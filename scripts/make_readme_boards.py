#!/usr/bin/env python3
"""Draw the README boards: assets/hero.svg, pieces.svg, limits.svg.

GitHub shows each file through an img tag, so motion is CSS and SMIL inside
the SVG. The static drawing is the figure. Animation only brings the active
part forward, and it stops under prefers-reduced-motion.

Numbers are the ones already printed in the README or in the coupling sweep.
Nothing new is claimed.
"""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SWEEP = ROOT / "results" / "coupling_regime_sweep.csv"
THRESHOLD = ROOT / "results" / "coupling_threshold.json"

PAPER = "#07090f"
PANEL = "#0c121b"
LINE = "#243246"
INK = "#f4f1ea"
MUTED = "#93a0b0"
DIM = "#66778a"
STEEL = "#7f93a3"
MEMBER = "#c5d0d8"
HOT = "#9fd8dc"
HOT_SOFT = "#d8f7f6"
SAND = "#d2c0a0"
SANS = '"Segoe UI", Helvetica, Arial, sans-serif'
SERIF = 'Georgia, Palatino, "Times New Roman", serif'
MONO = '"Segoe UI Mono", ui-monospace, Consolas, monospace'

# Strings the boards must keep. A missing one fails the build.
LOCKED = (
    "diaphragm-rom-seismic",
    "An S8R diaphragm audit",
    "Nine of eleven rung-4 rows are outside 5%",
    "588 of 605",
    "-51.75%",
    "9 of 11",
    "+9.83%",
    "+12.74%",
    "0.02018",
    "0.01743",
    "0.00841",
    "0.38984",
    "0.40763",
    "H1 stays open",
    "12.878585%",
    "at alpha 0.01",
    "0.04429227676355003",
    "66.558",
    "57.722",
    "28.861",
    "+2.05%",
    "+5.68%",
    "-8.00%",
    "-27.04%",
    "0.715",
    "11.42 percentage points",
    "+/-1.5%",
    "+/-2.0%",
    "nu is not applied",
    "alpha 29 to 67",
    "prefers-reduced-motion",
)

HYPE = (
    "passionate",
    "cutting-edge",
    "groundbreaking",
    "delve",
    "optimized",
    "showcase",
)

BOXES: list[tuple[float, float, float, float, str]] = []
BLOCKS: list[tuple[float, float, float, float, str]] = []


def reset_layout() -> None:
    BOXES.clear()
    BLOCKS.clear()


def width_of(text: str, size: float, kind: str) -> float:
    factor = {"mono": 0.62, "serif": 0.52, "sans": 0.50}[kind]
    return len(text) * size * factor


def text(
    x: float,
    y: float,
    body: str,
    cls: str,
    size: float,
    kind: str,
    anchor: str = "start",
    fill: str | None = None,
) -> str:
    wide = width_of(body, size, kind)
    if anchor == "middle":
        x0 = x - wide / 2
    elif anchor == "end":
        x0 = x - wide
    else:
        x0 = x
    BOXES.append((x0, y - size, x0 + wide, y + 3, body))
    extra = f' fill="{fill}"' if fill else ""
    anchor_attr = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}"{anchor_attr}{extra}>{body}</text>'


def block(x0: float, y0: float, x1: float, y1: float, name: str) -> None:
    BLOCKS.append((x0, y0, x1, y1, name))


def overlaps() -> list[str]:
    found = []
    for i, a in enumerate(BOXES):
        for b in BOXES[i + 1 :]:
            if a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1:
                found.append(f"text '{a[4]}' meets '{b[4]}'")
        for wall in BLOCKS:
            if a[0] < wall[2] - 1 and wall[0] < a[2] - 1 and a[1] < wall[3] - 1 and wall[1] < a[3] - 1:
                found.append(f"text '{a[4]}' meets {wall[4]}")
    return found


def assert_clear(name: str) -> None:
    hits = overlaps()
    reset_layout()
    if hits:
        raise SystemExit(name + "\n" + "\n".join(hits[:20]))


def poly(pts: list[tuple[float, float]]) -> str:
    return "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)


