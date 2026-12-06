"""Vision fallback: text first, and a small downscaled crop with the refs drawn on it only when the text isn't
enough (an action failed or changed nothing, find missed, canvas/charts/images or unnamed controls came into view).
Also maps `@x,y` (pixels of the last picture this tab gave) back to page coordinates."""
import base64, re

from . import config as cfg
from .util import UserError, clip, color_name, img_size, img_tokens, log, nohash, png_pixels, shot_path

POINT_RE = re.compile(r"(shot#\d+)?@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)")  # shot#3@x,y: pixels of that picture


class VisionMixin:

    # --- vision fallback: text first, a small marked picture only when the text isn't enough
    def vision(self, pid, why, refs=None, box=None, opts=None, strong=True, grid=None):
        """Save a downscaled jpeg crop of the relevant region (the refs' area, a box in viewport css px, or the whole
        view) with the refs drawn on it; returns the one line that tells the agent about it ('' if off/failed)."""
        mode = str((opts or {}).get("vision") or cfg.VISION).lower()
        if mode in ("off", "0", "no", "false") or pid is None or pid not in self.live_pids():
            return ""
        try:
            main = self.main_key(pid)
            try:
                self.snap(pid)  # every element gets a ref, so the marks match what `click <ref>` takes
            except Exception:
                pass
            m = self.frame_call(pid, main, "metrics")
            vw, vh = m["vw"], m["vh"]
            if box is None and refs:
                local = [self.refs[(pid, r)]["local"] for r in refs
                         if (pid, r) in self.refs and self.refs[(pid, r)]["fkey"] == main]
                box = self.frame_call(pid, main, "region", {"refs": local}) if local else None
            if box:
                x0, y0, x1, y1 = box
                w, h = min(vw, max(x1 - x0 + 80, 420)), min(vh, max(y1 - y0 + 80, 240))
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                x0, y0 = max(0, min(cx - w / 2, vw - w)), max(0, min(cy - h / 2, vh - h))
                x1, y1 = x0 + w, y0 + h
            else:
                x0, y0, x1, y1 = 0, 0, vw, vh
            w, h = x1 - x0, y1 - y0
            if w < 4 or h < 4:
                return ""
            sc = min(1.0, cfg.VISION_MAX / max(w, h))
            n, arg = 0, {"region": [x0, y0, x1, y1]}
            if grid:  # a canvas: a light ruler/grid in picture px over it, so `click @x,y` lands the first time
                g = [max(x0, grid[0]), max(y0, grid[1]), min(x1, grid[2]), min(y1, grid[3])]
                if g[2] - g[0] > 40 and g[3] - g[1] > 40:
                    arg["grid"] = {"box": g, "origin": [x0, y0], "scale": sc, "step": 100}
            try:
                n = self.frame_call(pid, main, "marks", arg) or 0
                res = self.cdp(pid, "Page.captureScreenshot", {
                    "format": "jpeg", "quality": 60, "fromSurface": True, "captureBeyondViewport": False,
                    "clip": {"x": m["sx"] + x0, "y": m["sy"] + y0, "width": w, "height": h, "scale": sc}})
            finally:
                try:
                    self.frame_call(pid, main, "marks", {"off": True})
                except Exception:
                    pass
            data = base64.b64decode(res["data"])
            path = shot_path("vision-%H%M%S", pid)
            with open(path, "wb") as f:
                f.write(data)
            W, H = img_size(data)
            img = self.last_img[pid] = {"x0": m["sx"] + x0, "y0": m["sy"] + y0, "s": W / w if w else 1,
                                        "url": nohash(self.url_of(pid))}
            how = "look at it" if strong else "Read it if the text isn't enough"
            marks = (f", {n} refs drawn on it" if n else "") + (", grid every 100 px" if arg.get("grid") else "")
            h = self.keep_shot(path, pid, img)
            return (f"vision ({why}): {path} ({W}x{H} jpeg, ~{img_tokens(W, H)} image tokens{marks}) {h}: {how}, "
                    f"then act by ref or `click {h}@x,y` (pixels in that image)")
        except Exception as e:
            log(f"vision failed: {e!r}")
            return ""

    def visual_note(self, pid, st, opts=None, fresh=False):
        """Picture-only content (canvas, svg charts, images without alt) or unnamed controls newly in view: one crop of
        them. Offered once per document and element."""
        vis = st.get("visuals") or []
        # images only count where the view is mostly picture: an article photo next to plenty of text doesn't
        text_len = sum(len(t) for t in st.get("texts") or [])
        area = float(st.get("vw") or 1280) * float(st.get("vh") or 900)
        vis = [v for v in vis if v["tag"] != "img" or text_len < 500
               or (v["box"][2] - v["box"][0]) * (v["box"][3] - v["box"][1]) > 0.25 * area]
        unnamed = [it for it in st["items"] if it.get("ref") and it.get("inView") and not it.get("name")
                   and it["role"] not in ("link", "textbox", "searchbox", "combobox", "file", "draggable")  # links: logos
                   and not it["ref"].startswith("f")]
        # a pair of icons either side of one label (a stepper's -/+, a pager's or calendar's arrows) reads fine as
        # text ("left of "1"" / "right of "1""): no picture for those
        sides = {}
        for it in unnamed:
            m = re.match(r'(left of|right of|above|below) (".*")$', it.get("near") or "")
            if m:
                sides.setdefault(m.group(2), set()).add(m.group(1))
        pairs = {k for k, v in sides.items() if v in ({"left of", "right of"}, {"above", "below"})}
        unnamed = [it for it in unnamed if re.sub(r"^\S+ of |^above |^below ", "", it.get("near") or "") not in pairs]
        doc, seen = self.vis_seen.get(pid, (None, set()))
        if doc != st.get("doc") or fresh:
            doc, seen = st.get("doc"), set()
        keys = {f"{v['tag']}:{v['box']}" for v in vis} | {it["ref"] for it in unnamed}
        new = keys - seen
        self.vis_seen[pid] = (doc, seen | keys)
        if not new:
            return ""
        boxes = [v["box"] for v in vis]
        for it in unnamed:
            x, y, w, h = it.get("box") or (0, 0, 0, 0)
            if w and h:
                boxes.append([x, y, x + w, y + h])
        if not boxes:
            return ""
        box = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
        what = []
        if vis:
            what.append(", ".join(f"{v['tag']} {v['w']}x{v['h']}" for v in vis[:2]) + " isn't in the text")
        if unnamed:
            what.append(f"{len(unnamed)} control(s) without a name")
        canv = [v["box"] for v in vis if v["tag"] == "canvas"]
        grid = [min(b[0] for b in canv), min(b[1] for b in canv), max(b[2] for b in canv),
                max(b[3] for b in canv)] if canv else None
        # pictures (<img>) are often decorative: offered, not pushed; canvas and charts are where the content is
        strong = any(v["tag"] != "img" for v in vis)
        return self.vision(pid, "; ".join(what), box=box, opts=opts, strong=strong, grid=grid)

    def point(self, pid, target, opts=None):
        """`@x,y` -> a viewport css point. x,y are pixels in picture shot#N when given (`shot#3@x,y`), else in the last
        picture this tool gave for this tab (screenshot or vision crop) when there is one for this page, else viewport
        css px; scrolls the point into view if needed."""
        m = POINT_RE.fullmatch(target.strip())
        x, y = float(m.group(2)), float(m.group(3))
        main = self.main_key(pid)
        met = self.frame_call(pid, main, "metrics")
        img = self.last_img.get(pid)
        if m.group(1):
            if m.group(1) not in self.shots:
                raise UserError(f"no {m.group(1)} " + (f"(kept: {next(iter(self.shots))}..{next(reversed(self.shots))})"
                                                       if self.shots else "(no pictures yet)"))
            path, spid, img = self.shots[m.group(1)]
            if spid != pid or not img or img["url"] != nohash(self.url_of(pid)):
                raise UserError(f"{m.group(1)} isn't a picture of this page as it is now (take a new one)")
        if img and img["url"] == nohash(self.url_of(pid)) and not (opts or {}).get("css"):
            px, py = img["x0"] + x / img["s"], img["y0"] + y / img["s"]
        else:
            px, py = met["sx"] + x, met["sy"] + y
        vx, vy = px - met["sx"], py - met["sy"]
        if not (0 <= vx < met["vw"] and 0 <= vy < met["vh"]):
            self.frame_call(pid, main, "scrollTo", {"x": px - met["vw"] / 2, "y": py - met["vh"] / 2})
            met = self.frame_call(pid, main, "metrics")
            vx, vy = px - met["sx"], py - met["sy"]
        at = self.frame_call(pid, main, "at", {"x": vx, "y": vy}) or {}
        self.last_at = at
        desc = target.strip()
        if at:
            self.refs[(pid, at["ref"])] = {"fkey": main, "local": at["ref"], "role": at["role"], "name": at["name"],
                                          "doc": at.get("doc")}
            self.acted = [at["ref"]]
            desc += f' ({at["ref"]} {at["role"]} "{clip(at["name"], 40)}")' if at.get("name") else f' ({at["ref"]} {at["role"]})'
        return vx, vy, desc

    def pixel_note(self, pid, vx, vy):
        """On a canvas / picture, the colour under a viewport point (' on orange #ff7f0e'): says whether a click hit
        the shape it aimed at without another screenshot."""
        if (getattr(self, "last_at", None) or {}).get("tag") not in ("canvas", "img", "svg", "video"):
            return ""
        try:
            m = self.frame_call(pid, self.main_key(pid), "metrics")
            res = self.cdp(pid, "Page.captureScreenshot", {"format": "png", "fromSurface": True, "clip": {
                "x": m["sx"] + vx - 1, "y": m["sy"] + vy - 1, "width": 3, "height": 3, "scale": 1}})
            rows = png_pixels(base64.b64decode(res["data"]))
            rgb = rows[len(rows) // 2][len(rows[0]) // 2]
        except Exception as e:
            log(f"pixel probe failed: {e!r}")
            return ""
        return f" on {color_name(rgb)} #{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
