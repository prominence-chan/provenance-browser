"""Several agents on one machine, without a browser: daemons share the extension port (one owns it, the others relay
through it and take over when it exits), and each agent session gets its own tabs (own current tab, `close` only
closes its own, never the user's). A fake extension speaks the real websocket protocol.
Run: python3 -m unittest tests.test_sharing -v"""
import base64, json, os, secrets, shutil, socket, sys, tempfile, threading, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
EXT_ID = "ebbjnbjjpokmglkojecfbcimhonelopi"
PORT = 18791


def fresh_modules(home):
    """provenance_browser configured for `home` (config is read at import)."""
    for k in [k for k in os.environ if k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))]:
        del os.environ[k]
    os.environ.update(PROVENANCE_BROWSER_HOME=home, PROVENANCE_BROWSER_EXT_PORT=str(PORT),
                      PROVENANCE_BROWSER_SHARED_DIR=os.path.join(os.path.dirname(home), "pb_shared_" + os.path.basename(home)))
    for m in [m for m in sys.modules if m.startswith("provenance_browser")]:
        del sys.modules[m]
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    import provenance_browser.chrome_bridge as cb
    return cb


_ENV, _MODS = {}, {}


def setUpModule():  # what the other test modules imported, to put back afterwards
    _ENV.update(os.environ)
    _MODS.update({k: v for k, v in sys.modules.items() if k.startswith("provenance_browser")})


def tearDownModule():  # put the environment and the modules other test modules imported back
    os.environ.clear()
    os.environ.update(_ENV)
    for m in [m for m in sys.modules if m.startswith("provenance_browser")]:
        del sys.modules[m]
    sys.modules.update(_MODS)


class FakeChrome:
    """Tabs of a fake Chrome: the agent group and the user's own tabs, and the ops the extension runs on them."""

    def __init__(self):
        self.tabs = {}  # id -> {"url", "title", "group": bool}
        self.next = 100
        self.events = {"newTabs": [], "newTabOpeners": {}}
        self.lock = threading.Lock()

    def add(self, url, group=True, opener=None):
        with self.lock:
            self.next += 1
            self.tabs[self.next] = {"url": url, "title": url.rsplit("/", 1)[-1], "group": group}
            if group and opener is not None:
                self.events["newTabs"].append(self.next)
                self.events["newTabOpeners"][str(self.next)] = opener
            return self.next

    def info(self, i):
        t = self.tabs[i]
        return {"id": i, "title": t["title"], "url": t["url"], "active": False, "status": "complete"}

    def ours(self, i):
        if i not in self.tabs:
            raise RuntimeError(f"no tab {i}")
        if not self.tabs[i]["group"]:
            raise RuntimeError(f"tab {i} isn't in the Provenance group")

    def op(self, op, p):
        if op == "info":
            return {"version": "test", "ua": "Macintosh", "tabs": [self.info(i) for i in self.tabs if self.tabs[i]["group"]]}
        if op == "tabs":
            return [self.info(i) for i in sorted(self.tabs) if self.tabs[i]["group"]]
        if op == "open":
            if not p.get("newTab") and p.get("tabId") is not None:
                self.ours(p["tabId"])
                self.tabs[p["tabId"]]["url"] = p["url"]
                self.tabs[p["tabId"]]["title"] = p["url"].rsplit("/", 1)[-1]
                return self.info(p["tabId"])
            return self.info(self.add(p["url"]))
        if op in ("tab", "activate", "settle"):
            self.ours(p["tabId"])
            return self.info(p["tabId"])
        if op == "close":
            self.ours(p["tabId"])
            del self.tabs[p["tabId"]]
            return True
        if op == "frames":
            self.ours(p["tabId"])
            u = self.tabs[p["tabId"]]["url"]
            fn = p.get("fn")
            res = {"snapshot": {"url": u, "title": self.tabs[p["tabId"]]["title"], "scroll": [0, 0], "items": [],
                                "texts": ["page " + u], "doc": 1, "vw": 1280, "vh": 900},
                   "check": True, "challenge": {}, "busy": False}.get(fn)
            return [{"frameId": 0, "result": res, "url": u, "parent": -1}]
        if op == "cdp":
            self.ours(p["tabId"])
            return {"result": {"type": "string", "value": "visible"}}
        if op == "echo":
            time.sleep(float(p.get("sleep") or 0))
            return p
        raise RuntimeError("unknown op " + op)

    def run(self, op, p):
        try:
            res = {"ok": True, "result": self.op(op, p)}
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "error": str(e)}
        with self.lock:
            if self.events["newTabs"]:
                res["events"] = {"newTabs": self.events["newTabs"], "newTabOpeners": self.events["newTabOpeners"]}
                self.events = {"newTabs": [], "newTabOpeners": {}}
        return res


