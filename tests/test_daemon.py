"""The daemon and its IPC, without launching a browser: Unix socket permissions, auth, persistent and concurrent
connections, warm-call latency (in-process and through the real CLI), restart on code change and on an older
protocol, idle exit. Run: python3 -m unittest tests.test_daemon -v"""
import json, os, shutil, socket, stat, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
BOOT = "import sys; sys.path.insert(0, %r); from provenance_browser.cli import main; sys.exit(main(sys.argv[1:]))" % SRC


def env_for(home, **extra):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))}
    e.update({"PROVENANCE_BROWSER_HOME": home, "PROVENANCE_BROWSER_EXT_PORT": "0", "PROVENANCE_BROWSER_IDLE": "120"})
    e.update(extra)
    return e


def cli(home, *argv, **extra):
    return subprocess.run([sys.executable, "-c", BOOT, *argv], env=env_for(home, **extra), capture_output=True,
                          text=True, timeout=90)


def state(home):
    with open(os.path.join(home, "daemon.json")) as f:
        return json.load(f)


def client_in(home):
    """The client module configured for `home` (a fresh interpreter would read the env; here we set it first)."""
    os.environ.update(env_for(home))
    for m in [m for m in sys.modules if m.startswith("provenance_browser")]:
        del sys.modules[m]
    sys.path.insert(0, SRC)
    from provenance_browser import client
    return client


