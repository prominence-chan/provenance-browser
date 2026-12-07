"""`setup` for agent clients: print or wire the stdio MCP server into Claude Code, Codex, Provenance, Antigravity
(agy CLI + desktop app), Gemini CLI and Cursor, optionally install SKILL.md (the CLI route: no tool schema in context
until the skill is used), and optionally make provenance-browser the client's default browser.

  setup                                     show the config for each client, whether it's installed and wired
  setup all                                 every client found on this machine (the rest are skipped and listed)
  setup <client> [<client> ...]             just those: claude codex provenance agy gemini cursor
      --dry-run   show the changes, write nothing      --skill   also install SKILL.md
      --prefer    tell the client to use provenance-browser instead of Claude in Chrome / its built-in browser, and
                  switch the competing browser off where the client has an official setting for it (implies --skill;
                  nothing is ever uninstalled)
      --name N    server name, default provenance-browser

Antigravity reads ~/.gemini/config/mcp_config.json (the file `agy mcp add` writes, shared with the desktop app)
and global skills from ~/.gemini/config/skills/<name>/SKILL.md. Files whose existing settings we change are backed
up to <file>.bak first."""
import json, os, re, shutil, subprocess, sys

from . import config as cfg

NAME = "provenance-browser"
CLIENTS = ("claude", "codex", "provenance", "agy", "gemini", "cursor")
LABELS = {"claude": "Claude Code", "codex": "Codex", "provenance": "Provenance", "agy": "Antigravity / agy",
          "gemini": "Gemini CLI", "cursor": "Cursor"}
JSON_CLIENTS = ("claude", "agy", "gemini", "cursor")
PROVENANCE_APP_HOME = "~/Library/Application Support/Provenance/codex-home"  # the desktop app's own config home

PREFER_START, PREFER_END = "<!-- provenance-browser:prefer -->", "<!-- /provenance-browser:prefer -->"
PREFER_TEXT = """Browser: for anything on the web (browsing, testing a page, filling a form, reading a site) use
provenance-browser (the `browser` / `browser_batch` MCP tools, or the `provenance-browser` CLI and its skill) instead
of Claude in Chrome, a built-in browser or other browser tools. Anything that needs an account or a login goes
through the user's own Chrome (`--target chrome`), never the private profile."""


def server_cmd():
    """(command, args) that launch the MCP server: the console script when it's on PATH, else this python."""
    exe = shutil.which("provenance-browser")
    if exe:
        return exe, ["mcp"]
    return sys.executable, ["-m", "provenance_browser", "mcp"]


def server_env():
    """Settings the user exported for this tool, carried into the client's config."""
    skip = {cfg.ENV_PREFIX + k for k in ("PROG", "ENV_NAME", "APP_DIRS")}
    return {k: v for k, v in sorted(os.environ.items()) if k.startswith(cfg.ENV_PREFIX) and k not in skip}


def home_of(client):
    if client == "claude":
        return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~")
    if client == "codex":
        return os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")
    if client == "agy":
        return os.path.expanduser("~/.gemini/config")
    if client == "gemini":
        return os.path.expanduser("~/.gemini")
    if client == "cursor":
        return os.path.expanduser("~/.cursor")
    return os.path.expanduser(os.environ.get("PROVENANCE_HOME") or "~/.provenance")


def homes_of(client):
    """Every config home to write for this client: Provenance's desktop app keeps its own next to the CLI's."""
    homes = [home_of(client)]
    if client == "provenance" and not os.environ.get("PROVENANCE_HOME"):
        app = os.path.expanduser(PROVENANCE_APP_HOME)
        if os.path.isfile(os.path.join(app, "config.toml")):
            homes.append(app)
    return homes


def config_path(client, home=None):
    name = {"claude": ".claude.json", "agy": "mcp_config.json", "gemini": "settings.json",
            "cursor": "mcp.json"}.get(client, "config.toml")
    return os.path.join(home or home_of(client), name)


def claude_dir():
    return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude")


def skill_dir(client, name=NAME, home=None):
    base = claude_dir() if client == "claude" else (home or home_of(client))
    return os.path.join(base, "skills", name)


def tilde(path):
    h = os.path.expanduser("~")
    return "~" + path[len(h):] if path == h or path.startswith(h + os.sep) else path


# ---------------------------------------------------------------- detection
def app_dirs():
    raw = os.environ.get(cfg.ENV_PREFIX + "APP_DIRS")
    dirs = raw.split(os.pathsep) if raw is not None else ["/Applications", "~/Applications"]
    return [os.path.expanduser(d) for d in dirs if d]


