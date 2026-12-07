"""`setup` for agent clients: print or wire the stdio MCP server into Claude Code, Codex, Provenance and
Antigravity (agy CLI + desktop app), and optionally install SKILL.md (the CLI route: no tool schema in context
until the skill is used).

  setup                                     show the config for each client and whether it's wired
  setup claude|codex|provenance|agy|all     wire it (--dry-run: show the change; --skill: also install SKILL.md;
                                            --name N: server name, default provenance-browser)

Antigravity reads ~/.gemini/config/mcp_config.json (the file `agy mcp add` writes, shared with the desktop app)
and global skills from ~/.gemini/config/skills/<name>/SKILL.md; edited files are backed up to <file>.bak."""
import json, os, re, shutil, subprocess, sys

from . import config as cfg

NAME = "provenance-browser"
CLIENTS = ("claude", "codex", "provenance", "agy")


def server_cmd():
    """(command, args) that launch the MCP server: the console script when it's on PATH, else this python."""
    exe = shutil.which("provenance-browser")
    if exe:
        return exe, ["mcp"]
    return sys.executable, ["-m", "provenance_browser", "mcp"]


def server_env():
    """Settings the user exported for this tool, carried into the client's config."""
    return {k: v for k, v in sorted(os.environ.items())
            if k.startswith(cfg.ENV_PREFIX) and k not in (cfg.ENV_PREFIX + "PROG", cfg.ENV_PREFIX + "ENV_NAME")}


def home_of(client):
    if client == "claude":
        return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~")
    if client == "codex":
        return os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")
    if client == "agy":
        return os.path.expanduser("~/.gemini/config")
    return os.path.expanduser(os.environ.get("PROVENANCE_HOME") or "~/.provenance")


def config_path(client):
    name = {"claude": ".claude.json", "agy": "mcp_config.json"}.get(client, "config.toml")
    return os.path.join(home_of(client), name)


def skill_dir(client, name=NAME):
    base = os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude") if client == "claude" \
        else home_of(client)
    return os.path.join(base, "skills", name)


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


def agy_entry():
    cmd, args = server_cmd()
    entry = {"command": cmd, "args": args}
    env = server_env()
    if env:
        entry["env"] = env
    return entry


# ---------------------------------------------------------------- state
def wired(client, name=NAME):
    path = config_path(client)
    try:
        with open(path) as f:
            text = f.read()
    except OSError:
        return False
    if client in ("claude", "agy"):
        try:
            return name in (json.loads(text).get("mcpServers") or {})
        except (ValueError, AttributeError):
            return False
    return bool(re.search(rf"^\[mcp_servers\.{re.escape(toml_key(name))}\]", text, re.M))


def without_block(text, name):
    """The TOML text minus the [mcp_servers.<name>] table and its sub-tables."""
    key = re.escape(toml_key(name))
    out, skip = [], False
    for line in text.splitlines(keepends=True):
        m = re.match(r"^\s*\[\[?([^\]]+)\]\]?\s*(#.*)?$", line)
        if m:
            skip = bool(re.fullmatch(rf"mcp_servers\.{key}(\..+)?", m.group(1).strip()))
        if not skip:
            out.append(line)
    return "".join(out).rstrip("\n")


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


# ---------------------------------------------------------------- wiring
def wire_toml(client, name, dry):
    path = config_path(client)
    try:
        with open(path) as f:
            old = f.read()
    except FileNotFoundError:
        old = ""
    base = without_block(old, name)
    new = (base + "\n\n" if base else "") + toml_block(name)
    if dry:
        return f"would write to {path}:\n{toml_block(name)}"
    if new != old:
        write_atomic(path, new)
    return f"{client}: wired {name} in {path}"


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
    try:
        with open(path) as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {}
    except ValueError:
        return f"claude: {path} isn't valid JSON; not touching it"
    d.setdefault("mcpServers", {})[name] = claude_entry()
    write_atomic(path, json.dumps(d, indent=2) + "\n")
    return f"claude: wired {name} in {path}"


