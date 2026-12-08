"""Chrome Web Store media for the Provenance Browser Bridge, captured from the real extension: Playwright Chromium
loads the unpacked extension, a temporary daemon (own state folder and port) pairs with it through the real Approve
page, the agent opens and clicks a local demo page, and the pairing page, the driven tab (with its glow), the popup
and the CLI's real output are laid out as 1280x800 screenshots, a 440x280 promo tile and a 1400x560 marquee.
Run through `ext_store.py images`."""
import base64, functools, http.server, os, re, shutil, subprocess, tempfile, threading, time

PORT = 18796
URL_SHOWN = "https://trailhead.example/tents"

DEMO = """<!doctype html><html><head><meta charset="utf-8"><title>Trailhead Supply: tents</title><style>
body{font:15px system-ui,-apple-system,sans-serif;margin:0;color:#1d2a22;background:#f6f4ef}
header{display:flex;align-items:center;gap:18px;padding:14px 28px;background:#21412f;color:#fff}
header b{font-size:19px;letter-spacing:.3px}header input{flex:1;max-width:420px;padding:8px 10px;border:0;border-radius:6px;font:inherit}
header button{padding:8px 14px;border:0;border-radius:6px;background:#f2b544;font:600 14px system-ui}
nav{padding:12px 28px;font-size:13px;color:#5b6b60}main{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;padding:4px 28px 28px}
.card{background:#fff;border-radius:10px;padding:14px;box-shadow:0 1px 3px #0002}
.pic{height:150px;border-radius:8px;margin-bottom:10px}
.card h3{margin:0 0 4px;font-size:16px}.card p{margin:0 0 10px;color:#5b6b60;font-size:13px}
.row{display:flex;justify-content:space-between;align-items:center}.price{font-weight:700}
.card button{padding:6px 12px;border-radius:6px;border:1px solid #21412f;background:#fff;color:#21412f;font:600 13px system-ui}
.card button.in{background:#21412f;color:#fff}
#cart{margin-left:auto;font-size:14px}
</style></head><body>
<header><b>Trailhead Supply</b><input aria-label="Search gear" placeholder="Search gear" value="2-person tent">
<button>Search</button><span id="cart">Cart (0)</span></header>
<nav>Home / Camping / Tents · 3 results for "2-person tent" · sorted by rating</nav>
<main>
<div class="card"><div class="pic" style="background:linear-gradient(135deg,#7fb08f,#2f6b4a)"></div><h3>Ridgeline 2 Ultralight</h3>
<p>1.3 kg · 3-season · 4.8 ★ (412)</p><div class="row"><span class="price">$289</span><button>Add to cart</button></div></div>
<div class="card"><div class="pic" style="background:linear-gradient(135deg,#f2c46d,#c46a2b)"></div><h3>Meadow Dome 2</h3>
<p>2.1 kg · 3-season · 4.6 ★ (1,080)</p><div class="row"><span class="price">$149</span><button>Add to cart</button></div></div>
<div class="card"><div class="pic" style="background:linear-gradient(135deg,#9db7d6,#3c5f8c)"></div><h3>Alpine Shelter 2</h3>
<p>2.6 kg · 4-season · 4.7 ★ (233)</p><div class="row"><span class="price">$399</span><button>Add to cart</button></div></div>
</main>
<script>let n=0;document.querySelectorAll('.card button').forEach(b=>b.onclick=()=>{b.textContent='In cart ✓';
b.className='in';document.getElementById('cart').textContent='Cart ('+(++n)+')'});</script>
</body></html>"""

USER_TAB = "<!doctype html><title>Inbox (3)</title><body style='font:15px system-ui;padding:30px'>the human's own tab</body>"

