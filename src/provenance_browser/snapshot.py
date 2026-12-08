"""The compact page model: elements in view as one line each (`e12 button "Send"`), folded runs of plain links,
an incremental diff of what changed since the agent last looked (+ new, ~ changed, - gone), local fuzzy `find`,
and `text --grep`. Pure functions over the page snapshot dicts that page.js returns; no browser here."""
import collections, difflib, re, urllib.parse

from .util import clip, nohash

REF_RE = re.compile(r"(f\d+)?e\d+")


def short_href(href, page_url):
    if not href or href.startswith("javascript:") or href == "#":
        return ""
    try:
        u, p = urllib.parse.urlsplit(href), urllib.parse.urlsplit(page_url or "")
        if u.netloc and u.netloc == p.netloc:
            href = (u.path or "/") + ("?" + u.query if u.query else "") + ("#" + u.fragment if u.fragment else "")
    except ValueError:
        pass
    if "?" in href and len(href) > 60:
        href = href.split("?")[0] + "?…"
    return clip(href, 70)


def href_info(it, url):
    """The link target only when it tells the agent something the name doesn't: no in-page anchors, no clipped
    urls (not usable anyway), no slugs that just repeat the name (/wiki/Sponge_cake for "sponge cake")."""
    h = short_href(it.get("href"), url)
    if not h or h.startswith("#") or "…" in h or nohash(h) == nohash(short_href(url, url)):
        return ""
    name = set(re.findall(r"[a-z0-9]+", (it.get("name") or "").lower()))
    path = set(re.findall(r"[a-z0-9]+", urllib.parse.unquote(h.split("?")[0]).lower()))
    if name and name <= path:
        return ""
    return h


PLAIN = {"link", "button", "tab", "menuitem", "option", "clickable", "treeitem", "radio", "checkbox", "switch"}
STATE_FLAGS = {"checked", "selected", "expanded"}


def plain(it):
    return (it.get("ref") and it["role"] in PLAIN and not it.get("value") and not it.get("options")
            and set(it.get("flags") or ()) <= STATE_FLAGS)


def fold_short(it, url, prev=None):
    name = it["name"] or ("(no name, " + it["near"] + ")" if it.get("near") else
                          "(no name, in: " + clip(it["ctx"], 40) + ")" if it.get("ctx") and it["role"] != "link"
                          else "(no name)")
    pn = (prev or {}).get("name") or ""
    if len(pn) >= 6 and pn in name and name != pn:  # "Toggle Climate subsection" right after "Climate"
        name = name.replace(pn, "…", 1)
    s = f'{it["ref"]} ' + ("" if it["role"] in ("link", "clickable") else it["role"] + " ") + clip(name, 60)
    if it["name"] and it.get("ctx") and it["role"] != "link":  # links: their href already tells them apart
        s += f' (in: {clip(it["ctx"], 40)})'
    if it.get("flags"):
        s += " [" + ",".join(it["flags"]) + "]"
    href = href_info(it, url)
    return s + (f" → {href}" if href else "")


def fold_lines(items, url, min_run=4):
    """Lines for items in order; runs of >= min_run plain links/buttons (menus, tables of contents, result lists) go
    on one line: `e11 Toponymy · e13 button Toggle … · e14 Climate`."""
    out, run = [], []

    def flush():
        if len(run) >= min_run:
            out.append(" · ".join(fold_short(it, url, run[i - 1] if i else None) for i, it in enumerate(run)))
        else:
            out.extend(fmt_item(it, url) for it in run)
        run.clear()
    for it in items:
        if plain(it):
            run.append(it)
            continue
        flush()
        out.append(fmt_item(it, url))
    flush()
    return out


def item_key(it):
    if it.get("ref"):
        return it["ref"]
    if it["role"] == "heading":
        return f"h{it.get('level', 1)}:{it['name']}"
    return it.get("key") or f"{it['role']}:{it['name']}"