class FakeExtension(threading.Thread):
    """The extension's side of the bridge: connects to 127.0.0.1:PORT/ext, pairs by HMAC like background.js, runs
    ops on a FakeChrome, and reconnects (to whichever daemon holds the port) when the connection drops."""

    def __init__(self, chrome, token):
        super().__init__(daemon=True)
        self.chrome, self.token, self.stop, self.connects = chrome, token, False, 0
        self.sock = None

    def hm(self, msg):
        import hashlib, hmac
        return hmac.new(self.token.encode(), msg.encode(), hashlib.sha256).hexdigest()

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big")
                                if n < 65536 else bytes([0x80 | 127]) + n.to_bytes(8, "big"))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def read(self, n):
        while len(self.buf) < n:
            c = self.sock.recv(65536)
            if not c:
                raise EOFError
            self.buf += c
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self):
        b1, b2 = self.read(2)
        n = b2 & 0x7F
        if n == 126:
            n = int.from_bytes(self.read(2), "big")
        elif n == 127:
            n = int.from_bytes(self.read(8), "big")
        data = self.read(n)
        if b1 & 0x0F == 8:
            raise EOFError
        return json.loads(data)

    def session(self):
        self.sock = socket.create_connection(("127.0.0.1", PORT), timeout=5)
        self.buf = b""
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /ext HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                           f"Origin: chrome-extension://{EXT_ID}\r\n\r\n").encode())
        while b"\r\n\r\n" not in self.buf:
            c = self.sock.recv(4096)
            if not c:
                raise EOFError
            self.buf += c
        head, _, self.buf = self.buf.partition(b"\r\n\r\n")
        assert b" 101 " in head.split(b"\r\n")[0], head
        cnonce = secrets.token_hex(8)
        self.send({"type": "hello", "cnonce": cnonce, "version": "test"})
        ch = self.recv()
        assert ch["proof"] == self.hm("server:" + cnonce)
        self.send({"type": "auth", "proof": self.hm("client:" + ch["snonce"]), "version": "test", "ua": "Macintosh"})
        assert self.recv()["type"] == "ready"
        self.connects += 1
        self.sock.settimeout(None)
        while not self.stop:
            m = self.recv()
            if m.get("type") == "cmd":
                def answer(m=m):
                    r = self.chrome.run(m["op"], m.get("params") or {})
                    try:
                        self.send({"type": "res", "id": m["id"], **r})
                    except OSError:
                        pass
                threading.Thread(target=answer, daemon=True).start()

    def run(self):
        while not self.stop:
            try:
                self.session()
            except (OSError, EOFError, ValueError, AssertionError):
                pass
            try:
                self.sock and self.sock.close()
            except OSError:
                pass
            time.sleep(0.2)


def wait_for(cond, secs=10):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