CSS = """*{box-sizing:border-box}
body{margin:0;overflow:hidden;font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",system-ui,sans-serif;
color:#f1f3f5;-webkit-font-smoothing:antialiased;
background:radial-gradient(900px 520px at 88% -8%,rgba(255,138,31,.24),transparent 62%),
radial-gradient(700px 500px at -5% 110%,rgba(255,138,31,.10),transparent 60%),#0f1014}
.top{position:absolute;left:64px;top:50px;right:64px}
.top h1{margin:0;font-size:44px;letter-spacing:-.8px;font-weight:700}
.top h1 em{font-style:normal;color:#ff9a3c}
.top p{margin:12px 0 0;font-size:21px;color:#a9afbb;max-width:1080px;line-height:1.4}
.brand{position:absolute;right:64px;bottom:34px;display:flex;align-items:center;gap:10px;font-size:15px;color:#8a909c}
.brand img{width:26px;height:26px}
.term{position:absolute;background:#16181d;color:#d9dde4;border-radius:12px;border:1px solid #2a2d36;
box-shadow:0 24px 60px rgba(0,0,0,.45);font:14px/1.5 ui-monospace,"SF Mono",Menlo,monospace;padding:42px 20px 16px;
white-space:pre;overflow:hidden}
.term:before{content:"";position:absolute;left:16px;top:16px;width:12px;height:12px;border-radius:50%;
background:#ff5f57;box-shadow:20px 0 #febc2e,40px 0 #28c840}
.term .p{color:#ff9a3c}.term .d{color:#7f8796}.term .g{color:#6ee7a8}
.win{position:absolute;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,.5);
border:1px solid #2a2d36}
.strip{height:40px;background:#dee3ea;display:flex;align-items:flex-end;gap:6px;padding:0 12px;font-size:12.5px;
color:#3c4043}
.dots{display:flex;gap:7px;align-self:center;margin-right:10px}.dots i{width:11px;height:11px;border-radius:50%;
background:#ff5f57}.dots i+i{background:#febc2e}.dots i+i+i{background:#28c840}
.t{height:32px;display:flex;align-items:center;gap:7px;padding:0 12px;border-radius:9px 9px 0 0;max-width:190px;
white-space:nowrap;overflow:hidden}
.t.other{color:#5f6368}.t.act{background:#fff}
.fav{width:14px;height:14px;border-radius:3px;flex:none}
.grp{display:flex;align-items:flex-end;gap:2px;border-bottom:2.5px solid #fa903e;padding:0}
.chip{align-self:center;background:#fa903e;color:#202124;font-weight:600;border-radius:7px;padding:3px 9px;
margin:0 4px 4px 2px;font-size:12px}
.omni{height:40px;background:#fff;display:flex;align-items:center;gap:10px;padding:0 12px;border-bottom:1px solid #e3e6ea}
.url{flex:1;height:28px;border-radius:14px;background:#f1f3f4;display:flex;align-items:center;padding:0 14px;
font-size:13px;color:#202124}
.url span{color:#5f6368}
.ext{position:relative;width:22px;height:22px}.ext img{width:22px;height:22px}
.badge{position:absolute;right:-7px;bottom:-5px;background:#ff8a1f;color:#111;font:700 8.5px system-ui;
padding:1px 3px;border-radius:4px}
.shot{position:absolute;border-radius:12px;box-shadow:0 24px 60px rgba(0,0,0,.5);border:1px solid #2a2d36}
ul.pts{position:absolute;margin:0;padding:0;list-style:none}
ul.pts li{margin:0 0 22px;padding-left:40px;position:relative;font-size:21px;line-height:1.3}
ul.pts li:before{content:"";position:absolute;left:0;top:5px;width:20px;height:20px;border-radius:6px;
background:linear-gradient(160deg,#ffb04d,#ff7a00)}
ul.pts b{display:block;color:#fff}ul.pts span{color:#a9afbb;font-size:17px}"""


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def term_html(lines):
    out = []
    for line in lines:
        if line.startswith("$ "):
            out.append(f'<span class="p">$</span> {esc(line[2:])}')
        elif line.startswith(("#", "(")):
            out.append(f'<span class="d">{esc(line)}</span>')
        elif line.startswith("connected"):
            out.append(f'<span class="g">{esc(line)}</span>')
        else:
            out.append(esc(line))
    return "\n".join(out)


def data_url(png):
    return "data:image/png;base64," + base64.b64encode(png).decode()


def clip(lines, keep, width):
    lines = [l for l in lines if l.strip()]
    return [l if len(l) <= width else l[:width - 1] + "…" for l in lines][:keep]


def browser_window(page_png, icon, width, url=URL_SHOWN, badge="ON"):
    """A Chrome window frame around a real page screenshot: the human's own tab, then the orange Provenance group
    with the agent's tab, and the extension's toolbar icon with its badge."""
    host, path = url.split("://")[1].split("/", 1)
    return f"""<div class=strip><div class=dots><i></i><i></i><i></i></div>
<div class="t other"><span class=fav style="background:#4285f4"></span>Inbox (3)</div>
<div class="t other"><span class=fav style="background:#9aa0a6"></span>Calendar</div>
<div class=grp><span class=chip>Provenance</span><div class="t act"><span class=fav style="background:#21412f"></span>
Trailhead Supply: tents</div></div></div>
<div class=omni><div class=url>{esc(host)}<span>/{esc(path)}</span></div>
<div class=ext><img src="{icon}">{f'<span class=badge>{badge}</span>' if badge else ''}</div></div>
<img src="{data_url(page_png)}" style="display:block;width:{width}px">"""


