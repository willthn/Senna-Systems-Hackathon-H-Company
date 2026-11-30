# /// script
# requires-python = ">=3.12"
# dependencies = ["uharfbuzz==0.50.2", "fonttools==4.59.0"]
# ///
"""Regenerate the README images in docs/assets/ with the Senna brand.

Run from the repo root:  uv run scripts/readme_assets.py [path to the DM Sans variable font]

Text is drawn as outlines (DM Sans): GitHub shows SVG files as images and loads no font.
Colours come from the brand wallpapers (light and dark), ink and radius from the Senna design system.
"""

import re
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "assets"
FONT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Library/Fonts/DMSans-VariableFont_opsz,wght.ttf"
FACE = hb.Face(hb.Blob.from_file_path(str(FONT)))

INK = "#181818"
RADIUS = 5.23
THEMES = {
    "light": {"bg": "#FFFFFF", "grid": "#E4E4E1", "rail": "#A3A39E", "logo": "#000000", "text": "#181818",
              "muted": "#585858", "panel": "#F7F7F7", "bar": "#E5E7EB", "chip": "#FFFFFF"},
    "dark": {"bg": "#0F0F0E", "grid": "#2A2A28", "rail": "#6E6E69", "logo": "#FFFFFF", "text": "#FFFFFF",
             "muted": "#B5B3AE", "panel": "#181818", "bar": "#2A2A2A", "chip": "#181818"},
}
REGULAR, MEDIUM, SEMIBOLD = 400, 500, 600


def text(x, y, content, size, weight=REGULAR, fill="#000", anchor="start"):
    """One line of DM Sans as an SVG path; returns (svg, width)."""
    font = hb.Font(FACE)
    font.set_variations({"wght": weight, "opsz": min(40, max(9, size))})
    buf = hb.Buffer()
    buf.add_str(content)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    scale = size / FACE.upem
    width = sum(p.x_advance for p in buf.glyph_positions) * scale
    cursor = x - {"start": 0, "middle": width / 2, "end": width}[anchor]
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        font.draw_glyph_with_pen(info.codepoint, TransformPen(
            pen, (scale, 0, 0, -scale, cursor + pos.x_offset * scale, y - pos.y_offset * scale)))
        cursor += pos.x_advance * scale
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>', width


def t(*args, **kwargs):
    return text(*args, **kwargs)[0]


def svg(name, width, height, title, desc, body):
    (OUT / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-labelledby="t d">\n<title id="t">{title}</title>\n<desc id="d">{desc}</desc>\n'
        + "\n".join(body) + "\n</svg>\n", encoding="utf-8")


def cells(c, size, boxes):
    """Brand grid: thin square cells."""
    return "".join(f'<rect x="{x * size + .5}" y="{y * size + .5}" width="{size}" height="{size}"/>' for x, y in boxes) \
        .join([f'<g fill="none" stroke="{c["grid"]}">', "</g>"])


def rails(c, size, curves):
    """Brand rail curves: 'h' leaves a cell flat, 'v' leaves it upright; up = bottom-left to top-right."""
    paths = []
    for x, y, kind, up in curves:
        x0, x1 = x * size + .5, (x + 1) * size + .5
        y0, y1 = (y + 1) * size + .5, y * size + .5
        if not up:
            y0, y1 = y1, y0
        k = size * .5
        if kind == "h":
            paths.append(f"M{x0} {y0}C{x0 + k} {y0} {x1 - k} {y1} {x1} {y1}")
        else:
            s = k if y1 > y0 else -k
            paths.append(f"M{x0} {y0}C{x0} {y0 + s} {x1} {y1 - s} {x1} {y1}")
    return f'<path fill="none" stroke="{c["rail"]}" stroke-width="1.4" d="{"".join(paths)}"/>'


def logo(x, y, width, fill):
    """Official Senna Systems logo, cropped to its ink (x 78 to 1615, y 103 to 317 of the brand file)."""
    src = (ROOT / "front/src/assets/senna-logo.svg").read_text(encoding="utf-8")
    paths = "".join(f'<path d="{d}"/>' for d in re.findall(r'<path d="([^"]+)"', src))
    scale = width / 1537
    return f'<g fill="{fill}" transform="translate({x} {y}) scale({scale:.5f}) translate(-78 -103)">{paths}</g>'