class SharedBridge(unittest.TestCase):
    """One owner per machine; every other daemon relays; the port changes hands when the owner exits."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="pb_s_", dir="/tmp")
        self.cb = fresh_modules(self.home)
        from provenance_browser.pairing import write_pair
        self.token = secrets.token_hex(16)
        write_pair({"token": self.token, "created": time.time()})
        self.chrome = FakeChrome()
        self.ext = None
        self.bridges = []

    def tearDown(self):
        if self.ext:
            self.ext.stop = True
        for b in self.bridges:
            b.close()
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.rmtree(os.environ["PROVENANCE_BROWSER_SHARED_DIR"], ignore_errors=True)
        time.sleep(0.3)

    def bridge(self):
        b = self.cb.ExtBridge(PORT, takeover_poll=0.1)
        self.bridges.append(b)
        return b

    def test_relay_shares_the_extension_and_takes_over(self):
        a = self.bridge()
        b = self.bridge()
        self.assertEqual(a.mode, "owner")
        self.assertEqual(b.mode, "relay", b.error)
        self.ext = FakeExtension(self.chrome, self.token)
        self.ext.start()
        self.assertTrue(wait_for(lambda: a.connected() and b.connected()), (a.connected(), b.connected(), b.error))
        self.assertIn(f"pid {os.getpid()}", b.shared_note())
        # both daemons drive the one extension at once; replies go back to whoever asked
        out = {}

        def go(name, br, n):
            out[name] = [br.call("echo", {"who": name, "i": i, "sleep": 0.02}, 5)[0]["who"] for i in range(n)]
        ts = [threading.Thread(target=go, args=(n, br, 15)) for n, br in (("a", a), ("b", b))]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(out, {"a": ["a"] * 15, "b": ["b"] * 15})
        # an error in the extension comes back as the same error through the relay
        with self.assertRaisesRegex(self.cb.UserError, "no tab 999"):
            b.call("tab", {"tabId": 999}, 5)
        # the owner exits (say, restarted for new code): b takes the port, the extension reconnects to b
        a.close()
        self.assertTrue(wait_for(lambda: b.mode == "owner" and b.connected(), 15), (b.mode, b.connected()))
        self.assertGreaterEqual(self.ext.connects, 2)
        self.assertEqual(b.call("echo", {"who": "b"}, 5)[0]["who"], "b")
        c = self.bridge()  # a third daemon now relays through b
        self.assertEqual(c.mode, "relay", c.error)
        self.assertTrue(wait_for(c.connected))
        self.assertEqual(c.call("echo", {"who": "c"}, 5)[0]["who"], "c")

    def test_call_during_handover_waits_instead_of_failing(self):
        a = self.bridge()
        b = self.bridge()
        self.ext = FakeExtension(self.chrome, self.token)
        self.ext.start()
        self.assertTrue(wait_for(lambda: a.connected() and b.connected()))
        a.close()
        t0 = time.time()
        self.assertEqual(b.call("echo", {"who": "b"}, 5)[0]["who"], "b")  # rides out the handover
        self.assertLess(time.time() - t0, 9)

    def test_port_held_by_something_else_says_so(self):
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", PORT))
        srv.listen(8)

        def refuse():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                c.recv(4096)
                c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                c.close()
        threading.Thread(target=refuse, daemon=True).start()
        try:
            b = self.bridge()
            self.assertNotEqual(b.mode, "owner")
            self.assertIn("doesn't share the Chrome extension", b.error)
            with self.assertRaisesRegex(self.cb.UserError, "isn't connected .*doesn't share"):
                b.call("tabs", {}, 2)
        finally:
            srv.close()

    def test_relay_needs_the_pairing_token(self):
        a = self.bridge()
        lc = socket.create_connection(("127.0.0.1", PORT), timeout=5)
        lc.sendall(b"GET /relay HTTP/1.1\r\nHost: x\r\nUpgrade: pb-relay\r\nConnection: Upgrade\r\n\r\n")
        data = b""
        while data.count(b"\n") < 5:
            data += lc.recv(4096)
        self.assertIn(b"101", data.split(b"\r\n")[0])
        lc.sendall(json.dumps({"type": "auth", "proof": "0" * 64}).encode() + b"\n")
        rest = b""
        while b"denied" not in rest:
            chunk = lc.recv(4096)
            if not chunk:
                break
            rest += chunk
        self.assertIn(b"denied", rest)
        self.assertNotIn(self.token.encode(), data + rest)
        lc.close()
        # a browser page can't open the relay (it always sends an Origin)
        s = socket.create_connection(("127.0.0.1", PORT), timeout=5)
        s.sendall(b"GET /relay HTTP/1.1\r\nHost: x\r\nUpgrade: pb-relay\r\nOrigin: https://evil.example\r\n\r\n")
        self.assertIn(b"403", s.recv(200))
        s.close()
        self.assertEqual(a.mode, "owner")


class FakeBridge:
    """ChromeTarget's bridge, answered in process by a FakeChrome."""

    def __init__(self, chrome):
        self.chrome, self.info, self.mode = chrome, {"ua": "Macintosh", "version": "test"}, "owner"

    def connected(self):
        return True

    def call(self, op, params, timeout=30):
        from provenance_browser.util import UserError
        r = self.chrome.run(op, params)
        if not r["ok"]:
            raise UserError(r["error"])
        return r["result"], r.get("events")