def shell_mesh(
    x0: float, x1: float, spring: float, rise: float
) -> tuple[list[str], str, list[tuple[float, float]]]:
    """Vault sprung clear of the beam. Lines, front crown, every node."""
    nu, nv = 11, 5
    rows: list[list[tuple[float, float]]] = []
    for j in range(nv):
        v = j / (nv - 1)
        inset = (1 - v) * 12
        lift = (1 - v) * 14
        row = []
        for i in range(nu):
            u = i / (nu - 1)
            span = 1 - (2 * u - 1) ** 2
            x = x0 + inset + (x1 - x0 - 2 * inset) * u
            y = spring - lift - rise * span
            row.append((x, y))
        rows.append(row)
    lines = [poly(row) for row in rows]
    lines += [poly([rows[j][i] for j in range(nv)]) for i in range(nu)]
    crown = poly(rows[-1])
    nodes = [point for row in rows for point in row]
    return lines, crown, nodes


def style() -> str:
    return f'''
    .eye {{ fill: {DIM}; font-family: {MONO}; font-size: 12px; letter-spacing: 2.4px; }}
    .name {{ fill: {INK}; font-family: {SERIF}; font-size: 30px; }}
    .sentence {{ fill: {MUTED}; font-family: {SANS}; font-size: 15px; }}
    .result {{ fill: {INK}; font-family: {SERIF}; font-size: 18px; }}
    .stat {{ fill: {INK}; font-family: {SERIF}; font-size: 28px; }}
    .title {{ fill: {INK}; font-family: {SERIF}; font-size: 22px; }}
    .note {{ fill: {MUTED}; font-family: {MONO}; font-size: 12px; }}
    .sandnote {{ fill: {SAND}; font-family: {SERIF}; font-size: 16px; }}
    .label {{ fill: {DIM}; font-family: {MONO}; font-size: 12px; letter-spacing: 1.1px; }}
    .index {{ fill: {DIM}; font-family: {MONO}; font-size: 12px; letter-spacing: 1.6px; }}
    .steel {{ fill: none; stroke: {STEEL}; stroke-width: 1.15; stroke-linejoin: round; }}
    .member {{ fill: none; stroke: {MEMBER}; stroke-width: 2.3; stroke-linejoin: round; stroke-linecap: square; }}
    .pin {{ fill: #101820; stroke: {STEEL}; stroke-width: 1; }}
    .wall {{ fill: #121a26; stroke: {STEEL}; stroke-width: 1.4; }}
    .glint {{ fill: none; stroke: {HOT_SOFT}; stroke-width: 1.8; stroke-linecap: round; stroke-dasharray: 18 160; animation: glide 5.2s linear infinite; }}
    .ridge {{ fill: none; stroke: {HOT}; stroke-width: 1.7; stroke-linecap: round; stroke-dasharray: 16 220; animation: glide 4.6s linear infinite; }}
    .bead {{ fill: {HOT_SOFT}; }}
    .halo {{ fill: {HOT}; opacity: 0.28; }}
    .live {{ fill: {HOT}; animation: blink 2.8s ease-in-out infinite; }}
    .scan {{ fill: {HOT_SOFT}; opacity: 0.22; }}
    .sandline {{ fill: none; stroke: {SAND}; stroke-width: 1.4; stroke-linecap: round; }}
    .sandmove {{ fill: none; stroke: {SAND}; stroke-width: 1.6; stroke-linecap: round; stroke-dasharray: 10 90; animation: glide 7s linear infinite; }}
    .bar {{ fill: {STEEL}; }}
    .rest {{ fill: {SAND}; }}
    .curve {{ fill: none; stroke: {MEMBER}; stroke-width: 1.6; stroke-linejoin: round; stroke-linecap: round; }}
    .tick {{ fill: none; stroke: #314458; stroke-width: 1; }}
    .band {{ fill: {SAND}; opacity: 0.16; }}
    @keyframes glide {{ to {{ stroke-dashoffset: -178; }} }}
    @keyframes blink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.25; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .glint, .ridge, .live, .scan, .sandmove {{
        animation: none;
      }}
      .mover {{ display: none; }}
    }}'''