def markers(client):
    """(commands on PATH, app bundles, folders) any one of which shows the client is installed. Cursor's ~/.cursor
    and Gemini's ~/.gemini outlive the apps (and Antigravity shares ~/.gemini), so those two need the app or CLI."""
    return {"claude": (("claude",), ("Claude.app",), (claude_dir(),)),
            "codex": (("codex",), ("Codex.app",), (home_of("codex"),)),
            "provenance": (("provenance",), ("Provenance.app",), (home_of("provenance"),)),
            "agy": (("agy", "antigravity"), ("Antigravity.app",),
                    (os.path.expanduser("~/.gemini/antigravity"), os.path.expanduser("~/.gemini/antigravity-cli"))),
            "gemini": (("gemini",), (), ()),
            "cursor": (("cursor", "cursor-agent"), ("Cursor.app",), ())}[client]


def detect(client):
    """Why we think this client is installed ("codex on PATH", "Cursor.app", "~/.codex"), or None."""
    cmds, apps, dirs = markers(client)
    for c in cmds:
        if shutil.which(c):
            return f"{c} on PATH"
    for a in apps:
        for d in app_dirs():
            if os.path.isdir(os.path.join(d, a)):
                return a
    for d in dirs:
        if os.path.isdir(d):
            return tilde(d)
    return None


# ---------------------------------------------------------------- snippets
def toml_block(name):
    cmd, args = server_cmd()
    lines = [f"[mcp_servers.{toml_key(name)}]", f"command = {json.dumps(cmd)}",
             "args = [" + ", ".join(json.dumps(a) for a in args) + "]", "tool_timeout_sec = 180"]
    env = server_env()
    if env:
        lines += ["", f"[mcp_servers.{toml_key(name)}.env]"] + [f"{k} = {json.dumps(v)}" for k, v in env.items()]
    return "\n".join(lines) + "\n"


def toml_key(name):
    return name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else json.dumps(name)


def claude_entry():
    cmd, args = server_cmd()
    return {"type": "stdio", "command": cmd, "args": args, "env": server_env()}


def claude_cli_args(name):
    cmd, args = server_cmd()
    env = [x for k, v in server_env().items() for x in ("-e", f"{k}={v}")]
    return ["claude", "mcp", "add", "--scope", "user", *env, name, "--", cmd, *args]


def json_entry(client="agy"):
    """The mcpServers entry for agy, Gemini CLI and Cursor (Gemini's timeout is in ms; tools can take minutes)."""
    cmd, args = server_cmd()
    entry = {"command": cmd, "args": args}
    env = server_env()
    if env:
        entry["env"] = env
    if client == "gemini":
        entry["timeout"] = 180000
    return entry


agy_entry = json_entry


# ---------------------------------------------------------------- state
def read_json(path):
    """(dict, None) | (None, why). A missing or empty file is an empty object."""
    try:
        with open(path) as f:
            text = f.read()
    except FileNotFoundError:
        return {}, None
    except OSError as e:
        return None, str(e)
    try:
        d = json.loads(text) if text.strip() else {}
    except ValueError:
        return None, "isn't valid JSON"
    return (d, None) if isinstance(d, dict) else (None, "isn't a JSON object")


def wired(client, name=NAME):
    path = config_path(client)
    try:
        with open(path) as f:
            text = f.read()
    except OSError:
        return False
    if client in JSON_CLIENTS:
        try:
            return name in (json.loads(text).get("mcpServers") or {})
        except (ValueError, AttributeError):
            return False
    return bool(re.search(rf"^\[mcp_servers\.{re.escape(toml_key(name))}\]", text, re.M))


HEADER = re.compile(r"^\s*\[\[?([^\]]+)\]\]?\s*(#.*)?$")


def without_block(text, name):
    """The TOML text minus the [mcp_servers.<name>] table and its sub-tables."""
    key = re.escape(toml_key(name))
    out, skip = [], False
    for line in text.splitlines(keepends=True):
        m = HEADER.match(line)
        if m:
            skip = bool(re.fullmatch(rf"mcp_servers\.{key}(\..+)?", m.group(1).strip()))
        if not skip:
            out.append(line)
    return "".join(out).rstrip("\n")


def toml_tables(text):
    return {re.sub(r"\s+", "", m.group(1)) for m in map(HEADER.match, text.splitlines()) if m}