class TabOwnership(unittest.TestCase):
    """Each agent session has its own current tab; nothing without --tab touches another session's tab; `close`
    only closes the session's own tabs and never the user's."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="pb_o_", dir="/tmp")
        self.cb = fresh_modules(self.home)
        self.chrome = FakeChrome()
        self.user_tab = self.chrome.add("https://user.example/mine", group=False)    # the user's, outside the group
        self.dragged = self.chrome.add("https://user.example/dragged", group=True)   # the user put it in the group
        self.t = self.cb.ChromeTarget(FakeBridge(self.chrome))

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.rmtree(os.environ["PROVENANCE_BROWSER_SHARED_DIR"], ignore_errors=True)

    def run_as(self, session, cmd, *args, **opts):
        return self.t.run(cmd, list(args), {"_session": session, "quiet": True, **opts})

    def url(self, pid):
        return self.chrome.tabs[self.t.cids[pid]]["url"]

    def test_sessions_get_their_own_tabs(self):
        UE = self.cb.UserError
        out = self.run_as("A", "open", "https://a.example/1")
        ta = int(out.split()[1])
        tb = int(self.run_as("B", "open", "https://b.example/1").split()[1])  # no --new-tab: still a new tab for B
        self.assertNotEqual(ta, tb)
        self.run_as("A", "open", "https://a.example/2")       # navigates A's tab, not B's
        self.assertEqual(self.url(ta), "https://a.example/2")
        self.assertEqual(self.url(tb), "https://b.example/1")
        self.assertIn("b.example/1", self.run_as("B", "text"))  # B's reads go to B's tab
        self.assertIn("a.example/2", self.run_as("A", "text"))
        # a session that never opened anything doesn't fall back onto someone else's (or the user's) tab
        with self.assertRaisesRegex(UE, "has no tab in the user's Chrome yet"):
            self.run_as("C", "text")
        # tabs lists everything in the group, marking what isn't yours
        listing = self.run_as("B", "tabs")
        self.assertRegex(listing, rf"(?m)^\* tab {tb} · ")
        self.assertRegex(listing, rf"(?m)^  tab {ta} · .*\[another agent session's\]$")
        self.assertRegex(listing, r"(?m)dragged.*\[not opened by an agent here\]$")
        # explicit --tab still works for reading another tab
        self.assertIn("a.example/2", self.run_as("B", "text", tab=str(ta)))
        # but switching onto another session's tab needs --force, and close never closes it
        with self.assertRaisesRegex(UE, "another agent session's"):
            self.run_as("B", "tab", str(ta))
        with self.assertRaisesRegex(UE, "belongs to another agent session"):
            self.run_as("B", "close", str(ta))
        with self.assertRaisesRegex(UE, "belongs to the user"):
            self.run_as("B", "close", str(self.t.ids[self.dragged]))
        self.assertIn(self.t.cids[ta], self.chrome.tabs)
        # B opens a second tab, then cleans up: only B's two tabs go
        tb2 = int(self.run_as("B", "open", "https://b.example/2", **{"new-tab": True}).split()[1])
        out = self.run_as("B", "close", all=True)
        self.assertIn(f"closed 2 tab(s) ({tb}, {tb2})", out)
        self.assertEqual(sorted(self.chrome.tabs), sorted([self.user_tab, self.dragged, self.t.cids[ta]]))
        self.assertIn("a.example/2", self.run_as("A", "text"))  # A never noticed
        self.assertEqual(self.run_as("B", "close", all=True), "closed 0 tab(s); this session has no tabs left")

    def test_a_tab_closed_from_outside_is_reported(self):
        ta = int(self.run_as("A", "open", "https://a.example/1").split()[1])
        ta2 = int(self.run_as("A", "open", "https://a.example/2", **{"new-tab": True}).split()[1])
        del self.chrome.tabs[self.t.cids[ta2]]  # the user (or a cleanup script) closes A's current tab
        with self.assertRaisesRegex(self.cb.UserError, f"tab {ta2} is gone"):
            self.run_as("A", "text")
        out = self.run_as("A", "text")  # then it says where it is now instead of switching silently
        self.assertIn(f"(your tab {ta2} was closed outside this session; now on your tab {ta})", out)
        self.assertIn("a.example/1", out)
        self.assertNotIn("closed outside", self.run_as("A", "text"))
        self.assertNotIn("closed outside", self.run_as("A", "close"))  # closing it yourself isn't news
        with self.assertRaisesRegex(self.cb.UserError, f"tab {ta} is gone|no tab {ta}"):
            self.t.cid(ta)

    def test_popups_belong_to_the_opener_tabs_session(self):
        ta = int(self.run_as("A", "open", "https://a.example/1").split()[1])
        tb = int(self.run_as("B", "open", "https://b.example/1").split()[1])
        # A's page opens a popup, but the event reaches the daemon with B's next command
        self.chrome.add("https://a.example/popup", group=True, opener=self.t.cids[ta])
        out = self.run_as("B", "text")
        self.assertNotIn("opened new tab", out)
        self.assertIn("b.example/1", self.run_as("B", "text"))
        popup = max(self.t.cids)
        self.assertEqual(self.t.owner[popup], "A")
        self.assertNotEqual(popup, tb)
        self.run_as("A", "close", str(popup))  # A may close it: it's A's

    def test_a_tab_that_appears_during_a_read_isnt_claimed(self):
        self.run_as("A", "open", "https://a.example/1")
        self.chrome.add("https://someone.example/else", group=True)  # no opener known (an older extension)
        self.chrome.events["newTabs"].append(max(self.chrome.tabs))
        out = self.run_as("B", "tabs")
        self.assertNotIn("opened new tab", out)
        self.assertRegex(out, r"someone.example/else \[not opened by an agent here\]")

    def test_owners_survive_a_daemon_restart(self):
        ta = int(self.run_as("A", "open", "https://a.example/1").split()[1])
        tb = int(self.run_as("B", "open", "https://b.example/1").split()[1])
        t2 = self.cb.ChromeTarget(FakeBridge(self.chrome))  # a new daemon, same state folder, same Chrome
        out = t2.run("text", [], {"_session": "B", "quiet": True})
        self.assertIn("b.example/1", out)
        self.assertEqual(t2.owner.get(ta), "A")
        self.assertEqual(t2.owner.get(tb), "B")
        with self.assertRaisesRegex(self.cb.UserError, "another agent session"):
            t2.run("close", [str(ta)], {"_session": "B"})

    def test_owners_are_shared_between_daemons_of_different_state_folders(self):
        ta = int(self.run_as("A", "open", "https://a.example/1").split()[1])
        a_cid = self.t.cids[ta]
        # another daemon (other HOME, same machine-wide owner map) driving the same Chrome through the relay
        other_home = tempfile.mkdtemp(prefix="pb_o2_", dir="/tmp")
        try:
            self.cb.cfg.HOME = other_home
            t2 = self.cb.ChromeTarget(FakeBridge(self.chrome))
            with self.assertRaisesRegex(self.cb.UserError, "has no tab in the user's Chrome yet"):
                t2.run("text", [], {"_session": "B", "quiet": True})
            p2 = t2.ids[a_cid]
            with self.assertRaisesRegex(self.cb.UserError, "belongs to another agent session"):
                t2.run("close", [str(p2)], {"_session": "B"})
            # a client that names no session gets the newest tab nobody owns (the user's dragged one), never A's
            out = t2.run("text", [], {"quiet": True})
            self.assertIn("user.example/dragged", out)
            self.assertIn(a_cid, self.chrome.tabs)
        finally:
            shutil.rmtree(other_home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
