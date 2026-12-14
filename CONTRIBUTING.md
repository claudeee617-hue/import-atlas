# Contributing

Thanks for helping. The most useful contribution is **support for another language**.

## Setup

```bash
git clone https://github.com/claudeee617-hue/import-atlas
cd import-atlas
pip install -e .
python -m unittest discover -s tests
import-atlas . --open      # look at your own changes
```

## How the pieces fit

- `import_atlas/scan.py`: finds files and resolves each import to a file path (one resolver per language).
- `import_atlas/graph.py`: builds the graph, ranks files, finds cycles, suggests cuts, marks risk and dead files.
- `import_atlas/gitinfo.py`: optional Git facts (hotspots, diffs). Never required.
- `import_atlas/config.py`: reads `.import-atlas.toml`.
- `import_atlas/report.py`: Markdown report and the health badge.
- `import_atlas/template.html`: the whole viewer (vanilla JS, no libraries, works offline).
- `import_atlas/render.py`: embeds the graph data into the template.

Languages live side by side. Python, JavaScript/TypeScript, Go, Java, Rust and C/C++ are
in `scan.py`, each with a small resolver class or functions.

## Adding a language

1. Add its extension to `EXT_LANG` in `scan.py`.
2. Write an import extractor and a resolver that maps an import to a file path inside the scanned folder.
3. Add the language to the loop in `scan()`.
4. Add tests in `tests/test_import_atlas.py` (real-looking snippets, including the awkward cases).
5. Say in the README table which imports it follows and which it does not.

## Ground rules

- No runtime dependencies. It must install with bare `pip`, and the HTML must work offline.
- A false link is worse than a missing one. When an import can't be resolved with confidence, skip it.
- Keep output deterministic.
- A new feature needs one test that would fail without it.

## Checks before a pull request

```bash
python -m unittest discover -s tests
import-atlas . --report /tmp/r.md --badge /tmp/b.svg    # smoke test
pip install pre-commit && pre-commit run --all-files   # hook check
```
