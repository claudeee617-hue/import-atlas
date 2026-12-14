"""Command line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .config import DEFAULTS, find_config, load_config
from .gitinfo import changed_paths, extract_ref, hotspots as git_hotspots, is_repo, short_ref
from .graph import DEFAULT_MAX_NODES, build_graph
from .render import render_html
from .report import render_badge_svg, render_markdown
from .scan import scan


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="import-atlas",
        description="Turn any codebase into an interactive map of how its files connect.",
    )
    p.add_argument("path", nargs="?", default=".", help="folder to map (default: .)")
    p.add_argument("-o", "--output", default=None,
                   help="HTML file to write (default: import-atlas.html)")
    p.add_argument("--open", action="store_true", help="open the map in your browser")
    p.add_argument("--json", metavar="FILE", help="also write the raw graph as JSON")
    p.add_argument("--exclude", action="append", default=None, metavar="PATTERN",
                   help="glob to skip, e.g. 'migrations' or '*.gen.ts' (repeatable)")
    p.add_argument("--include", action="append", default=None, metavar="PATTERN",
                   help="only map files that match, e.g. 'src/*' (repeatable)")
    p.add_argument("--max-nodes", type=int, default=None, metavar="N",
                   help=f"draw at most N files, most connected first (default: {DEFAULT_MAX_NODES})")
    p.add_argument("--fail-on-cycles", action=argparse.BooleanOptionalAction, default=None,
                   help="exit 1 if circular imports are found (for CI)")
    p.add_argument("--hotspots", action=argparse.BooleanOptionalAction, default=None,
                   help="colour files by how often Git changed them (default: on in a repo)")
    p.add_argument("--since", metavar="DATE",
                   help="only count commits since DATE for hotspots, e.g. '6 months ago'")
    p.add_argument("--diff", metavar="BASE[..HEAD]",
                   help="map HEAD and mark what changed since BASE (a commit, tag or branch)")
    p.add_argument("--report", nargs="?", const="import-atlas-report.md", default=None,
                   metavar="FILE", help="also write a Markdown report")
    p.add_argument("--badge", nargs="?", const="import-atlas-badge.svg", default=None,
                   metavar="FILE", help="also write a README health badge (.svg)")
    p.add_argument("--theme", choices=("auto", "light", "dark"), default=None,
                   help="starting theme of the map (default: auto)")
    p.add_argument("--no-output", action="store_true",
                   help="do not write the HTML file (for CI checks and hooks)")
    p.add_argument("--config", metavar="FILE", help=f"settings file (default: {'.import-atlas.toml'})")
    p.add_argument("-q", "--quiet", action="store_true", help="only print errors")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _settings(args, argv=None):
    """Load .import-atlas.toml and fill every option the user did not set.

    Command line --exclude and --include values are added to the lists from the
    settings file. Every other flag replaces the file value.
    """
    path = find_config(os.path.abspath(args.path), args.config)
    seen = set()
    cfg, warnings = (dict(DEFAULTS), [])
    if path:
        cfg, warnings = load_config(path, seen)
    elif args.config:
        warnings.append(f"config file not found: {args.config}")
    args.exclude = list(dict.fromkeys(list(cfg["exclude"]) + list(args.exclude or [])))
    args.include = list(dict.fromkeys(list(cfg["include"]) + list(args.include or [])))
    if args.max_nodes is None:
        args.max_nodes = cfg["max_nodes"]
    args.output = args.output or cfg["output"]
    if args.report is None:
        args.report = cfg["report"]
    if args.badge is None:
        args.badge = cfg["badge"]
    if args.fail_on_cycles is None:
        args.fail_on_cycles = cfg["fail_on_cycles"] if "fail_on_cycles" in seen else False
    args.theme = args.theme or cfg["theme"]
    if args.hotspots is None and "hotspots" in seen:
        args.hotspots = bool(cfg["hotspots"])  # an explicit file setting wins
    return cfg, warnings, path


def _edge_paths(graph):
    nodes = graph["nodes"]
    return {(nodes[s]["p"], nodes[t]["p"]) for s, t in graph["edges"]}


def _apply_diff(graph, info):
    graph["diff"] = info
    added, changed = set(info["added"]), set(info["changed"])
    for node in graph["nodes"]:
        node["ds"] = "a" if node["p"] in added else "m" if node["p"] in changed else ""


def _build(root, args, hotspots=None, diff=None):
    result = scan(root, excludes=args.exclude, includes=args.include)
    if not result.files:
        return None, None
    return result, build_graph(result, max_nodes=max(1, args.max_nodes),
                               hotspots=hotspots, diff=diff)


def _write(path: str, text: str) -> bool:
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError as exc:
        print(f"error: cannot write {exc.filename}: {exc.strerror}", file=sys.stderr)
        return False
    return True


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if not os.path.isdir(args.path):
        print(f"error: {args.path} is not a folder", file=sys.stderr)
        return 2

    cfg, warnings, config_path = _settings(args, argv)
    if warnings and not args.quiet:
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)

    root = os.path.abspath(args.path)
    in_repo = is_repo(root)
    if args.hotspots is None:
        args.hotspots = in_repo
    if args.diff and not in_repo:
        print("error: --diff needs a Git repository", file=sys.stderr)
        return 2

    hotspots, diff_info, base_notes = None, None, None
    if args.hotspots:
        if not in_repo:
            if not args.quiet:
                print("warning: --hotspots needs a Git repository; skipped", file=sys.stderr)
        else:
            hotspots = git_hotspots(root, since=args.since)
            if not hotspots and not args.quiet:
                print("warning: no Git history found for hotspots", file=sys.stderr)

    if args.diff:
        base, _, head = args.diff.partition("..")
        base, head = base.strip() or "HEAD~1", (head.strip() or "HEAD")
        base_tree = extract_ref(root, base)
        head_tree = extract_ref(root, head)
        try:
            if base_tree is None:
                print(f"error: cannot read '{base}' in this repository", file=sys.stderr)
                return 2
            if head_tree is None:
                print(f"error: cannot read '{head}' in this repository", file=sys.stderr)
                return 2
            _, base_graph = _build(base_tree.path, args, hotspots=hotspots)
            result, graph = _build(head_tree.path, args, hotspots=hotspots)
            if base_graph is None or graph is None:
                print("error: no supported source files in one of the two versions", file=sys.stderr)
                return 2
            result.name = os.path.basename(root) or result.name
            graph["name"] = result.name
            rows = changed_paths(root, base, head) or []
            added = sorted({p for s, p in rows if s == "A"})
            removed = sorted({p for s, p in rows if s == "D"})
            changed = sorted({p for s, p in rows if s not in ("A", "D")})
            base_edges, head_edges = _edge_paths(base_graph), _edge_paths(graph)
            diff_info = {
                "base": short_ref(root, base), "head": short_ref(root, head),
                "added": added, "removed": removed, "changed": changed,
                "edgesAdded": len(head_edges - base_edges),
                "edgesRemoved": len(base_edges - head_edges),
            }
            _apply_diff(graph, diff_info)
            base_notes = base_graph
        finally:
            if base_tree:
                base_tree.close()
            if head_tree:
                head_tree.close()
    else:
        result, graph = _build(root, args, hotspots=hotspots)

    if result is None:
        print("error: no Python, JavaScript/TypeScript, Go, Java, Rust or C/C++ files "
              "found there.", file=sys.stderr)
        return 2
    if not result.files:
        print("error: no supported source files found there.", file=sys.stderr)
        return 2

    graph["config"] = {
        "theme": args.theme,
        "tests": bool(cfg["tests"]),
        "labels": bool(cfg["labels"]),
        "halos": bool(cfg["halos"]),
        "hotspots": bool(hotspots),
        "config": config_path or "",
    }
    if not args.no_output and not _write(args.output, render_html(graph)):
        return 2
    if args.json and not _write(args.json, json.dumps(graph, indent=2)):
        return 2
    if args.report and not _write(args.report, render_markdown(graph)):
        return 2
    if args.badge and not _write(args.badge, render_badge_svg(graph)):
        return 2

    s = graph["summary"]
    h = graph["health"]
    if not args.quiet:
        langs = ", ".join(f"{l['name']} {l['files']}" for l in graph["langs"])
        print(f"{graph['name']}: {_plural(s['files'], 'file')}, {s['loc']:,} lines, "
              f"{_plural(s['links'], 'link')}  ({langs})")
        print(f"Imports health: {h['grade']} ({h['score']}/100)")
        if graph.get("diff"):
            d = graph["diff"]
            print(f"\nDiff {d['base']}..{d['head']}: {len(d['added'])} added, "
                  f"{len(d['changed'])} changed, {len(d['removed'])} removed, "
                  f"+{d['edgesAdded']}/-{d['edgesRemoved']} links")
        if s["truncated"]:
            print(f"  showing the {s['shown']} most connected files (use --max-nodes to change)")
        if graph["startHere"]:
            print("\nStart reading here:")
            for item in graph["startHere"][:5]:
                print(f"  {graph['nodes'][item['i']]['p']}  ({item['why']})")
        if s["cycles"]:
            breaks = {b["c"]: b for b in graph.get("cycleBreaks", [])}
            print(f"\n{_plural(s['cycles'], 'circular import group')}:")
            for ci, cyc in enumerate(graph["cycles"][:5]):
                names = [graph["nodes"][i]["p"] for i in cyc]
                shown = ", ".join(names[:4]) + (f", +{len(names) - 4} more" if len(names) > 4 else "")
                print(f"  {shown}")
                b = breaks.get(ci)
                if b and b.get("whole"):
                    print(f"    cut {graph['nodes'][b['from']]['p']} -> "
                          f"{graph['nodes'][b['to']]['p']} to break the group")
                elif b:
                    print("    no single cut breaks this group; cut one per loop:")
                    for loop in b.get("loops", [])[:3]:
                        print(f"      {graph['nodes'][loop['from']]['p']} -> "
                              f"{graph['nodes'][loop['to']]['p']}")
        if graph["dead"]:
            print(f"\nNothing imports {_plural(len(graph['dead']), 'file')} "
                  f"(dead code or entry points)")
            for item in graph["dead"][:5]:
                print(f"  {item['p']}")
        if graph.get("hotspots", {}).get("enabled"):
            hot = sorted((n for n in graph["nodes"] if n.get("h", -1) > 0),
                         key=lambda n: -n["h"])[:3]
            if hot:
                print("\nMost changed files (Git):")
                for n in hot:
                    print(f"  {n['p']}  (heat {n['h'] // 10}%)")
        print(f"\nWrote {args.output}" if not args.no_output else "\nMap checked (--no-output)")

    if args.open:
        webbrowser.open(Path(args.output).resolve().as_uri())
    if args.fail_on_cycles and s["cycles"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
