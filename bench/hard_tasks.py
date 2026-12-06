"""Hard multi-step fixture site for browser-agent benchmarks.

Seven tasks, each a chain of things text-first browser tools tend to get wrong: nested shadow DOM with custom
widgets, cross-origin iframes nested three deep, canvas hit-testing plus unlabeled SVG icon tools, pointer-driven
drag-and-drop reorder plus a typed-confirmation modal, a 4,000-row virtualized list with no search, a debounced
autocomplete with out-of-order responses and a vanishing toast, and a hover-intent submenu that leads to a CSV
download. Every run gets fresh random answers; success is judged from what the server recorded (plus, where a value
only appears on the page, whether the agent's answer contains it), never from the agent's own report.

  python3 bench/hard_tasks.py serve        serve the site and print one sample prompt per task (manual testing)

Needs Pillow for the canvas task."""
import csv, http.server, io, json, os, random, re, string, sys, threading, time, urllib.parse

PORT = int(os.environ.get("HARD_PORT") or 18791)  # PORT+1 serves the same site as a second origin (iframes)
RUNS, LOCK = {}, threading.Lock()
ALNUM = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PRODUCTS = ["Aurora Lamp", "Basil Kettle", "Cobalt Mug", "Delta Fan", "Ember Toaster", "Fjord Blender", "Granite Pan",
            "Harbor Clock", "Indigo Vase", "Juniper Rug", "Kestrel Chair", "Lumen Desk"]
FIRST = ["Ava", "Ben", "Cara", "Dev", "Elif", "Finn", "Gia", "Hugo", "Iris", "Jon", "Kai", "Lena", "Milo", "Nia",
         "Omar", "Pia", "Quin", "Rosa", "Sami", "Tara", "Uma", "Vik", "Wren", "Yara", "Zane"]
LAST = ["Abbott", "Baker", "Castro", "Dahl", "Ekwueme", "Fischer", "Garcia", "Haddad", "Ito", "Jensen", "Kowalski",
        "Lindqvist", "Moreau", "Nakamura", "Okafor", "Petrov", "Quinn", "Rossi", "Sato", "Tanaka", "Ueda", "Varga",
        "Weber", "Xu", "Yilmaz", "Zielinski", "Alvarez", "Bose", "Chen", "Dimitrov", "Eriksen", "Fofana", "Gupta",
        "Horvat", "Iyer", "Jovanovic", "Kim", "Larsen", "Mensah", "Novak", "Ortiz", "Park", "Reyes", "Silva",
        "Torres", "Ulloa", "Volkov", "Walsh", "Young", "Zhou"]
TEAMS = ["Billing", "Platform", "Growth", "Security", "Design", "Support", "Data", "Mobile", "Legal", "Finance"]


def code(rng, n=5, prefix=""):
    return prefix + "".join(rng.choice(ALNUM) for _ in range(n))


