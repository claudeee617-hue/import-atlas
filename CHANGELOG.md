# Changelog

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
