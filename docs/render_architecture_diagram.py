"""Draw docs/architecture.svg, the system diagram shown in the README.

Boxes sit in a hand-set grid of three columns so the arrows stay straight.
Edit the NODES table or the layout() function and re-run:
    python docs/render_architecture_diagram.py
The SVG follows the viewer's light/dark setting.
"""

import os
from html import escape

SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'
MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'

TITLE, BODY, MONO_SIZE, HEADER, LABEL = 21, 17, 16, 27, 16
LINE = 25                 # distance between text lines in a box
EXT_GAP = 4               # extra room above and below a row of outside-service chips
LID = 26                  # extra room at the top of a cylinder

COL_W = 335
COL = {1: 45, 2: 420, 3: 795}
W = COL[3] + COL_W + 45
INNER = COL_W - 32        # usable text width in a box

# kind: box | store (cylinder) | external (dashed)
# lines: ("mono", text) for a path, ("api", text) for an endpoint chip,
#        ("ext", [names]) for the outside services a part calls,
#        plain strings for a description.
NODES = {
    "openalex": dict(kind="external", title="OpenAlex", lines=[("mono", "api.openalex.org")]),

    "citations": dict(title="Impact & Reach", lines=[
        "citations, est. impact factor", ("mono", "services/citations/"), ("api", "/api/citations")]),
    "cns": dict(title="Research Topics & CNS", lines=[
        "Head-to-Head, Top Papers", ("mono", "services/cns/"), ("api", "/api/cns")]),
    "catalogue": dict(title="Catalogue", lines=[
        "Portfolio, Weekly Brief, WeChat", ("mono", "services/publications/"),
        ("mono", "services/dashboard/"), ("api", "/api/dashboard"), ("ext", ["OpenAlex", "Crossref"])]),

    "jobs": dict(title="Background jobs", lines=[
        "daily at 06:00 / 06:05 / 06:10", "citations · topics & CNS · promo", "auto-retries failed/partial runs"]),
    "db": dict(kind="store", title="Database", lines=[
        ("mono", "data/innovation.db"), "SQLite (WAL mode), one file", "auto-backed up to data/backups/"]),
    "promotion": dict(title="Promotion & Radar", lines=[
        ("mono", "services/promotion/"), ("api", "/api/promotion"),
        ("ext", ["OpenAlex", "Crossref", "Altmetric", "RSS"]), "daily auto-sync + manual refresh"]),

    "x": dict(title="X Analytics", lines=[
        "from uploaded X exports", ("mono", "services/x_analytics/"), ("api", "/api/x-analytics")]),
    "i18n": dict(title="Chinese translation", lines=[
        ("mono", "services/i18n/"), ("api", "/api/i18n"), ("ext", ["Azure", "DeepL", "MyMemory"]),
        "uses the first one set up"]),
    "aid": dict(title="Editorial Integrity", lines=[
        ("mono", "services/ai_detection/"), ("mono", "services/ethics/"),
        ("api", "/api/ai-detection"), ("api", "/api/ethics"),
        ("ext", ["Crossref", "OpenAlex", "Semantic Scholar"])]),

    "files": dict(title="Files you upload", lines=[
        "publications workbook (.xlsx)", "X Analytics exports (.csv/.xlsx)", "manuscripts: PDF, DOCX, TeX, TXT"]),
    "browser": dict(title="Browser", lines=[
        ("mono", "frontend/"), "plain HTML, CSS, JavaScript", "charts drawn with ECharts"]),
    "models": dict(kind="store", title="AI models", lines=[
        ("mono", "models/"), "two ModernBERT models", "from the ai-models-v2 release"]),
    "cli": dict(title="Command-line tools", lines=[
        ("mono", "scripts/download_papers.py"), "finds open-access PDFs",
        ("mono", "scripts/ai_detection/"), "trains the AI models"]),
}


def chip_width(value):
    return len(value) * MONO_SIZE * 0.61 + 12


