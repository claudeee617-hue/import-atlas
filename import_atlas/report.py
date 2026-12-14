"""Markdown report and SVG health badge, both built from the graph payload."""

from __future__ import annotations

import html

GRADE_COLOR = {
    "A": "#2da44e", "B": "#65a30d", "C": "#d4a72c", "D": "#e07b39", "F": "#d1242f",
}
RISK_NAME = ("low", "medium", "high")


def _row(path: str) -> str:
    return f"`{path}`"


def render_markdown(graph: dict) -> str:
    s = graph["summary"]
    h = graph.get("health") or {"score": 0, "grade": "?"}
    lines = [
        f"# Import map: {graph['name']}",
        "",
        f"**Imports health: {h['grade']}** ({h['score']}/100) · "
        f"{s['files']:,} files · {s['loc']:,} lines · {s['links']:,} links · "
        f"{s['cycles']} circular import group(s) · {s.get('dead', 0)} never imported",
        "",
        "Made with [import-atlas](https://github.com/claudeee617-hue/import-atlas).",
        "",
    ]
    if graph.get("diff"):
        d = graph["diff"]
        lines += [
            f"## What changed ({d['base']} → {d['head']})",
            "",
            f"- {len(d['added'])} file(s) added, {len(d['changed'])} changed, {len(d['removed'])} removed",
            f"- {d['edgesAdded']} new import link(s), {d['edgesRemoved']} removed",
            "",
        ]
        for title, key in (("Added", "added"), ("Changed", "changed"), ("Removed", "removed")):
            if d[key]:
                lines.append(f"**{title}:** " + ", ".join(_row(p) for p in d[key][:40]))
                if len(d[key]) > 40:
                    lines.append(f"_(+{len(d[key]) - 40} more)_")
                lines.append("")

    if graph.get("startHere"):
        lines += ["## Start here", ""]
        for item in graph["startHere"]:
            lines.append(f"- {_row(graph['nodes'][item['i']]['p'])} — {item['why']}")
        lines.append("")

    if graph.get("cycles"):
        lines += ["## Circular imports", ""]
        breaks = {b["c"]: b for b in graph.get("cycleBreaks", [])}
        for ci, cycle in enumerate(graph["cycles"]):
            names = ", ".join(_row(graph["nodes"][i]["p"]) for i in cycle[:12])
            more = f" _(+{len(cycle) - 12} more)_" if len(cycle) > 12 else ""
            lines.append(f"{ci + 1}. {names}{more}")
            b = breaks.get(ci)
            if b and b.get("whole"):
                lines.append(f"   - Suggested cut: `{graph['nodes'][b['from']]['p']}` → "
                             f"`{graph['nodes'][b['to']]['p']}` breaks this group.")
            elif b:
                lines.append("   - No single cut breaks this group. Cut one per loop:")
                for loop in b.get("loops", [])[:3]:
                    lines.append(f"     - `{graph['nodes'][loop['from']]['p']}` → "
                                 f"`{graph['nodes'][loop['to']]['p']}`")
        lines.append("")

    if graph.get("dead"):
        lines += [f"## Never imported ({len(graph['dead'])})", "",
                  "Nothing in this folder imports these files. They may be dead code, "
                  "entry points, or loaded at runtime.", ""]
        for item in graph["dead"][:40]:
            lines.append(f"- {_row(item['p'])}")
        if len(graph["dead"]) > 40:
            lines.append(f"- _(+{len(graph['dead']) - 40} more)_")
        lines.append("")

    nodes = graph["nodes"]
    risky = sorted((n for n in nodes if n.get("z") == 2), key=lambda n: -n.get("d", 0))[:10]
    if risky:
        lines += ["## Change with care (high risk)", "",
                  "| File | Direct dependents | All dependents |", "|---|---|---|"]
        for n in risky:
            lines.append(f"| {_row(n['p'])} | {n['i']} | {n.get('d', 0)} |")
        lines.append("")

    if graph.get("hotspots", {}).get("enabled"):
        hot = sorted((n for n in nodes if n.get("h", -1) > 0), key=lambda n: -n["h"])[:10]
        lines += ["## Git hotspots (most changed files)", "",
                  "| File | Heat |", "|---|---|"]
        for n in hot:
            lines.append(f"| {_row(n['p'])} | {n['h'] // 10}% |")
        lines.append("")

    if graph.get("externals") or graph.get("stdlib"):
        lines += ["## Packages", ""]
        if graph.get("externals"):
            lines.append("Third-party: " + ", ".join(f"`{name}` ({c})" for name, c in graph["externals"]))
            lines.append("")
        if graph.get("stdlib"):
            lines.append("Standard library: " + ", ".join(f"`{name}` ({c})" for name, c in graph["stdlib"]))
            lines.append("")

    lines += ["## Folders", "", "| Folder | Files |", "|---|---|"]
    for g in graph["groups"][:30]:
        lines.append(f"| `{g['name']}` | {g['count']} |")
    lines.append("")
    return "\n".join(lines)


def render_badge_svg(graph: dict, label: str = "imports health") -> str:
    """A small shields-style badge, safe to paste into a README."""
    h = graph.get("health") or {"score": 0, "grade": "?"}
    grade = str(h["grade"])
    color = GRADE_COLOR.get(grade, "#666")
    value = f"{grade} {h['score']}"
    # 6.1px per character is close enough for the system monospace font
    lw = int(len(label) * 6.6) + 12
    vw = int(len(value) * 7.2) + 12
    width = lw + vw
    label_esc = html.escape(label)
    value_esc = html.escape(value)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" '
        f'role="img" aria-label="{label_esc}: {value_esc}">'
        '<title>' + label_esc + ": " + value_esc + '</title>'
        '<linearGradient id="s" x2="0" y2="100%">'
        '<stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
        '<stop offset="1" stop-opacity=".1"/></linearGradient>'
        f'<clipPath id="r"><rect width="{width}" height="20" rx="3" fill="#fff"/></clipPath>'
        '<g clip-path="url(#r)">'
        f'<rect width="{lw}" height="20" fill="#555"/>'
        f'<rect x="{lw}" width="{vw}" height="20" fill="{color}"/>'
        f'<rect width="{width}" height="20" fill="url(#s)"/></g>'
        '<g fill="#fff" text-anchor="middle" '
        'font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">'
        f'<text x="{lw / 2:.1f}" y="15" fill="#010101" fill-opacity=".3">{label_esc}</text>'
        f'<text x="{lw / 2:.1f}" y="14">{label_esc}</text>'
        f'<text x="{lw + vw / 2:.1f}" y="15" fill="#010101" fill-opacity=".3">{value_esc}</text>'
        f'<text x="{lw + vw / 2:.1f}" y="14">{value_esc}</text>'
        '</g></svg>\n'
    )
