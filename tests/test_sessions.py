"""Two agent sessions driving one daemon's own browser at the same time, through the real CLI: each has its own
current tab, an `open` without --tab never lands in the other's tab, and `close` only closes the session's own tabs.
Run: python3 -m unittest tests.test_sessions -v   (headless Chromium, temp state folder)"""
import functools, http.server, os, re, shutil, subprocess, sys, tempfile, threading, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_e2e import TOOL, Quiet, clean_env  # noqa: E402

PAGES = {
    f"{name}{i}.html": f"<!doctype html><title>{name.upper()} page {i}</title><h1>{name} content {i}</h1>"
                       f"<input placeholder='{name} box'><a href='{name}{i + 1}.html'>next {name}</a>"
    for name in ("alpha", "beta") for i in range(1, 30)
}


class TwoSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = tempfile.mkdtemp(prefix="pb_site_")
        for n, body in PAGES.items():
            with open(os.path.join(cls.site, n), "w") as f:
                f.write(body)
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=cls.site))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.home = tempfile.mkdtemp(prefix="pb_ss_", dir="/tmp")
        cls.env = clean_env(PROVENANCE_BROWSER_HOME=cls.home, PROVENANCE_BROWSER_EXT_PORT="0",
                            PROVENANCE_BROWSER_TARGET="own", PROVENANCE_BROWSER_IDLE="300")

    @classmethod
    def tearDownClass(cls):
        subprocess.run([sys.executable, *TOOL, "stop"], env=cls.env, capture_output=True, timeout=60)
        cls.httpd.shutdown()
        shutil.rmtree(cls.site, ignore_errors=True)
        shutil.rmtree(cls.home, ignore_errors=True)

    def b(self, session, *args, ok=True):
        p = subprocess.run([sys.executable, *TOOL, *args], env={**self.env, "PROVENANCE_BROWSER_SESSION": session},
                           capture_output=True, text=True, timeout=120)
        out = p.stdout + p.stderr
        if ok is not None:
            self.assertEqual(p.returncode == 0, ok, f"{session}: {args} -> {out}")
        return out

    def test_concurrent_sessions_stay_in_their_own_tabs(self):
        a = self.b("A", "open", f"{self.base}/alpha1.html")
        ta = re.search(r"tab (\d+)", a).group(1)
        b = self.b("B", "open", f"{self.base}/beta1.html")  # no --new-tab, and still not A's tab
        tb = re.search(r"tab (\d+)", b).group(1)
        self.assertNotEqual(ta, tb)
        errors = []

        def agent(session, name, n):
            try:
                for i in range(2, n):
                    out = self.b(session, "open", f"{self.base}/{name}{i}.html", "--no-snap", ok=None)
                    if f"{name.upper()} page {i}" not in out:
                        errors.append(f"{session} open {i}: {out[:200]}")
                    out = self.b(session, "text", ok=None)
                    if f"{name} content {i}" not in out:
                        errors.append(f"{session} text after open {i}: {out[:200]}")
                    out = self.b(session, "type", f"find={name} box", f"{session}{i}", ok=None)
                    if f"{name} box" not in out:
                        errors.append(f"{session} type {i}: {out[:200]}")
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))

        ts = [threading.Thread(target=agent, args=("A", "alpha", 9)), threading.Thread(target=agent, args=("B", "beta", 9))]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors, [])
        # each session's tab ended on its own page
        self.assertIn("alpha content 8", self.b("A", "text"))
        self.assertIn("beta content 8", self.b("B", "text"))
        # B can read A's tab when it names it, but can't close it or switch onto it
        self.assertIn("alpha content 8", self.b("B", "text", "--tab", ta))
        self.assertIn("another agent session", self.b("B", "close", ta, ok=False))
        self.assertIn("another agent session", self.b("B", "tab", ta, ok=False))
        tabs = self.b("B", "tabs")
        self.assertRegex(tabs, rf"(?m)^\* tab {tb} · ")
        self.assertRegex(tabs, rf"(?m)^  tab {ta} · .*another agent session's")
        # a popup-style new tab of B's, then B cleans up: only B's tabs close
        self.b("B", "open", f"{self.base}/beta20.html", "--new-tab", "--no-snap")
        out = self.b("B", "close", "--all")
        self.assertIn("closed 2 tab(s)", out)
        self.assertIn("alpha content 8", self.b("A", "text"))
        self.assertNotIn(f"tab {tb} ", self.b("A", "tabs"))
        # a session that never opened anything starts its own tab instead of using A's
        c = self.b("C", "open", f"{self.base}/beta3.html")
        self.assertNotIn(f"tab {ta} ", c.splitlines()[0])
        self.assertIn("alpha content 8", self.b("A", "text"))


if __name__ == "__main__":
    unittest.main()


class BackgroundTabScripts(unittest.TestCase):
    """The page-event scripts the chrome target uses in a background tab (where Chrome holds trusted mouse input),
    and the content-settle probe, run in a real page."""

    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True)
        cls.page = cls.browser.new_page()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def test_synthetic_click_hover_and_date_commit(self):
        import json
        from provenance_browser.actions import QUIET_JS
        from provenance_browser.chrome_bridge import FIELD_JS, SYNTH_JS, SYNTH_REF_JS
        p = self.page
        p.set_content("""<button id=b style="position:absolute;left:10px;top:10px;width:100px;height:40px"
          onclick="this.textContent='clicked'" data-bref=e1>go</button>
          <div id=h data-bref=e2 style="position:absolute;left:10px;top:80px;width:100px;height:40px"
          onmouseenter="this.textContent='hovered'">h</div>
          <input id=d data-bref=e3 placeholder="MM/DD/YYYY" onchange="window.changed=this.value">
          <ul id=l></ul>""")
        self.assertEqual(p.evaluate(SYNTH_JS % json.dumps([{"type": "click", "x": 50, "y": 30}])), "button")
        self.assertEqual(p.text_content("#b"), "clicked")
        p.evaluate(SYNTH_REF_JS % (json.dumps("e2"), json.dumps("hover")))
        self.assertEqual(p.text_content("#h"), "hovered")
        self.assertTrue(p.evaluate(FIELD_JS % (json.dumps("e3"), json.dumps("probe")))["datey"])
        p.fill("#d", "05/01/2027")
        p.evaluate(FIELD_JS % (json.dumps("e3"), json.dumps("commit")))
        self.assertEqual(p.evaluate("window.changed"), "05/01/2027")
        n0 = p.evaluate(QUIET_JS)[0]
        p.evaluate("for (let i = 0; i < 3; i++) document.getElementById('l').appendChild(document.createElement('li'))")
        self.assertGreater(p.evaluate(QUIET_JS)[0], n0)
