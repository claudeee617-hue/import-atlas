# Changelog

## [0.4.0] - 2026-12-14

### Added

- **Java, Rust and C/C++ support.** Java `package` / `import` (and nested classes),
  Rust `mod` / `use crate::` / `use super::` / external crates, and C/C++
  `#include "file.h"` next to the file or under `include/`.
- **Direct and indirect dependents** for every file, shown on hover and in the detail
  panel ("2 files import it directly. 6 files depend on it in total").
- **Risk badge** (low, medium, high) in the detail panel, from dependents and cycles.
- **Dead-file detector:** files nothing imports, with entry points and tests excluded.
- **Git hotspot overlay** (`--hotspots`, `--since`): colour files by commit count,
  and a "Heat" colour mode with its own legend.
- **Diff mode** (`--diff main..HEAD`): added, changed and removed files, new and lost
  import links, and a "Changed only" filter.
- **Search with jump-to-file:** `/`, arrow keys and `Enter`; the map flies to the file.
- **Cycle loop path:** clicking a cycle draws the full loop with arrows.
- **Cycle break suggestions:** one import per cycle whose removal stops the loop, shown
  in the sidebar, in the terminal, in the report and in the Markdown export.
- **Folder groups are collapsible**, and the "Origin" mode shows your code, tests and
  vendored code apart. Packages are split into third-party and standard library.
- **Minimap and zoom controls** (`+`, `−`, fit), plus keyboard shortcuts
  (`?` for the list).
- **Dark mode toggle** (auto, light, dark), remembered between visits.
- **Export PNG, SVG and Markdown** from the browser; `--report FILE.md` and
  `--badge FILE.svg` from the CLI.
- **Settings file** `.import-atlas.toml` for excludes, includes, theme, hotspots and
  output paths.
- **Imports health score and README badge** built from cycles, dead files, coupling and
  hub size.
- **`--include` glob filter** next to `--exclude`.
- **`--no-output`** for CI checks and hooks.
- **VS Code extension** (`vscode-extension/`) that opens the map in a panel.
- **Pre-commit hook** (`.pre-commit-hooks.yaml`) that blocks new circular imports.
- CI now tests Python 3.10 to 3.13 on Linux, macOS and Windows, maps a five-language
  repo, checks that `--fail-on-cycles` exits 1, and runs the pre-commit hook.

### Changed

- The viewer was rewritten: search results list, risk chips, mode bar with Origin and
  Heat, minimap, export menu, help overlay.
- `--fail-on-cycles` is unchanged, but the run now also prints the suggested cut.
- The unused-file list is called "possibly unused" in the viewer and the report, because
  a static scan cannot see runtime loading.

### Fixed

- A Java import no longer overwrites the scanned folder name.
- Hotspots really are on by default in a Git repo, as the README says. An explicit
  `hotspots = true/false` in the settings file still wins.
- C/C++, Java and Go files are no longer reported as "nothing imports this" and no
  longer lower the health score. A `.c` file is compiled, a Java class in the same
  package needs no import, and a Go import names a package.
- The cycle cut suggestion is now checked against every loop: one import is offered
  only when it makes the whole group acyclic. Otherwise you get one cut per loop and a
  clear message. Type-only imports no longer take part.
- `--diff A..B` with a bad `B` is an error instead of silently mapping the working
  folder, and both sides come from Git, so uncommitted changes no longer show up.
- Hotspots now work in `--diff` mode.
- Cycle numbers stay correct when `--max-nodes` drops files.
- Rust `use super::Item` and `use crate::Item` link to the module file that holds them.
- Git paths are relative to the mapped folder, and non-ASCII file names are read
  correctly (`core.quotepath=false`, `--relative`).
- Windows: extracting a ref no longer fails when drives differ.
- `--no-fail-on-cycles` turns off a settings file that enables it.
- `--exclude` and `--include` add to the settings file lists instead of replacing them.
- Indirect dependent counts are computed on the condensed graph with bitsets, so big
  repos stay fast.

## [0.3.0] - 2026-12-10

### Added
- Folder halos with names on the map.
- "Show impact": every file that depends on the selected one, directly or indirectly.
- Guided tour of the "Start here" files, and moving dots that show import direction.
- `paths` and `baseUrl` from `tsconfig.json` / `jsconfig.json`.

### Changed
- Refreshed design with summary cards.

## [0.2.0] - 2026-12-10

First release on PyPI.

### Fixed
- Imports under `if TYPE_CHECKING:` and TypeScript `import type` are no longer reported as
  circular imports. They are still drawn as links.
- Commented-out imports in JavaScript/TypeScript are no longer counted.
- An output path that cannot be written prints an error instead of a traceback.
- Screenshots now load on the PyPI project page.

## [0.1.0] - 2026-11-07

### Added
- Scan Python, JavaScript/TypeScript and Go and resolve imports between files.
- Single-file, offline, interactive HTML map: force layout, search, zoom/pan, click-to-inspect,
  colour by folder / role / language, dark and light themes, PNG export.
- "Start here" list, circular import detection (Tarjan SCC), PageRank-based importance.
- CLI: `--open`, `--json`, `--exclude`, `--max-nodes`, `--fail-on-cycles`.
