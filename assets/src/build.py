#!/usr/bin/env python3
"""Render the README banner and the social preview image.

Needs Google Chrome or Chromium, and network access for the fonts.
usage: assets/src/build.py [browser-command]
"""
import pathlib
import subprocess
import sys
import tempfile

OUT = pathlib.Path(__file__).resolve().parent.parent
BROWSER = sys.argv[1] if len(sys.argv) > 1 else "google-chrome-stable"
INK, MINT, SHADE = "#0b0f0d", "#b8f5d0", "#8fdcb0"


def laptop(x, y, s):
    return f"""<g transform="translate({x} {y}) scale({s})">
  <rect x="30" y="0" width="300" height="196" rx="14" fill="{INK}"/>
  <rect x="42" y="12" width="276" height="172" rx="5" fill="#fff"/>
  <g font-family="JetBrains Mono" font-size="19" font-weight="600" fill="{INK}">
    <text x="60" y="50">$ docker ps</text>
    <rect x="60" y="72" width="150" height="9" rx="4.5" opacity=".28"/>
    <rect x="60" y="94" width="206" height="9" rx="4.5" opacity=".28"/>
    <rect x="60" y="116" width="176" height="9" rx="4.5" opacity=".28"/>
    <text x="60" y="162">$</text><rect x="78" y="146" width="11" height="20"/>
  </g>
  <path d="M0 196h360l-10 15q-4 5-12 5H22q-8 0-12-5z" fill="{INK}"/>
  <path d="M150 196h60l-5 7h-50z" fill="#fff" opacity=".35"/>
</g>"""


def container(x, y, w, h, fill):
    ribs = "".join(
        f'<rect x="{x + 14 + i * (w - 28) / 6:.1f}" y="{y + 12}" width="5" height="{h - 24}" rx="2.5" '
        f'fill="{INK}" opacity=".32"/>'
        for i in range(7)
    )
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}"/>{ribs}'


def tower(x, y, s):
    boxes = "".join(
        container(cx, cy, 104, 58, fill)
        for cx, cy, fill in [
            (36, 296, MINT), (148, 296, "#fff"),
            (36, 230, "#fff"), (148, 230, MINT),
            (36, 164, MINT), (148, 164, "#fff"),
            (36, 98, "#fff"),
        ]
    )
    return f"""<g transform="translate({x} {y}) scale({s})">
  <path d="M288 0l44 26v372l-44 22z" fill="{SHADE}"/>
  <path d="M288 0l44 26v372l-44 22z" fill="{INK}" opacity=".55"/>
  <rect width="288" height="420" rx="16" fill="{INK}"/>
  <rect x="22" y="78" width="244" height="290" rx="8" fill="#fff" opacity=".09"/>
  {boxes}
  <circle cx="44" cy="40" r="9" fill="{MINT}"/>
  <rect x="180" y="35" width="76" height="10" rx="5" fill="#fff" opacity=".3"/>
  <rect x="30" y="420" width="50" height="12" rx="3" fill="{INK}"/>
  <rect x="208" y="420" width="50" height="12" rx="3" fill="{INK}"/>
</g>"""


def text(x, y, size, content, weight=500, family="Inter"):
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-weight="{weight}" '
            f'font-size="{size}" fill="{INK}">{content}</text>')


def cable(path):
    return f'<path d="{path}" fill="none" stroke="{INK}" stroke-width="9" stroke-linecap="round"/>'


def title(x, y, size):
    return (f'<text x="{x}" y="{y}" font-family="Space Grotesk" font-weight="700" font-size="{size}" '
            f'letter-spacing="-{size * 0.035:.1f}" fill="{INK}">remote-dockerd</text>')


SOCIAL = (1280, 640, "".join([
    f'<rect width="1280" height="640" fill="#fff"/><rect x="800" width="480" height="640" fill="{MINT}"/>',
    title(64, 138, 92),
    text(68, 194, 31, "Docker commands on a weak laptop."),
    text(68, 236, 31, "The daemon on your own desktop, over SSH."),
    cable("M424 556H870"),
    text(500, 532, 25, "one SSH connection", 600),
    laptop(68, 344, 1.0),
    tower(868, 92, 1.08),
]))

BANNER = (1280, 420, "".join([
    f'<rect width="1280" height="420" fill="#fff"/><rect x="900" width="380" height="420" fill="{MINT}"/>',
    title(48, 164, 72),
    text(51, 212, 24, "Docker commands on a weak laptop."),
    text(51, 246, 24, "The daemon on your own desktop, over SSH."),
    cable("M895 366H980"),
    laptop(610, 194, 0.84),
    tower(962, 44, 0.78),
]))


def render(name, width, height, body):
    page = f"""<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@500;600&family=JetBrains+Mono:wght@600&family=Space+Grotesk:wght@700&display=block">
<style>body{{margin:0}}svg{{display:block}}</style>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>"""
    with tempfile.TemporaryDirectory() as tmp:
        source = pathlib.Path(tmp, "page.html")
        source.write_text(page, encoding="utf-8")
        subprocess.run(
            [BROWSER, "--headless", "--hide-scrollbars", "--no-first-run", f"--user-data-dir={tmp}/profile",
             f"--window-size={width},{height}", "--virtual-time-budget=8000",
             f"--screenshot={OUT / name}", source.as_uri()],
            check=True, stderr=subprocess.DEVNULL, timeout=50,
        )


render("social-preview.png", *SOCIAL)
render("banner.png", *BANNER)
