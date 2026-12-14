// import-atlas for VS Code: map the open folder and show it in a webview.
const vscode = require("vscode");
const { spawn } = require("child_process");
const path = require("path");
const fs = require("fs");
const os = require("os");

let panel = null;
let output = null;

function channel() {
  if (!output) output = vscode.window.createOutputChannel("import-atlas");
  return output;
}

function rootFolder() {
  const folders = vscode.workspace.workspaceFolders;
  if (!folders || !folders.length) return null;
  return folders[0].uri.fsPath;
}

function runAtlas(cwd, args) {
  const configured = vscode.workspace.getConfiguration("importAtlas");
  const candidates = [configured.get("pythonPath", "") || null, "python3", "python"].filter(Boolean);
  const extra = configured.get("extraArgs", []) || [];
  const log = channel();
  log.show(true);

  const attempt = (index) => new Promise((resolve, reject) => {
    if (index >= candidates.length) {
      reject(new Error("Could not start Python. Set importAtlas.pythonPath in settings."));
      return;
    }
    const py = candidates[index];
    const full = ["-m", "import_atlas", ...args, ...extra];
    log.appendLine(`$ ${py} ${full.join(" ")}   (in ${cwd})`);
    const child = spawn(py, full, { cwd });
    let stderr = "";
    child.stdout.on("data", (d) => log.append(d.toString()));
    child.stderr.on("data", (d) => { stderr += d.toString(); log.append(d.toString()); });
    child.on("error", () => attempt(index + 1).then(resolve, reject));
    child.on("close", (code) => {
      if (code === 0) resolve();
      else if (code === 1) resolve({ exitCode: 1 });
      else if (index + 1 < candidates.length && stderr.includes("No module named")) {
        attempt(index + 1).then(resolve, reject);
      } else reject(new Error(stderr.trim() || `import-atlas exited with code ${code}`));
    });
  });
  return attempt(0);
}

async function openMap() {
  const root = rootFolder();
  if (!root) {
    vscode.window.showErrorMessage("import-atlas: open a folder first.");
    return;
  }
  const out = path.join(os.tmpdir(), `import-atlas-${Date.now()}.html`);
  try {
    await vscode.window.withProgress(
      { location: vscode.ProgressLocation.Notification, title: "import-atlas: mapping this repo…" },
      () => runAtlas(root, [".", "-o", out, "--quiet"])
    );
  } catch (err) {
    vscode.window.showErrorMessage(`import-atlas: ${err.message}`);
    return;
  }
  if (!fs.existsSync(out)) {
    vscode.window.showErrorMessage("import-atlas: no map was written. See the output panel.");
    return;
  }
  const html = fs.readFileSync(out, "utf8");
  if (panel) panel.dispose();
  panel = vscode.window.createWebviewPanel(
    "importAtlas", "import-atlas: " + path.basename(root),
    vscode.ViewColumn.Active, { enableScripts: true, retainContextWhenHidden: true }
  );
  panel.webview.html = html;
  panel.onDidDispose(() => { panel = null; });
}

async function checkCycles() {
  const root = rootFolder();
  if (!root) {
    vscode.window.showErrorMessage("import-atlas: open a folder first.");
    return;
  }
  try {
    const result = await runAtlas(root, [".", "--fail-on-cycles", "--no-output"]);
    if (result && result.exitCode === 1) {
      vscode.window.showWarningMessage("import-atlas: circular imports found. See the output panel.");
    } else {
      vscode.window.showInformationMessage("import-atlas: no circular imports. 👍");
    }
  } catch (err) {
    vscode.window.showErrorMessage(`import-atlas: ${err.message}`);
  }
}

function activate(context) {
  context.subscriptions.push(vscode.commands.registerCommand("importAtlas.open", openMap));
  context.subscriptions.push(vscode.commands.registerCommand("importAtlas.checkCycles", checkCycles));
}

function deactivate() {
  if (panel) { panel.dispose(); panel = null; }
}

module.exports = { activate, deactivate };