def frame(width: int, height: int) -> str:
    return f'''
    <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M24 0 H0 V24" fill="none" stroke="#121a26" stroke-width="1"/>
    </pattern>
    <clipPath id="board"><rect width="{width}" height="{height}" rx="22"/></clipPath>'''


def chrome(width: int, height: int) -> str:
    return f'''
    <g clip-path="url(#board)">
    <rect width="{width}" height="{height}" fill="{PAPER}"/>
    <rect width="{width}" height="{height}" fill="url(#grid)"/>
    <path class="tick" d="M28 28 H72 M28 28 V72 M{width - 28} 28 H{width - 72} M{width - 28} 28 V72 M28 {height - 28} H72 M28 {height - 28} V{height - 72} M{width - 28} {height - 28} H{width - 72} M{width - 28} {height - 28} V{height - 72}"/>'''


def half_shifts() -> list[tuple[float, float]]:
    rows = []
    with SWEEP.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                alpha = float(row["alpha"])
                shift = float(row["shift_half_pct"])
            except ValueError:
                continue
            rows.append((alpha, shift))
    if not rows:
        raise SystemExit("coupling sweep has no numeric rows")
    return sorted(rows)


def hero() -> str:
    reset_layout()
    width, height = 1200, 500
    roof, mid, ground = 156.0, 286.0, 404.0
    wall_l, wall_r = 592.0, 664.0
    col = 1104.0
    vault_l, vault_r = 748.0, 1060.0
    spring = mid - 22
    mesh, crown, nodes = shell_mesh(vault_l, vault_r, spring, 48)
    mesh_top = min(y for _x, y in nodes)
    mesh_bot = max(y for _x, y in nodes)
    block(wall_l, roof, wall_r, ground, "wall")
    block(col - 6, roof, col + 6, ground, "column")
    block(wall_l, roof - 5, col, roof + 5, "roof beam")
    block(vault_l - 4, mesh_top - 2, vault_r + 4, mesh_bot + 2, "vault")
    block(vault_l, mid + 16, vault_r, ground - 14, "X panel")
    block(wall_l, ground - 5, col, ground + 5, "ground")

    mesh_draw = "\n      ".join(f'<path d="{d}" class="steel"/>' for d in mesh)
    x_a = poly([(vault_l, mid + 20), (vault_r, ground - 18)])
    x_b = poly([(vault_l, ground - 18), (vault_r, mid + 20)])
    route = crown + f" L {vault_r:.1f} {ground - 18:.1f}"
    pins = []
    for x in (wall_l + 36, col):
        pins.append(
            f'<path d="M {x - 8:.0f} {ground + 12:.0f} H {x + 8:.0f} L {x:.0f} {ground:.0f} Z" class="pin"/>'
        )
    locks = []
    for x in (vault_l, vault_r):
        locks.append(
            f'<path d="M {x - 6:.0f} {mid - 6:.0f} H {x + 6:.0f} L {x:.0f} {spring + 2:.0f} Z" class="pin"/>'
        )

    left = "\n      ".join(
        [
            text(48, 118, "diaphragm-rom-seismic", "name", 30, "serif"),
            text(48, 168, "An S8R diaphragm audit, and a finished", "sentence", 15, "sans"),
            text(48, 190, "nonlinear time-history benchmark on seven", "sentence", 15, "sans"),
            text(48, 212, "reinforced concrete archetypes.", "sentence", 15, "sans"),
            text(48, 278, "Nine of eleven rung-4 rows are outside 5%.", "result", 18, "serif"),
            text(48, 314, "The anchor ratios sit on the plateau.", "result", 18, "serif"),
            text(48, 350, "588 of 605 analyses converge.", "result", 18, "serif"),
        ]
    )
    bay_mid = (vault_l + vault_r) / 2
    caption_draw = "\n      ".join(
        [
            text(wall_l + 8, roof - 22, "wall", "label", 12, "mono"),
            text(bay_mid, mesh_top - 20, "S8R", "label", 12, "mono", anchor="middle"),
            text(wall_r + 14, mid - 38, "beam", "label", 12, "mono"),
            text(bay_mid, 448, "X-strut", "label", 12, "mono", anchor="middle"),
            text(vault_r, 448, "w-lock", "label", 12, "mono", anchor="end"),
        ]
    )
    assert_clear("hero")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {width} {height}" role="img">
  <title>diaphragm-rom-seismic. Nine of eleven rung-4 rows are outside 5%. The anchor ratios sit on the plateau. 588 of 605 analyses converge.</title>
  <desc>An S8R vault over one bay of a wall-frame, a Timoshenko beam under the vault, an X-strut in the storey below, and a w-lock on the vault springs.</desc>
  <defs>
    {frame(width, height)}
    <clipPath id="stage"><rect x="548" y="24" width="620" height="452" rx="16"/></clipPath>
    <linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="{HOT}" stop-opacity="0"/>
      <stop offset="0.5" stop-color="{HOT_SOFT}" stop-opacity="0.14"/>
      <stop offset="1" stop-color="{HOT}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <style>{style()}</style>
  {chrome(width, height)}
    <circle class="live" cx="48" cy="68" r="3.4"/>
    <text class="eye" x="62" y="72">DIAPHRAGM</text>
    {left}
    <g clip-path="url(#stage)">
      <rect x="548" y="24" width="620" height="452" fill="{PANEL}"/>
      <rect class="scan mover" x="548" y="40" width="620" height="1.4">
        <animate attributeName="y" values="40;460;40" dur="9s" repeatCount="indefinite"/>
      </rect>
      <rect class="mover" x="548" y="24" width="90" height="452" fill="url(#sheen)">
        <animate attributeName="x" values="500;1120" dur="8s" repeatCount="indefinite"/>
      </rect>
      <text class="eye" x="572" y="58">WALL-FRAME</text>
      <rect class="wall" x="{wall_l:.0f}" y="{roof:.0f}" width="{wall_r - wall_l:.0f}" height="{ground - roof:.0f}"/>
      <path class="member" d="{poly([(wall_l, roof), (col, roof)])}"/>
      <path class="member" d="{poly([(wall_l, mid), (col, mid)])}"/>
      <path class="member" d="{poly([(wall_l, ground), (col, ground)])}"/>
      <path class="member" d="{poly([(col, roof), (col, ground)])}"/>
      {"".join(pins)}
      {mesh_draw}
      <path d="{crown}" class="ridge"/>
      <path d="{x_a}" class="steel"/>
      <path d="{x_b}" class="steel"/>
      <path d="{x_a}" class="glint"/>
      <path d="{x_b}" class="glint" style="animation-delay:-1.6s"/>
      {"".join(locks)}
      <path id="route" d="{route}" fill="none" stroke="none"/>
      <circle class="halo mover" r="7">
        <animateMotion dur="11s" repeatCount="indefinite">
          <mpath href="#route" xlink:href="#route"/>
        </animateMotion>
      </circle>
      <circle class="bead mover" r="3.1">
        <animateMotion dur="11s" repeatCount="indefinite">
          <mpath href="#route" xlink:href="#route"/>
        </animateMotion>
      </circle>
      <path class="ridge mover" d="M {wall_l + 8:.0f} 210 H {wall_r - 8:.0f}">
        <animate attributeName="d" dur="6s" repeatCount="indefinite"
          values="M {wall_l + 8:.0f} 180 H {wall_r - 8:.0f};M {wall_l + 8:.0f} 300 H {wall_r - 8:.0f};M {wall_l + 8:.0f} 180 H {wall_r - 8:.0f}"/>
      </path>
      {caption_draw}
    </g>
  </g>
  <rect x="548.5" y="24.5" width="619" height="451" rx="16" fill="none" stroke="{LINE}"/>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="22" fill="none" stroke="{LINE}"/>
