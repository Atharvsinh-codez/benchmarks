"""Render the score vs. code runtime scatter chart from results/engineering_results.json.

Writes SVG files next to this script. Pass --png to also rasterize them with a
local Chromium-based browser (Edge or Chrome). Requires Pillow for text widths.
"""
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile

from PIL import ImageFont

ROOT = Path(__file__).resolve().parent
SERIF = "Georgia, 'Times New Roman', serif"
# agent id: display name, color, label side for 16:9, label side for 1:1
STYLE = {
    "factoryai": ("FactoryAI", "#f97316", "t", "t"),
    "pi.dev": ("Pi.dev", "#9056a8", "r", "r"),
    "antigravity": ("Antigravity", "#22a559", "b", "b"),
    "codex": ("Codex", "#1a1a1a", "r", "r"),
    "capy": ("Capy", "#997329", "l", "l"),
    "opencode": ("OpenCode", "#2f7df6", "l", "l"),
    "grokbuild": ("Grok Build", "#666674", "r", "r"),
    "t3code": ("T3 Code", "#198793", "l", "l"),
    "claudecode": ("Claude Code", "#c8826b", "r", "l"),
}
Y0, Y1, X0, X1 = 85, 100, 800, 2200
# The highlighted quadrant is the upper-left half of each axis.
YS, XS = (Y0 + Y1) / 2, (X0 + X1) / 2

try:
    FONT = ImageFont.truetype("segoeui.ttf", 100)
except OSError:
    FONT = ImageFont.load_default(100)


def text_width(s, size):
    return FONT.getlength(s) * size / 100


