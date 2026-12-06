"""Small helpers shared by every module."""
import math, os, re, struct, time, zlib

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


def png_pixels(data):
    """Decode a small 8-bit RGB/RGBA png (a screenshot clip) to rows of (r, g, b)."""
    w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
    if depth != 8 or ctype not in (2, 6):
        raise ValueError("unsupported png")
    i, raw = 8, b""
    while i < len(data):
        n, kind = struct.unpack(">I4s", data[i:i + 8])
        if kind == b"IDAT":
            raw += data[i + 8:i + 8 + n]
        i += 12 + n
    raw, bpp = zlib.decompress(raw), 3 if ctype == 2 else 4
    stride, rows, prev = w * bpp, [], bytearray(w * bpp)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b, c = prev[x], prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x:x + 3]) for x in range(0, stride, bpp)])
        prev = line
    return rows


COLOR_NAMES = {"black": (0, 0, 0), "white": (255, 255, 255), "gray": (128, 128, 128), "red": (220, 40, 40),
               "orange": (255, 140, 20), "yellow": (240, 220, 30), "green": (40, 160, 50), "teal": (20, 150, 150),
               "blue": (30, 110, 200), "purple": (150, 90, 200), "pink": (240, 120, 180), "brown": (140, 85, 40)}


def color_name(rgb):
    """A rough everyday name for a pixel colour (by hue for saturated colours, else black/gray/white)."""
    r, g, b = rgb
    mx, mn = max(rgb), min(rgb)
    if mx - mn < 28:
        return "black" if mx < 60 else "white" if mn > 225 else "gray"
    return min((n for n in COLOR_NAMES if n not in ("black", "white", "gray")),
               key=lambda n: sum((a - c) ** 2 for a, c in zip(rgb, COLOR_NAMES[n])))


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