def fmt_item(it, url="", ctx=False):
    """One element as a line. Unnamed controls (icon buttons) show the text of their row/card (`in: ...`); with
    ctx=True (find results) same-named ones do too, so 30 "Like" buttons can be told apart."""
    if it["role"] == "heading":
        return "#" * it.get("level", 1) + " " + clip(it["name"], 100)
    if it["role"] == "frame":
        return f"[frame {it['name']}]"
    s = f'{it["ref"]} {it["role"]}'
    if it.get("inputType"):
        s += f':{it["inputType"]}'
    if it["name"]:
        s += f' "{clip(it["name"], 80)}"'
    if not it["name"] and it.get("near"):
        s += f' (no name, {it["near"]})'
    elif it.get("ctx") and (ctx or it["role"] != "link"):
        s += f' (in: {clip(it["ctx"], 50 if ctx else 40)})'
    if it.get("value"):
        s += f' = "{clip(it["value"], 50)}"'
    if it.get("flags"):
        s += " [" + ",".join(it["flags"]) + "]"
    href = href_info(it, url)
    if href:
        s += f" → {href}"
    if it.get("options"):
        s += " options: " + " | ".join(it["options"]) + (f" (+{it['moreOptions']})" if it.get("moreOptions") else "")
    return s


FOOTNOTE = re.compile(r"^\[(\d{1,3}|[a-z]{1,2}|note \d+|citation needed|edit)\]$", re.I)


def is_footnote(it):
    return it.get("role") == "link" and bool(FOOTNOTE.match(it.get("name") or ""))


def dedup(items, url, footnotes=False):
    """Drop a link that repeats the previous link's target (image link + title link to the same article) and, unless
    footnotes=True, footnote links like [12]."""
    out, prev = [], None
    for it in items:
        if not footnotes and is_footnote(it):
            continue
        if it.get("role") == "link" and prev is not None and prev.get("role") == "link" and it.get("href") \
                and it.get("href") == prev.get("href") and (not it["name"] or it["name"] == prev["name"]
                                                            or not prev["name"]):
            continue
        out.append(it)
        if it.get("ref"):
            prev = it
    return out


MODAL_NOTE = '(modal "%s" is open: listing only it; the page behind is dimmed/inert · snapshot --background for all)'


def render_view(st, full=False, limit=None):
    """Lines for the elements in view (or all), the trailing summary, and {key: line} of what was shown."""
    items, url = st["items"], st["url"]
    elems = [it for it in items if it.get("ref")]
    chosen = items if full else [it for it in items if it.get("inView")]
    if limit is not None:
        refs = [it for it in chosen if it.get("ref")]
        if len(refs) > limit:
            order = sorted(refs, key=lambda it: not it.get("inView"))[:limit]
            keep = {id(it) for it in order}
            chosen = [it for it in chosen if not it.get("ref") or id(it) in keep]
    shown = {}
    kept = dedup(chosen, url, footnotes=full)
    for it in kept:
        shown[item_key(it)] = fmt_item(it, url)
    lines = fold_lines(kept, url)
    if st.get("modal"):
        lines.insert(0, MODAL_NOTE % clip(st["modal"], 60))
    notes = [it for it in chosen if is_footnote(it) and item_key(it) not in shown]
    if notes:
        lines.append(f"({len(notes)} footnote links like {notes[0]['ref']} \"{notes[0]['name']}\" not listed)")
        shown.update((item_key(it), fmt_item(it, url)) for it in notes)
    n_shown = sum(1 for k in shown if REF_RE.fullmatch(k))
    if not full and n_shown <= 15:
        lines += view_texts(st, kept)
    y, maxy = st.get("scroll") or [0, 0]
    pos = f"scrolled {round(100 * y / maxy)}%" if maxy > 0 else "whole page fits"
    above = sum(1 for it in elems if it.get("above") and item_key(it) not in shown)
    below = sum(1 for it in elems if not it.get("inView") and not it.get("above") and item_key(it) not in shown)
    tail = f"[{n_shown} of {len(elems)} elements · {pos}"
    rest = len(elems) - n_shown
    if rest > 0:
        where = ", ".join(x for x in (f"{above} above" if above else "", f"{below} below" if below else "") if x)
        tail += f" · {where or str(rest) + ' not shown'}: scroll, find <words> or snapshot --all"
    lines.append(tail + "]")
    return lines, shown


