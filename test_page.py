"""Headless check of the interactive page: no JS errors, every what-if answer renders,
and moving the controls changes the answers.

Run after `quarto render report.qmd`:  python test_page.py [libs_dir]
libs_dir (optional): a node_modules folder with d3, @observablehq/plot, @observablehq/inputs
and htl, served in place of the jsdelivr CDN (for offline machines).
"""
import functools
import http.server
import json
import re
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
LIBS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
N = 6  # answer boxes: field-data demo, findings, four what-if questions


def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    h.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def cdn(route):
    m = re.match(r"https://cdn\.jsdelivr\.net/npm/((?:@[^/]+/)?[^@/]+)(?:@[^/]*)?(/.*)?$", route.request.url)
    pkg, path = m.group(1), (m.group(2) or "").lstrip("/")
    base = LIBS / pkg
    meta = json.loads((base / "package.json").read_text()) if (base / "package.json").exists() else {}
    main_file = meta.get("jsdelivr") or meta.get("unpkg") or meta.get("main") or "index.js"
    f = base / (path if path and path != "+esm" else main_file)
    if not f.exists() and path.endswith(".js"):
        f = base / main_file
    if not f.exists():
        print("missing from local libs:", route.request.url)
        return route.abort()
    ctype = "application/json" if f.suffix == ".json" else "application/javascript"
    route.fulfill(status=200, body=f.read_bytes(), headers={"content-type": ctype, "access-control-allow-origin": "*"})


def answers(page):
    return [t.strip() for t in page.locator(".qa").all_inner_texts()]


def slide(page, label, value):
    r = page.locator("form", has_text=label).locator("input[type=range]")
    r.fill(str(value))
    r.dispatch_event("input")


def main():
    port = serve()
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1200, "height": 900})
        if LIBS:
            page.route("https://cdn.jsdelivr.net/npm/**", cdn)
            page.route("https://cdn.jsdelivr.net/npm/mathjax@*/**", lambda r: r.fulfill(status=200, body="", headers={"content-type": "application/javascript"}))
            page.route("https://cdnjs.cloudflare.com/polyfill/**", lambda r: r.fulfill(status=200, body="", headers={"content-type": "application/javascript"}))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.goto(f"http://127.0.0.1:{port}/report.html")
        try:
            page.wait_for_function(f"document.querySelectorAll('.qa').length >= {N}", timeout=90000)
        except Exception:
            print("page did not finish:", page.locator(".observablehq--error").all_inner_texts()[:5], errors[:8])
            raise
        page.wait_for_timeout(3000)
        a0 = answers(page)
        assert len(a0) == N and all(len(a) > 80 for a in a0), a0
        assert not page.locator(".observablehq--error").count(), page.locator(".observablehq--error").all_inner_texts()
        assert page.locator("table.limits").count() == 2  # parts list + spares
        assert page.locator("img[src*='board_schematic']").count() == 1
        page.screenshot(path="/tmp/page_default.png", full_page=True)

        # yellow bar: a bigger fleet changes the fleet answers (Q2, Q4)
        slide(page, "Boards in the field", 2000)
        page.wait_for_timeout(3000)
        a1 = answers(page)
        assert a1[3] != a0[3] and a1[5] != a0[5], (a1[3], a1[5])

        # each question's own controls
        slide(page, "Board-years in the field", 2000)
        slide(page, "Air in the cabinet", 30)
        slide(page, "Switches per hour", 60)
        slide(page, "Service period", 3)
        page.wait_for_timeout(5000)
        a2 = answers(page)
        assert "2,000 board-years" in a2[0], a2[0]
        assert "At 30 °C" in a2[2], a2[2]
        assert "60 switches an hour" in a2[3] and "will not last the warranty" in a2[3], a2[3]
        assert "2,000 boards for 3 years" in a2[5], a2[5]
        page.screenshot(path="/tmp/page_changed.png", full_page=True)
        b.close()
    assert not errors, errors
    print("page ok:", N, "answers, controls update them, no errors")
    for a in a2:
        print("-", a[:260].replace("\n", " "))


if __name__ == "__main__":
    main()
