"""The stdio MCP server end to end: handshake, tool list, and real tool calls against a local page through the shared
daemon (own Playwright target), including image content for screenshots and state shared with the CLI.
Run: python3 -m unittest tests.test_mcp -v"""
import functools, http.server, json, os, shutil, subprocess, sys, tempfile, threading, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
BOOT = "import sys; sys.path.insert(0, %r); from provenance_browser.cli import main; sys.exit(main(sys.argv[1:]))" % SRC
PAGE = """<!doctype html><title>MCP Page</title><h1>Hello MCP</h1><label for=q>Search box</label><input id=q>
<button onclick="out.textContent = 'got:' + q.value">Send</button><div id=out>idle</div>"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Mcp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = tempfile.mkdtemp(prefix="pb_mcp_site_")
        with open(os.path.join(cls.site, "index.html"), "w") as f:
            f.write(PAGE)
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=cls.site))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.httpd.server_address[1]}/index.html"
        cls.home = tempfile.mkdtemp(prefix="pb_m_", dir="/tmp")
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))}
        cls.env.update(PROVENANCE_BROWSER_HOME=cls.home, PROVENANCE_BROWSER_EXT_PORT="0",
                       PROVENANCE_BROWSER_IDLE="120")
        cls.proc = subprocess.Popen([sys.executable, "-c", BOOT, "mcp"], env=cls.env, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.proc.stdin.close()
        cls.proc.wait(timeout=30)
        subprocess.run([sys.executable, "-c", BOOT, "stop"], env=cls.env, capture_output=True, timeout=60)
        cls.httpd.shutdown()
        shutil.rmtree(cls.site, ignore_errors=True)
        shutil.rmtree(cls.home, ignore_errors=True)

    def rpc(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method, **({"params": params} if params is not None else {})}
        if not notify:
            type(self).n += 1
            msg["id"] = self.n
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        if notify:
            return None
        resp = json.loads(self.proc.stdout.readline())
        self.assertEqual(resp.get("id"), msg["id"])
        return resp

    def tool(self, name, **args):
        r = self.rpc("tools/call", {"name": name, "arguments": args})["result"]
        return r, "\n".join(c["text"] for c in r["content"] if c["type"] == "text")

    def test_1_handshake_and_tools(self):
        r = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "test", "version": "0"}})["result"]
        self.assertEqual(r["protocolVersion"], "2025-06-18")
        self.assertEqual(r["serverInfo"]["name"], "provenance-browser")
        self.rpc("notifications/initialized", notify=True)
        tools = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, {"browser", "browser_batch"})
        for t in tools:
            self.assertEqual(t["inputSchema"]["type"], "object")
        self.assertEqual(self.rpc("ping")["result"], {})

    def test_2_open_act_batch_screenshot(self):
        r, text = self.tool("browser", cmd=f"open {self.url}")
        self.assertFalse(r["isError"], text)
        self.assertIn("# Hello MCP", text)
        self.assertRegex(text, r'e\d+ textbox "Search box"')
        r, text = self.tool("browser_batch", steps=["type 'find=search box' 'hi mcp'", "click find=send",
                                                    "text --grep got"])
        self.assertFalse(r["isError"], text)
        self.assertIn("got:hi mcp", text)
        r, text = self.tool("browser", cmd="screenshot --region 0,0,200,100")
        imgs = [c for c in r["content"] if c["type"] == "image"]
        self.assertEqual(len(imgs), 1, text)
        self.assertEqual(imgs[0]["mimeType"], "image/jpeg")
        self.assertIn("(200x100 jpeg", text)
        handle = text.split()[-1]
        self.assertRegex(handle, r"^shot#\d+$")
        r, text = self.tool("browser", cmd=f"view {handle}")  # a kept picture comes back as an image again
        self.assertEqual(len([c for c in r["content"] if c["type"] == "image"]), 1, text)
        r, text = self.tool("browser", cmd="click e999")
        self.assertTrue(r["isError"])
        self.assertIn("unknown ref", text)

    def test_2b_optional_crops_are_lazy(self):
        from provenance_browser.mcp_server import images, lazy_vision
        weak = ("vision (2 control(s) without a name): /x/v.jpg (420x240 jpeg, ~135 image tokens) shot#4: Read it if "
                "the text isn't enough, then act by ref or `click @x,y` (pixels in that image)")
        self.assertEqual(images("click", weak), [])  # not attached...
        self.assertIn(": `view shot#4` shows it if the text isn't enough", lazy_vision(weak))  # ...but one call away
        strong = weak.replace("Read it if the text isn't enough", "look at it")
        self.assertEqual(lazy_vision(strong), strong)

    def test_3_state_shared_with_cli(self):
        self.tool("browser", cmd=f"open {self.url}")
        out = subprocess.run([sys.executable, "-c", BOOT, "tabs"], env=self.env, capture_output=True, text=True,
                             timeout=60).stdout
        self.assertIn("MCP Page", out)  # the CLI sees the tab the MCP client opened (one daemon)


if __name__ == "__main__":
    unittest.main()
