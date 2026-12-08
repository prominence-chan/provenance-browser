"""Chrome Web Store tooling for the Provenance Browser Bridge extension (src/provenance_browser/extension).

    python3 .github/scripts/ext_store.py icons     extension icons 16/32/48/128 from .github/assets/extension/*.svg
    python3 .github/scripts/ext_store.py images    store media in .github/assets/extension/store/: icon 128,
                                                   screenshots 1280x800, promo tile 440x280, marquee 1400x560,
                                                   from the real extension (Playwright Chromium, a temporary daemon)
    python3 .github/scripts/ext_store.py zip       dist/provenance-browser-bridge-<version>.zip (manifest "key" removed)
    python3 .github/scripts/ext_store.py check     MV3, name/description limits, icon sizes, no remote code

The privacy policy is site/privacy/index.html, served by GitHub Pages from the gh-pages branch at
https://yufanwang07.github.io/provenance-browser/privacy/ (publish: copy site/ to the root of gh-pages).
Listing text and permission justifications: .github/assets/extension/store/LISTING.md."""
import json, os, re, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXT = os.path.join(ROOT, "src", "provenance_browser", "extension")
ASSETS = os.path.join(ROOT, ".github", "assets", "extension")
STORE = os.path.join(ASSETS, "store")
SITE = os.path.join(ROOT, "site")
DIST = os.path.join(ROOT, "dist")
ICONS = (16, 32, 48, 128)
SHIP = ("manifest.json", "background.js", "page.js", "popup.html", "popup.js") + tuple(f"icon{s}.png" for s in ICONS)
TOOL = [sys.executable, "-c", f"import sys; sys.path.insert(0, {os.path.join(ROOT, 'src')!r}); "
        "from provenance_browser.cli import main; sys.exit(main(sys.argv[1:]))"]


def manifest():
    with open(os.path.join(EXT, "manifest.json")) as f:
        return json.load(f)


# ------------------------------------------------------------------ icons
def render_svg(page, svg_path, size, art):
    """One PNG: the SVG drawn at art x art px, centered on a transparent size x size canvas."""
    svg = open(svg_path).read()
    svg = re.sub(r'<svg([^>]*?) width="\d+" height="\d+"', rf'<svg\1 width="{art}" height="{art}"', svg, count=1)
    o = (size - art) // 2
    page.set_viewport_size({"width": size, "height": size})
    page.set_content(f"<!doctype html><style>html,body{{margin:0;background:transparent}}svg{{position:absolute;"
                     f"left:{o}px;top:{o}px;display:block}}</style>{svg}")
    return page.screenshot(omit_background=True, scale="css")


def cmd_icons():
    """16 and 32 from icon-small.svg (heavier strokes), 48 and 128 from icon.svg. 128 is 96x96 art in 16 px of
    transparent padding (Chrome's icon guideline, so it sits right next to other extensions); 48 has 2 px."""
    from playwright.sync_api import sync_playwright
    plan = {16: ("icon-small.svg", 16), 32: ("icon-small.svg", 32), 48: ("icon.svg", 44), 128: ("icon.svg", 96)}
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chromium", headless=True)
        page = b.new_page(device_scale_factor=1)
        for size, (src, art) in plan.items():
            png = render_svg(page, os.path.join(ASSETS, src), size, art)
            for out in (os.path.join(EXT, f"icon{size}.png"),) + ((os.path.join(SITE, f"icon{size}.png"),)
                                                                  if size in (32, 128) else ()):
                with open(out, "wb") as f:
                    f.write(png)
                print("wrote", os.path.relpath(out, ROOT))
        b.close()
    return 0


# ------------------------------------------------------------------ zip / check
REMOTE = [(re.compile(r"<script[^>]+src=[\"']https?:", re.I), "a <script> from the network"),
          (re.compile(r"\beval\s*\("), "eval()"), (re.compile(r"\bnew\s+Function\s*\("), "new Function()"),
          (re.compile(r"importScripts\s*\(\s*[\"']https?:"), "importScripts() from the network"),
          (re.compile(r"import\s*\(\s*[\"']https?:"), "import() from the network")]


def problems():
    from PIL import Image
    m, out = manifest(), []
    if m.get("manifest_version") != 3:
        out.append("manifest_version must be 3")
    if len(m.get("name", "")) > 75:
        out.append(f"name is {len(m['name'])} chars (max 75)")
    if not 0 < len(m.get("description", "")) <= 132:
        out.append(f"description is {len(m.get('description', ''))} chars (1-132)")
    for name in SHIP:
        path = os.path.join(EXT, name)
        if not os.path.exists(path):
            out.append(f"missing {name}")
        elif name.endswith((".js", ".html")):
            text = open(path).read()
            out += [f"{name}: {what}" for rx, what in REMOTE if rx.search(text)]
    for key in ("icons",):
        for size, name in m.get(key, {}).items():
            try:
                if Image.open(os.path.join(EXT, name)).size != (int(size), int(size)):
                    out.append(f"{name}: not {size}x{size}")
            except OSError:
                out.append(f"{name}: missing")
    return out


def cmd_check():
    out = problems()
    print("\n".join(out) if out else "ok: MV3, limits, icons, no remote code")
    return 1 if out else 0


def cmd_zip():
    bad = problems()
    if bad:
        print("fix these first:\n" + "\n".join(bad))
        return 1
    m = manifest()
    m.pop("key", None)  # the store item has its own key; an upload with "key" is refused
    os.makedirs(DIST, exist_ok=True)
    path = os.path.join(DIST, f"provenance-browser-bridge-{m['version']}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in SHIP:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))  # same input, same zip
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            data = (json.dumps(m, indent=2) + "\n").encode() if name == "manifest.json" else open(
                os.path.join(EXT, name), "rb").read()
            z.writestr(info, data)
    print(f"{os.path.relpath(path, ROOT)} ({os.path.getsize(path) // 1024} KB)")
    return 0


def main(argv):
    cmds = {"icons": cmd_icons, "zip": cmd_zip, "check": cmd_check}
    if not argv or argv[0] not in cmds and argv[0] != "images":
        print(__doc__)
        return 0 if not argv else 1
    if argv[0] == "images":
        from store_images import cmd_images
        return cmd_images(ROOT, EXT, ASSETS, STORE, TOOL)
    return cmds[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