def view_texts(st, items, budget=400):
    """Visible text blocks that aren't already an element's name or row context, as `text:` lines (short ones like
    weekday headers or badges joined on one line)."""
    names = {(it.get("name") or "").lower() for it in items}
    ctxs = " ".join((it.get("ctx") or "") + " " + (it.get("name") or "") for it in items).lower()
    out, short = [], []
    for t in st.get("texts") or []:
        lt = t.lower()
        if lt in names or (len(t) <= 60 and lt in ctxs):
            continue
        if len(t) <= 3:
            short.append(t)
            continue
        if budget <= 0 or len(out) >= 12:
            break
        out.append("text: " + clip(t, 140))
        budget -= min(len(t), 140)
    if short:
        out.append("text: " + clip(" ".join(short), 100))
    return out


def diff_view(seen, old_texts, st, limit=40):
    """What changed since the agent last looked: '+' new in view, '~' changed, '-' gone; plus new text. Runs of >= 4
    new plain links/buttons (a menu or calendar that opened) go on one line, and so do long runs of removals."""
    url = st["url"]
    now = collections.OrderedDict((item_key(it), it) for it in dedup(st["items"], url, footnotes=True))
    rows, new_seen, removed, notes = [], {}, [], 0  # rows: (mark, item, line)
    for k, it in now.items():
        line = fmt_item(it, url)
        if is_footnote(it):
            if k not in seen and it.get("inView"):
                notes += 1
            new_seen[k] = line
            continue
        if k in seen:
            if seen[k] == line:
                new_seen[k] = line
            elif it.get("inView"):
                rows.append(("~", it, line))
                new_seen[k] = line
        elif it.get("inView"):
            rows.append(("+", it, line))
            new_seen[k] = line
    hidden = 0
    for k, line in seen.items():
        if k not in now:
            if st.get("modal"):  # behind the dialog, not gone: remember it so it isn't re-listed when the dialog closes
                new_seen[k] = line
                hidden += 1
                continue
            removed.append(clip(line.split(" → ")[0], 70))
    lines = [MODAL_NOTE % clip(st["modal"], 60)] if hidden else []
    if len(removed) > 4:
        names = [re.sub(r'^\S+ (?:\w+ )?"?|"$', "", r) for r in removed]
        lines.append(f"- {len(removed)} gone: " + clip(", ".join(names), 120))
    else:
        lines += ["- " + r for r in removed]
    run = []

    def flush():
        if len(run) >= 4:
            lines.append("+ " + " · ".join(fold_short(it, url, run[i - 1] if i else None) for i, it in enumerate(run)))
        else:
            lines.extend("+ " + fmt_item(it, url) for it in run)
        run.clear()
    for mark, it, line in rows:
        if mark == "+" and plain(it):
            run.append(it)
            continue
        flush()
        lines.append(f"{mark} {line}")
    flush()
    if notes:
        lines.append(f"+ {notes} footnote links")
    extra = len(lines) - limit
    if extra > 0:
        for ln in lines[limit:]:  # not shown: forget them so they come back as new later
            for k in re.findall(r"(?:^[+~] |· )((?:f\d+)?e\d+)", ln):
                new_seen.pop(k, None)
        lines = lines[:limit] + [f"… {extra} more changes (snapshot for the full view)"]
    old_t = set(old_texts or ())
    names = {(it.get("name") or "").lower() for it in now.values()}
    budget, added, short = 600, 0, []
    for t in st.get("texts") or []:
        if t in old_t or budget <= 0 or added >= 8 or t.lower() in names:
            continue
        if len(t) <= 3:  # weekday headers, counters: one line for all of them
            short.append(t)
            continue
        lines.append("+ text: " + clip(t, 140))
        budget -= min(len(t), 140)
        added += 1
    if short:
        lines.append("+ text: " + clip(" ".join(short), 100))
    return lines, new_seen


