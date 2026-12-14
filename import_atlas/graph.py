"""Turn scanned files into a graph with the numbers that make it useful."""

from __future__ import annotations

import posixpath
from collections import Counter, deque

DEFAULT_MAX_NODES = 1500
VENDOR_PARTS = {"vendor", "_vendor", "vendored", "third_party", "thirdparty", "extern", "external"}
# "nothing imports it" only means something when imports name a file. In C/C++ a .c
# file is compiled, not included; in Java classes of one package need no import; in
# Go an import names a package, not every file in it.
DEAD_LANGS = {"Python", "JavaScript", "TypeScript", "Rust"}

# names that usually start a program, so "nothing imports it" is expected
ENTRY_NAMES = {
    "main.py", "__main__.py", "cli.py", "__init__.py", "setup.py", "conftest.py", "manage.py",
    "wsgi.py", "asgi.py", "app.py", "server.py", "run.py", "index.js", "index.ts",
    "index.tsx", "index.jsx", "main.go", "main.rs", "lib.rs", "build.rs",
    "extension.js", "extension.ts",
}
ENTRY_STEMS = {"main", "app", "cli", "server", "index", "run", "manage", "wsgi", "asgi",
               "setup", "conftest", "__main__", "program", "start", "bootstrap", "worker",
               "extension", "activate"}
ENTRY_DIRS = {"bin", "cmd", "scripts", "tools", "examples", "example", "demo", "benchmarks"}


def _is_vendored(path: str) -> bool:
    return any(part.lower() in VENDOR_PARTS for part in path.split("/")[:-1])


def _group_depth(paths):
    """Pick the folder depth that splits the repo into meaningful groups."""
    depth = 0
    while depth < 2:
        counts = Counter(
            (p.split("/")[depth] if len(p.split("/")) > depth + 1 else "(root)") for p in paths
        )
        counts.pop("(root)", None)
        if counts and counts.most_common(1)[0][1] >= 0.8 * len(paths):
            depth += 1
        else:
            break
    return depth


def pagerank(n, out_adj, iters=40, damping=0.85):
    if n == 0:
        return []
    rank = [1.0 / n] * n
    for _ in range(iters):
        new = [(1 - damping) / n] * n
        dangling = sum(rank[i] for i in range(n) if not out_adj[i])
        for i in range(n):
            if out_adj[i]:
                share = damping * rank[i] / len(out_adj[i])
                for j in out_adj[i]:
                    new[j] += share
        extra = damping * dangling / n
        rank = [x + extra for x in new]
    top = max(rank)
    return [x / top for x in rank]


def strongly_connected(n, adj):
    """Iterative Tarjan. Returns a list of components (lists of node indexes)."""
    index = [-1] * n
    low = [0] * n
    on_stack = [False] * n
    stack, comps = [], []
    counter = 0
    for start in range(n):
        if index[start] != -1:
            continue
        work = [(start, 0)]
        while work:
            v, i = work.pop()
            if i == 0:
                index[v] = low[v] = counter
                counter += 1
                stack.append(v)
                on_stack[v] = True
            descended = False
            for k in range(i, len(adj[v])):
                w = adj[v][k]
                if index[w] == -1:
                    work.append((v, k + 1))
                    work.append((w, 0))
                    descended = True
                    break
                if on_stack[w]:
                    low[v] = min(low[v], index[w])
            if descended:
                continue
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack[w] = False
                    comp.append(w)
                    if w == v:
                        break
                comps.append(comp)
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
    return comps


def _reach(start, adj):
    seen = {start}
    queue = deque([start])
    while queue:
        v = queue.popleft()
        for w in adj[v]:
            if w not in seen:
                seen.add(w)
                queue.append(w)
    return len(seen) - 1


def _indirect_counts(n, out_adj, in_adj):
    """How many files depend on each file, directly or through other files.

    Walks the condensed graph (one node per cycle group) with bitsets, so a repo
    with thousands of files stays fast.
    """
    comps = strongly_connected(n, out_adj)
    comp_id = [-1] * n
    for ci, comp in enumerate(comps):
        for v in comp:
            comp_id[v] = ci
    k = len(comps)
    parents = [set() for _ in range(k)]
    for u in range(n):
        cu = comp_id[u]
        for v in out_adj[u]:
            cv = comp_id[v]
            if cu != cv:
                parents[cv].add(cu)
    children = [[] for _ in range(k)]
    indeg = [len(p) for p in parents]
    for c in range(k):
        for p in parents[c]:
            children[p].append(c)
    queue = deque(c for c in range(k) if indeg[c] == 0)
    order = []
    while queue:
        c = queue.popleft()
        order.append(c)
        for child in children[c]:
            indeg[child] -= 1
            if indeg[child] == 0:
                queue.append(child)
    reach = [0] * k
    for c in order:
        bits = 0
        for p in parents[c]:
            bits |= reach[p]
        reach[c] = bits | (1 << c)
    sizes = [len(c) for c in comps]
    totals = [0] * k
    for c in range(k):
        bits, total = reach[c], 0
        while bits:
            low = bits & -bits
            total += sizes[low.bit_length() - 1]
            bits ^= low
        totals[c] = total
    return [totals[comp_id[i]] - 1 for i in range(n)]