</svg>
'''


def deflection_bars() -> str:
    specs = [("free", 0.02018), ("beam", 0.01743), ("w-lock", 0.00841)]
    scale = 112 / 0.02018
    parts = []
    for i, (label, value) in enumerate(specs):
        y = 168 + i * 36
        parts.append(text(18, y + 12, label, "label", 12, "mono"))
        length = value * scale
        parts.append(f'<rect class="bar" x="78" y="{y:.0f}" width="{length:.1f}" height="16" rx="2"/>')
        parts.append(text(198, y + 12, f"{value:.5f}", "note", 12, "mono"))
        block(78, y, 78 + length, y + 16, label)
    parts.append(
        '<path class="ridge mover" d="M78 168 H190">'
        '<animate attributeName="d" dur="4.8s" repeatCount="indefinite" '
        'values="M78 168 H150;M78 204 H150;M78 240 H130;M78 168 H150"/>'
        "</path>"
    )
    return "\n      ".join(parts)


def bay_drawing() -> str:
    mesh, crown, nodes = shell_mesh(48, 230, 236, 46)
    top = min(y for _x, y in nodes)
    bot = max(y for _x, y in nodes)
    mesh_draw = "\n      ".join(f'<path d="{d}" class="steel"/>' for d in mesh)
    cross_a = poly([(124, top + 18), (154, bot - 4)])
    cross_b = poly([(154, top + 18), (124, bot - 4)])
    block(40, top - 2, 238, bot + 2, "bay vault")
    return f'''{mesh_draw}
      <path d="{crown}" class="ridge"/>
      <path d="{cross_a}" class="steel"/>
      <path d="{cross_b}" class="steel"/>
      <path d="{cross_a}" class="glint"/>
      <path d="M48 {bot + 10:.0f} H230" class="tick"/>
      {text(48, bot + 28, "flat plate 1.00000", "label", 12, "mono")}'''


def coupling_plot() -> str:
    rows = half_shifts()
    x0, y0, plot_w, plot_h = 28.0, 178.0, 228.0, 112.0
    y_max = 14.0
    log_min, log_max = -4.0, 2.35

    def px(alpha: float) -> float:
        return x0 + (log10(alpha) - log_min) / (log_max - log_min) * plot_w

    def py(shift: float) -> float:
        return y0 + plot_h - (shift / y_max) * plot_h

    pts = [(px(alpha), py(shift)) for alpha, shift in rows]
    floor, crit = 0.0007450520540906048, 0.04429227676355003
    band_l, band_r = px(floor), px(crit)
    five = py(5.0)
    axis = y0 + plot_h
    left_a, right_a = px(28.861), px(66.558)
    block(x0, y0, x0 + plot_w, axis, "coupling plot")
    return f'''<path class="sandline" d="M {x0:.1f} {five:.1f} H {x0 + plot_w:.1f}"/>
      <rect class="band" x="{band_l:.1f}" y="{axis - 4:.1f}" width="{max(band_r - band_l, 2):.1f}" height="4"/>
      {text(x0, y0 - 8, "5%", "label", 12, "mono", fill=SAND)}
      <path class="tick" d="M {left_a:.1f} {axis - 12:.1f} H {right_a:.1f}"/>
      {text((left_a + right_a) / 2, axis + 18, "anchors", "label", 12, "mono", anchor="middle")}
      <path class="curve" d="{poly(pts)}"/>
      <path id="shift" d="{poly(pts)}" fill="none" stroke="none"/>
      <circle class="halo mover" r="6">
        <animateMotion dur="8s" repeatCount="indefinite">
          <mpath href="#shift" xlink:href="#shift"/>
        </animateMotion>
      </circle>
      <circle class="bead mover" r="2.8">
        <animateMotion dur="8s" repeatCount="indefinite">
          <mpath href="#shift" xlink:href="#shift"/>
        </animateMotion>
      </circle>'''


def log10(value: float) -> float:
    import math

    return math.log10(value)


def matrix_bar() -> str:
    width = 240.0
    done = width * (588 / 605)
    return f'''<rect class="bar" x="18" y="176" width="{done:.1f}" height="14" rx="2"/>
      <rect class="rest" x="{18 + done:.1f}" y="176" width="{width - done:.1f}" height="14" rx="2"/>
      <path class="ridge mover" d="M18 183 H{18 + done:.1f}">
        <animate attributeName="d" dur="5s" repeatCount="indefinite"
          values="M18 183 H40;M18 183 H{18 + done:.1f};M18 183 H40"/>
      </path>
      {text(18, 210, "converge", "label", 12, "mono")}
      {text(258, 210, "not converged", "label", 12, "mono", anchor="end", fill=SAND)}'''


def card(i: int, index: str, title: str, stat: str, sub: str, diagram: str, notes: list[tuple[str, str]]) -> str:
    x = 20 + i * 294
    head = "\n      ".join(
        [
            text(18, 36, index, "index", 12, "mono"),
            text(18, 72, title, "title", 22, "serif"),
            text(18, 114, stat, "stat", 28, "serif"),
            text(18, 140, sub, "note", 12, "mono"),
        ]
    )
    body = "\n      ".join(
        text(18, 330 + 28 * k, line, kind, 16 if kind == "sandnote" else 12, "serif" if kind == "sandnote" else "mono", fill=SAND if kind == "sandnote" else None)
        for k, (kind, line) in enumerate(notes)
    )
    block(266, 24, 290, 430, "card edge")
    assert_clear(title)
    return f'''<g transform="translate({x} 56)">
      <rect width="278" height="448" rx="18" fill="{PANEL}" stroke="{LINE}"/>
      {head}
      {diagram}
      {body}
    </g>'''


def pieces() -> str:
    reset_layout()
    width, height = 1200, 528
    cards = "\n    ".join(
        [
            card(
                0,
                "01",
                "S8R audit",
                "-51.75%",
                "locked shell against the beam",
                deflection_bars(),
                [
                    ("note", "9 of 11 outside 5%"),
                    ("note", "X-strut +9.83% and +12.74%"),
                    ("sandnote", "both panels fail 5%"),
                ],
            ),
            card(
                1,
                "02",
                "Recorded bay",
                "0.38984",
                "cross Et/(E T), rise 0.60 m",
                bay_drawing(),
                [
                    ("note", "smooth shell 0.40763"),
                    ("sandnote", "H1 stays open"),
                ],
            ),
            card(
                2,
                "03",
                "Coupling",
                "29 to 67",
                "anchor alpha, on the plateau",
                coupling_plot(),
                [
                    ("note", "12.878585% at alpha 0.01"),
                    ("note", "alpha_crit 0.04429227676355003"),
                    ("sandnote", "above it the shift falls"),
                ],
            ),
            card(
                3,
                "04",
                "Wall-frame",
                "588 of 605",
                "analyses converge",
                matrix_bar(),
                [
                    ("note", "X-strut +2.05% to +5.68%"),
                    ("note", "w-lock -8.00% to -27.04%"),
                    ("note", "R^2 0.715"),
                    ("note", "RMSE 11.42 percentage points"),
                ],
            ),
        ]
    )
    play = (
        '<circle class="mover" r="3.2" cy="48" fill="#9fd8dc">'
        '<animate attributeName="cx" dur="16s" repeatCount="indefinite" '
        'values="159;159;453;453;747;747;1041;1041;159" '
        'keyTimes="0;0.20;0.26;0.45;0.51;0.70;0.76;0.95;1"/>'
        "</circle>"
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {width} {height}" role="img">
  <title>Four pieces. S8R audit -51.75%. Recorded bay 0.38984. Coupling on the plateau. 588 of 605 analyses converge.</title>
  <desc>The w-lock rise is -51.75%, and 9 of 11 rung-4 rows are outside 5%. The X-strut panels are +9.83% and +12.74%. Free S8R, the beam and w-locked S8R deflect 0.02018 mm, 0.01743 mm and 0.00841 mm. The cross Et/(E T) is 0.38984 against the smooth shell at 0.40763, and H1 stays open. The largest 50% shift is 12.878585% at alpha 0.01. alpha_crit is 0.04429227676355003. The anchors are 66.558, 57.722 and 28.861. On the four long plans the X-strut median is +2.05% to +5.68% and the w-lock median is -8.00% to -27.04%. The ductility-adjusted fit rounds to R^2 0.715 and RMSE 11.42 percentage points.</desc>
  <defs>{frame(width, height)}</defs>
  <style>{style()}</style>
  {chrome(width, height)}
    <circle class="live" cx="36" cy="36" r="3.2"/>
    <text class="eye" x="48" y="40">FOUR PIECES</text>
    {play}
    {cards}
  </g>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="22" fill="none" stroke="{LINE}"/>
</svg>
'''


