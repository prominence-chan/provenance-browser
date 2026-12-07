"""Fast unit tests (no browser): the compact snapshot/diff engine, find and grep, flag and batch parsing, key
events, settings precedence, help text, `setup` MCP wiring, and the MCP request handler.
Run: python3 -m unittest tests.test_unit -v"""
import json, os, subprocess, sys, tempfile, shutil, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from provenance_browser import actions, args, integrations, mcp_server, snapshot  # noqa: E402
from provenance_browser.util import UserError  # noqa: E402


def item(ref, role, name, **kw):
    return {"ref": ref, "role": role, "name": name, "inView": True, **kw}


def page(items, texts=(), url="https://example.com/a"):
    return {"url": url, "title": "T", "items": list(items), "texts": list(texts), "scroll": [0, 0]}


class Snapshot(unittest.TestCase):
    def test_render_folds_runs_of_plain_links(self):
        items = [{"role": "heading", "name": "Menu", "level": 2, "inView": True}] + [
            item(f"e{i}", "link", f"Item {i}", href=f"/other/{i * 7}") for i in range(1, 6)] + [
            item("e9", "textbox", "Search", value="hi")]
        lines, shown = snapshot.render_view(page(items))
        self.assertEqual(lines[0], "## Menu")
        self.assertIn(" · ", lines[1])
        self.assertIn("e1 Item 1 → /other/7", lines[1])
        self.assertEqual(lines[2], 'e9 textbox "Search" = "hi"')
        self.assertRegex(lines[-1], r"\[6 of 6 elements · whole page fits\]")
        self.assertIn("e9", shown)

    def test_href_that_repeats_the_name_is_dropped(self):
        it = item("e1", "link", "Sponge cake", href="/wiki/Sponge_cake")
        self.assertEqual(snapshot.fmt_item(it, "https://en.wikipedia.org/wiki/Cake"), 'e1 link "Sponge cake"')

    def test_unnamed_control_shows_its_row(self):
        it = item("e4", "button", "", ctx="Granite Pan $30")
        self.assertEqual(snapshot.fmt_item(it), 'e4 button (in: Granite Pan $30)')

    def test_diff_reports_only_changes(self):
        before = page([item("e1", "button", "Go"), item("e2", "textbox", "Q")], ["idle"])
        _, seen = snapshot.render_view(before)
        after = page([item("e1", "button", "Go"), item("e2", "textbox", "Q", value="abc"),
                      item("e3", "link", "New thing", href="/x")], ["idle", "clicked!"])
        lines, _ = snapshot.diff_view(seen, before["texts"], after)
        self.assertIn('~ e2 textbox "Q" = "abc"', lines)
        self.assertTrue(any(ln.startswith("+ e3") for ln in lines), lines)
        self.assertIn("+ text: clicked!", lines)
        self.assertFalse(any("e1" in ln for ln in lines))
        gone, _ = snapshot.diff_view(seen, before["texts"], page([item("e1", "button", "Go")], ["idle"]))
        self.assertEqual(gone, ['- e2 textbox "Q"'])

    def test_find_scores_role_words_and_fuzz(self):
        items = [item("e1", "button", "Submit order"), item("e2", "link", "Order history"),
                 item("e3", "textbox", "Search products")]
        hits = snapshot.find_items(items, "search box")
        self.assertEqual(hits[0][0]["ref"], "e3")
        self.assertEqual(snapshot.find_items(items, "submit button")[0][0]["ref"], "e1")
        self.assertEqual(snapshot.find_items(items, "zebra unicorn"), [])

    def test_grep_text(self):
        text = "Intro\nElevation\n5,895 m\n" + "Filler.\n" * 50 + "\nIts summit elevation was surveyed in 2008."
        g = snapshot.grep_text(text, "elevation")
        self.assertIn("5,895 m", g)
        self.assertIn("surveyed", g)
        self.assertNotIn("Filler", g)
        self.assertIn("no lines with", snapshot.grep_text(text, "zebra"))
        self.assertIn("2008", snapshot.grep_text(text, "zebra|surveyed"))


