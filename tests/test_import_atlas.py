import json
import os
import re
import tempfile
import unittest

from import_atlas.cli import main
from import_atlas.graph import build_graph, pagerank, strongly_connected
from import_atlas.render import render_html
from import_atlas.scan import PyResolver, is_test_path, js_resolve, js_specs, scan


def cycle_count(files):
    return build_graph(scan(make_repo(files)))["summary"]["cycles"]


def make_repo(files):
    root = tempfile.mkdtemp()
    for name, content in files.items():
        path = os.path.join(root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
    return root


def links(root):
    result = scan(root)
    return {f.path: set(f.imports) for f in result.files}, result


class PythonTests(unittest.TestCase):
    def test_absolute_relative_and_package_imports(self):
        root = make_repo({
            "app/__init__.py": "",
            "app/main.py": "from app import util\nfrom .models import User\nimport app.db.conn\n",
            "app/util.py": "",
            "app/models.py": "from . import util\n",
            "app/db/__init__.py": "",
            "app/db/conn.py": "",
        })
        got, _ = links(root)
        self.assertEqual(got["app/main.py"], {"app/util.py", "app/models.py", "app/db/conn.py"})
        self.assertEqual(got["app/models.py"], {"app/util.py"})

    def test_from_package_import_modules_does_not_link_init(self):
        root = make_repo({
            "pkg/__init__.py": "",
            "pkg/a.py": "from . import b, c\n",
            "pkg/b.py": "", "pkg/c.py": "",
        })
        got, _ = links(root)
        self.assertEqual(got["pkg/a.py"], {"pkg/b.py", "pkg/c.py"})

    def test_from_package_import_name_links_init(self):
        root = make_repo({
            "pkg/__init__.py": "VALUE = 1\n",
            "pkg/a.py": "from . import VALUE\n",
        })
        got, _ = links(root)
        self.assertEqual(got["pkg/a.py"], {"pkg/__init__.py"})

    def test_src_layout(self):
        root = make_repo({
            "src/mylib/__init__.py": "",
            "src/mylib/core.py": "",
            "tests/test_core.py": "from mylib import core\n",
        })
        got, _ = links(root)
        self.assertEqual(got["tests/test_core.py"], {"src/mylib/core.py"})

    def test_stdlib_names_do_not_match_local_files(self):
        root = make_repo({"pkg/logging.py": "", "pkg/a.py": "import logging\nimport requests\n"})
        got, result = links(root)
        self.assertEqual(got["pkg/a.py"], set())
        a = next(f for f in result.files if f.path == "pkg/a.py")
        self.assertEqual(a.externals, ["requests"])

    def test_syntax_error_falls_back_to_regex(self):
        root = make_repo({"a.py": "def broken(:\nfrom b import x\n", "b.py": ""})
        got, _ = links(root)
        self.assertEqual(got["a.py"], {"b.py"})

    def test_ambiguous_suffix_is_not_guessed(self):
        r = PyResolver({"x/util.py", "y/util.py", "main.py"})
        found, _ = r.absolute("util", ())
        self.assertEqual(found, [])


class JavaScriptTests(unittest.TestCase):
    def test_specifier_extraction(self):
        text = (
            "import a from './a';\nimport {\n  b,\n} from \"./b\";\nexport * from './c';\n"
            "const d = require('./d');\nconst e = await import('./e');\nimport './side';\n"
            "const msg = 'import x from nowhere';\n"
        )
        self.assertEqual(js_specs(text), ["./a", "./b", "./c", "./d", "./e", "./side"])

    def test_resolution(self):
        paths = {"src/a.ts", "src/b/index.tsx", "src/c.ts", "src/util/x.js"}
        self.assertEqual(js_resolve("./b", "src/a.ts", paths)[0], "src/b/index.tsx")
        self.assertEqual(js_resolve("./c.js", "src/a.ts", paths)[0], "src/c.ts")
        self.assertEqual(js_resolve("../src/util/x", "src/a.ts", paths)[0], "src/util/x.js")
        self.assertEqual(js_resolve("@/util/x", "src/a.ts", paths)[0], "src/util/x.js")
        self.assertEqual(js_resolve("react", "src/a.ts", paths), (None, "react"))
        self.assertEqual(js_resolve("@scope/pkg/deep", "src/a.ts", paths), (None, "@scope/pkg"))
        self.assertEqual(js_resolve("fs", "src/a.ts", paths), (None, None))
        self.assertEqual(js_resolve("./missing", "src/a.ts", paths), (None, None))

    def test_scan_js_repo(self):
        root = make_repo({
            "index.js": "const a = require('./lib/a');\nconst x = require('express');\n",
            "lib/a.js": "import b from './b';\n",
            "lib/b.js": "",
        })
        got, result = links(root)
        self.assertEqual(got["index.js"], {"lib/a.js"})
        self.assertEqual(got["lib/a.js"], {"lib/b.js"})
        self.assertEqual(next(f for f in result.files if f.path == "index.js").externals, ["express"])


class GoTests(unittest.TestCase):
    def test_module_imports(self):
        root = make_repo({
            "go.mod": "module example.com/app\n\ngo 1.22\n",
            "main.go": 'package main\n\nimport (\n\tfmt\n\t"example.com/app/store"\n\t"github.com/x/y/z"\n)\n',
            "store/store.go": "package store\n",
            "store/other.go": "package store\n",
        })
        got, result = links(root)
        self.assertEqual(got["main.go"], {"store/store.go"})
        self.assertEqual(next(f for f in result.files if f.path == "main.go").externals,
                         ["github.com/x/y"])


class GraphTests(unittest.TestCase):
    def test_cycles_and_roles(self):
        root = make_repo({
            "a.py": "import b\n", "b.py": "import c\n", "c.py": "import a\nimport leaf\n",
            "leaf.py": "", "lonely.py": "", "main.py": "import a\n",
        })
        graph = build_graph(scan(root))
        by_path = {n["p"]: n for n in graph["nodes"]}
        self.assertEqual(graph["summary"]["cycles"], 1)
        self.assertEqual(sorted(graph["nodes"][i]["p"] for i in graph["cycles"][0]),
                         ["a.py", "b.py", "c.py"])
        self.assertEqual(by_path["lonely.py"]["r"], "orphan")
        self.assertEqual(by_path["main.py"]["r"], "entry")
        self.assertEqual(by_path["leaf.py"]["r"], "leaf")
        self.assertGreaterEqual(by_path["a.py"]["c"], 0)
        self.assertEqual(by_path["leaf.py"]["c"], -1)

    def test_tarjan_deep_chain_does_not_recurse(self):
        n = 5000
        adj = [[i + 1] if i + 1 < n else [0] for i in range(n)]
        comps = strongly_connected(n, adj)
        self.assertEqual(len(comps), 1)
        self.assertEqual(len(comps[0]), n)

    def test_pagerank_prefers_imported_files(self):
        rank = pagerank(3, [[2], [2], []])
        self.assertEqual(max(range(3), key=lambda i: rank[i]), 2)

    def test_vendored_code_is_not_a_starting_point(self):
        root = make_repo({
            "_vendor/lib.py": "", "_vendor/a.py": "import lib\n", "_vendor/b.py": "import lib\n",
            "app/core.py": "", "app/x.py": "from app import core\n",
        })
        graph = build_graph(scan(root))
        starts = [graph["nodes"][s["i"]]["p"] for s in graph["startHere"]]
        self.assertIn("app/core.py", starts)
        self.assertTrue(all(not p.startswith("_vendor") for p in starts))

    def test_max_nodes_keeps_most_connected(self):
        files = {f"m{i}.py": "import hub\n" for i in range(10)}
        files["hub.py"] = ""
        files["alone.py"] = ""
        graph = build_graph(scan(make_repo(files)), max_nodes=5)
        self.assertEqual(len(graph["nodes"]), 5)
        self.assertTrue(graph["summary"]["truncated"])
        self.assertIn("hub.py", [n["p"] for n in graph["nodes"]])
        for s, t in graph["edges"]:
            self.assertLess(max(s, t), 5)

    def test_test_file_detection(self):
        for p in ("tests/a.py", "test_a.py", "a_test.go", "src/a.test.ts", "x/__tests__/a.js"):
            self.assertTrue(is_test_path(p), p)
        for p in ("src/latest.py", "contest/a.py"):
            self.assertFalse(is_test_path(p), p)


class RenderTests(unittest.TestCase):
    def test_html_is_self_contained_and_safe(self):
        # Windows forbids characters such as "<" in filenames. Inject the hostile
        # path into the graph payload instead of trying to create it on disk, so
        # the HTML-escaping regression test remains portable across CI runners.
        root = make_repo({"ok.py": "import os\n"})
        payload = build_graph(scan(root))
        payload["nodes"][0]["p"] = "</script><b>.py"
        html_text = render_html(payload)
        self.assertEqual(html_text.count("</script>"), 1)  # only the real closing tag
        self.assertNotIn("__ATLAS_DATA__", html_text)
        self.assertNotIn("__TITLE__", html_text)
        self.assertNotRegex(html_text, r"(src|href)=[\"']https?://(?!github\.com)")
        match = re.search(r"const D = (\{.*?\});\n\(function", html_text, re.S)
        data = json.loads(match.group(1))
        self.assertIn("</script><b>.py", [n["p"] for n in data["nodes"]])


class CliTests(unittest.TestCase):
    def test_writes_html_and_json(self):
        root = make_repo({"a.py": "import b\n", "b.py": ""})
        out = os.path.join(tempfile.mkdtemp(), "map.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([root, "-o", out, "--json", js, "-q"]), 0)
        with open(out, encoding="utf-8") as fh:
            self.assertIn("<canvas", fh.read())
        with open(js, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["summary"]["links"], 1)

    def test_fail_on_cycles(self):
        root = make_repo({"a.py": "import b\n", "b.py": "import a\n"})
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        self.assertEqual(main([root, "-o", out, "-q"]), 0)
        self.assertEqual(main([root, "-o", out, "-q", "--fail-on-cycles"]), 1)

    def test_exclude(self):
        root = make_repo({"a.py": "", "gen/b.py": "", "c.gen.py": ""})
        result = scan(root, excludes=["gen", "*.gen.py"])
        self.assertEqual([f.path for f in result.files], ["a.py"])

    def test_errors(self):
        self.assertEqual(main(["/definitely/not/here"]), 2)
        self.assertEqual(main([make_repo({"README.md": "hi"}), "-o", os.devnull]), 2)


class TypeOnlyAndCommentTests(unittest.TestCase):
    def test_type_checking_import_is_a_link_but_not_a_cycle(self):
        files = {
            "a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import b\n",
            "b.py": "import a\n",
        }
        found, _ = links(make_repo(files))
        self.assertEqual(found["a.py"], {"b.py"})
        self.assertEqual(cycle_count(files), 0)

    def test_runtime_import_in_else_still_counts(self):
        self.assertEqual(cycle_count({
            "a.py": "import typing\nif typing.TYPE_CHECKING:\n    pass\nelse:\n    import b\n",
            "b.py": "import a\n",
        }), 1)

    def test_import_type_is_not_a_cycle(self):
        self.assertEqual(cycle_count({
            "a.ts": "import type { B } from './b'\n",
            "b.ts": "import { a } from './a'\n",
        }), 0)

    def test_default_import_named_type_is_a_runtime_import(self):
        self.assertEqual(cycle_count({
            "a.ts": "import type from './b'\n",
            "b.ts": "import { a } from './a'\n",
        }), 1)

    def test_commented_out_js_imports_are_ignored(self):
        src = "// import x from './x'\n/* require('./y') */\nconst u = 'http://a'; import z from './z'\n"
        self.assertEqual(js_specs(src), ["./z"])

    def test_unwritable_output_gives_an_error_not_a_traceback(self):
        root = make_repo({"a.py": "x = 1\n"})
        self.assertEqual(main([root, "-o", os.path.join(root, "nope", "map.html")]), 2)


class TsConfigTests(unittest.TestCase):
    def test_paths_and_base_url_with_comments_and_trailing_commas(self):
        root = make_repo({
            "web/tsconfig.json": '{\n // aliases\n "compilerOptions": {"baseUrl": ".", "paths": {"@app/*": ["code/*"], "cfg": ["code/config.ts"],},},\n}\n',
            "web/main.ts": "import a from '@app/a'\nimport c from 'cfg'\nimport b from 'code/b'\nimport r from 'react'\n",
            "web/code/a.ts": "", "web/code/b.ts": "", "web/code/config.ts": "",
        })
        found, result = links(root)
        self.assertEqual(found["web/main.ts"], {"web/code/a.ts", "web/code/b.ts", "web/code/config.ts"})
        main_file = next(f for f in result.files if f.path == "web/main.ts")
        self.assertEqual(main_file.externals, ["react"])

    def test_broken_config_is_ignored(self):
        root = make_repo({"tsconfig.json": "[not json", "a.ts": "import b from './b'\n", "b.ts": ""})
        found, _ = links(root)
        self.assertEqual(found["a.ts"], {"b.ts"})


if __name__ == "__main__":
    unittest.main()


def git(root, *args):
    import subprocess
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)


GIT = __import__("shutil").which("git")


class JavaTests(unittest.TestCase):
    def test_package_and_static_imports(self):
        root = make_repo({
            "src/main/java/com/shop/App.java":
                "package com.shop;\nimport com.shop.model.Item;\nimport com.shop.util.*;\n"
                "import java.util.List;\nimport org.junit.Test;\n"
                "public class App {}\n",
            "src/main/java/com/shop/model/Item.java": "package com.shop.model;\npublic class Item {}\n",
            "src/main/java/com/shop/util/Helper.java": "package com.shop.util;\npublic class Helper {}\n",
        })
        got, result = links(root)
        app = "src/main/java/com/shop/App.java"
        self.assertEqual(got[app], {"src/main/java/com/shop/model/Item.java"})
        info = next(f for f in result.files if f.path == app)
        self.assertEqual(info.externals, ["org.junit"])
        self.assertIn("java", info.stdlib)

    def test_nested_class_import_resolves_to_outer_file(self):
        root = make_repo({
            "a/Outer.java": "package a;\npublic class Outer {}\n",
            "a/Use.java": "package a;\nimport a.Outer.Inner;\n",
        })
        got, _ = links(root)
        self.assertEqual(got["a/Use.java"], {"a/Outer.java"})


class RustTests(unittest.TestCase):
    def test_mod_use_and_externals(self):
        root = make_repo({
            "src/main.rs": "mod cli;\nmod store;\nuse crate::store::db;\nuse std::fmt;\nuse serde::Serialize;\n",
            "src/cli.rs": "use super::store;\nuse crate::store::db::Conn;\n",
            "src/store/mod.rs": "pub mod db;\n",
            "src/store/db.rs": "use std::collections::HashMap;\n",
        })
        got, result = links(root)
        self.assertEqual(got["src/main.rs"], {"src/cli.rs", "src/store/mod.rs", "src/store/db.rs"})
        self.assertEqual(got["src/cli.rs"], {"src/store/mod.rs", "src/store/db.rs"})
        main = next(f for f in result.files if f.path == "src/main.rs")
        self.assertEqual(main.externals, ["serde"])
        self.assertIn("std::fmt", main.stdlib)

    def test_glob_use_links_module(self):
        root = make_repo({"src/lib.rs": "pub mod a;\nuse crate::a::*;\n", "src/a.rs": ""})
        got, _ = links(root)
        self.assertEqual(got["src/lib.rs"], {"src/a.rs"})


class CTests(unittest.TestCase):
    def test_quoted_and_system_includes(self):
        root = make_repo({
            "src/main.c": '#include "util.h"\n#include <stdio.h>\n#include <zlib.h>\n#include "missing.h"\n',
            "src/util.h": "#pragma once\n",
        })
        got, result = links(root)
        self.assertEqual(got["src/main.c"], {"src/util.h"})
        main = next(f for f in result.files if f.path == "src/main.c")
        self.assertEqual(main.externals, ["zlib"])
        self.assertIn("stdio.h", main.stdlib)

    def test_cpp_header_from_include_root(self):
        root = make_repo({"app.cpp": '#include "core/engine.hpp"\n', "include/core/engine.hpp": ""})
        got, _ = links(root)
        self.assertEqual(got["app.cpp"], {"include/core/engine.hpp"})


class IncludeFlagTests(unittest.TestCase):
    def test_include_limits_the_scan(self):
        root = make_repo({"src/a.py": "", "src/b.py": "", "docs/c.py": "", "app.py": ""})
        result = scan(root, includes=["src/*"])
        self.assertEqual(sorted(f.path for f in result.files), ["src/a.py", "src/b.py"])


class MetricTests(unittest.TestCase):
    def _graph(self, files, **kw):
        return build_graph(scan(make_repo(files)), **kw)

    def test_direct_and_indirect_dependents(self):
        graph = self._graph({
            "core.py": "", "mid.py": "import core\n", "top.py": "import mid\n", "far.py": "import top\n",
        })
        by = {n["p"]: n for n in graph["nodes"]}
        self.assertEqual(by["core.py"]["i"], 1)      # direct
        self.assertEqual(by["core.py"]["d"], 3)      # indirect
        self.assertEqual(by["far.py"]["d"], 0)

    def test_risk_badge_grows_with_dependents(self):
        files = {f"m{i}.py": "import core\n" for i in range(12)}
        files["core.py"] = ""
        graph = self._graph(files)
        by = {n["p"]: n for n in graph["nodes"]}
        self.assertEqual(by["core.py"]["z"], 2)
        self.assertEqual(by["m0.py"]["z"], 0)

    def test_dead_file_detector(self):
        graph = self._graph({
            "used.py": "", "a.py": "import used\n", "leftover.py": "x = 1\n",
            "main.py": "print(1)\n", "tests/test_x.py": "import unused_thing\n",
        })
        dead = [d["p"] for d in graph["dead"]]
        self.assertIn("leftover.py", dead)
        self.assertNotIn("used.py", dead)
        self.assertNotIn("main.py", dead)

    def test_cycle_break_really_breaks_the_cycle(self):
        graph = self._graph({
            "a.py": "import b\n", "b.py": "import c\n", "c.py": "import a\n",
        })
        self.assertEqual(graph["summary"]["cycles"], 1)
        brk = graph["cycleBreaks"][0]
        nodes = graph["nodes"]
        src, dst = nodes[brk["from"]]["p"], nodes[brk["to"]]["p"]
        self.assertEqual(brk["path"][0], brk["from"])
        # cutting exactly that import leaves no cycle
        files = {"a.py": "import b\n", "b.py": "import c\n", "c.py": "import a\n"}
        files[src] = files[src].replace(f"import {dst[:-3]}", "")
        self.assertEqual(cycle_count(files), 0)

    def test_health_grade_falls_with_cycles(self):
        clean = self._graph({f"f{i}.py": "" for i in range(4)})
        messy = self._graph({"a.py": "import b\n", "b.py": "import a\n", "x.py": "", "y.py": ""})
        self.assertGreater(clean["health"]["score"], messy["health"]["score"])
        self.assertIn(clean["health"]["grade"], "ABCDF")

    def test_hotspots_are_attached_to_nodes(self):
        graph = self._graph({"a.py": "import b\n", "b.py": ""},
                            hotspots={"a.py": 10, "b.py": 2})
        by = {n["p"]: n for n in graph["nodes"]}
        self.assertEqual(by["a.py"]["h"], 1000)
        self.assertEqual(by["b.py"]["h"], 200)
        self.assertTrue(graph["hotspots"]["enabled"])

    def test_stdlib_is_kept_apart_from_third_party(self):
        graph = self._graph({"a.py": "import os\nimport requests\n"})
        node = graph["nodes"][0]
        self.assertEqual(node["x"], ["requests"])
        self.assertIn("os", node["y"])


class ConfigAndReportTests(unittest.TestCase):
    def test_config_file_changes_the_run(self):
        root = make_repo({"a.py": "import b\n", "b.py": "", "gen/c.py": ""})
        with open(os.path.join(root, ".import-atlas.toml"), "w", encoding="utf-8") as fh:
            fh.write('exclude = ["gen"]\ntheme = "dark"\nmax_nodes = 5\nfail_on_cycles = false\n')
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([root, "-o", out, "--json", js, "-q"]), 0)
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["config"]["theme"], "dark")
        self.assertEqual([n["p"] for n in data["nodes"]], ["a.py", "b.py"])

    def test_bad_config_is_a_warning_not_a_crash(self):
        root = make_repo({"a.py": ""})
        with open(os.path.join(root, ".import-atlas.toml"), "w", encoding="utf-8") as fh:
            fh.write("max_nodes = 'many'\nunknown_key = 1\n")
        self.assertEqual(main([root, "-o", os.path.join(tempfile.mkdtemp(), "m.html"), "-q"]), 0)

    def test_markdown_report_and_badge(self):
        root = make_repo({"a.py": "import b\n", "b.py": "import a\n"})
        out_dir = tempfile.mkdtemp()
        out = os.path.join(out_dir, "m.html")
        rep = os.path.join(out_dir, "r.md")
        badge = os.path.join(out_dir, "b.svg")
        self.assertEqual(main([root, "-o", out, "--report", rep, "--badge", badge, "-q"]), 0)
        with open(rep, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("import-atlas", text)
        self.assertIn("Circular imports", text)
        self.assertIn("Suggested cut: `", text)
        with open(badge, encoding="utf-8") as fh:
            svg = fh.read()
        self.assertIn("<svg", svg)
        self.assertIn("imports health", svg)


@unittest.skipUnless(GIT, "git is not installed")
class GitFeatureTests(unittest.TestCase):
    def setUp(self):
        self.root = make_repo({
            "a.py": "import b\n", "b.py": "", ".gitignore": "*.html\n",
        })
        for args in (("init", "-q"), ("config", "user.email", "t@example.com"),
                     ("config", "user.name", "T"), ("add", "."), ("commit", "-qm", "one")):
            self.assertEqual(git(self.root, *args).returncode, 0, args)

    def test_hotspots_count_commits(self):
        git(self.root, "add", "a.py")
        git(self.root, "commit", "-qm", "touch a")
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([self.root, "-o", out, "--json", js, "-q", "--hotspots"]), 0)
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
        heat = {n["p"]: n["h"] for n in data["nodes"]}
        self.assertEqual(heat["a.py"], 1000)
        self.assertTrue(data["hotspots"]["enabled"])

    def test_diff_marks_added_and_changed_files(self):
        with open(os.path.join(self.root, "c.py"), "w", encoding="utf-8") as fh:
            fh.write("import b\n")
        with open(os.path.join(self.root, "a.py"), "w", encoding="utf-8") as fh:
            fh.write("import b\nimport c\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "two")
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([self.root, "-o", out, "--json", js, "-q", "--diff", "HEAD~1"]), 0)
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertIsNotNone(data["diff"])
        self.assertIn("c.py", data["diff"]["added"])
        self.assertIn("a.py", data["diff"]["changed"])
        # a.py -> c.py and c.py -> b.py are both new
        self.assertEqual(data["diff"]["edgesAdded"], 2)
        by = {n["p"]: n for n in data["nodes"]}
        self.assertEqual(by["c.py"]["ds"], "a")
        self.assertEqual(by["a.py"]["ds"], "m")


