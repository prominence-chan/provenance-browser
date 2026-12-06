"""Scripted oracle for bench/hard_tasks.py: solves every task with plain Playwright (knowing the secrets) and checks
the server's verdict, so a fixture bug can't masquerade as an agent failure.  python3 bench/selftest.py"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hard_tasks as ht  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402


def solve(pg, task, run):
    s = run["s"]
    pg.goto(ht.url_for(run))
    if task == "shadow":
        pg.locator("acme-combobox [role=combobox]").click()
        pg.locator("[role=option]", has_text=s["plan"]).click()
        pg.locator("button", has_text="Next").click()
        for _ in range(s["seats"] - 1):
            pg.locator("acme-stepper button.b").click()
        pg.locator("button", has_text="Next").click()
        y, m, d = s["date"]
        while pg.locator("acme-calendar .t").inner_text() != f"{ht.MONTHS[m]} {y}":
            pg.locator("acme-calendar button.n").click()
        pg.locator(f"acme-calendar .g button:text-is('{d}')").click()
        pg.locator("button", has_text="Next").click()
        pg.locator("acme-wizard .ag").check()
        pg.locator("button", has_text="Place order").click()
        pg.locator("acme-wizard .done", has_text="code").wait_for()
        return pg.locator("acme-wizard .done").inner_text()
    if task == "iframe":
        w = pg.frame_locator("iframe")
        w.locator("#on").fill(s["order"])
        w.locator("button", has_text="Look up").click()
        for it in s["ret"]:
            w.locator("label", has_text=it).locator("input").check()
        w.locator("#cont").click()
        r = w.frame_locator("iframe")
        r.locator("#dd").click()
        r.locator(".o", has_text=s["reason"]).click()
        r.locator("#cm").fill(s["comment"])
        r.locator("#sb").click()
        w.locator("#done", has_text="RMA").wait_for()
        return w.locator("#done").inner_text()
    if task == "canvas":
        box = pg.locator("#cv").bounding_box()
        for i, tool in ((s["lock"], "lock"), (s["delete"], "trash")):
            o = s["objs"][i]
            pg.mouse.click(box["x"] + o["x"], box["y"] + o["y"])
            pg.wait_for_function("document.getElementById('st').textContent.includes('selected')")
            pg.locator(f".tb[data-k='{s['keys'][ht.TOOLS.index(tool)]}']").click()
            pg.wait_for_timeout(300)
        pg.locator("#sv").click()
        pg.wait_for_timeout(300)
        return ""
    if task == "reorder":
        want = sorted(s["cards"], key=lambda c: s["prio"][c])
        for i, c in enumerate(want):
            h = pg.locator(".card", has_text=c).locator(".h").bounding_box()
            tgt = pg.locator(".card").nth(i).bounding_box()
            pg.mouse.move(h["x"] + 5, h["y"] + 5)
            pg.mouse.down()
            pg.mouse.move(h["x"] + 5, tgt["y"] + 3, steps=5)
            pg.mouse.up()
        pg.locator("#sv").click()
        pg.locator("#cf").fill(s["word"])
        pg.locator("#ok").click()
        pg.wait_for_timeout(300)
        return ""
    if task == "virtual":
        t = s["target"]
        idx = next(i for i, r in enumerate(s["rows"]) if r["id"] == t["id"])
        pg.locator("#vp").evaluate(f"e => e.scrollTop = {idx * 34}")
        pg.locator(f"button[data-id='{t['id']}']").click()
        pg.wait_for_timeout(300)
        return t["id"]
    if task == "debounce":
        pg.locator("#ct").press_sequentially(s["city"].split(",")[0][:4], delay=60)
        pg.locator("#sg .o", has_text=s["city"]).click(timeout=10000)
        pg.wait_for_function("!document.getElementById('wh').disabled", timeout=10000)
        pg.locator("#wh").select_option(s["best"])
        pg.locator("#wt").fill(str(s["weight"]))
        pg.locator("#gq").click()
        pg.locator("#toast").wait_for(state="visible")
        txt = pg.locator("#toast").inner_text()
        pg.locator("#ac").click()
        pg.wait_for_timeout(300)
        return txt
    if task == "export":
        pg.locator(".m.dd", has_text="Reports").hover()
        pg.locator(".sub > a").hover()
        a = pg.locator(".ex[data-f=regional]")
        pg.wait_for_function("document.querySelector('.ex[data-f=regional]').getAttribute('href') !== '#'")
        with pg.expect_download() as dl:
            a.click()
        return str(s["total"]) if open(dl.value.path()).read().startswith("region") else ""


def main():
    ht.serve()
    bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        for task in (sys.argv[1:] or ht.TASKS):
            rid, run = ht.new_run(task)
            pg = b.new_context(accept_downloads=True).new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            try:
                ans = solve(pg, task, run) or ""
                ok, why = ht.check(rid, ans)
            except Exception as e:  # noqa: BLE001
                ok, why = False, f"oracle crashed: {e}"
            bad += not ok
            print(f"{task:9} {'ok ' if ok else 'BAD'} {why[:150]} {errs[:2]}")
        b.close()
    return bad


if __name__ == "__main__":
    sys.exit(main())