ROLE_WORDS = {
    "button": {"button"}, "btn": {"button"}, "link": {"link"}, "links": {"link"},
    "field": {"textbox", "searchbox", "combobox", "spinbutton"}, "input": {"textbox", "searchbox", "combobox",
                                                                           "spinbutton"},
    "textbox": {"textbox", "searchbox"}, "textarea": {"textbox"}, "box": {"textbox", "searchbox", "checkbox",
                                                                         "combobox"},
    "searchbox": {"searchbox", "textbox"}, "dropdown": {"combobox", "listbox"}, "select": {"combobox", "listbox"},
    "combobox": {"combobox"}, "checkbox": {"checkbox"}, "radio": {"radio"}, "tab": {"tab"},
    "toggle": {"switch", "checkbox"}, "switch": {"switch"}, "slider": {"slider"}, "option": {"option"},
    "menuitem": {"menuitem"}, "upload": {"file"}, "heading": {"heading"}, "header": {"heading"},
}
STOP = {"the", "a", "an", "to", "of", "for", "on", "in", "at", "with", "and", "or", "that", "this", "my", "your",
        "its", "which", "is", "where", "i", "can", "me", "it", "called", "named", "labeled", "labelled", "says"}


def find_items(items, query, n=5):
    toks = re.findall(r"[a-z0-9]+", query.lower())
    roles, words = set(), []
    for t in toks:
        if t in ROLE_WORDS:
            roles |= ROLE_WORDS[t]
        elif t not in STOP:
            words.append(t)
    if not roles and not words:
        return []
    phrase = " ".join(words)
    scored = []
    for i, it in enumerate(items):
        if not it.get("ref") and it["role"] != "heading":
            continue
        hay = " ".join(str(x) for x in (it.get("name", ""), it.get("value", ""), it.get("href", "") or "",
                                        it.get("inputType", ""), " ".join(it.get("options") or []),
                                        it.get("ctx", ""))).lower()
        htoks = set(re.findall(r"[a-z0-9]+", hay))
        s = 0.0
        for w in words:
            if w in htoks:
                s += 1
            elif any((h.startswith(w) or (w.startswith(h) and len(h) >= 3)) for h in htoks):
                s += 0.7
            elif len(w) >= 4 and w in hay:
                s += 0.6
            elif difflib.get_close_matches(w, list(htoks), 1, 0.8):
                s += 0.5
        s = s / len(words) if words else 0.5
        if len(words) > 1 and phrase in hay:
            s += 0.4
        if words and it.get("name", "").lower().strip() == phrase:
            s += 0.3
        if roles:
            s += 0.35 if it["role"] in roles else (-0.25 if words else -1)
        if it.get("inView"):
            s += 0.05
        if "disabled" in (it.get("flags") or []):
            s -= 0.1
        if s >= 0.45:
            scored.append((-s, i, it))
    scored.sort(key=lambda x: (x[0], x[1]))
    out, seen = [], set()
    for s, _, it in scored:
        sig = (it["role"], it.get("name"), it.get("href"))
        if sig in seen:
            continue
        seen.add(sig)
        out.append((it, -s))
        if len(out) >= n:
            break
    return out


