# import-atlas for VS Code

Opens the import map of the current repo inside VS Code.

## Use

1. Install the Python tool once: `pip install import-atlas`
2. Install this extension: `cd vscode-extension && npm install && code --install-extension .`
3. Open a folder, then run **import-atlas: Open map for this repo**
   from the command palette, or press `Ctrl+Alt+A` (`Cmd+Alt+A` on macOS).

The map opens in a panel. It is the same offline HTML file the CLI writes.

## Commands

| Command | What it does |
|---|---|
| `import-atlas: Open map for this repo` | Builds the map and shows it in a panel |
| `import-atlas: Check for circular imports` | Runs the CI check and shows a warning when a loop exists |

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `importAtlas.pythonPath` | `""` | Python to use. Empty tries `python3`, then `python` |
| `importAtlas.extraArgs` | `[]` | Extra flags, for example `["--hotspots", "--exclude", "vendor"]` |

If the panel stays empty, open **View → Output → import-atlas** to read the error.
The usual cause is that `import-atlas` is not installed for the Python that VS Code uses.
