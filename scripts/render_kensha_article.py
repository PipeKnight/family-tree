#!/usr/bin/env python3
"""Build the reviewed public Kensha article from its Markdown source."""
import argparse
from pathlib import Path
import shutil
import subprocess

from render_chernozerye_surnames import render_chernozerye
from render_kensha_surnames import render_sitemap, render_surnames

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts"
RESEARCH = ROOT / "research"
SOURCE = RESEARCH / "penza-kensha-origins.ru.md"
CHARTS = ("population.png", "1911-ethnography.png", "1917-surnames.png", "revision-households.png")
HISTORICAL_MAP = ROOT / "media" / "maps" / "bazarnaya-kensha-mikhailovskie-vyselki.png"
REVIEWED_IMAGES = (
    *(RESEARCH / "penza-kensha-data" / name for name in CHARTS),
    RESEARCH / "penza-surnames" / "kensha-1897-1900.png",
    RESEARCH / "penza-surnames" / "kensha-1917.png",
    RESEARCH / "penza-surnames" / "chernozerye-1917.png",
    HISTORICAL_MAP,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site_dir", type=Path)
    args = parser.parse_args()
    pandoc = shutil.which("pandoc")
    if not pandoc:
        parser.error("pandoc is required to build the article")
    route = args.site_dir / "kensha"
    assets = route / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        pandoc, "--from=gfm-raw_html", "--to=html5", "--standalone",
        "--toc", "--toc-depth=2", "--metadata=pagetitle:Базарная Кеньша и Лупашины",
        "--template", str(SCRIPT_DIR / "kensha-article.html"),
        "--lua-filter", str(SCRIPT_DIR / "kensha-article.lua"),
        "--output", str(route / "index.html"), str(SOURCE),
    ], check=True)
    for source in REVIEWED_IMAGES:
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Unreviewed or missing article asset: {source.name}")
        shutil.copyfile(source, assets / source.name)
    render_surnames(args.site_dir)
    render_chernozerye(args.site_dir)
    render_sitemap(args.site_dir)


if __name__ == "__main__":
    main()