def limits() -> str:
    reset_layout()
    width, height = 1200, 392
    lines = [
        "H1 stays open.",
        "The +/-1.5% reversal did not finish.",
        "+/-2.0% was not run.",
        "The factor nu is not applied.",
        "No carbon search in this repository.",
        "An elongated plan or a stiff perimeter bay",
        "can enter the band.",
        "This moment frame, at alpha 29 to 67, does not.",
    ]
    left = "\n      ".join(
        text(56, 118 + 32 * i, line, "sandnote", 16, "serif") for i, line in enumerate(lines)
    )
    checks = [
        ("01", "check_suite.py", "ten printed-record checks"),
        ("02", "check_nonlinear_frame.py", "reads the frame results"),
        ("03", "check_nltha_engine.py", "does not rerun the 605"),
        ("04", "diaphragm_audit.py", "reads the printed files"),
    ]
    right = "\n      ".join(
        text(812, 118 + 58 * i, f"{index}  {name}", "note", 12, "mono")
        + text(812, 140 + 58 * i, job, "label", 12, "mono")
        for i, (index, name, job) in enumerate(checks)
    )
    assert_clear("limits")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">
  <title>Limits and checks. H1 stays open. The +/-1.5% reversal did not finish. The factor nu is not applied. At alpha 29 to 67 this frame does not enter the band.</title>
  <desc>H1 stays open. The +/-1.5% reversal did not finish, and +/-2.0% was not run. The factor nu is not applied. No carbon search is in this repository. At alpha 29 to 67, this frame does not enter the band. The checks read the printed files and do not rerun the 605 analyses.</desc>
  <defs>{frame(width, height)}</defs>
  <style>{style()}</style>
  {chrome(width, height)}
    <circle class="live" cx="36" cy="36" r="3.2"/>
    <text class="eye" x="48" y="40">LIMITS</text>
    <text class="eye" x="792" y="64">CHECKS</text>
    <rect x="28" y="84" width="720" height="280" rx="18" fill="{PANEL}" stroke="{LINE}"/>
    <rect x="772" y="84" width="400" height="280" rx="18" fill="{PANEL}" stroke="{LINE}"/>
    <path class="sandline" d="M40 104 V348"/>
    <path class="sandmove mover" d="M40 104 V348"/>
    {left}
    {right}
    <circle class="mover" r="3.2" cx="792" fill="#9fd8dc">
      <animate attributeName="cy" dur="12s" repeatCount="indefinite"
        values="114;114;172;172;230;230;288;288;114"
        keyTimes="0;0.18;0.26;0.44;0.52;0.70;0.78;0.94;1"/>
    </circle>
  </g>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="22" fill="none" stroke="{LINE}"/>
</svg>
'''


def reject(name: str, svg: str) -> None:
    if "\u2014" in svg:
        raise SystemExit(f"{name} contains an em dash")
    lowered = svg.lower()
    for word in HYPE:
        if word in lowered:
            raise SystemExit(f"{name} contains {word}")
    try:
        ET.fromstring(svg)
    except ET.ParseError as exc:
        raise SystemExit(f"{name} is not XML: {exc}") from exc


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    boards = {
        "hero.svg": hero(),
        "pieces.svg": pieces(),
        "limits.svg": limits(),
    }
    joined = "\n".join(boards.values())
    missing = [item for item in LOCKED if item not in joined]
    if missing:
        raise SystemExit("missing locked strings: " + ", ".join(missing))
    if "\u2014" in joined:
        raise SystemExit("em dash in the boards")
    for name, svg in boards.items():
        reject(name, svg)
        (ASSETS / name).write_text(svg, encoding="utf-8", newline="\n")
    print("wrote", ", ".join(boards))


if __name__ == "__main__":
    main()