def _looks_like_entry(path: str) -> bool:
    name = posixpath.basename(path)
    stem = name.split(".")[0].lower()
    if name.lower() in ENTRY_NAMES or stem in ENTRY_STEMS:
        return True
    return any(part.lower() in ENTRY_DIRS for part in path.split("/")[:-1])


def _path_between(src, dst, adj, banned, members):
    """Shortest path src -> dst inside `members`, never using the `banned` edge."""
    prev = {src: None}
    queue = deque([src])
    while queue:
        v = queue.popleft()
        if v == dst:
            break
        for w in adj[v]:
            if w not in members or (v, w) == banned or w in prev:
                continue
            prev[w] = v
            queue.append(w)
    if dst not in prev:
        return None
    path, v = [], dst
    while v is not None:
        path.append(v)
        v = prev[v]
    return list(reversed(path))


def _has_cycle(comp, adj, banned):
    """True when some loop is left in the group after removing the `banned` edge."""
    members = set(comp)
    white, gray, black = 0, 1, 2
    color = {}
    for start in comp:
        if color.get(start, white) != white:
            continue
        color[start] = gray
        stack = [(start, iter(adj[start]))]
        while stack:
            v, edges_from_v = stack[-1]
            descended = False
            for w in edges_from_v:
                if w not in members or (v, w) == banned:
                    continue
                seen = color.get(w, white)
                if seen == gray:
                    return True  # found a loop
                if seen == white:
                    color[w] = gray
                    stack.append((w, iter(adj[w])))
                    descended = True
                    break
            if not descended:
                color[v] = black
                stack.pop()
    return False


def _cycle_breaks(comps, out_adj, in_adj, files, indirect, limit=30):
    """For each cycle group, name the imports worth cutting.

    `whole` is True when one import breaks the whole group. When no single import
    does, we give the cheapest cut for each loop and say so.
    """
    found = []
    for ci, comp in enumerate(comps[:limit]):
        members = set(comp)
        internal = [(u, v) for u in comp for v in out_adj[u] if v in members]
        if len(internal) > 400:
            internal = internal[:400]
        if not internal:
            continue
        weight = lambda e: (indirect[e[0]], len(in_adj[e[0]]), files[e[0]].path, files[e[1]].path)  # noqa: E731

        def loop_for(edge):
            u, v = edge
            back = _path_between(v, u, out_adj, edge, members)
            return [u] + (back if back else [v])

        whole = [e for e in internal if not _has_cycle(comp, out_adj, e)]
        if whole:
            edge = min(whole, key=weight)
            loops = [{"from": edge[0], "to": edge[1], "path": loop_for(edge)}]
            is_whole = True
        else:
            is_whole = False
            loops, seen = [], set()
            for edge in sorted(internal, key=weight):
                back = _path_between(edge[1], edge[0], out_adj, edge, members)
                key = frozenset([edge[0]] + (back or []))
                if key in seen:
                    continue
                seen.add(key)
                loops.append({"from": edge[0], "to": edge[1], "path": [edge[0]] + (back or [edge[1]])})
                if len(loops) >= 3:
                    break
            if not loops:
                edge = min(internal, key=weight)
                loops = [{"from": edge[0], "to": edge[1], "path": [edge[0], edge[1]]}]
        primary = loops[0]
        found.append({
            "c": ci, "whole": is_whole,
            "from": primary["from"], "to": primary["to"], "path": primary["path"],
            "loops": loops,
        })
    return found


def _health(n, cycles, dead, avg_out, top_share):
    score = 100.0
    score -= min(30.0, 8.0 * cycles)
    if n:
        score -= min(25.0, 100.0 * (dead / n) * 1.5)
    score -= min(25.0, max(0.0, avg_out - 6.0) * 3.0)
    score -= min(20.0, top_share * 40.0)
    score = int(round(max(0.0, min(100.0, score))))
    grade = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 70 else "D" if score >= 60 else "F"
    return {"score": score, "grade": grade}