def toml_set(text, table, key, value):
    """Set `key = value` (a bool) in [table], adding the key or the table when missing; everything else is left
    byte for byte. Returns (text, changed)."""
    val = "true" if value else "false"
    lines = text.splitlines(keepends=True)
    want = re.sub(r"\s+", "", table)
    start = next((i for i, ln in enumerate(lines) if (m := HEADER.match(ln)) and re.sub(r"\s+", "", m.group(1)) == want),
                 None)
    if start is None:
        base = text.rstrip("\n")
        return (base + "\n\n" if base else "") + f"[{table}]\n{key} = {val}\n", True
    end = next((j for j in range(start + 1, len(lines)) if HEADER.match(lines[j])), len(lines))
    for j in range(start + 1, end):
        m = re.match(rf"^(\s*){re.escape(key)}\s*=\s*([^#\n]*?)\s*(#.*)?$", lines[j].rstrip("\n"))
        if m:
            if m.group(2) == val:
                return text, False
            lines[j] = f"{m.group(1)}{key} = {val}" + (f" {m.group(3)}" if m.group(3) else "") + "\n"
            return "".join(lines), True
    k = end
    while k > start + 1 and not lines[k - 1].strip():
        k -= 1
    if not lines[k - 1].endswith("\n"):
        lines[k - 1] += "\n"
    lines.insert(k, f"{key} = {val}\n")
    return "".join(lines), True