def one_decimal(v):
    return str(Decimal(str(v)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def load():
    rows = json.loads((ROOT.parent / "results" / "engineering_results.json").read_text("utf-8"))
    out = []
    for row in sorted(rows, key=lambda r: -r["score"]):
        runtime = 1000 * sum(statistics.median(s["seconds"] for s in task) for task in row["times"])
        out.append((row["agent"], row["score"], runtime))
    return out


def build(points, W, H, k, name, side_idx, per_row):
    f = lambda v: f"{v:.1f}"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'font-family="\'Segoe UI\', Helvetica, Arial, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="{f(56*k)}" y="{f(84*k)}" font-family="{SERIF}" font-size="{f(40*k)}" fill="#222222">'
         'harness v2: Score vs. Code Runtime</text>',
         f'<text x="{f(56*k)}" y="{f(120*k)}" font-size="{f(17.5*k)}" fill="#a3a3a3">harness v2 engineering score '
         "· Summed median runtime of each agent's code on the four timed tasks</text>"]
    ly = 176 * k
    o += [f'<rect x="{f(56*k)}" y="{f(ly-11*k)}" width="{f(30*k)}" height="{f(22*k)}" rx="{f(3*k)}" '
          'fill="#dcf5d8" stroke="#c9ecc4" stroke-width="1"/>',
          f'<text x="{f(100*k)}" y="{f(ly+7*k)}" font-size="{f(20*k)}" fill="#222222">Most attractive quadrant</text>',
          f'<line x1="{f(356*k)}" x2="{f(390*k)}" y1="{f(ly)}" y2="{f(ly)}" stroke="#222222" '
          f'stroke-width="{f(3.4*k)}" stroke-linecap="round" stroke-dasharray="0 {f(8.5*k)}"/>',
          f'<text x="{f(404*k)}" y="{f(ly+7*k)}" font-size="{f(20*k)}" fill="#222222">Pareto line</text>']
    x, y, rows = 64 * k, 224 * k, 1
    for i, (agent, _, _) in enumerate(points):
        label, color = STYLE[agent][:2]
        if i and i % per_row == 0:
            x, y, rows = 64 * k, y + 44 * k, rows + 1
        o.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(7.5*k)}" fill="{color}"/>')
        o.append(f'<text x="{f(x+15*k)}" y="{f(y+7*k)}" font-size="{f(20*k)}" fill="#222222">{label}</text>')
        x += 15 * k + text_width(label, 20 * k) + 34 * k
    L, R, T, B = 112 * k, W - 56 * k, (322 + 44 * (rows - 1)) * k, H - 112 * k
    px = lambda v: L + (v - X0) / (X1 - X0) * (R - L)
    py = lambda v: B - (v - Y0) / (Y1 - Y0) * (B - T)
    o += [f'<rect x="{f(L)}" y="{f(T)}" width="{f(px(XS)-L)}" height="{f(py(YS)-T)}" fill="#e3f8df"/>',
          f'<rect x="{f(px(XS))}" y="{f(py(YS))}" width="{f(R-px(XS))}" height="{f(B-py(YS))}" fill="#f8f8f8"/>',
          f'<line x1="{f(L)}" x2="{f(R)}" y1="{f(B)}" y2="{f(B)}" stroke="#cfcfcf" stroke-width="1.5"/>']
    for v in range(Y0, Y1 + 1, 5):
        o.append(f'<line x1="{f(L-7*k)}" x2="{f(L)}" y1="{f(py(v))}" y2="{f(py(v))}" stroke="#cfcfcf" stroke-width="1.5"/>')
        o.append(f'<text x="{f(L-14*k)}" y="{f(py(v)+6*k)}" font-size="{f(17*k)}" fill="#5c5c5c" text-anchor="end">{v}</text>')
    for v in range(X0, X1 + 1, 200):
        o.append(f'<line x1="{f(px(v))}" x2="{f(px(v))}" y1="{f(B)}" y2="{f(B+7*k)}" stroke="#cfcfcf" stroke-width="1.5"/>')
        o.append(f'<text x="{f(px(v))}" y="{f(B+30*k)}" font-size="{f(17*k)}" fill="#5c5c5c" text-anchor="middle">{v:,}</text>')
    o += [f'<text transform="translate({f(42*k)} {f((T+B)/2)}) rotate(-90)" font-size="{f(19*k)}" fill="#222222" '
          'text-anchor="middle">harness v2 Score</text>',
          f'<text x="{f((L+R)/2)}" y="{f(H-40*k)}" font-size="{f(19*k)}" fill="#222222" text-anchor="middle">'
          'Code Runtime (ms, lower is better)</text>',
          f'<text x="{f(R-16*k)}" y="{f(T+34*k)}" font-family="{SERIF}" font-size="{f(21*k)}" fill="#8a8a8a" '
          'text-anchor="end">harness v2</text>']
    # Pareto frontier: walking from fastest to slowest, keep each new best score.
    front, best = [], -1
    for p in sorted(points, key=lambda p: p[2]):
        if p[1] > best:
            front.append(p)
            best = p[1]
    d = "M" + " L".join(f"{f(px(p[2]))},{f(py(p[1]))}" for p in front)
    o.append(f'<path d="{d}" fill="none" stroke="#222222" stroke-width="{f(3.4*k)}" stroke-linecap="round" '
             f'stroke-dasharray="0 {f(8.5*k)}"/>')
    for agent, score, runtime in points:
        label, color = STYLE[agent][:2]
        side = STYLE[agent][2 + side_idx]
        cx, cy = px(runtime), py(score)
        o.append(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(9.5*k)}" fill="{color}" stroke="#ffffff" stroke-width="{f(1.5*k)}"/>')
        tx, ty, anchor = {"r": (cx + 17 * k, cy + 6.5 * k, "start"), "l": (cx - 17 * k, cy + 6.5 * k, "end"),
                          "t": (cx, cy - 18 * k, "middle"), "b": (cx, cy + 32 * k, "middle")}[side]
        o.append(f'<text x="{f(tx)}" y="{f(ty)}" font-size="{f(19*k)}" fill="#222222" text-anchor="{anchor}">'
                 f'{label} ({one_decimal(score)})</text>')
    o.append("</svg>")
    svg = ROOT / f"{name}.svg"
    svg.write_text("\n".join(o) + "\n", encoding="utf-8", newline="\n")
    return svg


def browser():
    for exe in ("msedge", "chrome", "chromium", "google-chrome"):
        if shutil.which(exe):
            return shutil.which(exe)
    for path in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                 r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(path).exists():
            return path
    sys.exit("--png needs Edge or Chrome")


def rasterize(svg, W, H, scale):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        subprocess.run([browser(), "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",
                        f"--force-device-scale-factor={scale}", f"--window-size={W},{H}",
                        f"--screenshot={svg.with_suffix('.png')}", svg.as_uri()],
                       check=True, timeout=120, capture_output=True)


if __name__ == "__main__":
    points = load()
    for W, H, k, name, side_idx, per_row, scale in ((1920, 1080, 1.25, "scatter_16x9", 0, 9, 2),
                                                    (1080, 1080, 1.0, "scatter_1x1", 1, 5, 4)):
        svg = build(points, W, H, k, name, side_idx, per_row)
        if "--png" in sys.argv:
            rasterize(svg, W, H, scale)