def build_graph(result, max_nodes: int = DEFAULT_MAX_NODES, hotspots=None, diff=None) -> dict:
    files = result.files
    n = len(files)
    index = {f.path: i for i, f in enumerate(files)}

    edge_set = set()
    for i, f in enumerate(files):
        for target in f.imports:
            j = index.get(target)
            if j is not None and j != i:
                edge_set.add((i, j))
    edges = sorted(edge_set)
    out_adj = [[] for _ in range(n)]
    in_adj = [[] for _ in range(n)]
    for s, t in edges:
        out_adj[s].append(t)
        in_adj[t].append(s)

    rank = pagerank(n, out_adj)
    # type-only imports never run, so they cannot cause a circular import
    runtime_adj = [
        [j for j in out_adj[i] if files[j].path not in files[i].type_only] for i in range(n)
    ]
    runtime_in = [[] for _ in range(n)]
    for i in range(n):
        for j in runtime_adj[i]:
            runtime_in[j].append(i)
    comps = [c for c in strongly_connected(n, runtime_adj) if len(c) > 1]
    comps.sort(key=lambda c: (-len(c), min(files[i].path for i in c)))
    cycle_of = [-1] * n
    for ci, comp in enumerate(comps):
        for i in comp:
            cycle_of[i] = ci

    ind = [len(a) for a in in_adj]
    outd = [len(a) for a in out_adj]
    indirect = _indirect_counts(n, out_adj, in_adj)
    sorted_in = sorted(ind)
    p90 = sorted_in[int(0.9 * (n - 1))] if n else 0
    hub_cut = max(4, p90)

    def role(i):
        if ind[i] == 0 and outd[i] == 0:
            return "orphan"
        if ind[i] == 0:
            return "entry"
        if ind[i] >= hub_cut:
            return "hub"
        if outd[i] == 0:
            return "leaf"
        return "module"

    roles = [role(i) for i in range(n)]

    # risk: how much breaks if this file changes
    high_cut = max(8, int(0.05 * n))

    def risk(i):
        if indirect[i] >= high_cut or (cycle_of[i] >= 0 and ind[i] >= 4):
            return 2
        if indirect[i] >= 3 or ind[i] >= 3:
            return 1
        return 0

    risks = [risk(i) for i in range(n)]
    dead = [
        i for i in range(n)
        if ind[i] == 0 and files[i].lang in DEAD_LANGS and not files[i].is_test
        and not _is_vendored(files[i].path) and not _looks_like_entry(files[i].path)
    ]

    # "start here": the files that matter most, plus the entry points that reach the most code
    start = []
    non_test = [i for i in range(n) if not files[i].is_test and not _is_vendored(files[i].path)]
    if not non_test:
        non_test = [i for i in range(n) if not files[i].is_test]
    core = sorted((i for i in non_test if ind[i] > 0), key=lambda i: -rank[i])[:6]
    for i in core:
        why = f"imported by {ind[i]} file{'s' if ind[i] != 1 else ''}"
        if indirect[i] > ind[i]:
            why += f", {indirect[i]} depend on it in total"
        start.append({"i": i, "why": why})
    entries = [i for i in non_test if roles[i] == "entry" and outd[i] >= 2]
    entries.sort(key=lambda i: (-outd[i], files[i].path))
    scored = sorted(((_reach(i, out_adj), i) for i in entries[:150]), key=lambda t: (-t[0], t[1]))
    for reach, i in scored[:3]:
        if all(s["i"] != i for s in start):
            start.append({"i": i, "why": f"entry point, reaches {reach} files"})

    breaks = _cycle_breaks(comps, runtime_adj, runtime_in, files, indirect)

    # choose group depth and groups
    depth = _group_depth([f.path for f in files])

    def group_name(path):
        parts = path.split("/")
        return parts[depth] if len(parts) > depth + 1 else "(root)"

    group_counts = Counter(group_name(f.path) for f in files)
    group_order = [g for g, _ in group_counts.most_common()]
    group_idx = {g: i for i, g in enumerate(group_order)}

    langs = Counter()
    lang_loc = Counter()
    for f in files:
        langs[f.lang] += 1
        lang_loc[f.lang] += f.loc
    lang_order = [l for l, _ in langs.most_common()]
    lang_idx = {l: i for i, l in enumerate(lang_order)}

    externals = Counter()
    stdlib = Counter()
    for f in files:
        externals.update(f.externals)
        stdlib.update(f.stdlib)

    # keep the most connected nodes when the repo is too large to draw
    keep = list(range(n))
    shown_truncated = False
    if n > max_nodes:
        keep.sort(key=lambda i: (-(ind[i] + outd[i]), -files[i].loc, files[i].path))
        keep = sorted(keep[:max_nodes])
        shown_truncated = True
    remap = {old: new for new, old in enumerate(keep)}

    # cycle numbers must match what the viewer shows, even after truncation
    cycle_remap, kept_cycles = {}, []
    for old_ci, comp in enumerate(comps[:30]):
        kept = sorted((remap[i] for i in comp if i in remap),
                      key=lambda x: files[keep[x]].path)
        if len(kept) > 1:
            cycle_remap[old_ci] = len(kept_cycles)
            kept_cycles.append(kept)

    hotspots = hotspots or {}
    hot_max = max(hotspots.values()) if hotspots else 0
    dead_set = set(dead)
    diff = diff or {}
    added = set(diff.get("added", ()))
    changed = set(diff.get("changed", ()))

    nodes = []
    for old in keep:
        f = files[old]
        heat = -1
        if hot_max and f.path in hotspots:
            heat = int(round(1000 * hotspots[f.path] / hot_max))
        ds = "a" if f.path in added else "m" if f.path in changed else ""
        nodes.append({
            "p": f.path,
            "l": lang_idx[f.lang],
            "n": f.loc,
            "g": group_idx[group_name(f.path)],
            "t": 1 if f.is_test else 0,
            "r": roles[old],
            "k": round(rank[old], 4),
            "i": ind[old],
            "o": outd[old],
            "c": cycle_remap.get(cycle_of[old], -1),
            "x": f.externals[:12],
            "y": f.stdlib[:12],
            "d": indirect[old],
            "z": risks[old],
            "h": heat,
            "q": 1 if old in dead_set else 0,
            "v": 1 if _is_vendored(f.path) else 0,
            "ds": ds,
        })
    out_edges = [[remap[s], remap[t]] for s, t in edges if s in remap and t in remap]

    def to_new(lst):
        return [remap[i] for i in lst if i in remap]

    start_out = [s for s in ({"i": remap[x["i"]], "why": x["why"]} for x in start if x["i"] in remap)]
    cycles_out = kept_cycles
    cycle_breaks = []
    for b in breaks:
        new_ci = cycle_remap.get(b["c"])
        if new_ci is None:
            continue
        loops = []
        for loop in b["loops"]:
            path = to_new(loop["path"])
            if len(path) > 1:
                loops.append({"from": path[0], "to": path[1], "path": path})
        if not loops:
            continue
        cycle_breaks.append({
            "c": new_ci, "whole": b["whole"],
            "from": loops[0]["from"], "to": loops[0]["to"],
            "path": loops[0]["path"], "loops": loops,
        })

    dead_out = sorted(
        ({"i": remap[i], "p": files[i].path} for i in dead if i in remap),
        key=lambda d: d["p"],
    )
    risky = sum(1 for i in keep if risks[i] == 2)
    avg_out = (len(edges) / n) if n else 0.0
    top_share = (max(indirect) / n) if n else 0.0
    health = _health(len(keep), min(len(comps), 30), len(dead_out), avg_out, top_share)

    return {
        "name": result.name,
        "nodes": nodes,
        "edges": out_edges,
        "groups": [{"name": g, "count": group_counts[g]} for g in group_order],
        "langs": [{"name": l, "files": langs[l], "loc": lang_loc[l]} for l in lang_order],
        "startHere": start_out,
        "cycles": cycles_out,
        "cycleBreaks": cycle_breaks,
        "dead": dead_out,
        "externals": [[name, count] for name, count in externals.most_common(12)],
        "stdlib": [[name, count] for name, count in stdlib.most_common(12)],
        "hotspots": {"enabled": bool(hot_max), "max": hot_max, "files": len(hotspots)},
        "diff": {
            "base": diff.get("base", ""),
            "head": diff.get("head", ""),
            "added": sorted(added),
            "removed": sorted(diff.get("removed", ())),
            "changed": sorted(changed),
            "edgesAdded": diff.get("edgesAdded", 0),
            "edgesRemoved": diff.get("edgesRemoved", 0),
        } if diff else None,
        "health": health,
        "summary": {
            "files": n,
            "loc": sum(f.loc for f in files),
            "links": len(edges),
            "cycles": len(comps),
            "dead": len(dead_out),
            "risky": risky,
            "shown": len(nodes),
            "truncated": shown_truncated or result.truncated,
        },
    }