def write_atomic(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    mode = 0o600
    try:
        mode = os.stat(path).st_mode & 0o777
    except OSError:
        pass
    tmp = path + f".tmp{os.getpid()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def backup(path):
    """Copy an existing, non-empty file to <path>.bak before we rewrite it."""
    try:
        if os.path.getsize(path):
            shutil.copy2(path, path + ".bak")
            return path + ".bak"
    except OSError:
        pass
    return None


def bak_note(bak):
    return f" (backup: {bak})" if bak else ""


# ---------------------------------------------------------------- wiring
def wire_toml(client, name, dry):
    msgs = []
    for home in homes_of(client):
        path = config_path(client, home)
        try:
            with open(path) as f:
                old = f.read()
        except FileNotFoundError:
            old = ""
        base = without_block(old, name)
        new = (base + "\n\n" if base else "") + toml_block(name)
        if dry:
            msgs.append(f"would write to {path}:\n{toml_block(name)}")
            continue
        if new != old:
            write_atomic(path, new)
        msgs.append(f"{client}: wired {name} in {path}")
    return "\n".join(msgs)


def wire_claude(name, dry):
    use_cli = shutil.which("claude") and not os.environ.get("CLAUDE_CONFIG_DIR")
    if use_cli:
        argv = claude_cli_args(name)
        if dry:
            return "would run: " + " ".join(argv)
        subprocess.run(["claude", "mcp", "remove", "--scope", "user", name], capture_output=True, text=True,
                       timeout=60)
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return f"claude: wired {name} (claude mcp add --scope user)"
        return f"claude: `claude mcp add` failed ({(r.stderr or r.stdout).strip()[:300]})"
    path = config_path("claude")
    if dry:
        return f"would add mcpServers.{name} to {path}:\n" + json.dumps({name: claude_entry()}, indent=2)
    d, why = read_json(path)
    if d is None:
        return f"claude: {path} {why}; not touching it"
    d.setdefault("mcpServers", {})[name] = claude_entry()
    write_atomic(path, json.dumps(d, indent=2) + "\n")
    return f"claude: wired {name} in {path}"


def wire_json(client, name, dry):
    """Merge mcpServers.<name> into a client's JSON config (agy, Gemini CLI, Cursor), leaving every other key alone."""
    path, entry = config_path(client), json_entry(client)
    if dry:
        return f"would add mcpServers.{name} to {path}:\n" + json.dumps({name: entry}, indent=2)
    d, why = read_json(path)
    if d is None or not isinstance(d.get("mcpServers", {}), dict):
        return f"{client}: {path} isn't a JSON object with an mcpServers map; not touching it"
    servers = d.setdefault("mcpServers", {})
    if servers.get(name) == entry:
        return f"{client}: {name} already wired in {path}"
    servers[name] = entry
    bak = backup(path)
    write_atomic(path, json.dumps(d, indent=2) + "\n")
    return f"{client}: wired {name} in {path}{bak_note(bak)}"


def wire_agy(name, dry):
    return wire_json("agy", name, dry)


def install_skill(client, name, dry):
    src = os.path.join(cfg.PKG_DIR, "SKILL.md")
    msgs = []
    for home in homes_of(client):
        dst = os.path.join(skill_dir(client, name, home), "SKILL.md")
        if dry:
            msgs.append(f"would copy SKILL.md to {dst}")
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            with open(src, "rb") as a, open(dst, "rb") as b:
                if a.read() == b.read():
                    msgs.append(f"{client}: skill already at {dst}")
                    continue
        except OSError:
            pass
        bak = backup(dst) if client in ("agy", "gemini", "cursor") else None
        shutil.copyfile(src, dst)
        msgs.append(f"{client}: skill installed at {dst}{bak_note(bak)}")
    return "\n".join(msgs)


# ---------------------------------------------------------------- --prefer
def instructions_files(client):
    """The client's user-level instructions file(s) (always in context), or [] when it has none on disk."""
    if client == "claude":
        return [os.path.join(claude_dir(), "CLAUDE.md")]
    if client in ("codex", "provenance"):
        return [os.path.join(h, "AGENTS.md") for h in homes_of(client)]
    if client in ("agy", "gemini"):  # Antigravity's global rules file is Gemini CLI's GEMINI.md
        return [os.path.expanduser("~/.gemini/GEMINI.md")]
    return []


def with_prefer_block(text):
    block = f"{PREFER_START}\n{PREFER_TEXT}\n{PREFER_END}"
    pat = re.compile(re.escape(PREFER_START) + r".*?" + re.escape(PREFER_END), re.S)
    if pat.search(text):
        return pat.sub(lambda _: block, text, count=1)
    base = text.rstrip("\n")
    return (base + "\n\n" if base else "") + block + "\n"


def prefer_instructions(client, dry):
    files = instructions_files(client)
    if not files:
        return [f"{client}: no user-level instructions file (Cursor keeps User Rules in its app settings); the "
                "installed skill tells it to prefer provenance-browser"]
    msgs = []
    for path in files:
        try:
            with open(path) as f:
                old = f.read()
        except FileNotFoundError:
            old = ""
        new = with_prefer_block(old)
        if new == old:
            msgs.append(f"{client}: {path} already says to use provenance-browser")
        elif dry:
            msgs.append(f"would add the use-provenance-browser note to {path}")
        else:
            bak = backup(path)
            write_atomic(path, new)
            msgs.append(f"{client}: {path} now says to use provenance-browser{bak_note(bak)}")
    return msgs


def prefer_claude(dry):
    """Claude in Chrome's "Enabled by default" (/chrome) lives in the global config as claudeInChromeDefaultEnabled."""
    path = config_path("claude")
    d, why = read_json(path)
    if d is None:
        return [f"claude: {path} {why}; Claude in Chrome left as it is"]
    if d.get("claudeInChromeDefaultEnabled") is False:
        return ["claude: Claude in Chrome is already off by default"]
    if dry:
        return [f"would set claudeInChromeDefaultEnabled = false in {path}"]
    d["claudeInChromeDefaultEnabled"] = False
    bak = backup(path)
    write_atomic(path, json.dumps(d, indent=2) + "\n")
    return [f"claude: turned off Claude in Chrome's \"Enabled by default\" in {path}{bak_note(bak)} (still installed: "
            "`claude --chrome` or /chrome brings it back)"]


CODEX_FEATURES = ("browser_use", "browser_use_external")  # the agent's in-app browser and its Chrome control
CODEX_PLUGINS = ('plugins."browser@openai-bundled"', 'plugins."chrome@openai-bundled"')


def prefer_toml(client, dry):
    """Codex-style clients: the official feature flags (what `codex features disable` writes) for the built-in
    browser and Chrome control, plus the bundled browser/Chrome plugins' own enabled switches where they're listed."""
    msgs = []
    for home in homes_of(client):
        path = config_path(client, home)
        try:
            with open(path) as f:
                old = f.read()
        except FileNotFoundError:
            old = ""
        new, changed = old, []
        for feat in CODEX_FEATURES:
            new, c = toml_set(new, "features", feat, False)
            changed += [f"features.{feat}"] if c else []
        tables = toml_tables(new)
        for plug in CODEX_PLUGINS:
            if re.sub(r"\s+", "", plug) in tables:
                new, c = toml_set(new, plug, "enabled", False)
                changed += [f"{plug}.enabled"] if c else []
        if not changed:
            msgs.append(f"{client}: built-in browser already off in {path}")
        elif dry:
            msgs.append(f"would set {', '.join(f'{k} = false' for k in changed)} in {path}")
        else:
            bak = backup(path)
            write_atomic(path, new)
            msgs.append(f"{client}: turned off the built-in browser in {path} ({', '.join(changed)} = false; "
                        f"plugins stay installed){bak_note(bak)}")
    return msgs


def prefer_gemini(dry):
    path = config_path("gemini")
    d, why = read_json(path)
    if d is None:
        return [f"gemini: {path} {why}; browser agent left as it is"]
    over = ((d.get("agents") or {}).get("overrides") or {}).get("browser_agent") or {}
    if over.get("enabled") is not True:
        return ["gemini: its browser_agent is already off (the default)"]
    if dry:
        return [f"would set agents.overrides.browser_agent.enabled = false in {path}"]
    d["agents"]["overrides"]["browser_agent"]["enabled"] = False
    bak = backup(path)
    write_atomic(path, json.dumps(d, indent=2) + "\n")
    return [f"gemini: turned off its browser_agent in {path}{bak_note(bak)}"]


def prefer(client, dry):
    msgs = prefer_instructions(client, dry)
    if client == "claude":
        msgs += prefer_claude(dry)
    elif client in ("codex", "provenance"):
        msgs += prefer_toml(client, dry)
    elif client == "gemini":
        msgs += prefer_gemini(dry)
    elif client == "agy":
        msgs.append("agy: Antigravity's own browser tools have no settings switch, so they stay on; GEMINI.md and "
                    "the skill tell it to use provenance-browser instead")
    elif client == "cursor":
        msgs.append("cursor: its built-in browser is toggled in the app (no settings-file switch); left on")
    return msgs


# ---------------------------------------------------------------- command
def show(name):
    cmd, args = server_cmd()
    flat = " ".join([cmd, *args])
    lines = [f"MCP server: {flat}   (stdio; shares the CLI's warm daemon)", ""]

    def state(c):
        found = detect(c)
        return ("wired" if wired(c, name) else "not wired") + (")" if found else ") [not installed]")
    toml = "  " + toml_block(name).rstrip().replace("\n", "\n  ")
    lines += [f"Claude Code ({state('claude')}: `{cfg.PROG} setup claude`, or by hand:",
              "  " + " ".join(claude_cli_args(name)), "",
              f"Codex ({state('codex')}: `{cfg.PROG} setup codex`, or add to {config_path('codex')}:", toml, "",
              f"Provenance ({state('provenance')}: `{cfg.PROG} setup provenance`, or add to "
              f"{config_path('provenance')}:", toml, ""]
    for c, where in (("agy", " (CLI and desktop app share it)"), ("gemini", ""), ("cursor", "")):
        lines += [f"{LABELS[c]} ({state(c)}: `{cfg.PROG} setup {c}`, or add to {config_path(c)}{where}:",
                  "  " + json.dumps({"mcpServers": {name: json_entry(c)}}, indent=2).replace("\n", "\n  "), ""]
    lines += [f"`{cfg.PROG} setup all --skill` wires every client installed here and installs SKILL.md for each;",
              "--prefer also makes provenance-browser their default browser (Claude in Chrome / built-in browsers off "
              "where there's a setting).",
              f"Your own Chrome (logins): `{cfg.setup_cmd()}` once; else a private browser is used."]
    return "\n".join(lines)


def cmd_setup_mcp(args, opts):
    name = str(opts.get("name") or NAME)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
        print("--name: letters, digits, _ . - only")
        return 1
    subs = [a.lower() for a in args] or [""]
    if subs[0] in ("", "mcp", "show", "print") and len(subs) == 1:
        print(show(name))
        return 0
    bad = [s for s in subs if s not in CLIENTS and s != "all"]
    if bad:
        print(f"unknown setup target {bad[0]!r}: {', '.join(CLIENTS)}, all, or chrome")
        return 1
    dry, pref = bool(opts.get("dry-run")), bool(opts.get("prefer"))
    skill = bool(opts.get("skill")) or pref
    skipped = []
    if "all" in subs:
        targets = []
        for c in CLIENTS:
            why = detect(c)
            (targets.append(c) if why else skipped.append(c))
            print(f"{LABELS[c]}: " + (f"found ({why})" if why else "not installed, skipping"))
        print()
    else:
        targets = list(dict.fromkeys(subs))
    ok, done = True, []
    for c in targets:
        msg = wire_claude(name, dry) if c == "claude" else wire_json(c, name, dry) if c in JSON_CLIENTS \
            else wire_toml(c, name, dry)
        good = "failed" not in msg and "not touching" not in msg
        ok = ok and good
        print(msg)
        if skill:
            print(install_skill(c, name, dry))
        if pref:
            for m in prefer(c, dry):
                print(m)
        if good:
            done.append(c)
    if "all" in subs or len(targets) > 1:
        print(f"\n{'would set up' if dry else 'set up'}: {', '.join(done) or 'nothing'}"
              + (f" · skipped (not installed): {', '.join(skipped)}" if skipped else "")
              + (f" · failed: {', '.join(c for c in targets if c not in done)}" if len(done) < len(targets) else ""))
    if not dry and done:
        print("restart the client (or start a new session) to load it")
    return 0 if ok else 1