class Parsing(unittest.TestCase):
    def test_parse_globals_values_and_bools(self):
        g, o, pos = args.parse(["click", "e3", "--tab", "2", "--quiet", "--grep", "a b", "--px=40", "--", "--x"])
        self.assertEqual(g, {"tab": "2"})
        self.assertEqual(o, {"quiet": True, "grep": "a b", "px": "40"})
        self.assertEqual(pos, ["click", "e3", "--x"])

    def test_batch_steps_strings_json_and_apostrophes(self):
        steps = actions.parse_steps(["type e4 don't --submit", "click 'find=go button'"], {})
        self.assertEqual(steps[0], ("type", ["e4", "don't"], {"submit": True}))
        self.assertEqual(steps[1][1], ["find=go button"])
        steps = actions.parse_steps([json.dumps([["click", "e3"], ["press", "Enter", {"quiet": True}]])], {})
        self.assertEqual(steps, [("click", ["e3"], {}), ("press", ["Enter"], {"quiet": True})])
        with self.assertRaises(UserError):
            actions.parse_steps(["text --grep"], {})  # a flag without its value: an error, not an exit

    def test_key_events(self):
        down, up = actions.key_events("Control+a", mac=True)
        self.assertEqual(down["commands"], ["selectAll"])
        self.assertEqual((down["modifiers"], up["type"]), (2, "keyUp"))
        with self.assertRaises(UserError):
            actions.key_events("Hyper+x")


def run_cli(*argv, env=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))}
    e.update(env or {})
    code = ("import sys; sys.path.insert(0, %r); from provenance_browser.cli import main; sys.exit(main(sys.argv[1:]))"
            % os.path.join(ROOT, "src"))
    return subprocess.run([sys.executable, "-c", code, *argv], env=e, capture_output=True, text=True, timeout=60)


class Settings(unittest.TestCase):
    def test_env_precedence_and_legacy_names(self):
        code = "import sys; sys.path.insert(0, %r); from provenance_browser import config as c; print(c.HOME, c.IDLE, c.GROUP)"
        base = {k: v for k, v in os.environ.items() if not k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))}
        out = subprocess.run([sys.executable, "-c", code % os.path.join(ROOT, "src")], capture_output=True, text=True,
                             env={**base, "BROWSER_PY_HOME": "/tmp/legacy", "BROWSER_PY_IDLE": "5",
                                  "PROVENANCE_BROWSER_IDLE": "7"}).stdout.split()
        self.assertEqual(out, ["/tmp/legacy", "7.0", "Provenance"])

    def test_help_is_short_and_generic(self):
        r = run_cli()
        self.assertEqual(r.returncode, 0)
        self.assertLess(len(r.stdout), 2000)
        self.assertIn("provenance-browser batch", r.stdout)
        self.assertNotIn("python3", r.stdout)
        full = run_cli("help", "all").stdout
        self.assertIn("cookies export", full)
        self.assertIn("setup claude|codex|provenance|agy|all", full)
        self.assertIn("provenance-browser setup chrome [--new]", full)
        self.assertRegex(run_cli("--version").stdout, r"^provenance-browser \d+\.\d+")

    def test_no_personal_paths_in_package(self):
        pkg = os.path.join(ROOT, "src", "provenance_browser")
        for dirpath, _, files in os.walk(pkg):
            for f in files:
                if f.endswith((".py", ".js", ".html", ".json", ".md")):
                    text = open(os.path.join(dirpath, f), encoding="utf-8").read()
                    self.assertNotRegex(text, r"/Users/|prominence|browser\.py setup", f)