class ReviewFixTests(unittest.TestCase):
    def _graph(self, files, **kw):
        return build_graph(scan(make_repo(files)), **kw)

    def test_compiled_languages_are_not_called_dead(self):
        root = make_repo({
            "main.c": '#include "h.h"\n', "a.c": '#include "h.h"\n', "b.c": '#include "h.h"\n',
            "h.h": "#pragma once\n",
        })
        graph = build_graph(scan(root))
        self.assertEqual([d["p"] for d in graph["dead"]], [])
        self.assertGreaterEqual(graph["health"]["score"], 80)

    def test_java_classes_are_not_dead(self):
        root = make_repo({
            "p/A.java": "package p;\nimport p.B;\n", "p/B.java": "package p;\n",
            "p/C.java": "package p;\n",
        })
        graph = build_graph(scan(root))
        self.assertEqual([d["p"] for d in graph["dead"]], [])

    def test_two_loops_sharing_a_file_get_one_cut_each(self):
        files = {"a.py": "import b\nimport c\n", "b.py": "import a\n", "c.py": "import a\n"}
        graph = self._graph(files)
        brk = graph["cycleBreaks"][0]
        self.assertFalse(brk["whole"])
        self.assertGreaterEqual(len(brk["loops"]), 2)
        # cutting every suggested edge must remove every loop
        for loop in brk["loops"]:
            src = graph["nodes"][loop["from"]]["p"]
            dst = graph["nodes"][loop["to"]]["p"]
            name = dst.rsplit("/", 1)[-1][:-3]
            files[src] = files[src].replace(f"import {name}\n", "")
        self.assertEqual(cycle_count(files), 0)

    def test_simple_pair_has_a_whole_group_cut(self):
        graph = self._graph({"a.py": "import b\n", "b.py": "import a\n"})
        self.assertTrue(graph["cycleBreaks"][0]["whole"])

    def test_cycle_numbers_survive_truncation(self):
        files = {"a.py": "import b\n", "b.py": "import a\n"}
        files.update({f"n{i}.py": "import hub\n" for i in range(8)})
        files["hub.py"] = ""
        graph = build_graph(scan(make_repo(files)), max_nodes=6)
        for i, node in enumerate(graph["nodes"]):
            if node["c"] >= 0:
                self.assertIn(i, graph["cycles"][node["c"]])
        for brk in graph["cycleBreaks"]:
            self.assertEqual(brk["c"], graph["nodes"][brk["from"]]["c"])

    def test_rust_super_item_links_to_the_module_file(self):
        root = make_repo({
            "src/main.rs": "mod cli;\nfn item() {}\n", "src/cli.rs": "use super::item;\n",
        })
        got, _ = links(root)
        self.assertEqual(got["src/cli.rs"], {"src/main.rs"})

    def test_type_only_edges_do_not_create_breaks(self):
        graph = self._graph({
            "a.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import b\n",
            "b.py": "import a\n",
        })
        self.assertEqual(graph["summary"]["cycles"], 0)

    def test_config_options_can_be_switched_off(self):
        root = make_repo({"a.py": "import b\n", "b.py": "import a\n"})
        with open(os.path.join(root, ".import-atlas.toml"), "w", encoding="utf-8") as fh:
            fh.write('fail_on_cycles = true\nexclude = ["gen"]\n')
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        self.assertEqual(main([root, "-o", out, "-q"]), 1)
        self.assertEqual(main([root, "-o", out, "-q", "--no-fail-on-cycles"]), 0)

    def test_include_and_exclude_add_to_the_config_lists(self):
        root = make_repo({"src/a.py": "", "gen/b.py": "", "old/c.py": "", "keep/d.py": ""})
        with open(os.path.join(root, ".import-atlas.toml"), "w", encoding="utf-8") as fh:
            fh.write('exclude = ["gen"]\n')
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([root, "-o", out, "--json", js, "-q", "--exclude", "old"]), 0)
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(sorted(n["p"] for n in data["nodes"]),
                         ["keep/d.py", "src/a.py"])