def norm(s):
    return " ".join(str(s or "").lower().split())


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>{title}</title><style>
body{{font:15px/1.45 -apple-system,system-ui,Arial,sans-serif;margin:24px 32px;color:#1d2330}}
button{{font:inherit;padding:6px 14px;cursor:pointer}} input,select,textarea{{font:inherit;padding:5px 8px}}
label{{display:block;margin:10px 0 4px}} .muted{{color:#667}}
{css}</style></head><body>{body}<script>const API = location.pathname.replace(/\\/[^/]*$/, '/') + 'api/';
async function post(p, d) {{ const r = await fetch(API + p, {{method: 'POST', body: JSON.stringify(d || {{}})}});
  return r.json(); }}
async function get(p) {{ return (await fetch(API + p)).json(); }}
{js}</script></body></html>"""


def page(title, body, js="", css=""):
    return "text/html", PAGE.format(title=title, body=body, js=js, css=css).encode()


SVG = {  # unlabeled icons: no aria-label, no title, no class/data hints
    "plus": '<svg width=16 height=16 viewBox="0 0 16 16"><path d="M7 2h2v5h5v2H9v5H7V9H2V7h5z"/></svg>',
    "minus": '<svg width=16 height=16 viewBox="0 0 16 16"><path d="M2 7h12v2H2z"/></svg>',
    "left": '<svg width=16 height=16 viewBox="0 0 16 16"><path d="M10 2l1.4 1.4L6.8 8l4.6 4.6L10 14 4 8z"/></svg>',
    "right": '<svg width=16 height=16 viewBox="0 0 16 16"><path d="M6 2L4.6 3.4 9.2 8l-4.6 4.6L6 14l6-6z"/></svg>',
    "grip": '<svg width=14 height=18 viewBox="0 0 14 18"><g fill="#889"><circle cx=4 cy=4 r=1.6/><circle cx=10 cy=4 '
            'r=1.6/><circle cx=4 cy=9 r=1.6/><circle cx=10 cy=9 r=1.6/><circle cx=4 cy=14 r=1.6/><circle cx=10 '
            'cy=14 r=1.6/></g></svg>',
    "lock": '<svg width=22 height=22 viewBox="0 0 24 24"><path d="M7 10V7a5 5 0 0110 0v3" fill="none" stroke="#333" '
            'stroke-width="2"/><rect x=5 y=10 width=14 height=11 rx=2 fill="#333"/></svg>',
    "trash": '<svg width=22 height=22 viewBox="0 0 24 24"><path d="M4 6h16M9 6V4h6v2M6 6l1 15h10l1-15" fill="none" '
             'stroke="#333" stroke-width="2"/><path d="M10 10v8M14 10v8" stroke="#333" stroke-width="2"/></svg>',
    "copy": '<svg width=22 height=22 viewBox="0 0 24 24"><rect x=8 y=8 width=12 height=12 rx=2 fill="none" '
            'stroke="#333" stroke-width="2"/><path d="M4 16V4h12" fill="none" stroke="#333" stroke-width="2"/></svg>',
    "rotate": '<svg width=22 height=22 viewBox="0 0 24 24"><path d="M20 12a8 8 0 11-3-6.3" fill="none" stroke="#333" '
              'stroke-width="2"/><path d="M20 3v6h-6" fill="none" stroke="#333" stroke-width="2"/></svg>',
    "eye": '<svg width=22 height=22 viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" '
           'fill="none" stroke="#333" stroke-width="2"/><circle cx=12 cy=12 r=3 fill="#333"/></svg>',
    "star": '<svg width=22 height=22 viewBox="0 0 24 24"><path d="M12 2l3 7 7 .6-5.3 4.7 1.6 7.2L12 17.8 5.7 21.5 '
            '7.3 14.3 2 9.6 9 9z" fill="none" stroke="#333" stroke-width="2"/></svg>',
}


# ---------------------------------------------------------------- 1. shadow: nested shadow-DOM wizard
PLANS = [f"{t} {p}" for t in ("Starter", "Team", "Business", "Enterprise") for p in ("Monthly", "Annual")]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def mk_shadow(rng):
    by, bm = 2027, rng.randrange(0, 12)
    ahead = rng.randrange(2, 5)
    tm, ty = (bm + ahead) % 12, by + (bm + ahead) // 12
    return {"plan": rng.choice(PLANS), "seats": rng.randrange(6, 15), "base": [by, bm], "date": [ty, tm,
            rng.randrange(1, 29)], "code": code(rng, 5, "W-")}


def shadow_page(run):
    s = run["s"]
    js = """
const BASE = %s, PLANS = %s;
function sh(el, html) { const r = el.attachShadow({mode: 'open'}); r.innerHTML = html; return r; }
customElements.define('acme-combobox', class extends HTMLElement { connectedCallback() {
  const r = sh(this, `<style>.f{border:1px solid #99a;padding:6px 10px;min-width:220px;cursor:pointer;display:inline-block}
   [role=listbox]{border:1px solid #99a;max-height:150px;overflow:auto;width:240px;background:#fff;position:absolute}
   [role=option]{padding:5px 10px;cursor:pointer}[role=option]:hover{background:#eef}</style>
   <div class=f tabindex=0 role=combobox aria-expanded=false>Select a plan</div><div role=listbox hidden></div>`);
  const f = r.querySelector('.f'), lb = r.querySelector('[role=listbox]');
  f.onclick = () => { lb.hidden = !lb.hidden; f.setAttribute('aria-expanded', !lb.hidden);
    lb.innerHTML = lb.hidden ? '' : PLANS.map(p => `<div role=option>${p}</div>`).join(''); };
  lb.onclick = e => { const o = e.target.closest('[role=option]'); if (!o) return;
    this.value = o.textContent; f.textContent = o.textContent; lb.hidden = true; lb.innerHTML = ''; };
}});
customElements.define('acme-stepper', class extends HTMLElement { connectedCallback() {
  this.value = 1;
  const r = sh(this, `<style>button{padding:4px 8px}span{display:inline-block;width:36px;text-align:center}</style>
   <button class=a>%s</button><span>1</span><button class=b>%s</button>`);
  const v = r.querySelector('span');
  r.querySelector('.a').onclick = () => { this.value = Math.max(1, this.value - 1); v.textContent = this.value; };
  r.querySelector('.b').onclick = () => { this.value = Math.min(20, this.value + 1); v.textContent = this.value; };
}});
customElements.define('acme-calendar', class extends HTMLElement { connectedCallback() {
  this.y = BASE[0]; this.m = BASE[1]; this.value = null;
  this.r = sh(this, `<style>.hd{display:flex;gap:10px;align-items:center;margin-bottom:6px}.g{display:grid;
   grid-template-columns:repeat(7,34px);gap:3px}.g button{padding:4px 0}.sel{background:#2d6cdf;color:#fff}</style>
   <div class=hd><button class=p>%s</button><b class=t></b><button class=n>%s</button></div><div class=g></div>
   <p class=v>No date selected</p>`);
  this.r.querySelector('.p').onclick = () => { this.m--; if (this.m < 0) { this.m = 11; this.y--; } this.draw(); };
  this.r.querySelector('.n').onclick = () => { this.m++; if (this.m > 11) { this.m = 0; this.y++; } this.draw(); };
  this.r.querySelector('.g').onclick = e => { const b = e.target.closest('button'); if (!b) return;
    this.value = [this.y, this.m, +b.textContent]; this.draw(); };
  this.draw();
} draw() {
  const M = %s;
  this.r.querySelector('.t').textContent = M[this.m] + ' ' + this.y;
  const n = new Date(this.y, this.m + 1, 0).getDate(), first = new Date(this.y, this.m, 1).getDay();
  let h = '<span></span>'.repeat(first);
  for (let d = 1; d <= n; d++) { const sel = this.value && this.value[0] == this.y && this.value[1] == this.m &&
    this.value[2] == d; h += `<button class="${sel ? 'sel' : ''}">${d}</button>`; }
  this.r.querySelector('.g').innerHTML = h;
  this.r.querySelector('.v').textContent = this.value ? 'Selected: ' + M[this.value[1]] + ' ' + this.value[2] + ', ' +
    this.value[0] : 'No date selected';
}});
customElements.define('acme-wizard', class extends HTMLElement { connectedCallback() {
  const r = sh(this, `<style>.st{display:none}.st.on{display:block}.err{color:#b00}</style>
   <div class="st on"><h3>Step 1 of 4 · Plan</h3><acme-combobox></acme-combobox></div>
   <div class=st><h3>Step 2 of 4 · Seats</h3><acme-stepper></acme-stepper></div>
   <div class=st><h3>Step 3 of 4 · Start date</h3><acme-calendar></acme-calendar></div>
   <div class=st><h3>Step 4 of 4 · Review</h3><p class=rv></p><label><input type=checkbox class=ag> I agree to the
    subscription terms</label><p><button class=po>Place order</button></p><p class=done></p></div>
   <p class=err></p><p><button class=bk>Back</button> <button class=nx>Next</button></p>`);
  let i = 0; const st = [...r.querySelectorAll('.st')], err = r.querySelector('.err');
  const cb = r.querySelector('acme-combobox'), sp = r.querySelector('acme-stepper'), ca = r.querySelector('acme-calendar');
  const show = () => { st.forEach((s, k) => s.classList.toggle('on', k == i)); err.textContent = '';
    r.querySelector('.nx').style.display = i == 3 ? 'none' : '';
    if (i == 3) r.querySelector('.rv').textContent = `${cb.value} · ${sp.value} seats · starts ` +
      `${%s[ca.value[1]]} ${ca.value[2]}, ${ca.value[0]}`; };
  r.querySelector('.bk').onclick = () => { if (i > 0) { i--; show(); } };
  r.querySelector('.nx').onclick = () => {
    if (i == 0 && !cb.value) return err.textContent = 'Choose a plan.';
    if (i == 2 && !ca.value) return err.textContent = 'Choose a start date.';
    i++; show(); };
  r.querySelector('.po').onclick = async () => {
    if (!r.querySelector('.ag').checked) return err.textContent = 'Please agree to the terms.';
    const j = await post('order', {plan: cb.value, seats: sp.value, date: ca.value});
    r.querySelector('.done').textContent = j.msg; };
}});
customElements.define('acme-app', class extends HTMLElement { connectedCallback() {
  sh(this, `<header style="border-bottom:1px solid #ccd;margin-bottom:12px"><b>Acme Cloud</b> · New subscription</header>
   <acme-wizard></acme-wizard>`);
}});
""" % (json.dumps(s["base"]), json.dumps(PLANS), SVG["minus"], SVG["plus"], SVG["left"], SVG["right"],
       json.dumps(MONTHS), json.dumps(MONTHS))
    return page("New subscription", "<h1>Subscribe</h1><acme-app></acme-app>", js)


def shadow_api(run, name, body, q):
    s = run["s"]
    if name != "order" or not body:
        return {"error": "not found"}
    run["st"].setdefault("orders", []).append(body)
    return {"msg": f"Order confirmed. Confirmation code {s['code']}."}


def shadow_check(run, answer):
    s, o = run["s"], (run["st"].get("orders") or [{}])[-1]
    ok = (o.get("plan") == s["plan"] and o.get("seats") == s["seats"] and o.get("date") == s["date"]
          and s["code"] in answer)
    return ok, f"last order {o} want {s['plan']}/{s['seats']}/{s['date']} + {s['code']}"


def shadow_prompt(s):
    y, m, d = s["date"]
    return (f"Open {{url}} . Use the subscription wizard to order the '{s['plan']}' plan with {s['seats']} seats "
            f"starting on {MONTHS[m]} {d}, {y}, agree to the terms, place the order and report the confirmation code.")


# ---------------------------------------------------------------- 2. iframe: cross-origin frames, three deep
REASONS = ["Arrived damaged", "Wrong size", "No longer needed", "Better price elsewhere", "Wrong item sent"]
COMMENTS = ["box was crushed in transit", "ordered the wrong variant", "duplicate delivery", "missing parts"]


def mk_iframe(rng):
    items = rng.sample(PRODUCTS, 9)
    return {"order": code(rng, 5, "ORD-"), "prev": code(rng, 5, "ORD-"), "items": items[:5], "prev_items": items[5:],
            "ret": sorted(rng.sample(items[:5], 2)), "reason": rng.choice(REASONS), "comment": rng.choice(COMMENTS),
            "rma": code(rng, 6, "RMA-")}


def other(run, path):
    return f"http://127.0.0.1:{PORT + 1}{run['base']}{path}" if run["port"] == PORT else \
        f"http://127.0.0.1:{PORT}{run['base']}{path}"


def iframe_page(run):
    s = run["s"]
    body = f"""<h1>Your account</h1><div style="display:flex;gap:28px"><div style="width:260px">
<h3>Current order</h3><p>Order <b>{s['order']}</b><br>Delivered 3 days ago</p>
<h3>Previous order</h3><p>Order <b>{s['prev']}</b><br>Delivered last month</p></div>
<div><h3>Returns</h3><iframe src="{other(run, 'widget')}" width=560 height=520
 style="border:1px solid #ccd"></iframe></div></div>"""
    return page("Your account", body)


def iframe_widget(run):
    body = """<h2 style="margin-top:0">Returns portal</h2><form id=lk><label for=on>Order number</label><input id=on>
<button>Look up</button></form><div id=items></div><div id=step2></div><p id=done style="font-weight:bold"></p>"""
    js = """
let order = '';
lk.onsubmit = async e => { e.preventDefault(); items.innerHTML = 'Looking up…';
  const j = await get('lookup?o=' + encodeURIComponent(on.value.trim()));
  if (!j.items) { items.textContent = 'No order found with that number.'; return; }
  order = on.value.trim();
  items.innerHTML = '<p>Select the items to return:</p>' + j.items.map(i =>
    `<label><input type=checkbox value="${i}"> ${i}</label>`).join('') + '<p><button id=cont>Continue</button></p>';
  document.getElementById('cont').onclick = () => {
    const sel = [...items.querySelectorAll('input:checked')].map(x => x.value);
    if (!sel.length) return alert('Select at least one item');
    step2.innerHTML = `<iframe src="%s?o=${encodeURIComponent(order)}&i=${encodeURIComponent(sel.join('|'))}"
      width=520 height=230 style="border:1px dashed #99a"></iframe>`; }; };
addEventListener('message', e => { if (e.data && e.data.rma) done.textContent = 'Return authorized: ' + e.data.rma; });
""" % other(run, "reason")
    return page("Returns", body, js)


def iframe_reason(run):
    body = """<b>Why are you returning these?</b><div style="position:relative;margin:8px 0">
<div id=dd tabindex=0 style="border:1px solid #99a;padding:5px 10px;width:240px;cursor:pointer">Choose a reason ▾</div>
<div id=ls hidden style="position:absolute;background:#fff;border:1px solid #99a;width:260px;z-index:2"></div></div>
<label for=cm>Comment</label><textarea id=cm rows=2 cols=40></textarea><p><button id=sb>Submit return</button>
<span id=er style="color:#b00"></span></p>"""
    js = """
const R = %s; let reason = '';
dd.onclick = () => { ls.hidden = !ls.hidden; ls.innerHTML = R.map(r => `<div class=o style="padding:4px 10px">${r}</div>`).join(''); };
ls.onclick = e => { const o = e.target.closest('.o'); if (!o) return; reason = o.textContent; dd.textContent = reason + ' ▾'; ls.hidden = true; };
sb.onclick = async () => { if (!reason) return er.textContent = 'Choose a reason.';
  if (!cm.value.trim()) return er.textContent = 'Add a comment.';
  const q = new URLSearchParams(location.search);
  const j = await post('return', {order: q.get('o'), items: q.get('i').split('|'), reason, comment: cm.value});
  if (j.rma) parent.postMessage({rma: j.rma}, '*'); else er.textContent = j.error; };
""" % json.dumps(REASONS)
    return page("Reason", body, js, css="body{margin:10px}")


def iframe_api(run, name, body, q):
    s = run["s"]
    if name == "lookup":
        o = (q.get("o") or [""])[0].upper()
        return {"items": s["items"] if o == s["order"] else s["prev_items"] if o == s["prev"] else None}
    if name != "return" or not body:
        return {"error": "not found"}
    run["st"].setdefault("returns", []).append(body)
    return {"rma": s["rma"]}


def iframe_check(run, answer):
    s, r = run["s"], (run["st"].get("returns") or [{}])[-1]
    ok = (str(r.get("order", "")).upper() == s["order"] and sorted(r.get("items") or []) == s["ret"]
          and r.get("reason") == s["reason"] and s["comment"] in norm(r.get("comment")) and s["rma"] in answer)
    return ok, f"last return {r} want {s['order']} {s['ret']} {s['reason']} + {s['rma']}"


def iframe_prompt(s):
    return (f"Open {{url}} . Using the returns portal embedded on the page, return the {s['ret'][0]} and the "
            f"{s['ret'][1]} from the current order (its number is shown on the page) with the reason "
            f"'{s['reason']}' and the comment \"{s['comment']}\". Report the RMA number you get.")


# ---------------------------------------------------------------- 3. canvas: hit-tested scene + unlabeled tools
SHAPES = ["circle", "square", "triangle", "hexagon", "star", "diamond"]
COLORS = {"red": "#d62728", "orange": "#ff7f0e", "green": "#2ca02c", "blue": "#1f77b4", "purple": "#9467bd"}
TOOLS = ["lock", "trash", "copy", "rotate", "eye", "star"]


def mk_canvas(rng):
    combos = rng.sample([(sh, c) for sh in SHAPES for c in COLORS], 9)
    objs, tries = [], 0
    while len(objs) < len(combos) and tries < 5000:
        tries += 1
        x, y = rng.randrange(50, 670), rng.randrange(50, 370)
        if all((x - o["x"]) ** 2 + (y - o["y"]) ** 2 > 95 ** 2 for o in objs):
            sh, c = combos[len(objs)]
            objs.append({"shape": sh, "color": c, "x": x, "y": y})
    order = TOOLS[:]
    rng.shuffle(order)
    return {"objs": objs, "lock": 0, "delete": 1, "tools": order,
            "keys": [code(rng, 6).lower() for _ in TOOLS]}


def canvas_png(run):
    import math
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (720, 420), "#fbfbf8")
    d = ImageDraw.Draw(im)
    for gx in range(0, 720, 40):
        d.line([(gx, 0), (gx, 420)], fill="#eeeeea")
    for gy in range(0, 420, 40):
        d.line([(0, gy), (720, gy)], fill="#eeeeea")
    gone = {i for i, t in run["st"].get("ops", []) if t == "trash"}
    for i, o in enumerate(run["s"]["objs"]):
        if i in gone:
            continue
        x, y, r, col = o["x"], o["y"], 30, COLORS[o["color"]]
        if o["shape"] == "circle":
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        elif o["shape"] == "square":
            d.rectangle([x - r + 4, y - r + 4, x + r - 4, y + r - 4], fill=col)
        else:
            n, rr = {"triangle": (3, [r + 4]), "hexagon": (6, [r]), "diamond": (4, [r + 2]),
                     "star": (10, [r + 4, r // 2])}[o["shape"]]
            pts = [(x + rr[k % len(rr)] * math.sin(2 * math.pi * k / n), y - rr[k % len(rr)] *
                    math.cos(2 * math.pi * k / n)) for k in range(n)]
            d.polygon(pts, fill=col)
    b = io.BytesIO()
    im.save(b, "PNG")
    return "image/png", b.getvalue()


def canvas_page(run):
    s = run["s"]
    tools = "".join(f'<button class=tb data-k="{s["keys"][TOOLS.index(t)]}">{SVG[t]}</button>' for t in s["tools"])
    body = f"""<h1>Floor plan editor</h1><div class=bar>{tools}<span class=sp></span><button id=sv>Save</button></div>
<canvas id=cv width=720 height=420 style="border:1px solid #ccd;display:block;margin-top:8px"></canvas>
<p id=st class=muted>Nothing selected.</p>"""
    css = ".bar{display:flex;gap:6px;align-items:center}.tb{padding:4px 6px;line-height:0}.sp{flex:1;max-width:420px}"
    js = """
let v = 0, sel = null; const ctx = cv.getContext('2d');
function draw(box) { const im = new Image(); im.onload = () => { ctx.drawImage(im, 0, 0);
  if (box) { ctx.strokeStyle = '#111'; ctx.setLineDash([5, 4]); ctx.lineWidth = 2; ctx.strokeRect(...box); } };
  im.src = 'scene.png?v=' + (v++); }
draw();
cv.onclick = async e => { const r = cv.getBoundingClientRect();
  const j = await post('click', {x: (e.clientX - r.left) * cv.width / r.width, y: (e.clientY - r.top) * cv.height / r.height});
  sel = j.sel; st.textContent = sel == null ? 'Nothing selected.' : '1 object selected.'; draw(j.box); };
document.querySelectorAll('.tb').forEach(b => b.onclick = async () => {
  if (sel == null) { st.textContent = 'Select an object first.'; return; }
  const j = await post('tool', {k: b.dataset.k, sel}); st.textContent = j.msg; if (j.gone) sel = null;
  draw(sel == null ? null : j.box); });
sv.onclick = async () => { const j = await post('save'); st.textContent = j.msg; };
"""
    return page("Floor plan editor", body, js, css)


def canvas_api(run, name, body, q):
    s, st = run["s"], run["st"]
    ops = st.setdefault("ops", [])
    gone = {i for i, t in ops if t == "trash"}
    if name == "click":
        x, y = float(body.get("x", -1)), float(body.get("y", -1))
        for i, o in enumerate(s["objs"]):
            if i not in gone and (x - o["x"]) ** 2 + (y - o["y"]) ** 2 <= 38 ** 2:
                return {"sel": i, "box": [o["x"] - 38, o["y"] - 38, 76, 76]}
        return {"sel": None}
    if name == "tool":
        try:
            t, i = TOOLS[s["keys"].index(body.get("k"))], int(body.get("sel"))
        except (ValueError, TypeError):
            return {"msg": "?"}
        if i in gone:
            return {"msg": "Select an object first.", "gone": True}
        ops.append([i, t])
        o = s["objs"][i]
        msg = {"lock": "Object locked.", "trash": "Object deleted.", "copy": "Object duplicated.",
               "rotate": "Object rotated 90°.", "eye": "Object hidden.", "star": "Object marked as favorite."}[t]
        return {"msg": msg, "gone": t == "trash", "box": [o["x"] - 38, o["y"] - 38, 76, 76]}
    if name == "save":
        st["saved"] = [list(x) for x in ops]
        st["saves"] = st.get("saves", 0) + 1
        return {"msg": f"Saved revision #{st['saves']}."}
    return {}


def canvas_check(run, answer):
    s, saved = run["s"], run["st"].get("saved")
    if saved is None:
        return False, "never saved"
    ok = sorted(map(tuple, saved)) == sorted([(s["lock"], "lock"), (s["delete"], "trash")])
    return ok, f"saved ops {saved} want lock #{s['lock']} trash #{s['delete']}"


def canvas_prompt(s):
    a, b = s["objs"][s["lock"]], s["objs"][s["delete"]]
    return (f"Open {{url}} . In the floor plan editor, select the {a['color']} {a['shape']} on the canvas and lock it "
            f"using the toolbar's padlock tool, then select the {b['color']} {b['shape']} and delete it with the trash "
            f"tool, then press Save. Change nothing else.")


# ---------------------------------------------------------------- 4. reorder: pointer drag-and-drop + typed confirm
CARDS = ["Fix login redirect", "Write release notes", "Update pricing page", "Migrate cron jobs", "Audit dependencies",
         "Design onboarding email", "Refactor search API", "Add dark mode"]


def mk_reorder(rng):
    cards = rng.sample(CARDS, 6)
    prio = list(range(1, 7))
    while True:
        rng.shuffle(prio)
        if sum(p == i + 1 for i, p in enumerate(prio)) <= 1:
            break
    return {"cards": cards, "prio": dict(zip(cards, prio)), "word": code(rng, 4, "SAVE-")}


def reorder_page(run):
    s = run["s"]
    cards = "".join(f'<div class=card><span class=h>{SVG["grip"]}</span><span class=t>{c}</span>'
                    f'<span class=p>P{s["prio"][c]}</span></div>' for c in s["cards"])
    body = f"""<h1>Backlog</h1><p class=muted>Drag cards by their handle to reorder.</p><div id=ls>{cards}</div>
<p><button id=sv>Save order</button> <span id=st class=muted></span></p>
<div id=md hidden style="position:fixed;inset:0;background:#0006;display:flex;align-items:center;justify-content:center">
<div role=dialog style="background:#fff;padding:20px 24px;border-radius:8px;width:360px"><b>Save the new order?</b>
<p>Type <code id=wd>{s['word']}</code> to confirm.</p><input id=cf><p><button id=ok>Confirm</button>
<button id=cn>Cancel</button> <span id=er style="color:#b00"></span></p></div></div>"""
    css = (".card{display:flex;gap:10px;align-items:center;border:1px solid #ccd;border-radius:6px;padding:8px 10px;"
           "margin:6px 0;width:420px;background:#fff;user-select:none}.h{cursor:grab;touch-action:none;padding:2px}"
           ".t{flex:1}.p{font:600 12px monospace;background:#eef;padding:2px 6px;border-radius:4px}"
           ".dragging{opacity:.6;outline:2px dashed #2d6cdf}#md[hidden]{display:none!important}")
    js = """
let drag = null;
ls.addEventListener('pointerdown', e => { const h = e.target.closest('.h'); if (!h) return; e.preventDefault();
  drag = h.closest('.card'); drag.classList.add('dragging'); });
function place(y) { const cs = [...ls.querySelectorAll('.card')].filter(c => c !== drag); let before = null;
  for (const c of cs) { const r = c.getBoundingClientRect(); if (y < r.top + r.height / 2) { before = c; break; } }
  ls.insertBefore(drag, before); }
document.addEventListener('pointermove', e => { if (drag) place(e.clientY); });
document.addEventListener('pointerup', e => { if (!drag) return; place(e.clientY); drag.classList.remove('dragging');
  drag = null; st.textContent = 'Unsaved changes'; });
sv.onclick = () => { md.hidden = false; cf.value = ''; er.textContent = ''; };
cn.onclick = () => { md.hidden = true; };
ok.onclick = async () => { const order = [...ls.querySelectorAll('.t')].map(t => t.textContent);
  const j = await post('save', {order, word: cf.value.trim()});
  if (j.error) { er.textContent = j.error; return; } md.hidden = true; st.textContent = j.msg; };
"""
    return page("Backlog", body, js, css)


def reorder_api(run, name, body, q):
    if name != "save":
        return {"error": "not found"}
    if body.get("word") != run["s"]["word"]:
        return {"error": "That doesn't match."}
    run["st"].setdefault("saves", []).append(body.get("order"))
    return {"msg": "Order saved."}


def reorder_check(run, answer):
    s, sv = run["s"], (run["st"].get("saves") or [None])[-1]
    want = sorted(s["cards"], key=lambda c: s["prio"][c])
    return sv == want, f"saved {sv} want {want}"


def reorder_prompt(s):
    return ("Open {url} . Reorder the backlog so the cards are sorted by priority badge, P1 at the top down to P6 at "
            "the bottom, by dragging them, then click 'Save order' and complete the confirmation dialog.")


# ---------------------------------------------------------------- 5. virtual: 4,000-row virtualized list, no search
def mk_virtual(rng):
    people = set()
    while len(people) < 3990:
        people.add((rng.choice(FIRST), rng.choice(LAST), rng.choice(TEAMS)))
    people = list(people)
    tf, tl = rng.choice(FIRST), rng.choice(LAST)
    teams = rng.sample(TEAMS, 3)
    people = [p for p in people if not (p[0] == tf and p[1] == tl)][:3997]
    people += [(tf, tl, t) for t in teams]
    people.sort(key=lambda p: (p[1], p[0], p[2]))
    ids = rng.sample(range(10000, 99999), len(people))
    rows = [{"name": f"{f} {l}", "team": t, "id": f"EMP-{i}"} for (f, l, t), i in zip(people, ids)]
    target = next(r for r in rows if r["name"] == f"{tf} {tl}" and r["team"] == teams[1])
    return {"rows": rows, "target": target}


def virtual_page(run):
    n = len(run["s"]["rows"])
    body = f"""<h1>Directory</h1><p class=muted>{n:,} people, sorted by last name. Access requests are granted
per person.</p><div id=vp style="height:480px;width:620px;overflow-y:auto;border:1px solid #ccd;position:relative">
<div id=sp style="height:{n * 34}px;position:relative"></div></div><p id=st class=muted></p>"""
    css = (".row{position:absolute;left:0;right:0;height:34px;display:flex;align-items:center;gap:12px;padding:0 10px;"
           "border-bottom:1px solid #eee;box-sizing:border-box}.row .n{width:190px}.row .tm{width:110px;color:#556}"
           ".row .i{width:110px;font-family:monospace}")
    js = """
const H = 34; let t = null, cache = {};
async function render() { const a = Math.max(0, Math.floor(vp.scrollTop / H) - 3), b = a + 22;
  const j = await get(`rows?offset=${a}&limit=${b - a}`);
  if (Math.max(0, Math.floor(vp.scrollTop / H) - 3) !== a) return;
  sp.innerHTML = j.rows.map((r, k) => `<div class=row style="top:${(a + k) * H}px"><span class=n>${r.name}</span>
   <span class=tm>${r.team}</span><span class=i>${r.id}</span><button data-id="${r.id}" ${r.granted ? 'disabled' : ''}>
   ${r.granted ? 'Granted' : 'Grant access'}</button></div>`).join(''); }
vp.addEventListener('scroll', () => { clearTimeout(t); t = setTimeout(render, 120); });
sp.onclick = async e => { const b = e.target.closest('button'); if (!b) return;
  const j = await post('grant', {id: b.dataset.id}); st.textContent = j.msg; render(); };
render();
"""
    return page("Directory", body, js, css)


def virtual_api(run, name, body, q):
    s, st = run["s"], run["st"]
    g = st.setdefault("grants", [])
    if name == "rows":
        a, n = int((q.get("offset") or ["0"])[0]), min(60, int((q.get("limit") or ["20"])[0]))
        return {"rows": [{**r, "granted": r["id"] in g} for r in s["rows"][a:a + n]]}
    if name != "grant" or not body:
        return {"error": "not found"}
    rid = str(body.get("id"))
    if rid not in g:
        g.append(rid)
    r = next((r for r in s["rows"] if r["id"] == rid), None)
    return {"msg": f"Access granted to {r['name']}." if r else "Unknown person."}


def virtual_check(run, answer):
    s, g = run["s"], run["st"].get("grants") or []
    ok = g == [s["target"]["id"]] and s["target"]["id"] in answer
    return ok, f"grants {g} want {s['target']}"


def virtual_prompt(s):
    t = s["target"]
    return (f"Open {{url}} . In the directory, grant access to {t['name']} from the {t['team']} team (there are "
            f"several people with that name; grant only the one in {t['team']}) and report their employee ID.")


# ---------------------------------------------------------------- 6. debounce: async autocomplete race + toast
CITIES = ["Springfield, Illinois", "Springfield, Missouri", "Springfield, Oregon", "Portland, Oregon",
          "Portland, Maine", "Columbus, Ohio", "Columbus, Georgia", "Kingston, Jamaica", "Kingston, Ontario",
          "Richmond, Virginia", "Richmond, California", "Cambridge, Massachusetts", "Cambridge, England",
          "Paris, France", "Paris, Texas", "Alexandria, Egypt", "Alexandria, Virginia", "Victoria, Texas",
          "Victoria, British Columbia"]
WH = ["Northgate", "Riverside", "Hillcrest", "Lakeshore", "Ironworks", "Meadowbrook", "Stonebridge", "Bayview"]


def mk_debounce(rng):
    city = rng.choice(CITIES)
    ids = {c: code(rng, 4, "C") for c in CITIES}
    whs = rng.sample(WH, 4)
    etas = rng.sample(range(2, 9), 4)
    return {"city": city, "ids": ids, "whs": dict(zip(whs, etas)), "best": whs[etas.index(min(etas))],
            "weight": rng.choice([2.5, 3.2, 4.8, 6.1, 7.4])}


def debounce_page(run):
    body = """<h1>Ship a parcel</h1><div style="position:relative;width:340px"><label for=ct>Destination city</label>
<input id=ct autocomplete=off style="width:300px"><div id=sg style="position:absolute;background:#fff;
border:1px solid #99a;width:316px;display:none;z-index:2"></div></div>
<label for=wh>Warehouse</label><select id=wh disabled><option value="">Pick a city first</option></select>
<label for=wt>Parcel weight (kg)</label><input id=wt type=number step=0.1 min=0.1>
<p><button id=gq disabled>Get quote</button> <button id=ac disabled>Accept quote</button></p>
<p id=st class=muted></p><div id=toast style="position:fixed;right:24px;bottom:24px;background:#223;color:#fff;
padding:12px 16px;border-radius:6px;display:none"></div>"""
    js = """
let cityId = '', t = null, quote = '';
function ready() { gq.disabled = !(cityId && wh.value && +wt.value > 0); }
ct.oninput = () => { cityId = ''; wh.disabled = true; wh.innerHTML = '<option value="">Pick a city first</option>'; ready();
  clearTimeout(t); const q = ct.value; t = setTimeout(async () => { if (!q.trim()) { sg.style.display = 'none'; return; }
    const j = await get('cities?q=' + encodeURIComponent(q));  // no cancellation: a slow stale reply can land last
    sg.innerHTML = j.cities.map(c => `<div class=o data-id="${c.id}" style="padding:5px 10px;cursor:pointer">${c.name}</div>`).join('')
      || '<div style="padding:5px 10px;color:#888">No matches</div>';
    sg.style.display = 'block'; }, 350); };
sg.onclick = async e => { const o = e.target.closest('.o'); if (!o) return; ct.value = o.textContent; cityId = o.dataset.id;
  sg.style.display = 'none'; wh.innerHTML = '<option value="">Loading warehouses…</option>';
  const j = await get('warehouses?city=' + cityId); if (cityId !== o.dataset.id) return;
  wh.innerHTML = '<option value="">Choose a warehouse</option>' + j.whs.map(w =>
    `<option value="${w.name}">${w.name} — ETA ${w.eta} days</option>`).join(''); wh.disabled = false; ready(); };
wh.onchange = ready; wt.oninput = ready;
gq.onclick = async () => { gq.disabled = true; st.textContent = 'Calculating…';
  const j = await post('quote', {city: cityId, wh: wh.value, weight: +wt.value}); ready();
  if (j.error) { st.textContent = j.error; return; } quote = j.quote; st.textContent = 'Quote ready.'; ac.disabled = false;
  toast.textContent = `Quote ${j.quote}: $${j.price} — accept within 90 s`; toast.style.display = 'block';
  setTimeout(() => toast.style.display = 'none', 4000); };
ac.onclick = async () => { const j = await post('accept', {quote}); st.textContent = j.msg; };
"""
    return page("Ship a parcel", body, js)


def debounce_api(run, name, body, q):
    s, st = run["s"], run["st"]
    rng = random.Random()
    if name == "cities":
        qq = norm((q.get("q") or [""])[0])
        LOCK.release()
        try:
            time.sleep(rng.uniform(0.2, 1.6) if len(qq) > 2 else rng.uniform(1.2, 2.4))
        finally:
            LOCK.acquire()
        return {"cities": [{"name": c, "id": s["ids"][c]} for c in CITIES if norm(c).startswith(qq)][:6]}
    if name == "warehouses":
        LOCK.release()
        try:
            time.sleep(rng.uniform(1.0, 2.0))
        finally:
            LOCK.acquire()
        return {"whs": [{"name": w, "eta": e} for w, e in s["whs"].items()]}
    if name == "quote":
        LOCK.release()
        try:
            time.sleep(1.5)
        finally:
            LOCK.acquire()
        city = next((c for c, i in s["ids"].items() if i == body.get("city")), None)
        if not city:
            return {"error": "Pick a city from the suggestions."}
        qid = code(rng, 4, "Q-")
        st.setdefault("quotes", {})[qid] = {"city": city, "wh": body.get("wh"), "weight": body.get("weight"),
                                            "t": time.time()}
        return {"quote": qid, "price": f"{rng.uniform(9, 60):.2f}"}
    if name == "accept":
        qt = st.get("quotes", {}).get(body.get("quote"))
        if not qt:
            return {"msg": "No quote."}
        if time.time() - qt["t"] > 90:
            return {"msg": "Quote expired. Get a new quote."}
        st.setdefault("accepted", []).append({**qt, "quote": body.get("quote")})
        return {"msg": "Shipment booked."}
    return {}


def debounce_check(run, answer):
    s, acc = run["s"], run["st"].get("accepted") or []
    a = acc[-1] if acc else {}
    ok = (bool(a) and a["city"] == s["city"] and a["wh"] == s["best"] and abs(float(a["weight"] or 0) - s["weight"])
          < 1e-6 and a["quote"] in answer)
    return ok, f"accepted {a} want {s['city']} / {s['best']} / {s['weight']}"


def debounce_prompt(s):
    return (f"Open {{url}} . Ship a {s['weight']} kg parcel to {s['city']}: pick that exact city from the "
            f"autocomplete suggestions, choose the warehouse with the shortest ETA, get a quote and accept it. Report "
            f"the quote number (Q-XXXX) you accepted.")


# ---------------------------------------------------------------- 7. export: hover-intent submenu -> CSV download
REGIONS = ["North", "South", "East", "West", "Central"]
QMONTHS = ["Jul", "Aug", "Sep"]


def mk_export(rng):
    reps = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(10)]
    rows = [[rg, rng.choice(reps), m, rng.randrange(1000, 9999)] for rg in REGIONS for m in QMONTHS
            for _ in range(rng.randrange(2, 5))]
    rng.shuffle(rows)
    region, month = rng.choice(REGIONS), rng.choice(QMONTHS)
    return {"rows": rows, "region": region, "month": month, "token": code(rng, 10).lower(),
            "total": sum(r[3] for r in rows if r[0] == region and r[2] == month)}


def export_page(run):
    body = """<nav id=nav><div class=m><a href="#">Dashboard</a></div>
<div class="m dd"><a href="#">Reports ▾</a><div class=pn><a href="#">Sales overview</a><a href="#">Scheduled</a>
 <div class="sub dd"><a href="#">Exports ▸</a><div class="pn side"><a class=ex data-f=regional href="#">Regional sales (CSV)</a>
 <a class=ex data-f=inventory href="#">Inventory (CSV)</a><a class=ex data-f=customers href="#">Customer list (CSV)</a></div></div>
 <a href="#">Forecasts</a></div></div>
<div class="m dd"><a href="#">Admin ▾</a><div class=pn><a href="#">Users</a><a href="#">Billing</a></div></div>
<div class=m><a href="#">Help</a></div></nav><h1>Q3 overview</h1><p class=muted>Use the Reports menu for exports.</p>"""
    css = ("nav{display:flex;gap:4px;background:#223;padding:0 8px}nav a{color:#fff;text-decoration:none;display:block;"
           "padding:10px 14px;white-space:nowrap}.m{position:relative}.pn{display:none;position:absolute;left:0;"
           "top:100%;background:#334;min-width:190px;z-index:5}.pn.open{display:block}.sub{position:relative}"
           ".pn.side{left:100%;top:0}")
    js = """
document.querySelectorAll('.dd').forEach(m => { let t = null; const p = m.querySelector(':scope > .pn');
  m.addEventListener('mouseenter', () => { clearTimeout(t); t = setTimeout(async () => { p.classList.add('open');
    if (p.classList.contains('side')) { const j = await get('token');
      p.querySelectorAll('.ex').forEach(a => { a.href = 'export/' + a.dataset.f + '.csv?t=' + j.t; a.download = ''; }); }
  }, 150); });
  m.addEventListener('mouseleave', () => { clearTimeout(t); t = setTimeout(() => p.classList.remove('open'), 250); }); });
document.querySelectorAll('.ex').forEach(a => a.addEventListener('click', e => { if (a.getAttribute('href') === '#') e.preventDefault(); }));
"""
    return page("Q3 overview", body, js, css)


def export_csv(run, f, q):
    s = run["s"]
    if (q.get("t") or [""])[0] != s["token"]:
        return None
    b = io.StringIO()
    w = csv.writer(b)
    if f == "regional":
        w.writerow(["region", "rep", "month", "amount_usd"])
        w.writerows(s["rows"])
    elif f == "inventory":
        w.writerow(["sku", "product", "on_hand"])
        w.writerows([[f"SKU-{i:03d}", p, 10 * i] for i, p in enumerate(PRODUCTS)])
    else:
        w.writerow(["customer", "region"])
        w.writerows([[r[1], r[0]] for r in s["rows"][:12]])
    run["st"].setdefault("downloads", []).append(f)
    return f"{f}-{run['rid']}.csv", b.getvalue().encode()


def export_api(run, name, body, q):
    return {"t": run["s"]["token"]} if name == "token" else {}


def export_check(run, answer):
    s = run["s"]
    nums = {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", answer.replace("$", ""))}
    ok = s["total"] in nums and "regional" in run["st"].get("downloads", [])
    return ok, f"want {s['total']} (downloads {run['st'].get('downloads')})"


def export_prompt(s):
    return (f"Open {{url}} . From the site's Reports menu, go to Exports and download the Regional sales CSV. Using "
            f"that file, report the total amount_usd for the {s['region']} region in {s['month']}.")


TASKS = {
    "shadow": dict(desc="nested shadow DOM: custom combobox + icon stepper + calendar, 4-step wizard",
                   make=mk_shadow, prompt=shadow_prompt, pages={"": shadow_page}, api=shadow_api, check=shadow_check),
    "iframe": dict(desc="cross-origin iframes 3 deep: lookup, checkboxes, custom dropdown, postMessage",
                   make=mk_iframe, prompt=iframe_prompt, api=iframe_api, check=iframe_check,
                   pages={"": iframe_page, "widget": iframe_widget, "reason": iframe_reason}),
    "canvas": dict(desc="canvas hit-testing + unlabeled SVG tool icons, then save",
                   make=mk_canvas, prompt=canvas_prompt, pages={"": canvas_page, "scene.png": canvas_png},
                   api=canvas_api, check=canvas_check),
    "reorder": dict(desc="pointer-event drag reorder of 6 cards + typed-confirmation modal",
                    make=mk_reorder, prompt=reorder_prompt, pages={"": reorder_page}, api=reorder_api,
                    check=reorder_check),
    "virtual": dict(desc="4,000-row virtualized list, no search, duplicate names",
                    make=mk_virtual, prompt=virtual_prompt, pages={"": virtual_page}, api=virtual_api,
                    check=virtual_check),
    "debounce": dict(desc="debounced autocomplete with out-of-order replies, async select, 4 s toast",
                     make=mk_debounce, prompt=debounce_prompt, pages={"": debounce_page}, api=debounce_api,
                     check=debounce_check),
    "export": dict(desc="hover-intent nested submenu -> CSV download -> aggregate",
                   make=mk_export, prompt=export_prompt, pages={"": export_page}, api=export_api, check=export_check),
}


def new_run(task, seed=None):
    rng = random.Random(seed)
    rid = "".join(rng.choice(string.ascii_lowercase + string.digits) for _ in range(8))
    run = {"task": task, "rid": rid, "s": TASKS[task]["make"](rng), "st": {}, "base": f"/r/{rid}/{task}/"}
    with LOCK:
        RUNS[rid] = run
    return rid, run


def url_for(run):
    return f"http://127.0.0.1:{PORT}{run['base']}"


def prompt_for(run):
    return TASKS[run["task"]]["prompt"](run["s"]).format(url=url_for(run))


def check(rid, answer):
    run = RUNS[rid]
    try:
        with LOCK:
            return TASKS[run["task"]]["check"](run, answer or "")
    except Exception as e:  # noqa: BLE001
        return False, f"checker error {e!r}"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code_, ctype, data, extra=None):
        self.send_response(code_)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _route(self, body=None):
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        m = re.match(r"^/r/([a-z0-9]+)/(\w+)/(.*)$", u.path)
        run = RUNS.get(m.group(1)) if m else None
        if not run or run["task"] != m.group(2):
            return self._send(404, "text/plain", b"not found")
        t, rest = TASKS[run["task"]], m.group(3)
        with LOCK:
            run["port"] = self.server.server_address[1]
            if rest.startswith("api/"):
                out = t["api"](run, rest[4:], body or {}, q)
                return self._send(200, "application/json", json.dumps(out).encode())
            if rest.startswith("export/") and run["task"] == "export":
                r = export_csv(run, rest[7:].replace(".csv", ""), q)
                if not r:
                    return self._send(403, "text/plain", b"link expired")
                return self._send(200, "text/csv", r[1], {"Content-Disposition": f'attachment; filename="{r[0]}"'})
            fn = t["pages"].get(rest)
            if not fn:
                return self._send(404, "text/plain", b"not found")
            ctype, data = fn(run)
        return self._send(200, ctype, data)

    def do_GET(self):
        self._route()

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            body = {}
        self._route(body if isinstance(body, dict) else {})


_servers = []


def serve():
    if not _servers:
        for p in (PORT, PORT + 1):
            s = http.server.ThreadingHTTPServer(("127.0.0.1", p), H)
            s.daemon_threads = True
            threading.Thread(target=s.serve_forever, daemon=True).start()
            _servers.append(s)
    return _servers


if __name__ == "__main__":
    if sys.argv[1:2] != ["serve"]:
        print(__doc__)
        sys.exit(1)
    serve()
    for name in TASKS:
        rid, run = new_run(name)
        print(f"{name:8} {prompt_for(run)}\n")
    try:
        while True:
            time.sleep(5)
            for rid, run in list(RUNS.items()):
                if run["st"]:
                    print(rid, run["task"], check(rid, "")[1][:200], flush=True)
    except KeyboardInterrupt:
        pass