class Daemon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp(prefix="pb_d_", dir="/tmp")  # short path: fits a Unix socket
        r = cli(cls.home, "status")
        assert "not running" in r.stdout, r.stdout + r.stderr
        cls.client = client_in(cls.home)
        cls.st = cls.client.ensure({"target": "own"})

    @classmethod
    def tearDownClass(cls):
        cli(cls.home, "stop")
        shutil.rmtree(cls.home, ignore_errors=True)

    def test_01_unix_socket_private(self):
        st = state(self.home)
        self.assertTrue(st["sock"].endswith("daemon.sock"))
        mode = os.stat(st["sock"]).st_mode
        self.assertTrue(stat.S_ISSOCK(mode))
        self.assertEqual(mode & 0o077, 0, oct(mode))
        self.assertEqual(os.stat(os.path.join(self.home, "daemon.json")).st_mode & 0o077, 0)
        self.assertEqual(st["v"], 3)

    def test_02_bad_token_refused(self):
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.st["sock"])
        s.sendall(json.dumps({"token": "nope", "cmd": "status"}).encode() + b"\n")
        r = json.loads(s.recv(4000).split(b"\n")[0])
        s.close()
        self.assertFalse(r["ok"])
        self.assertTrue(r["out"].startswith("forbidden: this client's token is for an earlier daemon"), r["out"])
        self.assertNotIn(self.st["token"], r["out"])
        # a client holding a replaced daemon's token rereads daemon.json and goes through, once
        stale = {**self.st, "token": "0" * 32}
        self.assertTrue(self.client.call(stale, "ping")["ok"])
        self.assertEqual(stale["token"], self.st["token"])
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.st["sock"])
        s.sendall(b"not json\n")
        self.assertIn(b"bad request", s.recv(200))
        s.close()

    def test_03_persistent_and_interleaved_connections(self):
        a, b = self.client.Conn(self.st), self.client.Conn(self.st)
        try:
            for _ in range(3):
                self.assertEqual(a.request("ping")["out"], "pong")
                self.assertEqual(b.request("ping")["out"], "pong")
            slow = socket.socket(socket.AF_UNIX)  # a client that sends half a request doesn't block the others
            slow.connect(self.st["sock"])
            slow.sendall(b'{"token": "')
            self.assertEqual(a.request("ping")["out"], "pong")
            slow.close()
        finally:
            a.close()
            b.close()

    def test_04_warm_latency(self):
        n = 200
        conn = self.client.Conn(self.st)
        t = time.perf_counter()
        for _ in range(n):
            conn.request("ping")
        persistent = (time.perf_counter() - t) / n * 1000
        conn.close()
        t = time.perf_counter()
        for _ in range(n):
            self.client.call(self.st, "ping")
        oneshot = (time.perf_counter() - t) / n * 1000
        runs = []
        for _ in range(5):
            t = time.perf_counter()
            r = subprocess.run([sys.executable, "-m", "provenance_browser", "status"], env=env_for(self.home, PYTHONPATH=SRC),
                               capture_output=True, text=True, timeout=30)
            runs.append((time.perf_counter() - t) * 1000)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("own browser: not started", r.stdout)
        cli_ms = sorted(runs)[len(runs) // 2]
        print(f"\n  warm round trip: persistent {persistent:.2f} ms, one-shot {oneshot:.2f} ms, CLI process {cli_ms:.0f} ms",
              file=sys.stderr)
        self.assertLess(persistent, 5)
        self.assertLess(oneshot, 10)
        self.assertLess(cli_ms, 400)

    def test_05_batch_errors_dont_kill_the_daemon(self):
        r = self.client.call(self.st, "batch", ["text --grep"], {"target": "own"})
        self.assertFalse(r["ok"])
        self.assertEqual(self.client.call(self.st, "ping")["out"], "pong")

    def test_05b_python_api(self):
        from provenance_browser import Browser, BrowserError
        with Browser() as b:
            self.assertEqual(b("ping"), "pong")
            with self.assertRaises(BrowserError) as cm:
                b("tabs", target="chrome")  # the bridge is off here: a clear error, no browser started
            self.assertIn("bridge is off", str(cm.exception))
            self.assertEqual(b("ping"), "pong")  # same connection still good

    def test_05c_login_goes_to_the_users_chrome_only(self):
        # the bridge is off here: login refuses (with how to connect Chrome) instead of opening the own profile,
        # even when the env default target is own; no own tab gets opened
        before = self.client.call(self.st, "status")["out"]
        for extra in ({}, {"PROVENANCE_BROWSER_TARGET": "own"}):
            r = cli(self.home, "login", "https://example.com/login", **extra)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("login needs the user's own Chrome", r.stdout)
            self.assertIn("setup chrome", r.stdout)
            self.assertNotIn("visible browser window", r.stdout)
        r = self.client.call(self.st, "login", ["https://example.com"], {})
        self.assertFalse(r["ok"])
        self.assertIn("Don't sign in on the private browser", r["out"])
        self.assertEqual(self.client.call(self.st, "status")["out"], before)

    def test_06_restart_on_code_change_and_old_protocol(self):
        pid = state(self.home)["pid"]
        st = state(self.home)
        st["code"] = "0"  # pretend the package changed since it started
        with open(os.path.join(self.home, "daemon.json"), "w") as f:
            json.dump(st, f)
        r = cli(self.home, "status")
        self.assertEqual(r.returncode, 0, r.stderr)
        new = state(self.home)
        self.assertNotEqual(new["pid"], pid)
        self.assertNotEqual(new["code"], "0")
        time.sleep(0.5)
        with self.assertRaises(OSError):
            os.kill(pid, 0)
        st = state(self.home)  # an older daemon (HTTP protocol v2) gets replaced too
        st["v"] = 2
        with open(os.path.join(self.home, "daemon.json"), "w") as f:
            json.dump(st, f)
        self.assertIn("browser not running", cli(self.home, "status").stdout)  # status never starts one
        self.assertEqual(cli(self.home, "ext_status").returncode, 0)  # any real command replaces it
        self.assertEqual(state(self.home)["v"], 3)
        self.assertNotEqual(state(self.home)["pid"], st["pid"])
        type(self).st = state(self.home)


class Idle(unittest.TestCase):
    def test_idle_exit_cleans_up(self):
        home = tempfile.mkdtemp(prefix="pb_i_", dir="/tmp")
        try:
            self.assertEqual(subprocess.run([sys.executable, "-c", BOOT, "status"], env=env_for(home),
                                            capture_output=True).returncode, 0)
            client_in(home)
            os.environ["PROVENANCE_BROWSER_IDLE"] = "2"
            for m in [m for m in sys.modules if m.startswith("provenance_browser")]:
                del sys.modules[m]
            from provenance_browser import client
            st = client.ensure({"target": "own"})
            end = time.time() + 20
            while time.time() < end and client.pid_alive(st["pid"]):
                time.sleep(0.3)
            self.assertFalse(client.pid_alive(st["pid"]), "daemon didn't exit when idle")
            self.assertFalse(os.path.exists(os.path.join(home, "daemon.json")))
            self.assertFalse(os.path.exists(os.path.join(home, "daemon.sock")))
        finally:
            os.environ["PROVENANCE_BROWSER_IDLE"] = "120"
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