def wire_agy(name, dry):
    """Merge mcpServers.<name> into Antigravity's global mcp_config.json, leaving every other key alone."""
    path = config_path("agy")
    if dry:
        return f"would add mcpServers.{name} to {path}:\n" + json.dumps({name: agy_entry()}, indent=2)
    try:
        with open(path) as f:
            old = f.read()
    except FileNotFoundError:
        old = ""
    try:
        d = json.loads(old) if old.strip() else {}
    except ValueError:
        d = None
    if not isinstance(d, dict) or not isinstance(d.get("mcpServers", {}), dict):
        return f"agy: {path} isn't a JSON object with an mcpServers map; not touching it"
    servers = d.setdefault("mcpServers", {})
    if servers.get(name) == agy_entry():
        return f"agy: {name} already wired in {path}"
    servers[name] = agy_entry()
    bak = backup(path)
    write_atomic(path, json.dumps(d, indent=2) + "\n")
    return f"agy: wired {name} in {path}" + (f" (backup: {bak})" if bak else "")


def install_skill(client, name, dry):
    src = os.path.join(cfg.PKG_DIR, "SKILL.md")
    dst = os.path.join(skill_dir(client, name), "SKILL.md")
    if dry:
        return f"would copy SKILL.md to {dst}"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    bak = None
    if client == "agy":
        try:
            with open(src, "rb") as a, open(dst, "rb") as b:
                if a.read() == b.read():
                    return f"{client}: skill already at {dst}"
        except OSError:
            pass
        bak = backup(dst)
    shutil.copyfile(src, dst)
    return f"{client}: skill installed at {dst}" + (f" (backup: {bak})" if bak else "")


def show(name):
    cmd, args = server_cmd()
    flat = " ".join([cmd, *args])
    lines = [f"MCP server: {flat}   (stdio; shares the CLI's warm daemon)", ""]
    state = {c: ("wired" if wired(c, name) else "not wired") for c in CLIENTS}
    lines += [f"Claude Code ({state['claude']}): `{cfg.PROG} setup claude`, or by hand:",
              "  " + " ".join(claude_cli_args(name)), "",
              f"Codex ({state['codex']}): `{cfg.PROG} setup codex`, or add to {config_path('codex')}:",
              "  " + toml_block(name).rstrip().replace("\n", "\n  "), "",
              f"Provenance ({state['provenance']}): `{cfg.PROG} setup provenance`, or add to "
              f"{config_path('provenance')}:", "  " + toml_block(name).rstrip().replace("\n", "\n  "), "",
              f"Antigravity / agy ({state['agy']}): `{cfg.PROG} setup agy`, or add to {config_path('agy')}"
              " (CLI and desktop app share it):",
              "  " + json.dumps({"mcpServers": {name: agy_entry()}}, indent=2).replace("\n", "\n  "), "",
              f"`{cfg.PROG} setup all --skill` wires all four and installs SKILL.md (CLI usage) for each.",
              f"Your own Chrome (logins): `{cfg.setup_cmd()}` once; else a private browser is used."]
    return "\n".join(lines)


def cmd_setup_mcp(args, opts):
    name = str(opts.get("name") or NAME)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
        print("--name: letters, digits, _ . - only")
        return 1
    sub = (args[0] if args else "").lower()
    if sub in ("", "mcp", "show", "print"):
        print(show(name))
        return 0
    targets = CLIENTS if sub == "all" else (sub,) if sub in CLIENTS else ()
    if not targets:
        print(f"unknown setup target {sub!r}: claude, codex, provenance, agy, all, or chrome")
        return 1
    dry = bool(opts.get("dry-run"))
    ok = True
    for c in targets:
        msg = wire_claude(name, dry) if c == "claude" else wire_agy(name, dry) if c == "agy" \
            else wire_toml(c, name, dry)
        ok = ok and "failed" not in msg and "not touching" not in msg
        print(msg)
        if opts.get("skill"):
            print(install_skill(c, name, dry))
    if not dry and ok:
        print("restart the client (or start a new session) to load it")
    return 0 if ok else 1
