#!/usr/bin/env python3
"""Render assets/og.png (1200x630) with the landing page's headline and artwork.

    uv run --with markdown --with pygments --with playwright python website/og.py

Set PLAYWRIGHT_CHROMIUM to a Chromium executable if Playwright's own is missing.
Pass --html to preview the standalone card on stdout without Playwright.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tomllib

from sitegen.pages_home import HEADLINE

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"


def card() -> str:
    config = tomllib.loads((HERE / "config.toml").read_text())
    core = (HERE.parent / config["core"]).resolve()
    mark = subprocess.check_output(["git", "-C", str(core), "show",
                                    f"{config['core_ref']}:assets/brand/tauten-icon.svg"], text=True)
    return f"""<!doctype html><html lang="en" data-theme="light"><head><meta charset="utf-8">
<title>tauten.dev</title><style>
{(ASSETS / 'site.css').read_text()}
.hero{{width:1200px;height:630px;padding:0 64px;gap:32px}}
.hero h1{{font-size:86px;margin:36px 0 0}}
.brand{{font-size:38px;gap:8px;margin-left:-6px}}
.brand svg{{width:56px;height:56px}}
</style></head><body><div class="hero">
<div><div class="brand">{mark}tauten</div><h1>{HEADLINE}</h1></div>
{(ASSETS / 'plumb.svg').read_text()}
</div></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", action="store_true")
    if parser.parse_args().html:
        print(card())
        return
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM"))
        tab = browser.new_page(viewport={"width": 1200, "height": 630})
        tab.set_content(card())
        tab.screenshot(path=str(ASSETS / "og.png"))
        browser.close()
    print("wrote", ASSETS / "og.png")


if __name__ == "__main__":
    main()
