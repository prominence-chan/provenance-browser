// Page-side helpers shared by Provenance Browser's own Playwright browser and the companion extension (injected into
// every frame). Defines globalThis.__bpy once per document; both sides call __bpy[fn](arg). Refs live in the DOM
// as data-bref="e12" (frame-local; the daemon prefixes subframe refs as f1e12).
(() => {
  const V = 10;
  if (globalThis.__bpy && globalThis.__bpy.v === V) return;
  const B = {v: V};
  const SEL = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[contenteditable=""],[contenteditable=true],'
    + '[role=button],[role=link],[role=checkbox],[role=radio],[role=tab],[role=menuitem],[role=menuitemcheckbox],'
    + '[role=menuitemradio],[role=option],[role=switch],[role=combobox],[role=textbox],[role=searchbox],[role=slider],'
    + '[role=spinbutton],[role=treeitem],[onclick],[tabindex]:not([tabindex="-1"]),[draggable=true],h1,h2,h3';
  // plain elements that are clickable only by script (custom dropdowns, calendar days): found by cursor: pointer;
  // drag handles by cursor: grab / move
  const CAND = 'div,span,li,td,th,img,svg,i,p,label,dt,dd,tr,section,article';
  const HAS_CONTROL = 'a[href],button,input,select,textarea,[role=button],[role=link],[role=checkbox],[role=switch]';
  // open shadow roots (and closed ones where the extension's content-script API can see them)
  const sroot = el => {
    try { return el.shadowRoot || (globalThis.chrome && chrome.dom && chrome.dom.openOrClosedShadowRoot
                                    ? chrome.dom.openOrClosedShadowRoot(el) : null); } catch (e) { return null; }
  };
  const shadowRoots = (root = document, out = []) => {
    for (const el of root.querySelectorAll('*')) { const s = sroot(el); if (s) { out.push(s); shadowRoots(s, out); } }
    return out;
  };
  // querySelectorAll that also looks inside shadow roots, in document (flat tree) order
  const deepAll = (sel, roots) => {
    roots = roots || shadowRoots();
    if (!roots.length) return [...document.querySelectorAll(sel)];
    const out = [];
    const walk = root => {
      const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
      let n;
      while ((n = w.nextNode())) { if (n.matches(sel)) out.push(n); const s = sroot(n); if (s) walk(s); }
    };
    walk(document);
    return out;
  };
  const deepOne = (sel) => {
    const el = document.querySelector(sel);
    if (el) return el;
    for (const s of shadowRoots()) { const e = s.querySelector(sel); if (e) return e; }
    return null;
  };
  const deepFromPoint = (x, y) => {  // elementFromPoint that looks into shadow roots
    let top = document.elementFromPoint(x, y);
    for (let i = 0; top && i < 10; i++) {
      const s = sroot(top); if (!s || !s.elementFromPoint) break;
      const inner = s.elementFromPoint(x, y); if (!inner || inner === top) break;
      top = inner;
    }
    return top;
  };
  const parentOf = el => el.parentElement || (el.parentNode && el.parentNode.host) || null;  // crosses shadow roots
  const closestDeep = (el, sel) => {
    for (let a = el; a; a = a.parentNode && a.parentNode.host && !a.parentElement ? a.parentNode.host : a.parentElement)
      if (a.matches && a.matches(sel)) return a;
    return null;
  };
  const shadowText = root => {
    const parts = [];
    for (const ch of root.children) {
      if (/^(STYLE|SCRIPT|TEMPLATE)$/.test(ch.tagName)) continue;
      const t = (ch.innerText || '').trim();
      if (t) parts.push(t);
    }
    for (const el of root.querySelectorAll('*')) { const s = sroot(el); if (s) { const t = shadowText(s); if (t) parts.push(t); } }
    return parts.join('\n');
  };
  const ICON_CLASS = /(?:^|\s)(?:fas?|far|fab|bi|mdi|icon|icons?|glyphicon|ti|lucide|octicon|gg|ri|ion|feather|codicon)[-_]([a-z][a-z0-9-]{1,30})/i;
  const iconName = el => {  // an icon-only control: name it from data-icon / <use href="#trash"> / class="fa-trash"
    for (const e of [el, ...el.querySelectorAll('svg,use,i,span,img')].slice(0, 8)) {
      const d = e.getAttribute('data-icon') || e.getAttribute('data-testid') || e.getAttribute('data-test-id') || '';
      if (d) return d.replace(/[-_]+/g, ' ');
      const h = e.getAttribute('href') || e.getAttribute('xlink:href') || '';
      if (e.tagName.toLowerCase() === 'use' && h.includes('#')) return h.split('#')[1].replace(/^(icon|i|svg|ic)[-_]/, '')
        .replace(/[-_]+/g, ' ');
      const c = typeof e.className === 'string' ? e.className : (e.className && e.className.baseVal) || '';
      const m = ICON_CLASS.exec(c);
      if (m && !/^(solid|regular|light|brands|fw|lg|sm|xs|\dx|button|btn|wrapper|container)$/.test(m[1]))
        return m[1].replace(/[-_]+/g, ' ');
    }
    return '';
  };
  const INTERACTIVE = 'a[href],button,select,option,label,summary,[role=button],[role=link],[role=tab],[role=option],'
    + '[role=menuitem],[role=checkbox],[role=radio],[role=switch]';
  const txt = s => (s || '').replace(/\s+/g, ' ').trim();
  const isUI = el => !!(el && el.closest && el.closest('[data-bpy-ui]'));
  const visible = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') return false;
    if (r.width < 1 || r.height < 1) return false;
    if (parseFloat(s.opacity) === 0 && el.tagName !== 'INPUT') return false;
    return true;
  };
  const roleOf = el => {
    const r = el.getAttribute('role'); if (r) return r.split(/\s+/)[0];
    const t = el.tagName.toLowerCase();
    if (t === 'a') return 'link';
    if (t === 'button' || t === 'summary') return 'button';
    if (t === 'select') return el.multiple ? 'listbox' : 'combobox';
    if (t === 'textarea') return 'textbox';
    if (/^h[1-6]$/.test(t)) return 'heading';
    if (t === 'input') {
      const ty = (el.type || 'text').toLowerCase();
      return ({checkbox: 'checkbox', radio: 'radio', submit: 'button', button: 'button', reset: 'button',
               image: 'button', range: 'slider', number: 'spinbutton', search: 'searchbox', file: 'file'})[ty]
             || 'textbox';
    }
    if (el.isContentEditable) return 'textbox';
    return 'clickable';
  };
  const nameOf = el => {
    let n = el.getAttribute('aria-label') || '';
    const lb = el.getAttribute('aria-labelledby');
    if (!n && lb) n = lb.split(/\s+/).map(id => (document.getElementById(id) || {}).innerText || '').join(' ');
    const field = ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName);
    if (!n && field && el.labels && el.labels.length) n = [...el.labels].map(l => l.innerText).join(' ');
    if (!n && el.tagName === 'INPUT' && ['submit', 'button', 'reset'].includes(el.type)) n = el.value;
    if (!n && field) n = el.getAttribute('placeholder') || el.getAttribute('title') || el.getAttribute('name') || '';
    if (!n && !field) n = el.innerText || '';
    if (!n) n = el.getAttribute('title') || el.getAttribute('alt') || '';
    if (!n && (field || ['checkbox', 'radio'].includes(el.getAttribute('role')))) {  // unlabeled: adjacent text
      for (const sib of [el.nextSibling, el.previousSibling]) {
        const t = sib && sib.nodeType === 3 ? txt(sib.nodeValue) : '';
        if (t.length > 1) { n = t.slice(0, 40); break; }
      }
      // ... or a short caption just before it in the layout ("Per Page" in the previous column)
      for (let a = el, d = 0; !n && a && d < 3; d++, a = a.parentElement) {
        const p = a.previousElementSibling;
        if (!p) continue;
        const t = txt(p.innerText);
        if (t && t.length <= 40 && !p.matches(SEL) && !p.querySelector('input,select,textarea,button')) n = t;
        if (t) break;
      }
      if (!n && el.id && /^[a-z][a-z0-9]*([_-][a-z0-9]+)*$/i.test(el.id) && el.id.length <= 30)
        n = el.id.replace(/[_-]+/g, ' ');
    }
    if (!n) { const img = el.querySelector && el.querySelector('img[alt],svg[aria-label]');
              if (img) n = img.getAttribute('alt') || img.getAttribute('aria-label') || ''; }
    if (!n) { const t = el.querySelector && el.querySelector('svg title'); if (t) n = t.textContent; }
    if (!n && !field) { const t = el.querySelector && el.querySelector('[aria-label],[title]');  // HN's "upvote" arrow
                        if (t) n = t.getAttribute('aria-label') || t.getAttribute('title') || ''; }
    if (!n && !field) { const ic = iconName(el); if (ic) n = ic + ' (icon)'; }
    return txt(n).slice(0, 100);
  };
  // Where an unnamed / same-named control sits: the nearby text of its row, card or list item ("Granite Pan").
  const ctxOf = (el, own) => {
    let a = parentOf(el);
    for (let d = 0; a && d < 6; d++, a = parentOf(a)) {
      if (a === document.body || a === document.documentElement) return '';
      let t = txt(a.innerText || '');
      if (own) t = txt(t.split(own).join(' '));
      if (t.length > 600) return '';
      if (t.length >= 2) return t.slice(0, 60);
    }
    return '';
  };
  // An unnamed control's nearest labelled neighbour and which side of it the control sits: steppers ("-" left of
  // "1"), calendar arrows (right of "July 2027"), so icon-only buttons can be told apart without a picture.
  const nearOf = el => {
    const r = el.getBoundingClientRect();
    for (const dir of [1, -1]) {
      let s = el;
      for (let k = 0; k < 3; k++) {
        s = dir > 0 ? s.nextElementSibling : s.previousElementSibling;
        if (!s) break;
        const t = txt(s.innerText || sroot(s) && shadowText(sroot(s)) || '');
        if (!t) continue;
        if (t.length > 30 || s.matches(SEL)) break;
        const q = s.getBoundingClientRect(), dx = (q.left + q.right - r.left - r.right) / 2,
              dy = (q.top + q.bottom - r.top - r.bottom) / 2;
        return (Math.abs(dx) >= Math.abs(dy) ? (dx > 0 ? 'left of' : 'right of') : (dy > 0 ? 'above' : 'below'))
          + ' "' + t + '"';
      }
    }
    return '';
  };
  const sensitiveOf = el => {
    if (el.tagName === 'INPUT' && el.type === 'password') return 'password';
    const s = [el.name, el.id, el.getAttribute('autocomplete'), el.getAttribute('aria-label'),
               el.getAttribute('placeholder')].join(' ');
    if (/^cc-/.test(el.getAttribute('autocomplete') || '') ||
        /card.?num|cc.?num|credit.?card|cvv|cvc|\bcsc\b|security.?code|card.?exp|exp.?date/i.test(s)) return 'payment';
    return '';
  };
  let next = 1;
  for (const el of deepAll('[data-bref]')) {
    const m = /^e(\d+)$/.exec(el.getAttribute('data-bref'));
    if (m) next = Math.max(next, +m[1] + 1);
  }
  const get = ref => deepOne(`[data-bref="${ref}"]`);
  B.doc = Math.random().toString(36).slice(2, 10);  // changes with every new document: refs from an old page are stale
  B.check = (a) => ({doc: B.doc, has: !!get(a.ref)});
  B.metrics = () => ({vw: innerWidth, vh: innerHeight, sx: scrollX, sy: scrollY, dpr: devicePixelRatio || 1,
                      cw: document.documentElement.scrollWidth, ch: document.documentElement.scrollHeight});
  // give a css / text match a ref (so the debugger path can act on it like any snapshot element)
  B.tag = (a) => {
    let el = null, score = 0;
    try {
      if (a.css) el = deepOne(a.css);
      else {
        const q = txt(a.text).toLowerCase();
        let best = null, bestLen = 1e9;
        for (const c of deepAll('a,button,label,summary,input,select,textarea,[role],h1,h2,h3,h4,h5,h6,'
                                + 'li,td,th,p,span,div,b,strong,em')) {
          const t = txt(c.innerText || c.value || '').toLowerCase();
          if (!t.includes(q) || !visible(c)) continue;
          const score = t.length - (c.matches(SEL) ? 1e6 : 0);
          if (score < bestLen) { best = c; bestLen = score; }
        }
        el = best;
        score = bestLen;
      }
    } catch (e) { return {error: String(e)}; }
    if (!el) return null;
    let ref = el.getAttribute('data-bref');
    if (!ref || !/^e\d+$/.test(ref)) { ref = 'e' + (next++); el.setAttribute('data-bref', ref); }
    let row = a.text ? txt(el.innerText || '') : '';  // the match's row / line, for `scroll --until`
    for (let p = parentOf(el), d = 0; row && p && p !== document.body && d < 3; p = parentOf(p), d++) {
      const t = txt(p.innerText || ''); if (t.length > 150) break; row = t;
    }
    return {ref, doc: B.doc, role: roleOf(el), name: nameOf(el), score, text: row.slice(0, 150)};
  };

  const within = (a, b) => { for (let n = b; n; n = parentOf(n)) if (n === a) return true; return false; };
  // The open modal dialog on top, if any: <dialog> opened with showModal(), aria-modal=true, or a role=dialog whose
  // backdrop covers the rest of the viewport. Snapshots then list only its contents (the page behind it is inert).
  const modalOf = () => {
    const cands = deepAll('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]')
      .filter(d => !isUI(d) && visible(d));
    for (const d of cands.reverse()) {
      const r = d.getBoundingClientRect();
      if (r.width < 40 || r.height < 30 || r.bottom <= 0 || r.top >= innerHeight) continue;
      let modal = d.getAttribute('aria-modal') === 'true';
      try { modal = modal || d.matches(':modal'); } catch (e) {}
      if (!modal) {  // a backdrop: a viewport-sized fixed layer is what you hit outside the dialog
        const pts = [[3, 3], [innerWidth - 3, 3], [3, innerHeight - 3], [innerWidth - 3, innerHeight - 3]]
          .filter(([x, y]) => x < r.left || x > r.right || y < r.top || y > r.bottom);
        modal = pts.length > 0 && pts.every(([x, y]) => {
          for (let t = deepFromPoint(x, y), i = 0; t && t.nodeType === 1 && i < 4; t = parentOf(t), i++) {
            const tr = t.getBoundingClientRect(), pos = getComputedStyle(t).position;
            if ((pos === 'fixed' || pos === 'absolute') && tr.width >= innerWidth * 0.9 && tr.height >= innerHeight * 0.9)
              return true;
          }
          return false;
        });
      }
      if (!modal) continue;
      const c = deepFromPoint(r.left + r.width / 2, r.top + Math.min(r.height / 2, 24));
      if (c && within(d, c)) return d;
    }
    return null;
  };

  // Interactive elements + h1-h3, in DOM order. inView = intersects the viewport grown by `margin` px.
  B.snapshot = (a) => {
    const margin = (a && a.margin) || 0;
    const vw = innerWidth, vh = innerHeight;
    const out = [], seen = new Set(), used = new Set(), els = [];
    const roots = shadowRoots();
    const modal = a && a.background ? null : modalOf();
    let probed = 0;
    for (const el of deepAll(SEL + ',' + CAND, roots)) {
      if (isUI(el) || modal && !within(modal, el)) continue;
      let cur = '';
      if (!el.matches(SEL)) {  // a plain element: keep it only if it looks clickable (outermost cursor: pointer)
        cur = probed++ > 4000 ? '' : getComputedStyle(el).cursor;
        if (!/^(pointer|grab|move)$/.test(cur)) continue;
        const p = parentOf(el);
        if (p && p.nodeType === 1 && getComputedStyle(p).cursor === cur) continue;
        if (closestDeep(p || el, SEL) || el.querySelector(HAS_CONTROL)) continue;
        if (el.tagName === 'LABEL' && (el.control || el.htmlFor)) continue;
        const rr = el.getBoundingClientRect();
        if (rr.width < 6 || rr.height < 6 || cur === 'pointer' && !txt(el.innerText || '') &&
            !el.querySelector('svg,img') && !/^(IMG|SVG)$/i.test(el.tagName)) continue;  // css-drawn grips count
      }
      const role = roleOf(el);
      const isFile = el.tagName === 'INPUT' && el.type === 'file';
      const vis = visible(el);
      if (!vis && !isFile) continue;
      if (role === 'clickable' || (!['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName) && role !== 'heading')) {
        const outer = parentOf(el) && closestDeep(parentOf(el), 'a[href],button,[role=button],[role=link]');
        if (outer && seen.has(outer)) continue;
      }
      seen.add(el);
      const r = el.getBoundingClientRect();
      const item = {role, name: nameOf(el), tag: el.tagName.toLowerCase(),
                    inView: r.bottom > -margin && r.top < vh + margin && r.right > 0 && r.left < vw,
                    above: r.bottom <= -margin, box: [Math.round(r.left), Math.round(r.top), Math.round(r.width),
                                                      Math.round(r.height)]};
      if (role === 'heading') { item.level = +el.tagName[1]; out.push(item); continue; }
      let ref = el.getAttribute('data-bref');
      if (!ref || !/^e\d+$/.test(ref) || used.has(ref)) {  // new element, or a clone that copied the attribute
        ref = 'e' + (next++);
        el.setAttribute('data-bref', ref);
      }
      used.add(ref);
      item.ref = ref;
      els.push([item, el]);
      if ((el.getAttribute('draggable') === 'true' || cur === 'grab' || cur === 'move') && role === 'clickable')
        item.role = 'draggable';
      const flags = [];
      if (el.disabled || el.getAttribute('aria-disabled') === 'true') flags.push('disabled');
      if (!vis) flags.push('hidden');
      if (el.checked || el.getAttribute('aria-checked') === 'true') flags.push('checked');
      if (el.getAttribute('aria-expanded') === 'true') flags.push('expanded');
      if (el.getAttribute('aria-selected') === 'true') flags.push('selected');
      if (el.required) flags.push('required');
      const sens = sensitiveOf(el);
      if (sens) flags.push(sens);
      item.flags = flags;
      if (el.tagName === 'A') item.href = el.getAttribute('href');
      if (el.tagName === 'SELECT') {
        const opts = [...el.options];
        item.value = txt((opts[el.selectedIndex] || {}).text);
        item.options = opts.slice(0, 12).map(o => txt(o.text).slice(0, 40));
        item.moreOptions = Math.max(0, opts.length - 12);
      } else if (['INPUT', 'TEXTAREA'].includes(el.tagName) && !['checkbox', 'radio', 'submit', 'button', 'file']
                 .includes(el.type)) {
        item.value = el.type === 'password' ? (el.value ? '••••' : '') : txt(el.value).slice(0, 60);
        if (el.type && !['text', 'textarea', 'search'].includes(el.type)) item.inputType = el.type;
      } else if (el.isContentEditable) {
        item.value = txt(el.innerText).slice(0, 60);
      }
      out.push(item);
    }
    // unnamed or same-named controls get the text of their row / card ("Like" x 30 -> which post)
    const cnt = new Map();
    for (const [it] of els) cnt.set(it.role + '|' + it.name, (cnt.get(it.role + '|' + it.name) || 0) + 1);
    let nctx = 0;
    for (const [it, el] of els) {
      if (nctx > 250) break;
      if (!it.name && (it.role === 'button' || it.role === 'clickable')) { const n = nearOf(el); if (n) it.near = n; }
      if (it.name && cnt.get(it.role + '|' + it.name) < 2) continue;
      const c = ctxOf(el, it.name);
      if (c) { it.ctx = c; nctx++; }
    }
    return {items: out, title: document.title, url: location.href, vw, vh, dpr: devicePixelRatio || 1, doc: B.doc,
            visuals: window === window.top ? B.visuals() : [], texts: B.viewText(modal),
            modal: modal ? (txt(modal.getAttribute('aria-label') || '') || txt((modal.querySelector(
              'h1,h2,h3,h4,h5,h6,[role=heading],legend,b,strong') || {}).innerText || '') || 'dialog').slice(0, 60) : null,
            scroll: [Math.round(scrollY), Math.max(0, document.documentElement.scrollHeight - vh)]};
  };

  // Short visible text blocks in the viewport that aren't link/button labels (for "what changed" after actions).
  B.viewText = (modal) => {
    const vw = innerWidth, vh = innerHeight, per = new Map();
    if (!document.body) return [];
    const roots = modal ? [modal, ...shadowRoots(modal)] : [document.body, ...shadowRoots()];
    let n, k = 0, w = null;
    const nextText = () => {
      while (true) {
        if (w) { const x = w.nextNode(); if (x) return x; }
        if (!roots.length) return null;
        w = document.createTreeWalker(roots.shift(), NodeFilter.SHOW_TEXT);
      }
    };
    while ((n = nextText()) && k < 4000) {
      k++;
      const s = n.nodeValue.trim();
      if (!s) continue;
      let el = n.parentElement;
      if (!el || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|OPTION)$/.test(el.tagName) || isUI(el)) continue;
      if (closestDeep(el, INTERACTIVE)) continue;
      // inline markup (<b>, <span>, <em>) belongs to its block: "Order ORD-123 Delivered" stays one line, in order
      for (let d = 0; d < 3 && el.parentElement && el.parentElement !== document.body
           && /^(B|STRONG|EM|I|SPAN|CODE|SMALL|MARK|SUB|SUP|U|S|ABBR|TIME|DATA|Q|KBD|VAR)$/.test(el.tagName)
           && getComputedStyle(el).display === 'inline'; d++) el = el.parentElement;
      if (!per.has(el)) {
        if (per.size >= 300) break;
        const r = el.getBoundingClientRect();
        if (r.bottom <= 0 || r.top >= vh || r.right <= 0 || r.left >= vw || r.width < 1 || r.height < 1) {
          per.set(el, null); continue;
        }
        per.set(el, []);
      }
      const arr = per.get(el);
      if (arr) arr.push(s);
    }
    const out = new Set();
    for (const [el, arr] of per) if (arr && arr.length) {
      const s = txt(arr.join(' '));
      if (s.length > 1) out.add(s.slice(0, 160));
    }
    return [...out];
  };

  B.text = (ref) => {
    const el = ref ? get(ref) : null;
    if (ref && !el) return null;
    const root = el || document.querySelector('main, article, [role=main]') || document.body;
    if (!root) return '';
    let r = root, t = root.innerText || root.textContent || '';
    if (!el && root !== document.body && t.trim().length < 200) { r = document.body; t = document.body.innerText || ''; }
    const hosts = [...r.querySelectorAll('*')].filter(sroot);  // innerText skips shadow DOM: add it
    for (const h of hosts.slice(0, 50)) { const st = shadowText(sroot(h)); if (st) t += '\n' + st; }
    t = t.replace(/[ \t ]+/g, ' ').replace(/\n\s*\n+/g, '\n\n').trim();
    // a dropdown reads as its current choice ("Lakeshore — ETA 2 days ▾"), not as its whole option list
    for (const sel of [...r.querySelectorAll('select')].slice(0, 50)) {
      if (sel.multiple || sel.options.length < 2) continue;
      const full = (sel.innerText || '').replace(/[ \t ]+/g, ' ').replace(/\n\s*\n+/g, '\n\n').trim();
      if (full && t.includes(full)) t = t.replace(full, txt((sel.options[sel.selectedIndex] || {}).text || '') + ' ▾');
    }
    // mark headings markdown-style ("## Bug fixes") so the structure survives flattening
    const heads = new Map();
    for (const h of [...r.querySelectorAll('h1,h2,h3,h4,h5,h6')].slice(0, 300)) {
      const s = txt(h.innerText);
      if (s && !heads.has(s)) heads.set(s, '#'.repeat(+h.tagName[1]) + ' ');
    }
    if (heads.size) t = t.split('\n').map(l => { const k = txt(l), m = heads.get(k);
                                                if (m) { heads.delete(k); return m + k; } return l; }).join('\n');
    return t;
  };

  // Something on screen says the page is still working (aria-busy, a progressbar, "Loading…" / "Wait for it...").
  const BUSY = /^(loading|please wait|wait for it|searching|processing|submitting|saving)\b.{0,30}$/i;
  B.busy = () => {
    for (const el of document.querySelectorAll('[aria-busy=true],[role=progressbar],progress'))
      if (!isUI(el) && visible(el)) return 'busy: ' + el.tagName.toLowerCase();
    for (const el of document.querySelectorAll('select')) {  // "Loading warehouses…" as a dropdown's only choice
      const o = el.options[el.selectedIndex], s = o ? txt(o.text) : '';
      if (s.length >= 4 && s.length <= 45 && BUSY.test(s) && visible(el)) return s;
    }
    if (!document.body) return '';
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n, k = 0;
    while ((n = w.nextNode()) && k++ < 3000) {
      const s = txt(n.nodeValue);
      if (s.length < 4 || s.length > 45 || !BUSY.test(s)) continue;
      const el = n.parentElement;
      if (el && !isUI(el) && visible(el)) { const r = el.getBoundingClientRect();
        if (r.bottom > 0 && r.top < innerHeight) return s; }
    }
    return '';
  };

  B.challenge = () => ({title: document.title || '',
    body: ((document.body && document.body.innerText) || '').slice(0, 4000),
    widget: !!document.querySelector('#challenge-form, #cf-challenge-running, .cf-turnstile, .h-captcha, '
      + '#px-captcha, iframe[src*="challenges.cloudflare.com"], iframe[src*="hcaptcha.com"], '
      + 'iframe[src*="captcha-delivery.com"], .g-recaptcha:not([data-size=invisible])'),
    password: !!document.querySelector('input[type=password]')});

  B.sensitive = (ref) => { const el = get(ref); return el ? sensitiveOf(el) : null; };

  // Scroll into view if needed; viewport-centre point + what's on top there (for trusted CDP clicks).
  B.point = (ref) => {
    const el = get(ref);
    if (!el) return null;
    let r = el.getBoundingClientRect();
    if (r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth) {
      el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
      r = el.getBoundingClientRect();
    }
    const inside = (a, b) => { for (let n = b; n; n = parentOf(n)) if (n === a) return true; return false; };
    const hits = (x, y) => {
      let top = deepFromPoint(x, y);
      return [top, !top || top === el || inside(el, top) || inside(top, el)
                   || !!(el.labels && [...el.labels].some(l => l.contains(top)))];
    };
    let x = r.left + Math.min(r.width / 2, Math.max(1, r.width - 1)), y = r.top + Math.min(r.height / 2, r.height - 1);
    let [top, ok] = hits(x, y);
    if (!ok) {  // clipped by a scrolling container, or under a sticky header: bring it to the middle and look again
      el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
      r = el.getBoundingClientRect();
      x = r.left + Math.min(r.width / 2, Math.max(1, r.width - 1)); y = r.top + Math.min(r.height / 2, r.height - 1);
      [top, ok] = hits(x, y);
    }
    let covered = '';
    if (!ok) {
      covered = (top.tagName.toLowerCase() + (top.id ? '#' + top.id : '') + ' "' + txt(top.innerText).slice(0, 40) + '"');
      // the controls of whatever covers it (a cookie banner's "Accept", a dialog's "Close"), so it can be dismissed
      let box = closestDeep(top, '[role=dialog],[role=alertdialog],dialog,[aria-modal=true]') || top;
      for (let a = top, d = 0; a && d < 8 && box === top; d++, a = parentOf(a)) {
        const pos = a.nodeType === 1 && getComputedStyle(a).position;
        if (pos === 'fixed' || pos === 'sticky') box = a;
      }
      const ctl = [];
      for (const c of box.querySelectorAll('button,a[href],[role=button],input[type=submit],input[type=button]')) {
        if (!visible(c) || ctl.length >= 4) continue;
        let ref = c.getAttribute('data-bref');
        if (!ref || !/^e\d+$/.test(ref)) { ref = 'e' + (next++); c.setAttribute('data-bref', ref); }
        ctl.push({ref, role: roleOf(c), name: nameOf(c)});
      }
      return {x, y, w: r.width, h: r.height, covered, coverCtl: ctl, disabled: !!el.disabled, top: window === window.top};
    }
    return {x, y, w: r.width, h: r.height, covered, disabled: !!el.disabled, top: window === window.top};
  };
  // Checked state of a checkbox / radio / switch (native or aria), null if it isn't one.
  B.checked = (ref) => {
    const el = get(ref); if (!el) return null;
    if (el.tagName === 'INPUT' && ['checkbox', 'radio'].includes(el.type)) return el.checked;
    const a = el.getAttribute('aria-checked') ?? el.getAttribute('aria-pressed'); if (a !== null) return a === 'true';
    let inp = el.tagName === 'LABEL' ? el.control : null;
    if (!inp && !/^(BODY|HTML|FORM|MAIN)$/.test(el.tagName)) {  // a wrapper around exactly one checkbox
      const all = el.querySelectorAll('input[type=checkbox],input[type=radio]');
      if (all.length === 1) inp = all[0];
    }
    return inp && ['checkbox', 'radio'].includes(inp.type) ? inp.checked : null;
  };
  // The url a click on this element would load in this tab ('' if it isn't a plain same-tab link).
  B.navHref = (ref) => {
    const el = get(ref), a = el && el.closest('a[href]');
    if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download') || /^javascript:/i.test(a.href)) return '';
    return a.href;
  };
  B.box = (ref) => { const el = get(ref); if (!el) return null; const r = el.getBoundingClientRect();
                     return {x: r.left, y: r.top, w: r.width, h: r.height}; };

  // Did a mouse click reach the element? arm() before dispatching it, fired() after.
  let armed = null;
  for (const t of ['pointerdown', 'mousedown', 'click'])
    addEventListener(t, e => { if (armed && e.composedPath().includes(armed.el)) armed.hit = true; }, true);
  B.arm = (a) => { const el = get(a.ref); armed = el ? {el, hit: false} : null; return !!el; };
  B.fired = () => (armed ? armed.hit : null);
  // An iframe of this document (matched by url, else by size) as a click target: the point (frame px) in this
  // document's viewport px, scrolled into view, and whether something covers it there.
  B.frameAt = (a) => {
    const all = deepAll('iframe,frame').filter(visible), norm = u => (u || '').split('#')[0];
    let hits = all.filter(f => norm(f.src) === norm(a.url));
    if (hits.length !== 1) {
      const bySize = (hits.length ? hits : all).filter(f => Math.abs(f.clientWidth - a.w) <= 2 && Math.abs(f.clientHeight - a.h) <= 2);
      if (bySize.length !== 1) return null;
      hits = bySize;
    }
    const f = hits[0];
    const at = () => { const r = f.getBoundingClientRect(), s = getComputedStyle(f);
      return [r.left + f.clientLeft + parseFloat(s.paddingLeft) + a.x, r.top + f.clientTop + parseFloat(s.paddingTop) + a.y]; };
    let [x, y] = at();
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) {
      f.scrollIntoView({block: 'nearest', inline: 'nearest', behavior: 'instant'});
      [x, y] = at();
      if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) {
        scrollBy(x < 0 || x >= innerWidth ? x - innerWidth / 2 : 0, y < 0 || y >= innerHeight ? y - innerHeight / 2 : 0);
        [x, y] = at();
      }
    }
    const top = deepFromPoint(x, y);
    const covered = top && top !== f ? top.tagName.toLowerCase() + (top.id ? '#' + top.id : '') + ' "'
      + txt(top.innerText).slice(0, 40) + '"' : '';
    return {x, y, covered};
  };
  B.click = (a) => {  // synthetic click: subframes the debugger can't reach by coordinates
    const el = get(a.ref); if (!el) return null;
    el.scrollIntoView({block: 'center', behavior: 'instant'});
    if (el.focus) el.focus();
    const r = el.getBoundingClientRect();
    const o = {bubbles: true, cancelable: true, composed: true, view: window, button: a.right ? 2 : 0,
               clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, pointerType: 'mouse', isPrimary: true};
    for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup'])
      el.dispatchEvent(t.startsWith('pointer') ? new PointerEvent(t, o) : new MouseEvent(t, o));
    const doClick = () => { if (typeof el.click === 'function') el.click(); else el.dispatchEvent(new MouseEvent('click', o)); };
    if (a.right) el.dispatchEvent(new MouseEvent('contextmenu', o));
    else { doClick(); if (a.double) { doClick(); el.dispatchEvent(new MouseEvent('dblclick', o)); } }
    return true;
  };

  // Focus a field and select its content (or put the caret at the end) so inserted text replaces / appends.
  B.focus = (a) => {
    const el = get(a.ref); if (!el) return null;
    el.scrollIntoView({block: 'center', behavior: 'instant'});
    el.focus();
    if ('value' in el && typeof el.select === 'function' && !['checkbox', 'radio', 'file'].includes(el.type)) {
      if (a.append) { try { const n = el.value.length; el.setSelectionRange(n, n); } catch (e) {} }
      else el.select();
    } else if (el.isContentEditable) {
      const rg = document.createRange(); rg.selectNodeContents(el);
      if (a.append) rg.collapse(false);
      const s = getSelection(); s.removeAllRanges(); s.addRange(rg);
    }
    return {active: document.activeElement === el || el.contains(document.activeElement), sensitive: sensitiveOf(el)};
  };

  B.fill = (a) => {  // fallback when there's no trusted input path
    const el = get(a.ref); if (!el) return null;
    el.focus();
    if (el.isContentEditable) { el.innerText = a.append ? el.innerText + a.text : a.text; }
    else {
      const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const set = Object.getOwnPropertyDescriptor(proto, 'value').set;
      set.call(el, a.append ? el.value + a.text : a.text);
    }
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
    return true;
  };

  B.select = (a) => {
    const el = get(a.ref); if (!el) return null;
    if (el.tagName !== 'SELECT') return {error: 'not a <select>'};
    const want = a.values.map(v => String(v).trim().toLowerCase());
    const got = [];
    for (const o of el.options) {
      const hit = want.includes(txt(o.text).toLowerCase()) || want.includes(String(o.value).toLowerCase());
      if (hit && (el.multiple || !got.length)) { o.selected = true; got.push(o.value); }
      else if (el.multiple) o.selected = false;
    }
    if (!got.length) return {error: 'no option matching ' + a.values.join(', ')};
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
    return {selected: got};
  };

  // A custom dropdown (ARIA combobox / listbox, or a button that opens one): its visible options, and the one whose
  // text matches `text` (exact, else the only one containing it) scrolled into view with a ref and a click point.
  // visible elements whose whole text is `q` (innermost ones), other than the trigger and what holds it
  const textHits = (el, q) => {
    const hits = [];
    for (const c of deepAll('div,li,span,a,button,p,td,label,dd,[role]')) {
      if (c === el || within(c, el) || within(el, c) || isUI(c) || txt(c.innerText || '').toLowerCase() !== q) continue;
      if (visible(c)) hits.push(c);
    }
    return hits.filter(c => !hits.some(d => d !== c && within(c, d)));
  };
  B.comboOption = (a) => {
    const el = get(a.ref); if (!el) return null;
    if (a.mark) B.preHits = new Set(textHits(el, txt(a.text).toLowerCase()));
    const roots = [];
    for (const id of ((el.getAttribute('aria-controls') || '') + ' ' + (el.getAttribute('aria-owns') || '')).split(/\s+/)) {
      if (!id) continue;
      const lb = (el.getRootNode().getElementById && el.getRootNode().getElementById(id)) || document.getElementById(id);
      if (lb) roots.push(lb);
    }
    if (el.getAttribute('role') === 'listbox') roots.push(el);
    let opts = [];
    const look = (root) => [...root.querySelectorAll('[role=option]')].filter(o => visible(o) && !isUI(o));
    for (const r of roots) opts.push(...look(r));
    for (let r = el.getRootNode(); !opts.length && r; r = r.host ? r.host.getRootNode() : null) opts = look(r);
    if (!opts.length) opts = deepAll('[role=option]').filter(o => visible(o) && !isUI(o));
    const input = ['INPUT', 'TEXTAREA'].includes(el.tagName) || el.isContentEditable;
    if (!opts.length && !a.mark) {  // a plain-div dropdown: the item with that exact text that opening it revealed
      const er = el.getBoundingClientRect(), pre = B.preHits || new Set();
      const d = c => { const r = c.getBoundingClientRect(); return Math.hypot(r.left - er.left, r.top - er.bottom); };
      opts = textHits(el, txt(a.text).toLowerCase()).filter(c => !pre.has(c)).sort((x, y) => d(x) - d(y)).slice(0, 1);
    }
    if (!opts.length) return {open: false, input, expanded: el.getAttribute('aria-expanded') === 'true'};
    const name = o => txt(o.innerText || o.textContent || o.getAttribute('aria-label') || '');
    const q = txt(a.text).toLowerCase();
    let hit = opts.filter(o => name(o).toLowerCase() === q);
    if (!hit.length) hit = opts.filter(o => name(o).toLowerCase().includes(q));
    if (!hit.length) hit = opts.filter(o => (o.getAttribute('data-value') || o.getAttribute('value') || '').toLowerCase() === q);
    const names = opts.slice(0, 15).map(o => name(o).slice(0, 40));
    if (hit.length !== 1) return {open: true, input, options: names, more: Math.max(0, opts.length - 15),
                                  ambiguous: hit.length > 1 ? hit.slice(0, 6).map(o => name(o).slice(0, 40)) : null};
    const o = hit[0];
    o.scrollIntoView({block: 'nearest', behavior: 'instant'});
    let ref = o.getAttribute('data-bref');
    if (!ref || !/^e\d+$/.test(ref)) { ref = 'e' + (next++); o.setAttribute('data-bref', ref); }
    return {open: true, input, ref, text: name(o), disabled: o.getAttribute('aria-disabled') === 'true'};
  };
  // what a combobox shows now (its value, text or the selected option), to confirm a pick
  B.comboValue = (ref) => {
    const el = get(ref); if (!el) return null;
    return txt(el.value || el.innerText || el.textContent || '').slice(0, 80);
  };

  B.exists = (a) => {
    try {
      if (a.css) { const el = deepOne(a.css); return !!el && visible(el); }
      // whitespace-insensitive: "Vik Okafor Support" matches a row whose name and team are separate cells
      const q = txt(a.text).toLowerCase(), has = t => txt(t).toLowerCase().includes(q);
      if (!document.body) return false;
      if (has(document.body.innerText)) return true;
      return shadowRoots().some(s => has(shadowText(s)));
    } catch (e) { return {error: String(e)}; }
  };

  // the page's scroller, or the biggest scrollable container in view when the page itself doesn't scroll (virtual lists)
  const scrollBox = () => {
    if (document.documentElement.scrollHeight - innerHeight >= 40) return null;
    let box = null, area = 0;
    for (const el of deepAll('main,[role=main],[role=grid],[role=list],[role=listbox],div,section,ul,ol,table,tbody')) {
      if (el.scrollHeight - el.clientHeight < 40) continue;
      const s = getComputedStyle(el).overflowY;
      if (s !== 'auto' && s !== 'scroll') continue;
      const r = el.getBoundingClientRect(), ar = r.width * r.height;
      if (r.bottom > 0 && r.top < innerHeight && ar > area) { box = el; area = ar; }
    }
    return box;
  };
  const scrollPos = box => box ? [Math.round(box.scrollTop), Math.max(0, box.scrollHeight - box.clientHeight)]
    : [Math.round(scrollY), Math.max(0, document.documentElement.scrollHeight - innerHeight)];

  B.scroll = (a) => {
    if (a.ref) { const el = get(a.ref); if (!el) return null; el.scrollIntoView({block: 'center', behavior: 'instant'}); }
    else {
      const box = scrollBox();
      const h = box ? box.clientHeight : innerHeight;
      const max = scrollPos(box)[1];
      if (a.frac != null) { const y = Math.round(max * Math.min(1, Math.max(0, a.frac)));
                            box ? box.scrollTo(0, y) : scrollTo(scrollX, y); }
      else if (a.where === 'top') box ? box.scrollTo(0, 0) : scrollTo(0, 0);
      else if (a.where === 'bottom') box ? box.scrollTo(0, box.scrollHeight) : scrollTo(0, document.documentElement.scrollHeight);
      else { const dy = (a.px || Math.round(h * 0.85)) * (a.where === 'up' ? -1 : 1);
             box ? box.scrollBy(0, dy) : scrollBy(0, dy); }
      return scrollPos(box);
    }
    return scrollPos(null);
  };

  // How far below the scroller's top the rendered text runs without a gap (px). A virtual list renders a few rows past
  // the visible ones; everything rendered has already been searched, so the next step can start where it ends.
  const textReach = (box, up) => {  // up: how far above the scroller's bottom, instead
    const root = box || document.body;
    if (!root) return 0;
    const br = box ? box.getBoundingClientRect() : {top: 0, bottom: innerHeight};
    const spans = [], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), rg = document.createRange();
    let n, k = 0;
    while ((n = w.nextNode()) && k++ < 3000) {
      if (!n.nodeValue.trim() || !n.parentElement || isUI(n.parentElement)) continue;
      rg.selectNodeContents(n);
      const r = rg.getBoundingClientRect();
      if (!r.height) continue;
      if (up ? r.top < br.bottom : r.bottom > br.top)
        spans.push(up ? [br.bottom - r.bottom, br.bottom - r.top] : [r.top - br.top, r.bottom - br.top]);
    }
    spans.sort((x, y) => x[0] - y[0]);
    let reach = 0, gap = 0;
    for (const [t, b] of spans) {
      if (t > reach + Math.max(60, gap)) break;  // a gap: unrendered rows (or a footer far below) start here
      gap = Math.max(gap, 2 * (b - t));
      reach = Math.max(reach, b);
    }
    return reach;
  };

  // One step of `scroll --until`: scroll down (past what's already rendered when that's further than 85% of a screen),
  // then wait for the page to react: as soon as the DOM goes quiet after changing, or `wait` ms if nothing changes.
  B.scrollStep = async (a) => {
    const box = scrollBox(), h = box ? box.clientHeight : innerHeight;
    const up = a.dir === 'up', reach = textReach(box, up) - 40;
    const dy = Math.round(Math.max(h * 0.85, Math.min(reach, h * 3))) * (up ? -1 : 1);
    let first = 0, last = 0;
    const mo = new MutationObserver(() => { last = performance.now(); if (!first) first = last; });
    mo.observe(box || document.documentElement, {childList: true, subtree: true, characterData: true});
    const y0 = scrollPos(box)[0];
    box ? box.scrollBy(0, dy) : scrollBy(0, dy);
    const t0 = performance.now(), wait = a.wait || 400, quiet = a.quiet || 40;
    await new Promise(res => { const tick = () => { const now = performance.now();
      if (first ? now - last >= quiet || now - t0 > 3000 : now - t0 >= wait) return res(); setTimeout(tick, 15); };
      setTimeout(tick, 15); });
    mo.disconnect();
    const end = performance.now() + (a.busy || 4000);
    while (B.busy() && performance.now() < end) await new Promise(r => setTimeout(r, 100));
    const [y, max] = scrollPos(box);
    return {y, max, moved: y !== y0, lag: first ? Math.round(first - t0) : null, dy,
            found: a.text ? B.exists({text: a.text}) === true : false};
  };

  // Set-of-marks: draw each in-view ref's box + label on top of the page (removed by marks({off: true})).
  B.marks = (a) => {
    document.querySelectorAll('[data-bpy-ui=marks]').forEach(e => e.remove());
    if (a && a.off) return 0;
    const host = document.createElement('div');
    host.setAttribute('data-bpy-ui', 'marks');
    host.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483647';
    const sh = host.attachShadow({mode: 'closed'});
    let n = 0;
    const reg = a && a.region;  // [x0, y0, x1, y1]: only refs inside it
    for (const el of deepAll('[data-bref]')) {
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1 || r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth) continue;
      if (a && a.refs && !a.refs.includes(el.getAttribute('data-bref'))) continue;
      if (reg && (r.right < reg[0] || r.left > reg[2] || r.bottom < reg[1] || r.top > reg[3])) continue;
      if (!visible(el)) continue;
      const hue = (n * 67) % 360, b = document.createElement('div'), l = document.createElement('div');
      b.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;`
        + `outline:2px solid hsl(${hue} 90% 45%);box-sizing:border-box`;
      l.textContent = el.getAttribute('data-bref');
      l.style.cssText = `position:fixed;left:${Math.max(0, r.left)}px;top:${Math.max(0, r.top - 14)}px;`
        + `background:hsl(${hue} 90% 35%);color:#fff;font:bold 11px/13px monospace;padding:0 2px`;
      sh.append(b, l);
      n++;
    }
    if (a && a.grid) {  // a light grid over a box, labelled in picture px from the picture's top left (what
      // `click @x,y` takes): a line every a.grid.step px
      const [gx0, gy0, gx1, gy1] = a.grid.box, [ox, oy] = a.grid.origin, k = a.grid.scale, st = a.grid.step;
      const line = (x, y, w, h, lx, ly, v) => {
        const ln = document.createElement('div'), lb = document.createElement('div');
        ln.style.cssText = `position:fixed;left:${x}px;top:${y}px;width:${w}px;height:${h}px;`
          + (w ? 'border-top' : 'border-left') + ':1px dashed rgba(0,90,255,.4)';
        lb.textContent = v;
        lb.style.cssText = `position:fixed;left:${lx}px;top:${ly}px;font:10px/11px monospace;color:#0047d6;`
          + 'background:rgba(255,255,255,.8)';
        sh.append(ln, lb);
      };
      for (let v = Math.ceil((gx0 - ox) * k / st) * st; ox + v / k < gx1; v += st)
        if (ox + v / k > gx0 + 2) line(ox + v / k, gy0, 0, gy1 - gy0, ox + v / k + 2, gy0 + 1, v);
      for (let v = Math.ceil((gy0 - oy) * k / st) * st; oy + v / k < gy1; v += st)
        if (oy + v / k > gy0 + 2) line(gx0, oy + v / k, gx1 - gx0, 0, gx0 + 1, oy + v / k + 1, v);
    }
    (document.body || document.documentElement).appendChild(host);
    return n;
  };

  // Picture-only content in view (canvas, charts as svg, images without alt text): [{tag, box}] biggest first.
  B.visuals = () => {
    const vw = innerWidth, vh = innerHeight, out = [];
    for (const el of deepAll('canvas,svg,img')) {
      if (isUI(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 120 || r.height < 60 || r.bottom <= 0 || r.top >= vh || r.right <= 0 || r.left >= vw) continue;
      const tag = el.tagName.toLowerCase();
      if (tag === 'svg' && (parentOf(el) && closestDeep(parentOf(el), 'svg'))) continue;
      if (tag === 'svg' && el.querySelectorAll('path,rect,circle,line,polyline,polygon,ellipse').length < 3) continue;
      if (tag === 'img' && (el.getAttribute('alt') || '').trim().length >= 3) continue;
      if (!visible(el)) continue;
      const x0 = Math.max(0, r.left), y0 = Math.max(0, r.top), x1 = Math.min(vw, r.right), y1 = Math.min(vh, r.bottom);
      out.push({tag, box: [Math.round(x0), Math.round(y0), Math.round(x1), Math.round(y1)],
                w: Math.round(r.width), h: Math.round(r.height)});
    }
    out.sort((a, b) => (b.box[2] - b.box[0]) * (b.box[3] - b.box[1]) - (a.box[2] - a.box[0]) * (a.box[3] - a.box[1]));
    return out.slice(0, 4);
  };
  // Union of the refs' boxes in viewport css px ([x0, y0, x1, y1]), null if none is on screen.
  B.region = (a) => {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, n = 0;
    for (const ref of a.refs || []) {
      const el = get(ref); if (!el) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1 || r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth) continue;
      x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom); n++;
    }
    return n ? [x0, y0, x1, y1] : null;
  };
  // What is at a viewport point (looking into shadow roots); gives it a ref.
  B.at = (a) => {
    let el = document.elementFromPoint(a.x, a.y);
    for (let i = 0; el && i < 10; i++) {
      const s = sroot(el); if (!s || !s.elementFromPoint) break;
      const inner = s.elementFromPoint(a.x, a.y); if (!inner || inner === el) break;
      el = inner;
    }
    if (!el) return null;
    const ctl = closestDeep(el, SEL) || el;
    let ref = ctl.getAttribute('data-bref');
    if (!ref || !/^e\d+$/.test(ref)) { ref = 'e' + (next++); ctl.setAttribute('data-bref', ref); }
    return {ref, role: roleOf(ctl), name: nameOf(ctl) || txt(ctl.innerText || '').slice(0, 40), tag: ctl.tagName.toLowerCase(),
            frame: ctl.tagName === 'IFRAME', doc: B.doc};
  };
  // HTML5 drag-and-drop by events (the extension can't start a native drag): the source must be draggable.
  B.dragHtml5 = (a) => {
    const src = get(a.ref); if (!src) return null;
    const d = closestDeep(src, '[draggable=true]');
    if (!d) return {html5: false};
    const dst = a.toRef ? get(a.toRef) : document.elementFromPoint(a.x, a.y);
    if (!dst) return null;
    const r = dst.getBoundingClientRect(), sr = d.getBoundingClientRect();
    const cx = a.toRef ? r.left + r.width / 2 : a.x, cy = a.toRef ? r.top + Math.min(r.height / 2, 40) : a.y;
    const dt = new DataTransfer();
    const ev = (t, el, x, y) => el.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, composed: true,
                                                                   dataTransfer: dt, clientX: x, clientY: y}));
    ev('dragstart', d, sr.left + sr.width / 2, sr.top + sr.height / 2);
    ev('drag', d, sr.left + sr.width / 2, sr.top + sr.height / 2);
    ev('dragenter', dst, cx, cy); ev('dragover', dst, cx, cy); ev('drop', dst, cx, cy); ev('dragend', d, cx, cy);
    return {html5: true};
  };

  // The list an element sits in (siblings that look alike: cards, rows, items) as short texts + its index, for drags.
  B.order = (ref) => {
    const el = get(ref); if (!el) return null;
    for (let a = el, d = 0; a && d < 8; d++, a = parentOf(a)) {
      const p = parentOf(a); if (!p || p === document.body || p.nodeType !== 1) break;
      const sib = [...p.children].filter(c => c.tagName === a.tagName && c.className === a.className && visible(c));
      if (sib.length >= 3 && sib.includes(a)) {
        const r = a.getBoundingClientRect();
        return {index: sib.indexOf(a), items: sib.slice(0, 15).map(c => txt(c.innerText || '').slice(0, 40)),
                more: Math.max(0, sib.length - 15), box: [r.left, r.top, r.width, r.height]};
      }
    }
    return null;
  };
  B.scrollTo = (a) => { scrollTo(Math.max(0, a.x), Math.max(0, a.y)); return [scrollX, scrollY]; };
  // The heading/label of the group an element sits in now (a kanban column, a form section): for drag results.
  B.where = (ref) => {
    const el = get(ref); if (!el) return null;
    let a = parentOf(el);
    for (let d = 0; a && d < 6; d++, a = parentOf(a)) {
      for (const h of a.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading],legend,caption,header')) {
        if (el.contains(h) || h.contains(el)) continue;
        const t = txt(h.innerText || ''); if (t) return t.slice(0, 60);
      }
    }
    return '';
  };
  // "An agent is driving this tab" glow (extension only). Never part of snapshots or screenshots.
  B.indicator = (a) => {
    let host = document.querySelector('[data-bpy-ui=indicator]');
    if (a && a.off) { if (host) host.remove(); return false; }
    if (window !== window.top) return false;
    if (!host) {
      host = document.createElement('div');
      host.setAttribute('data-bpy-ui', 'indicator');
      host.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483646';
      const sh = host.attachShadow({mode: 'closed'});
      sh.innerHTML = '<style>.g{position:fixed;inset:0;box-shadow:inset 0 0 0 3px #ff8a1f,inset 0 0 18px #ff8a1f88}'
        + '.t{position:fixed;right:10px;bottom:10px;background:#ff8a1f;color:#111;font:600 12px system-ui;'
        + 'padding:3px 8px;border-radius:10px}.t::after{content:"agent is driving this tab"}</style>'
        + '<div class="g"></div><div class="t"></div>';
      (document.body || document.documentElement).appendChild(host);
    }
    return true;
  };

  globalThis.__bpy = B;
})();