def grep_text(text, query, budget=2000, width=160):
    """Only the lines of `text` that contain the query words (whole line if short, else a window around the first
    hit), best lines first within the budget but printed in page order; a short line just before a hit (a table
    label, a heading) comes along as context."""
    def wordsof(q):
        ws = [w.strip(".,'-") for w in re.findall(r"[a-z0-9][a-z0-9.,'-]*", q.lower())]
        return [w for w in ws if w and w not in STOP] or [w for w in ws if w]
    alts = [a for a in (wordsof(a) for a in query.split("|")) if a] if "|" in query else []
    words = [w for a in alts for w in a] if alts else wordsof(query)
    if not words:
        return "(--grep needs some words)"
    lines = [ln.strip() for ln in text.split("\n")]
    scored = []
    for i, ln in enumerate(lines):
        low = ln.lower()
        if alts:  # "a b|c": a line matches an alternative when it has all of that alternative's words
            hits = [" ".join(a) for a in alts if all(w in low for w in a)]
        else:
            hits = [w for w in words if w in low]
        if hits:
            scored.append((-len(set(hits)), i, [w for w in words if w in low]))
    if not scored:
        return f'no lines with {" / ".join(words)} (other words, or text --max N for everything)'
    full = [x for x in scored if len(set(x[2])) == len(set(words))] if not alts else []
    partial = len(scored) - len(full) if full and len(set(words)) > 1 else 0
    if partial:  # lines with every word exist: show only those
        scored = full
    scored.sort()
    picked, used = {}, 0
    for _, i, hits in scored:
        ln = lines[i]
        if len(ln) > width * 2:
            at = min(ln.lower().find(w) for w in hits)
            a = max(0, at - width)
            ln = ("…" if a else "") + ln[a:at + width] + ("…" if at + width < len(ln) else "")
        extra = len(ln) + 1
        if i > 0 and i - 1 not in picked and 0 < len(lines[i - 1]) <= 80:
            extra += len(lines[i - 1]) + 1
        if used + extra > budget and picked:
            break
        if i > 0 and i - 1 not in picked and 0 < len(lines[i - 1]) <= 80:
            picked[i - 1] = lines[i - 1]
        picked[i] = ln
        used += extra
        if len(ln) <= 40 and not re.search(r"[.!?:;,)]$", ln):  # a heading/label: bring its content along
            j = next((j for j in range(i + 1, min(i + 4, len(lines))) if lines[j]), None)
            if j is not None and j not in picked and used + min(len(lines[j]), width) < budget:
                picked[j] = clip(lines[j], width)
                used += min(len(lines[j]), width) + 1
    n_hit = sum(1 for _, i, _ in scored if i in picked)
    out, prev = [], None
    for i in sorted(picked):
        if prev is not None and i > prev + 1:
            out.append("…")
        out.append(picked[i])
        prev = i
    if n_hit < len(scored):
        out.append(f"[{len(scored) - n_hit} more matching lines: --max {budget * 2}, or more specific words]")
    if partial:
        out.append(f"[{partial} more lines have only some of the words]")
    return "\n".join(out)


def fmt_logs(kind, entries, opts):
    n = int(opts.get("max") or (30 if kind == "console" else 40))
    out = []
    if kind == "console":
        if opts.get("errors"):
            entries = [e for e in entries if e.get("level") in ("error", "assert")]
        for e in entries:
            at = e.get("at") or ""
            at = re.sub(r"^https?://[^/]+", "", at)
            out.append(f"[{e.get('level', 'log')}] {clip(e.get('text', ''), 300)}" + (f"  ({clip(at, 60)})" if at
                                                                                      else ""))
    else:
        flt = (opts.get("filter") or "").lower()
        for e in entries:
            u = e.get("url", "")
            if u.startswith("data:") or (flt and flt not in u.lower()):
                continue
            st = e.get("status")
            if opts.get("failed") and not (e.get("failed") or (st or 0) >= 400):
                continue
            status = f"FAILED({e['failed']})" if e.get("failed") else str(st or "…")
            size = f" {e['bytes'] // 1024}k" if (e.get("bytes") or 0) >= 10240 else ""
            line = f"{e.get('method', 'GET')} {status} {e.get('type', '')}{size} {clip(u, 140)}".replace("  ", " ")
            if e.get("body"):  # the request body (POST/PUT...): full with --body, else the start of it
                line += "\n    body: " + clip(re.sub(r"\s+", " ", e["body"]), 4000 if opts.get("body") else 300)
            out.append(line)
    older = max(0, len(out) - n)
    out = out[-n:]
    if older:
        out.insert(0, f"({older} older not shown: --max {len(out) + older})")
    return "\n".join(out) or f"no {'console messages' if kind == 'console' else 'requests'} captured"