def hero(mode, c):
    body = [f'<rect width="1280" height="480" fill="{c["bg"]}"/>']
    body.append(cells(c, 80, [(0, 0), (1, 0), (0, 1), (1, 1), (0, 2), (1, 3), (2, 3), (0, 4), (1, 4), (2, 4), (2, 5), (1, 5),
                              (13, 0), (14, 0), (15, 0), (13, 1), (14, 1), (14, 2), (15, 2), (13, 3), (14, 3), (15, 3),
                              (14, 4), (13, 5), (14, 5), (15, 5)]))
    body.append(rails(c, 80, [(1, 1, "h", False), (1, 3, "v", True), (2, 4, "h", True), (1, 5, "v", False),
                              (13, 0, "h", True), (14, 1, "v", True), (15, 2, "h", False),
                              (13, 3, "h", False), (14, 3, "h", True), (14, 5, "v", True)]))
    body.append(logo(380, 156, 520, c["logo"]))
    body.append(t(640, 110, "H Company × 42AI Hackathon · Paris · Nov 2026", 17, fill=c["muted"], anchor="middle"))
    body.append(t(640, 314, "The AI copilot for tram control centres.", 34, MEDIUM, c["text"], "middle"))
    body.append(t(640, 362, "It listens to the radio call, operates the legacy tools, and", 21, fill=c["muted"], anchor="middle"))
    body.append(t(640, 392, "leaves every key decision to the human.", 21, fill=c["muted"], anchor="middle"))
    svg(f"hero-{mode}.svg", 1280, 480, "Senna Systems",
        "Senna Systems: the AI copilot for tram control centres. Banner with the Senna logo.", body)


def window(c, x, y, w, title, bars):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="100" rx="{RADIUS}" fill="{c["bg"]}" stroke="{c["rail"]}"/>',
           f'<path d="M{x} {y + 34}V{y + RADIUS}a{RADIUS} {RADIUS} 0 0 1 {RADIUS}-{RADIUS}h{w - 2 * RADIUS}a{RADIUS} {RADIUS} 0 0 1 '
           f'{RADIUS} {RADIUS}V{y + 34}z" fill="{INK if c["bg"] == "#FFFFFF" else "#2A2A2A"}"/>',
           t(x + 14, y + 22.5, title, 15, MEDIUM, "#FFFFFF")]
    out += [f'<rect x="{x + 14}" y="{y + 50 + 16 * i}" width="{b}" height="7" rx="2" fill="{c["bar"]}"/>' for i, b in enumerate(bars)]
    return "".join(out)


def cursor(c, x, y):
    return (f'<path transform="translate({x} {y})" d="M0 0V40L12 29L22 50L32 45L22 25H38Z" fill="{c["logo"]}" '
            f'stroke="{c["bg"]}" stroke-width="2.5" stroke-linejoin="round"/>')


def concept(mode, c):
    body = [f'<rect x=".5" y=".5" width="1279" height="559" rx="{RADIUS}" fill="{c["bg"]}" stroke="{c["grid"]}"/>']
    for x, title in ((64, "What the AI starts with"), (480, "What it can do"), (896, "What it faces")):
        body.append(t(x, 68, title, 22, SEMIBOLD, c["text"]))
    body.append(f'<circle cx="150" cy="188" r="80" fill="none" stroke="{c["rail"]}" stroke-width="2" stroke-dasharray="2.5 7" stroke-linecap="round"/>')
    body.append(t(150, 206, "Zero", 52, MEDIUM, c["text"], "middle"))
    for i, line in enumerate(("Knows nothing of the situation", "No API into the tools", "No script of the call")):
        body.append(t(64, 328 + 34 * i, line, 21, fill=c["muted"]))
    body.append(f'<path fill="none" stroke="{c["rail"]}" stroke-width="2" stroke-linecap="round" '
                f'd="M300 222C350 222 370 172 432 172M806 172C840 172 840 222 872 222"/>')
    body.append(f'<rect x="480" y="96" width="304" height="184" rx="{RADIUS}" fill="{c["panel"]}" stroke="{c["grid"]}"/>')
    body += [f'<rect x="504" y="{122 + 20 * i}" width="{w}" height="8" rx="2" fill="{c["bar"] if mode == "light" else "#3A3A38"}"/>'
             for i, w in enumerate((120, 200, 160, 210, 140))]
    body.append(cursor(c, 702, 170))
    body.append(t(504, 260, "a screenshot, nothing else", 18, fill=c["muted"]))
    for i, line in enumerate(("It sees pixels.", "It clicks and types,", "exactly like a human.")):
        body.append(t(480, 328 + 34 * i, line, 21, fill=c["text"]))
    for i, (title, bars) in enumerate((("SAEIV · Regulation map", (240, 190, 215)), ("SIV · Passenger info", (292, 210, 250)),
                                       ("Main courante · Event log", (270, 240, 180)))):
        body.append(window(c, 896, 96 + 112 * i, 320, title, bars))
    body.append(t(896, 462, "Old. Dense. In French.", 20, fill=c["muted"]))
    body.append(f'<rect x="64" y="488" width="1152" height="1" fill="{c["grid"]}"/>')
    body.append('<circle cx="70" cy="520" r="6" fill="#22C55E"/>')
    body.append(t(90, 527, "Senna builds the context live from a radio call, says how sure it is, and a human validates every key action.",
                  21, MEDIUM, c["text"]))
    svg(f"concept-{mode}.svg", 1280, 560, "A blank AI facing complex legacy tools",
        "The AI starts with no knowledge, no API and no script. It only sees screenshots of three old French-language "
        "control-centre tools and operates them like a human. Senna builds the context live from the radio call and a "
        "human validates every key action.", body)