def rendered_lines(node):
    """Expand ("ext", names) into as many rows of chips as fit the box."""
    rows = []
    for line in node["lines"]:
        if isinstance(line, tuple) and line[0] == "ext":
            row, used = [], 0.0
            for name in line[1]:
                need = chip_width(name) + (8 if row else 0)
                if row and used + need > INNER:
                    rows.append(("ext", row))
                    row, used = [], 0.0
                    need = chip_width(name)
                row.append(name)
                used += need
            rows.append(("ext", row))
        else:
            rows.append(line)
    return rows


def line_steps(node):
    """Each rendered line with the distance from the line above it."""
    steps, prev_ext = [], False
    for line in rendered_lines(node):
        is_ext = isinstance(line, tuple) and line[0] == "ext"
        steps.append((line, LINE + (EXT_GAP if is_ext or prev_ext else 0)))
        prev_ext = is_ext
    return steps


def height(name):
    n = NODES[name]
    steps = line_steps(n)
    h = 32 + sum(dy for _, dy in steps) + 22 + (EXT_GAP if steps and steps[-1][0][0] == "ext" else 0)
    return h + (LID if n.get("kind") == "store" else 0)


def place(name, col, y, x=None, w=COL_W):
    n = NODES[name]
    n["x"] = COL[col] if x is None else x
    n["y"] = y
    n["w"] = w
    n["h"] = height(name)


def bottom(name):
    return NODES[name]["y"] + NODES[name]["h"]


def cx(name):
    return NODES[name]["x"] + NODES[name]["w"] / 2


def layout():
    """Set every position. Returns the groups, edges and canvas height."""
    server_top = 150
    sub_top = 205
    r1 = sub_top + 36
    for name, col in (("citations", 1), ("cns", 2), ("catalogue", 3)):
        place(name, col, r1)
    sub = dict(x=COL[1] - 14, y=sub_top, w=COL[2] + COL_W + 14 - (COL[1] - 14),
               h=r1 + max(height("citations"), height("cns")) + 14 - sub_top)
    sub_bottom = sub["y"] + sub["h"]
    sub_cx = sub["x"] + sub["w"] / 2

    place("openalex", 1, 20, x=sub_cx - 135, w=270)

    r2 = max(sub_bottom + 62, bottom("catalogue") + 36)
    for name, col in (("jobs", 1), ("db", 2), ("promotion", 3)):
        place(name, col, r2)
    r3 = max(bottom(n) for n in ("jobs", "db", "promotion")) + 36
    for name, col in (("x", 1), ("i18n", 2), ("aid", 3)):
        place(name, col, r3)
    server_bottom = max(bottom(n) for n in ("x", "i18n", "aid")) + 25

    b1 = server_bottom + 82
    for name, col in (("files", 1), ("browser", 2), ("models", 3)):
        place(name, col, b1)
    b2 = max(bottom(n) for n in ("files", "browser", "models")) + 52
    place("cli", 3, b2)
    canvas_h = bottom("cli") + 25

    groups = [
        dict(kind="group", title="FastAPI server", x=20, y=server_top, w=W - 40,
             h=server_bottom - server_top),
        dict(kind="refresh", title="Daily refresh", **sub),
    ]

    band_mid = (server_bottom + b1) / 2 + 6
    edges = [
        # The daily refresh.
        ([(sub_cx, bottom("openalex")), (sub_cx, sub_top)], "loop",
         "2 · fetch", (sub_cx - 14, (bottom("openalex") + server_top) / 2 + 6), "end"),
        ([(cx("jobs"), r2), (cx("jobs"), sub_bottom)], "loop",
         "1 · start", (cx("jobs") + 14, (sub_bottom + r2) / 2 + 6), "start"),
        ([(cx("db"), sub_bottom), (cx("db"), r2)], "loop",
         "3 · save", (cx("db") + 14, (sub_bottom + r2) / 2 + 6), "start"),

        ([(cx("browser"), server_bottom), (cx("browser"), b1)], "both",
         "web page and JSON over HTTP", (cx("browser") + 14, band_mid), "start"),
        ([(cx("aid"), bottom("aid")), (cx("aid"), b1)], "flow",
         "scores text on this PC", (cx("aid") + 14, band_mid), "start"),
        ([(COL[1] + COL_W, b1 + height("files") / 2), (COL[2], b1 + height("files") / 2)],
         "flow", None, None, None),
        ([(cx("cli"), b2), (cx("cli"), bottom("models"))], "dashed",
         "builds", (cx("cli") + 14, (bottom("models") + b2) / 2 + 6), "start"),
    ]
    legend_at = (COL[1] - 15, b2 + 20)
    return groups, edges, legend_at, canvas_h