class SetupMcp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="pb_setup_")
        self.env = {"HOME": self.d, "CODEX_HOME": os.path.join(self.d, "codex"),
                    "PROVENANCE_HOME": os.path.join(self.d, "prov"), "CLAUDE_CONFIG_DIR": os.path.join(self.d, "cc"),
                    "PROVENANCE_BROWSER_HOME": os.path.join(self.d, "state")}

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_show_then_wire_all_idempotently(self):
        os.makedirs(self.env["CODEX_HOME"])
        with open(os.path.join(self.env["CODEX_HOME"], "config.toml"), "w") as f:
            f.write('model = "x"\n\n[mcp_servers.other]\ncommand = "o"\n')
        r = run_cli("setup", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Claude Code (not wired)", r.stdout)
        self.assertIn("[mcp_servers.provenance-browser]", r.stdout)
        for _ in range(2):
            r = run_cli("setup", "all", "--skill", env=self.env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        codex = open(os.path.join(self.env["CODEX_HOME"], "config.toml")).read()
        self.assertEqual(codex.count("[mcp_servers.provenance-browser]"), 1)
        self.assertIn('[mcp_servers.other]\ncommand = "o"', codex)
        self.assertIn('model = "x"', codex)
        self.assertIn("[mcp_servers.provenance-browser.env]", codex)  # the exported state folder rides along
        self.assertIn("tool_timeout_sec = 180", codex)
        prov = open(os.path.join(self.env["PROVENANCE_HOME"], "config.toml")).read()
        self.assertIn('args = ["mcp"]', prov.replace('"-m", "provenance_browser", ', ""))
        with open(os.path.join(self.env["CLAUDE_CONFIG_DIR"], ".claude.json")) as f:
            cc = json.load(f)
        self.assertEqual(cc["mcpServers"]["provenance-browser"]["type"], "stdio")
        for c in ("cc", "codex", "prov", ".gemini/config"):
            self.assertTrue(os.path.exists(os.path.join(self.d, c, "skills", "provenance-browser", "SKILL.md")))
        with open(os.path.join(self.d, ".gemini", "config", "mcp_config.json")) as f:
            self.assertEqual(json.load(f)["mcpServers"]["provenance-browser"]["args"][-1], "mcp")
        self.assertIn("Codex (wired)", run_cli("setup", env=self.env).stdout)
        if sys.version_info >= (3, 11):
            import tomllib
            tomllib.loads(codex)

    def test_agy_merges_backs_up_and_is_idempotent(self):
        cfg_dir = os.path.join(self.d, ".gemini", "config")
        path = os.path.join(cfg_dir, "mcp_config.json")
        os.makedirs(cfg_dir)
        other = {"mcpServers": {"fs": {"command": "npx", "args": ["x"], "disabled": True}}, "extra": 1}
        with open(path, "w") as f:
            json.dump(other, f)
        self.assertIn("Antigravity / agy (not wired)", run_cli("setup", env=self.env).stdout)
        r = run_cli("setup", "agy", "--dry-run", "--skill", env=self.env)
        self.assertIn("would add mcpServers.provenance-browser", r.stdout)
        self.assertEqual(json.load(open(path)), other)
        self.assertFalse(os.path.exists(os.path.join(cfg_dir, "skills")))
        r = run_cli("setup", "agy", "--skill", env=self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("backup:", r.stdout)
        d = json.load(open(path))
        self.assertEqual(d["mcpServers"]["fs"], other["mcpServers"]["fs"])
        self.assertEqual(d["extra"], 1)
        entry = d["mcpServers"]["provenance-browser"]
        self.assertEqual(entry["args"][-1], "mcp")
        self.assertIn("PROVENANCE_BROWSER_HOME", entry["env"])
        self.assertEqual(json.load(open(path + ".bak")), other)
        skill = os.path.join(cfg_dir, "skills", "provenance-browser", "SKILL.md")
        self.assertTrue(open(skill).read().startswith("---\nname: provenance-browser"))
        before = open(path).read()
        r = run_cli("setup", "agy", "--skill", env=self.env)
        self.assertIn("already wired", r.stdout)
        self.assertIn("skill already", r.stdout)
        self.assertEqual(open(path).read(), before)
        self.assertEqual(json.load(open(path + ".bak")), other)  # no second rewrite, backup untouched
        self.assertIn("Antigravity / agy (wired)", run_cli("setup", env=self.env).stdout)

    def test_agy_empty_file_and_bad_json(self):
        cfg_dir = os.path.join(self.d, ".gemini", "config")
        path = os.path.join(cfg_dir, "mcp_config.json")
        os.makedirs(cfg_dir)
        open(path, "w").close()  # agy ships an empty file
        self.assertEqual(run_cli("setup", "agy", env=self.env).returncode, 0)
        self.assertIn("provenance-browser", json.load(open(path))["mcpServers"])
        self.assertFalse(os.path.exists(path + ".bak"))
        with open(path, "w") as f:
            f.write("{not json")
        r = run_cli("setup", "agy", env=self.env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not touching", r.stdout)
        self.assertEqual(open(path).read(), "{not json")

    def test_dry_run_writes_nothing(self):
        r = run_cli("setup", "codex", "--dry-run", env=self.env)
        self.assertIn("would write", r.stdout)
        self.assertFalse(os.path.exists(self.env["CODEX_HOME"]))
        self.assertEqual(run_cli("setup", "bogus", env=self.env).returncode, 1)

    def test_block_removal_keeps_neighbours(self):
        text = '[a]\nx = 1\n[mcp_servers.provenance-browser]\ncommand = "c"\n[mcp_servers.provenance-browser.env]\n' \
               'K = "v"\n[mcp_servers.z]\ncommand = "z"\n'
        out = integrations.without_block(text, "provenance-browser")
        self.assertEqual(out, '[a]\nx = 1\n[mcp_servers.z]\ncommand = "z"')


class McpHandler(unittest.TestCase):
    def test_initialize_list_and_errors_without_a_daemon(self):
        s = mcp_server.Session()
        r = mcp_server.handle(s, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                  "params": {"protocolVersion": "2024-11-05"}})
        self.assertEqual(r["result"]["protocolVersion"], "2024-11-05")
        self.assertIn("tools", r["result"]["capabilities"])
        tools = mcp_server.handle(s, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["browser", "browser_batch"])
        self.assertLess(len(json.dumps(tools)), 2400)  # the whole tool surface stays a few hundred tokens
        self.assertIsNone(mcp_server.handle(s, {"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(mcp_server.handle(s, {"jsonrpc": "2.0", "id": 3, "method": "nope"})["error"]["code"], -32601)
        r = mcp_server.call_tool(s, "browser", {"cmd": "setup chrome"})
        self.assertTrue(r["isError"])
        self.assertIn("interactive", r["content"][0]["text"])
        r = mcp_server.call_tool(s, "browser", {"cmd": "help"})
        self.assertFalse(r["isError"])
        self.assertIn("find=", r["content"][0]["text"])
        self.assertTrue(mcp_server.call_tool(s, "browser_batch", {"steps": []})["isError"])

    def test_image_detection(self):
        d = tempfile.mkdtemp(prefix="pb_img_")
        try:
            p = os.path.join(d, "a.jpg")
            with open(p, "wb") as f:
                f.write(b"\xff\xd8fake")
            self.assertEqual(len(mcp_server.images("screenshot", f"{p} (200x100 jpeg, ~27 image tokens)")), 1)
            self.assertEqual(len(mcp_server.images("batch", f"2. {p} (200x100 jpeg, ~27 image tokens)")), 1)
            strong = f"vision (canvas): {p} (10x10 jpeg, ~1 image tokens): look at it, then act"
            weak = f"vision (2 control(s) without a name): {p} (10x10 jpeg, ~1 image tokens): Read it if the text"
            self.assertEqual(len(mcp_server.images("click", strong)), 1)
            self.assertEqual(mcp_server.images("click", weak), [])
            self.assertEqual(mcp_server.images("text", "no pictures here"), [])
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
