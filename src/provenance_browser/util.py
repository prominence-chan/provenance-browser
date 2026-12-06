"""Small helpers shared by every module."""
import math, os, re, struct, time

from . import config as cfg


class UserError(Exception):
    """A problem the agent can act on: printed as is, exit code 1."""


def clip(s, n):
    s = str(s)
    return s if len(s) <= n else s[:n - 1] + "…"


def approx_tokens(s):
    return math.ceil(len(s) / 4)


def img_tokens(w, h):  # rule of thumb for image input tokens
    return math.ceil(w * h / 750)


def nohash(url):
    return (url or "").split("#")[0]


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def img_size(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    i = 2
    while i < len(data) - 9:  # jpeg: walk the segments to a SOFn marker
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return 0, 0


def cap_out(s):
    if len(s) <= cfg.MAX_OUT:
        return s
    return s[:cfg.MAX_OUT] + f"\n… [output cut at {cfg.MAX_OUT} of {len(s)} chars: narrow it (--max, find, text <ref>)]"


def normalize_url(url):
    url = url.strip()
    if os.path.exists(os.path.expanduser(url)) and not re.match(r"^\w+:", url):
        return "file://" + os.path.abspath(os.path.expanduser(url))
    if not re.match(r"^[a-zA-Z][\w+.-]*:", url):
        return ("http://" if re.match(r"^(localhost|127\.|0\.0\.0\.0|\[::1\])", url) else "https://") + url
    return url


def check_files(paths):
    files = [os.path.abspath(os.path.expanduser(f)) for f in paths]
    for f in files:
        if not os.path.isfile(f):
            raise UserError(f"no such file: {f}")
    return files


def shot_path(prefix, pid, ext="jpg"):
    os.makedirs(cfg.SHOTS, exist_ok=True)
    return os.path.join(cfg.SHOTS, time.strftime(prefix) + f"{time.time() % 1:.3f}"[1:] + f"-{pid}.{ext}")


_page_js = None


def page_js():
    global _page_js
    if _page_js is None:
        with open(cfg.PAGE_JS_PATH) as f:
            _page_js = f.read()
    return _page_js


def page_js_version():
    return int(re.search(r"const V = (\d+);", page_js()).group(1))
