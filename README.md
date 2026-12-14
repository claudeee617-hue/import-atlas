# import-atlas

**Open any codebase and see how it fits together. One command, one offline HTML file.**

[![PyPI](https://img.shields.io/pypi/v/import-atlas)](https://pypi.org/project/import-atlas/)
[![Python](https://img.shields.io/pypi/pyversions/import-atlas)](https://pypi.org/project/import-atlas/)
[![CI](https://github.com/claudeee617-hue/import-atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/claudeee617-hue/import-atlas/actions/workflows/ci.yml)
[![Imports health](https://raw.githubusercontent.com/claudeee617-hue/import-atlas/main/docs/health-badge.svg)](https://github.com/claudeee617-hue/import-atlas)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/claudeee617-hue/import-atlas/blob/main/LICENSE)

![import-atlas demo: map, select a file, impact, search, cycle, heat, dark mode](docs/demo.gif)

**[▶ Try the live demo](https://htmlpreview.github.io/?https://github.com/claudeee617-hue/import-atlas/blob/main/docs/example-demo.html)** — no install needed.

```bash
pip install import-atlas
cd your-project
import-atlas . --open
```

That is the whole quickstart. It reads the real `import`, `#include`, `use` and `mod`
statements, and writes one `import-atlas.html` file. No server, no account, no runtime
dependencies, and your code never leaves your machine.

## What you get

![The map of a demo shop app: five languages, one circular import, two files nothing imports](docs/overview.png)

- **A map you can read.** Each dot is a file. Its size is how much the rest of the code
  depends on it, and its colour is its folder, role, language or age of changes.
- **Start here.** The map ranks the files worth reading first, and tells you why:
  *"imported by 4 files, 11 depend on it in total"*.
- **Search and jump.** Press `/`, type part of a path, pick a file with the arrow keys,
  press `Enter`. The map flies to it.
- **Impact in one click.** Select a file and see every file that depends on it,
  directly and indirectly, plus a risk badge (low, medium, high).
- **Circular imports.** Every loop is listed. Click one to trace the full loop path on
  the map, and read the suggested cut. When one import cannot break the whole group, it
  says so and gives one cut per loop.
- **Unused files.** Files that nothing imports are listed as possibly unused. This is
  only a hint: entry points and files loaded at runtime look the same to a static scan.
- **Git hotspots.** Colour the map by how often Git changed each file: the red dots are
  where the bugs live. This is on by default inside a Git repo; `--no-hotspots` turns it off.
- **Diff mode.** `--diff main` marks what a branch added, changed and removed, and how
  many import links appeared or disappeared.
- **Export.** PNG, SVG and a Markdown report, straight from the browser or the CLI.

## Features

Every one of these works offline, in the single HTML file:

| | |
|---|---|
| Search with jump-to-file | `/`, arrow keys, `Enter` |
| Dependents count | direct and indirect, per file |
| Risk badge | low, medium, high, from dependents and cycles |
| Dead-file detector | files nothing imports, entry points excluded |
| Git hotspot overlay | colour by commit count (`--hotspots`) |
| Diff mode | `--diff main..feature`, added / changed / removed |
| Folder clustering | collapsible groups and folder halos |
| Circular imports | full loop path plus a suggested import to cut |
| Third-party vs. yours | own code, vendored code, tests, stdlib and packages |
| Minimap and zoom | for large repos, plus `+` `−` and fit |
| Dark mode | auto, light or dark, remembered across visits |
| Keyboard shortcuts | `/` `Esc` `?` `d` `f` `e` `t` `h` `s` `+` `−` |
| Export | PNG, SVG and Markdown |
| Languages | Python, JavaScript/TypeScript, Go, Java, Rust, C/C++ |

## Usage

```bash
import-atlas                          # map the current folder -> import-atlas.html
import-atlas ~/code/myapp --open      # map another folder and open it
import-atlas . --exclude migrations --exclude '*.gen.ts'
import-atlas . --include 'src/*'      # only map one part of the repo
import-atlas . --hotspots --since '3 months ago'
import-atlas . --diff main..HEAD      # what did this branch change?
import-atlas . --report map.md --badge badge.svg
import-atlas . --json graph.json      # also write the raw graph
import-atlas . --fail-on-cycles       # exit 1 if circular imports exist (CI)
import-atlas . --no-hotspots          # turn the Git heat overlay off
```

It also prints a summary in the terminal:

```text
demo-shop: 37 files, 97 lines, 43 links  (Python 15, TypeScript 8, Rust 6, C 4, Java 3, JavaScript 1)
Imports health: C (72/100)

Start reading here:
  api/core/types.py  (imported by 2 files, 11 depend on it in total)
  api/orders/models.py  (imported by 4 files, 6 depend on it in total)
  ...

1 circular import group:
  api/orders/models.py, api/orders/validators.py
    cut api/orders/validators.py -> api/orders/models.py to break the group

Nothing imports 2 files (dead code or entry points)
  api/legacy/old_sync.py
  web/src/legacy/oldWidget.jsx

Most changed files (Git):
  api/core/db.py  (heat 100%)
```

## Settings file

Save your flags in `.import-atlas.toml` at the root of a repo. A command line flag wins,
except `--exclude` and `--include`, which add to the lists in the file.

```toml
exclude = ["migrations", "*.gen.ts", "vendor"]
include = []
max_nodes = 1500
theme = "auto"        # auto, light or dark
hotspots = true
tests = true          # show test files at first
labels = true
halos = true
output = "import-atlas.html"
report = "docs/import-map.md"
badge = "docs/import-badge.svg"
fail_on_cycles = false
```

## Imports health score

The badge is one number for the whole repo: cycles, dead files, average coupling and
how many files hang off the biggest hub. A is clean, F needs work.

```bash
import-atlas . --badge docs/import-badge.svg
```

```markdown
[![Imports health](docs/import-badge.svg)](https://github.com/you/your-repo)
```

## Use it in CI

Catch new circular imports before they merge, and keep a report in the build:

```yaml
- uses: actions/setup-python@v5
  with: { python-version: "3.12" }
- run: pip install import-atlas
- run: import-atlas . --fail-on-cycles -o atlas.html --report report.md --badge badge.svg
- uses: actions/upload-artifact@v4
  with: { name: import-atlas, path: atlas.html }
```

### Pre-commit hook

Block new circular imports on every commit:

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/claudeee617-hue/import-atlas
    rev: v0.4.0
    hooks:
      - id: import-atlas-cycles
```

Read the loop in the message, cut the suggested import, commit again.

### VS Code

The extension in [`vscode-extension/`](https://github.com/claudeee617-hue/import-atlas/tree/main/vscode-extension)
opens the map of the current repo:

```bash
cd vscode-extension && npm install && code --install-extension .
```

Then run **import-atlas: Open map for this repo** from the command palette.

## What it understands

| Language | Imports it follows |
|---|---|
| Python | `import x`, `from x import y`, relative imports, `src/` layouts, namespace packages |
| JavaScript / TypeScript | `import`, `export ... from`, `require()`, dynamic `import()`, `index` files, `@/` aliases, `tsconfig.json` / `jsconfig.json` paths |
| Go | imports of packages in your own module (`go.mod`) |
| Java | `package` and `import` of your own classes, static imports, nested classes |
| Rust | `mod` declarations, `use crate::`, `use super::`, `use self::`, external crates |
| C / C++ | `#include "file.h"` next to the file or under `include/`, `src/`, `inc/` |

Anything that does not resolve to a file inside the folder (`react`, `requests`, the
standard library) is not a link. It is listed as a package instead, split into
third-party and standard library.

**Limits, honestly:** this reads static imports. It cannot see dynamic `importlib`
tricks, runtime plugin loading, bundler-only aliases, or `paths` inherited through
`extends` in a tsconfig. For Go, an import links to the package's main file, not every
file in it. Java package wildcards (`import a.b.*;`) are skipped, because a wildcard
says nothing precise about a file. Repos over 1,500 files show the most connected
1,500 (change it with `--max-nodes`).

The unused-file list only covers Python, JavaScript/TypeScript and Rust. In C/C++ a
`.c` file is compiled rather than included, in Java classes of one package need no
import, and in Go an import names a package, so "nothing imports it" says nothing there.

## Development

```bash
git clone https://github.com/claudeee617-hue/import-atlas
cd import-atlas
pip install -e .
python -m unittest discover -s tests
```

See [CONTRIBUTING.md](https://github.com/claudeee617-hue/import-atlas/blob/main/CONTRIBUTING.md).
New language support is the most welcome kind of PR.

## License

MIT