STYLE = """
  .bg { fill: #ffffff; }
  .group { fill: #eff4ff; stroke: #c3d3f7; }
  .group-title { fill: #10204a; }
  .refresh { fill: #fff5f7; stroke: #e11d48; }
  .node { fill: #ffffff; stroke: #1e4fd8; }
  .node-ext { fill: #f7f9fe; stroke: #1e4fd8; stroke-dasharray: 7 5; }
  .title { fill: #111827; }
  .body { fill: #4b5563; }
  .chip { fill: #eef0f5; }
  .mono { fill: #374151; }
  .api-chip { fill: #dbe6ff; }
  .api { fill: #1a3fae; }
  .ext-chip { fill: none; stroke: #6b7280; stroke-dasharray: 4 3; }
  .ext { fill: #374151; }
  .flow { stroke: #5b6478; }
  .flow-head { fill: #5b6478; }
  .flow-label { fill: #5b6478; }
  .loop { stroke: #e11d48; }
  .loop-head { fill: #e11d48; }
  .loop-label { fill: #e11d48; }
  @media (prefers-color-scheme: dark) {
    .bg { fill: #141925; }
    .group { fill: #1c2333; stroke: #34415f; }
    .group-title { fill: #dfe8ff; }
    .refresh { fill: #261a26; stroke: #ff4d6d; }
    .node { fill: #232b3e; stroke: #6f95f5; }
    .node-ext { fill: #1b2130; stroke: #6f95f5; }
    .title { fill: #f3f4f6; }
    .body { fill: #b4bccd; }
    .chip { fill: #343b52; }
    .mono { fill: #d5dae6; }
    .api-chip { fill: #2f4180; }
    .api { fill: #dbe5ff; }
    .ext-chip { stroke: #9aa3bd; }
    .ext { fill: #d5dae6; }
    .flow { stroke: #9aa3bd; }
    .flow-head { fill: #9aa3bd; }
    .flow-label { fill: #b4bccd; }
    .loop { stroke: #ff4d6d; }
    .loop-head { fill: #ff4d6d; }
    .loop-label { fill: #ff6b85; }
  }
"""


def text(x, y, value, cls, size, family=SANS, weight="normal", anchor="start"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" font-family=\'{family}\' '
            f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>')


def chip(x, y, value, chip_cls, text_cls, weight):
    width = chip_width(value)
    return (f'<rect x="{x:.1f}" y="{y - MONO_SIZE + 2:.1f}" width="{width:.1f}" '
            f'height="{MONO_SIZE + 7}" rx="4" class="{chip_cls}" stroke-width="1.5"/>'
            + text(x + 6, y, value, text_cls, MONO_SIZE, MONO, weight))


def node(name):
    n = NODES[name]
    x, y, w, h = n["x"], n["y"], n["w"], n["h"]
    kind = n.get("kind", "box")
    out = []
    pad_top = 0
    if kind == "store":
        rx, ry = w / 2, 13
        out.append(f'<path class="node" stroke-width="2" d="M{x},{y + ry} '
                   f'a{rx},{ry} 0 0 0 {w},0 v{h - 2 * ry} a{rx},{ry} 0 0 1 {-w},0 z"/>')
        out.append(f'<path class="node" stroke-width="2" d="M{x},{y + ry} '
                   f'a{rx},{ry} 0 0 1 {w},0 a{rx},{ry} 0 0 1 {-w},0 z"/>')
        pad_top = LID
    else:
        cls = "node-ext" if kind == "external" else "node"
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" '
                   f'class="{cls}" stroke-width="2"/>')
    tx = x + 18
    ty = y + pad_top + 32
    out.append(text(tx, ty, n["title"], "title", TITLE, weight="bold"))
    for line, dy in line_steps(n):
        ty += dy
        if isinstance(line, tuple) and line[0] == "mono":
            out.append(chip(tx, ty, line[1], "chip", "mono", "normal"))
        elif isinstance(line, tuple) and line[0] == "api":
            out.append(chip(tx, ty, line[1], "api-chip", "api", "bold"))
        elif isinstance(line, tuple) and line[0] == "ext":
            cx_ = tx
            for value in line[1]:
                out.append(chip(cx_, ty, value, "ext-chip", "ext", "normal"))
                cx_ += chip_width(value) + 8
        else:
            out.append(text(tx, ty, line, "body", BODY))
    return "\n".join(out)


