"""Pairing state shared by the daemon, the CLI and setup: the token file, the one-time pairing window, and
whether some local Chrome profile has the extension. Stdlib only and import-light."""
import hashlib, hmac, json, os, sys, time

from . import config as cfg


MAC_CHROMES = ("Chrome", "Chrome Beta", "Chrome Dev", "Chrome Canary")


def chrome_support_dirs():
    """~/Library/Application Support/Google/<channel> for each Chrome channel on this Mac (stable even before its
    first launch, when the folder doesn't exist yet)."""
    base = os.path.expanduser("~/Library/Application Support/Google")
    dirs = [os.path.join(base, c) for c in MAC_CHROMES if os.path.isdir(os.path.join(base, c))]
    if not dirs and os.path.isdir("/Applications/Google Chrome.app"):
        dirs = [os.path.join(base, "Chrome")]
    return dirs


def store_installed(ext_id):
    """True when some local Chrome profile already has this extension (looks for its folder, reads nothing else)."""
    if sys.platform == "darwin":
        roots = chrome_support_dirs()
    elif sys.platform.startswith("linux"):
        roots = [os.path.expanduser(p) for p in ("~/.config/google-chrome", "~/.config/google-chrome-beta")]
    else:
        roots = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "User Data")]
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        if any(os.path.isdir(os.path.join(root, n, "Extensions", ext_id)) for n in names):
            return True
    return False


def hm(token, msg):
    return hmac.new(token.encode(), msg.encode(), hashlib.sha256).hexdigest()


def read_pair():
    try:
        with open(cfg.PAIR) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_pair(d):
    os.makedirs(cfg.HOME, mode=0o700, exist_ok=True)
    tmp = cfg.PAIR + f".{os.getpid()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f)
    os.replace(tmp, cfg.PAIR)


def save_pair_window(w):
    path = os.path.join(cfg.HOME, ".pair_window.json")
    try:
        if w is None:
            os.remove(path)
        else:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(w, f)
    except OSError:
        pass


def load_pair_window():
    try:
        with open(os.path.join(cfg.HOME, ".pair_window.json")) as f:
            w = json.load(f)
        if time.time() < float(w["until"]) and w.get("code"):
            return {"code": str(w["code"]), "until": float(w["until"])}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def ext_in_chrome():
    """True/False when we can tell whether some local Chrome profile has the extension (Web Store copy in
    Extensions/, or an unpacked load recorded in Preferences); None when there's no Chrome folder to look at."""
    ids = [i for i in (cfg.EXT_ID, cfg.STORE_ID) if i]
    if cfg.STORE_ID and store_installed(cfg.STORE_ID):
        return True
    roots = chrome_support_dirs() if sys.platform == "darwin" else []
    if not roots:
        return None
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for n in names:
            for f in ("Secure Preferences", "Preferences"):
                try:
                    with open(os.path.join(root, n, f), "rb") as fh:
                        data = fh.read()
                except OSError:
                    continue
                if any(i.encode() in data for i in ids):
                    return True
    return False


def pair_label():
    """What `status` says about the extension when it isn't connected right now."""
    p = read_pair()
    if not p.get("token"):
        return f"not set up (`{cfg.setup_cmd()}`)"
    if p.get("last_seen"):
        return "paired, last connected " + time.strftime("%m-%d %H:%M", time.localtime(p["last_seen"]))
    if ext_in_chrome() is False:
        return (f"never connected: the extension isn't in Chrome. `{cfg.setup_cmd()}`, then the human loads it "
                "and clicks Approve")
    return f"token made but the extension never connected: `{cfg.setup_cmd()}`, then the human clicks Approve"