def chips(name, mode, c, rows):
    """Rows of (label, role) chips, centred."""
    body, gap, height, width = [], 8, 30, 820
    for r, row in enumerate(rows):
        sizes = [(text(0, 0, a, 13.5, SEMIBOLD)[1], text(0, 0, b, 13.5)[1] if b else 0) for a, b in row]
        widths = [24 + a + (7 + b if b else 0) for a, b in sizes]
        x, y = (width - sum(widths) - gap * (len(row) - 1)) / 2, r * (height + gap)
        for (a, b), (wa, _), w in zip(row, sizes, widths):
            body.append(f'<rect x="{x + .5:.2f}" y="{y + .5}" width="{w - 1:.2f}" height="{height - 1}" rx="{RADIUS}" '
                        f'fill="{c["chip"]}" stroke="{c["grid"] if mode == "light" else "#3A3A38"}"/>')
            body.append(t(x + 12, y + 19.7, a, 13.5, SEMIBOLD, c["text"]))
            if b:
                body.append(t(x + 19 + wa, y + 19.7, b, 13.5, fill=c["muted"]))
            x += w + gap
    label = "; ".join(", ".join(f"{a} ({b})" if b else a for a, b in row) for row in rows)
    svg(f"{name}-{mode}.svg", width, len(rows) * (height + gap) - gap, "Partners and stack", label, body)


def rail(mode, c):
    svg(f"rail-{mode}.svg", 1280, 48, "Divider", "A thin rail line that changes track.", [
        f'<path fill="none" stroke="{c["grid"]}" d="M0 36.5H600M680 11.5H1280"/>',
        f'<path fill="none" stroke="{c["rail"]}" stroke-width="1.4" d="M560 36.5H600C640 36.5 640 11.5 680 11.5H720"/>'])


def annotated():
    """Cockpit screenshot with ink markers; the caption strip is an ink band, so one file fits both themes."""
    path = OUT / "cockpit-annotated.svg"
    src = path.read_text(encoding="utf-8")
    image = re.search(r"<image [^>]+/>", src).group(0)
    marks = [(274, 235), (312, 759), (331, 203), (1140, 116), (1140, 435)]
    captions = ["Radio call + live transcript", "Senna asks, you say Yes", "Actions, tagged by tool", "Procedure + context",
                "Live agent screens"]
    body = [image]
    for n, (x, y) in enumerate(marks, 1):
        body.append(f'<circle cx="{x}" cy="{y}" r="17" fill="{INK}" stroke="#FFFFFF" stroke-width="3"/>'
                    + t(x, y + 6.2, str(n), 18, SEMIBOLD, "#FFFFFF", "middle"))
    body.append(f'<rect y="900" width="1440" height="70" fill="{INK}"/>')
    for n, (x, label) in enumerate(zip((32, 326, 600, 876, 1124), captions), 1):
        body.append(f'<circle cx="{x + 14}" cy="935" r="14" fill="#FFFFFF"/>' + t(x + 14, 940.2, str(n), 15, SEMIBOLD, INK, "middle")
                    + t(x + 40, 941, label, 18, fill="#FFFFFF"))
    desc = re.search(r'<desc id="d">(.*?)</desc>', src, re.S).group(1)
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1440 970" '
                    'width="1440" height="970" role="img" aria-labelledby="t d">\n<title id="t">The Senna cockpit, annotated</title>\n'
                    f'<desc id="d">{desc}</desc>\n' + "\n".join(body) + "\n</svg>\n", encoding="utf-8")


PARTNERS = [("H Company", "computer-use agents"), ("Claude", "brain"), ("Gladia", "live speech-to-text"), ("42AI", "hackathon")]
STACK = [[("Python 3.12", ""), ("FastAPI", "back"), ("React", "cockpit"), ("TypeScript", ""), ("Vite", "")],
         [("Docker", ""), ("Railway", "hosting"), ("Playwright", "screenshots")]]

for theme, colours in THEMES.items():
    hero(theme, colours)
    concept(theme, colours)
    chips("stack", theme, colours, [PARTNERS, *STACK])
    rail(theme, colours)
annotated()