def cmd_images(root, ext, assets, store, tool):
    from playwright.sync_api import sync_playwright
    home, site, profile = (tempfile.mkdtemp(prefix=p) for p in ("cws_home_", "cws_site_", "cws_chrome_"))
    for name, body in (("tents.html", DEMO), ("inbox.html", USER_TAB)):
        with open(os.path.join(site, name), "w") as f:
            f.write(body)
    handler = type("Q", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(handler, directory=site))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    url = base + "/tents.html"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PROVENANCE_BROWSER_", "BROWSER_PY_"))}
    env.update(PROVENANCE_BROWSER_HOME=home, PROVENANCE_BROWSER_SHARED_DIR=home, PROVENANCE_BROWSER_EXT_PORT=str(PORT),
               PROVENANCE_BROWSER_IDLE="300", PROVENANCE_BROWSER_VISION="off", PROVENANCE_BROWSER_STORE_ID="",
               PROVENANCE_BROWSER_SESSION="store")

    def pb(*args):
        r = subprocess.run([*tool, *args], env=env, capture_output=True, text=True, timeout=120)
        return (r.stdout + r.stderr).replace(url, URL_SHOWN).replace(base, "https://trailhead.example").rstrip()

    os.makedirs(store, exist_ok=True)
    icon_png = open(os.path.join(ext, "icon128.png"), "rb").read()
    icon = data_url(icon_png)
    version = __import__("json").load(open(os.path.join(ext, "manifest.json")))["version"]
    shots = {}
    pw = sync_playwright().start()
    try:
        ctx = pw.chromium.launch_persistent_context(
            profile, channel="chromium", headless=True, viewport={"width": 1000, "height": 560},
            device_scale_factor=2, args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}"])
        sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
        ext_id = sw.url.split("/")[2]
        (ctx.pages[0] if ctx.pages else ctx.new_page()).goto(base + "/inbox.html")
        setup = pb("setup", "chrome", "--unpacked", "--no-open", "--no-wait", "--wait", "300")
        m = re.search(r"code is (\d{4})", setup)
        if not m:
            raise SystemExit("setup printed no pairing code:\n" + setup)
        code = m.group(1)
        sw.evaluate(f"chrome.storage.local.set({{port: {PORT}}})")  # unpaired: the daemon offers pairing
        deadline, pair_page = time.time() + 30, None
        while time.time() < deadline and not pair_page:
            pair_page = next((p for p in ctx.pages if p.url.endswith("popup.html#pair")), None)
            sw.evaluate("0")  # lets Playwright notice new pages
            time.sleep(0.3)
        if not pair_page:
            raise SystemExit("the extension didn't open its pairing tab")
        pair_page.set_viewport_size({"width": 540, "height": 640})
        pair_page.wait_for_selector("#code:not(:empty)")
        pair_page.wait_for_timeout(400)
        shots["pair"] = pair_page.locator("body").screenshot()
        pair_page.click("#approve")
        deadline = time.time() + 30
        while time.time() < deadline and "via extension" not in pb("status"):
            time.sleep(0.5)
        status = pb("status")
        opened = pb("open", url)
        card = re.search(r"(e\d+) button \"?Add to cart", opened)
        clicked = pb("click", card.group(1)) if card else ""
        page, deadline = None, time.time() + 15
        while page is None and time.time() < deadline:
            sw.evaluate("0")
            page = next((p for p in ctx.pages if p.url == url), None)
            time.sleep(0.2)
        page.set_viewport_size({"width": 1000, "height": 470})
        page.bring_to_front()
        found = pb("find", "Alpine Shelter add to cart")  # keeps the "agent is driving" glow on for the picture
        page.wait_for_timeout(500)
        shots["page"] = page.screenshot()
        pop = ctx.new_page()
        pop.set_viewport_size({"width": 320, "height": 300})
        pop.goto(f"chrome-extension://{ext_id}/popup.html")
        pb("text", "--grep", "Cart")
        pop.wait_for_timeout(1300)
        pop.set_viewport_size({"width": 320, "height": pop.evaluate("document.body.scrollHeight")})
        pop.wait_for_timeout(300)
        shots["popup"] = pop.screenshot()

        # what a new user's terminal shows with the store build (same wording as chrome_setup.install_from_store);
        # this run paired the unpacked copy, since that's what is loaded here
        setup_lines = ["$ provenance-browser setup chrome", "connect your own Chrome to provenance-browser (once):",
                       "(registered it with Chrome)", "(opened its Web Store page in Chrome)",
                       "human: in Chrome, click Add to Chrome, then Add extension;",
                       f"  then click Approve on the tab that shows code {code}", "waiting up to 10 min for that…",
                       f"connected: extension v{version} is paired. provenance-browser",
                       "now drives this Chrome by default, in its own tab group.", "",
                       "$ provenance-browser status"] + clip(status.splitlines(), 1, 62)
        open_lines = (["$ provenance-browser open trailhead.example/tents"] + clip(opened.splitlines(), 14, 50)
                      + [f"$ provenance-browser click {card.group(1) if card else 'e12'}"]
                      + clip(clicked.splitlines(), 4, 50))

        def render(html, w, h, name):
            p = ctx.new_page()
            p.set_viewport_size({"width": w, "height": h})
            p.set_content(html)
            p.wait_for_timeout(250)
            p.screenshot(path=os.path.join(store, name), scale="css")
            p.close()

        head = f"<!doctype html><meta charset=utf-8><style>{CSS}</style>"
        brand = f"<div class=brand><img src='{icon}'>Provenance Browser Bridge</div>"
        render(head + f"""<div class=top><h1>Your agent works in <em>its own tab group</em></h1><p>Provenance Browser
reads pages as compact text with element refs and acts by ref. It only touches tabs in the orange Provenance group,
never your other tabs.</p></div>
<div class=win style="left:64px;top:214px;width:720px">{browser_window(shots['page'], icon, 720)}</div>
<div class=term style="left:808px;top:214px;width:408px;height:420px;font-size:11.5px;padding-left:16px">{term_html(open_lines)}</div>
{brand}""", 1280, 800, "screenshot-1-tab-group.png")
        render(head + f"""<div class=top><h1>Connect once: <em>approve a code</em></h1><p>Run
<b>provenance-browser setup chrome</b> on your computer, check that the code matches, click Approve. The pairing token
stays on your machine.</p></div>
<div class=term style="left:64px;top:220px;width:630px;height:400px">{term_html(setup_lines)}</div>
<img class=shot src="{data_url(shots['pair'])}" style="left:740px;top:220px;width:440px">
{brand}""", 1280, 800, "screenshot-2-pair.png")
        render(head + f"""<div class=top><h1>You stay <em>in control</em></h1><p>See when it's driving, stop it
with one click, take a tab back by dragging it out of the group.</p></div>
<img class=shot src="{data_url(shots['popup'])}" style="left:100px;top:214px;width:380px">
<ul class=pts style="left:560px;top:226px;width:650px">
<li><b>Visible while acting</b><span>An ON badge, a glow around the page and Chrome's debugging bar.</span></li>
<li><b>One-click stop</b><span>Stop agent in the popup, or Cancel on Chrome's debugging bar.</span></li>
<li><b>Its own tab group only</b><span>Your other tabs, chrome:// pages, extension pages, files and the Web Store
are off limits.</span></li>
<li><b>Allow-listed debugger access</b><span>Input, screenshots, layout and accessibility. No cookie or storage
reads.</span></li></ul>
{brand}""", 1280, 800, "screenshot-3-control.png")
        node = ("display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;"
                "position:absolute;top:300px;height:200px;border-radius:16px;border:1px solid #2f323c;background:#17191f;"
                "font-size:20px;font-weight:600;padding:0 18px;line-height:1.3")
        sub = "display:block;font-size:14.5px;font-weight:400;color:#a9afbb;margin-top:8px"
        arrow = ("position:absolute;top:360px;height:80px;display:flex;flex-direction:column;align-items:center;"
                 "justify-content:center;gap:8px;color:#ff9a3c;font:600 13px ui-monospace,Menlo,monospace")
        line = ("<svg width=100 height=14 viewBox='0 0 100 14'><path d='M8 7H92M14 1L6 7L14 13M86 1L94 7L86 13' "
                "fill=none stroke='#ff9a3c' stroke-width=2.5 stroke-linecap=round stroke-linejoin=round /></svg>")
        render(head + f"""<div class=top><h1>Local only. <em>Nothing collected.</em></h1><p>The extension talks to one
thing: Provenance Browser on your own computer, at 127.0.0.1. No servers, no accounts, no analytics.</p></div>
<div style="{node};left:64px;width:250px">Your AI agent<span style="{sub}">Claude Code, Codex or any<br>MCP / CLI
agent you run</span></div>
<div style="{arrow};left:314px;width:120px">{line}CLI / MCP</div>
<div style="{node};left:434px;width:300px;border-color:#ff8a1f">provenance-browser<span style="{sub}">daemon on this
computer<br>ws://127.0.0.1:18765</span></div>
<div style="{arrow};left:734px;width:120px">{line}paired · HMAC</div>
<div style="{node};left:854px;width:362px"><span style="display:flex;align-items:center;gap:10px"><img src="{icon}"
style="width:34px">Bridge extension</span><span style="{sub}">works only in the orange<br>Provenance tab group of
your Chrome</span></div>
<div style="position:absolute;left:64px;right:64px;top:550px;display:flex;gap:18px;font-size:16.5px;color:#c9ced8">
<div style="flex:1;padding:16px 18px;border-radius:12px;background:#15171c;border:1px solid #262932"><b style="color:#fff">
Token-paired</b><br>You approve a 4-digit code once; the token never crosses the socket after that.</div>
<div style="flex:1;padding:16px 18px;border-radius:12px;background:#15171c;border:1px solid #262932"><b style="color:#fff">
No remote code</b><br>Everything is in the package. Open source (MIT) on GitHub.</div>
<div style="flex:1;padding:16px 18px;border-radius:12px;background:#15171c;border:1px solid #262932"><b style="color:#fff">
No data collection</b><br>Nothing is collected, sold or shared with the developer or third parties.</div></div>
{brand}""", 1280, 800, "screenshot-4-local-only.png")
        render(f"""<!doctype html><meta charset=utf-8><style>{CSS}
body{{width:440px;height:280px}}img.i{{position:absolute;left:30px;top:30px;width:84px}}
h1{{position:absolute;left:30px;top:128px;margin:0;font-size:29px;letter-spacing:-.5px;line-height:1.12}}
h1 em{{font-style:normal;color:#ff9a3c}}p{{position:absolute;left:30px;top:214px;margin:0;font-size:15px;color:#a9afbb}}
</style><img class=i src="{icon}"><h1>Your own Chrome,<br>for <em>your AI agent</em></h1>
<p>Own tab group · local only · one-click stop</p>""", 440, 280, "promo-small-440x280.png")
        render(f"""<!doctype html><meta charset=utf-8><style>{CSS}
body{{width:1400px;height:560px}}img.i{{position:absolute;left:80px;top:96px;width:112px}}
h1{{position:absolute;left:80px;top:236px;margin:0;font-size:50px;letter-spacing:-1px;line-height:1.08;width:600px}}
h1 em{{font-style:normal;color:#ff9a3c}}p{{position:absolute;left:80px;top:372px;margin:0;font-size:21px;color:#a9afbb;
width:560px;line-height:1.4}}.win{{left:720px;top:70px;width:620px}}
</style><img class=i src="{icon}"><h1>Your own Chrome,<br>for <em>your AI agent</em></h1>
<p>Provenance Browser works in its own tab group of your Chrome. Local only, token-paired, one-click stop.</p>
<div class=win>{browser_window(shots['page'], icon, 620)}</div>""", 1400, 560, "marquee-1400x560.png")
        with open(os.path.join(store, "icon-128.png"), "wb") as f:
            f.write(icon_png)
        print("captured:", "\n" + found[:300])
        ctx.close()
    finally:
        pw.stop()
        subprocess.run([*tool, "stop"], env=env, capture_output=True, timeout=60)
        httpd.shutdown()
        for d in (home, site, profile):
            shutil.rmtree(d, ignore_errors=True)
    from PIL import Image
    for name in sorted(os.listdir(store)):
        if not name.endswith(".png"):
            continue
        path = os.path.join(store, name)
        im = Image.open(path)
        if name != "icon-128.png" and im.mode != "RGB":  # the store wants no alpha in screenshots and tiles
            im = im.convert("RGB")
            im.save(path)
        print(f"{os.path.relpath(path, root)}  {im.size[0]}x{im.size[1]}")
    return 0
