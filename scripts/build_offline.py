"""Build offline/simulator-with-bank-rakyat.html: the whole simulator in one file.

    python scripts/build_offline.py          build if the figures or code changed
    python scripts/build_offline.py --force  build anyway

It joins the published site's code with the Bank Rakyat page, and puts the
figures, fonts and chart library inside, so it opens without the internet.
"""
import base64
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE, OFFLINE = ROOT / "site", ROOT / "offline"
OUT = OFFLINE / "simulator-with-bank-rakyat.html"


def swap(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"expected exactly one {old[:60]!r}, found {text.count(old)}")
    return text.replace(old, new)


def data_uri(path, kind):
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def script_safe(text):
    return text.replace("</script", "<\\/script")


def build():
    read = lambda path: path.read_text(encoding="utf-8")
    figures = {name: json.loads(read(SITE / "data" / f"{name}.json")) for name in ("models", "history", "sectors", "status")}
    figures["bank_rakyat"] = json.loads(read(OFFLINE / "bank_rakyat.json"))

    css = re.sub(r"url\((fonts/[^)]+)\)", lambda m: f"url({data_uri(SITE / m[1], 'font/woff2')})", read(SITE / "style.css"))
    engine = re.sub(r"^export ", "", read(SITE / "engine.js"), flags=re.M)
    app = re.sub(r"^import .*\n", "", read(SITE / "app.js"), flags=re.M)
    app = swap(app, "\ntry {\n  [M, H, S, STATUS]", "\n" + read(OFFLINE / "bank-rakyat.js") + "\ntry {\n  [M, H, S, STATUS]")

    page = read(SITE / "index.html")
    page = re.sub(r'<link rel="preload"[^>]*>\n', "", page)
    page = re.sub(r'<meta property="og:[^>]*>\n', "", page)
    page = swap(page, '<link rel="stylesheet" href="style.css">', f"<style>{css}</style>")
    page = swap(page, '<script defer src="vendor/plotly-basic.min.js"></script>\n<script type="module" src="app.js"></script>\n', "")
    page = swap(page, '    <a href="#simulator">Simulator</a>\n', '    <a href="#simulator">Simulator</a>\n    <a href="#rakyat">Bank Rakyat</a>\n')
    page = swap(page, '<section id="page-history"', read(OFFLINE / "bank-rakyat.html") + '\n<section id="page-history"')
    page = page.replace('href="glossary.pdf"', f'href="{data_uri(OFFLINE / "glossary.pdf", "application/pdf")}"')
    app = app.replace('href="glossary.pdf"', 'href="${$("asof").previousElementSibling.firstElementChild.href}"')
    scripts = (f"<script>{script_safe(read(SITE / 'vendor' / 'plotly-basic.min.js'))}</script>\n"
               f"<script>globalThis.EMBEDDED = {script_safe(json.dumps(figures, separators=(',', ':')))};</script>\n"
               f'<script type="module">\n{script_safe(engine)}\n{script_safe(app)}</script>\n')
    return swap(page, "</body>", scripts + "</body>")


def main():
    page = build()
    # The date of the last check changes weekly. On its own it is not worth a new copy.
    status = (SITE / "data" / "status.json").read_text(encoding="utf-8")
    checked = json.loads(status)["last_successful_check"]
    mark = hashlib.sha256(page.replace(checked, "").encode()).hexdigest()
    if "--force" not in sys.argv and OUT.exists() and f"<!-- {mark} -->" in OUT.read_text(encoding="utf-8")[-200:]:
        print("Offline version is up to date.")
        return
    OUT.write_text(f"{page.rstrip()}\n<!-- {mark} -->\n", encoding="utf-8")
    print(f"Offline version built: {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