def edge(points, style, label, label_pos, anchor):
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points)
    loop = style == "loop"
    stroke_cls = "loop" if loop else "flow"
    head = "url(#head-loop)" if loop else "url(#head-flow)"
    dash = ' stroke-dasharray="9 6"' if style == "dashed" else ""
    start = f' marker-start="{head}"' if style == "both" else ""
    width = 3 if loop else 2
    out = [f'<path d="{path}" class="{stroke_cls}" stroke-width="{width}" fill="none"'
           f'{dash}{start} marker-end="{head}"/>']
    if label:
        cls = "loop-label" if loop else "flow-label"
        weight = "bold" if loop else "normal"
        out.append(text(label_pos[0], label_pos[1], label, cls, LABEL, weight=weight, anchor=anchor))
    return "\n".join(out)


def legend(x, y):
    items = [
        ("flow", "Requests and data"),
        ("loop", "Daily refresh, in order 1 to 3"),
        ("dashed", "Builds"),
    ]
    out = [text(x, y, "Legend", "group-title", 18, weight="bold")]
    for i, (style, label) in enumerate(items):
        ly = y + 32 + i * 30
        out.append(edge([(x, ly - 5), (x + 46, ly - 5)], style, None, None, None))
        out.append(text(x + 58, ly, label, "body", 15))
    ly = y + 32 + 3 * 30
    out.append(f'<rect x="{x}" y="{ly - 16}" width="46" height="20" rx="4" '
               f'class="node-ext" stroke-width="2"/>')
    out.append(text(x + 58, ly, "Outside service", "body", 15))
    return "\n".join(out)


def build() -> str:
    groups, edges, legend_at, canvas_h = layout()
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {canvas_h}" width="{W}" '
        f'height="{canvas_h}" role="img" aria-label="The Innovation Dashboard architecture">',
        f"<style>{STYLE}</style>",
        "<defs>",
        '<marker id="head-flow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="flow-head"/></marker>',
        '<marker id="head-loop" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" '
        'markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="loop-head"/></marker>',
        "</defs>",
        f'<rect width="{W}" height="{canvas_h}" rx="16" class="bg"/>',
    ]
    for g in groups:
        if g["kind"] == "group":
            parts.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" rx="14" '
                         f'class="group" stroke-width="2"/>')
            parts.append(text(g["x"] + g["w"] / 2, g["y"] + 40, g["title"], "group-title", HEADER,
                              weight="bold", anchor="middle"))
        else:
            parts.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" rx="12" '
                         f'class="refresh" stroke-width="2" stroke-dasharray="8 6"/>')
            parts.append(text(g["x"] + 14, g["y"] + 25, g["title"], "loop-label", 16, weight="bold"))
    for e in edges:
        parts.append(edge(*e))
    for name in NODES:
        parts.append(node(name))
    parts.append(legend(*legend_at))
    parts.append("</svg>")
    return "\n".join(parts)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "architecture.svg")
    with open(out, "w", encoding="utf-8") as handle:
        handle.write(build())
    print(f"wrote {out}")