@unittest.skipUnless(GIT, "git is not installed")
class GitReviewFixTests(unittest.TestCase):
    def setUp(self):
        self.root = make_repo({
            "api/a.py": "import b\n", "api/b.py": "", ".gitignore": "*.html\n",
        })
        for args in (("init", "-q"), ("config", "user.email", "t@example.com"),
                     ("config", "user.name", "T"), ("add", "."), ("commit", "-qm", "one")):
            self.assertEqual(git(self.root, *args).returncode, 0, args)

    def test_hotspots_are_on_by_default_in_a_repo(self):
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([self.root, "-o", out, "--json", js, "-q"]), 0)
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertTrue(data["hotspots"]["enabled"])
        self.assertTrue(any(n["h"] >= 0 for n in data["nodes"]))

    def test_hotspots_work_for_a_subfolder(self):
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([os.path.join(self.root, "api"), "-o", out, "--json", js, "-q"]), 0)
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
        heat = {n["p"]: n["h"] for n in data["nodes"]}
        self.assertEqual(heat["a.py"], 1000)

    def test_bad_diff_ref_is_an_error(self):
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        self.assertEqual(main([self.root, "-o", out, "-q", "--diff", "HEAD~1..no-such-ref"]), 2)
        self.assertEqual(main([self.root, "-o", out, "-q", "--diff", "no-such-ref"]), 2)

    def test_diff_uses_committed_tree_not_the_working_copy(self):
        with open(os.path.join(self.root, "api", "c.py"), "w", encoding="utf-8") as fh:
            fh.write("import b\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "two")
        with open(os.path.join(self.root, "api", "a.py"), "w", encoding="utf-8") as fh:
            fh.write("import b\n# uncommitted\n")
        out = os.path.join(tempfile.mkdtemp(), "m.html")
        js = os.path.join(os.path.dirname(out), "g.json")
        self.assertEqual(main([self.root, "-o", out, "--json", js, "-q", "--diff", "HEAD~1..HEAD"]), 0)
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["diff"]["changed"], [])
        self.assertIn("api/c.py", data["diff"]["added"])
