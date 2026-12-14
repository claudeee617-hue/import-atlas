"""Read `.import-atlas.toml` so a project can keep its settings in one place.

Only a small TOML subset is needed (strings, numbers, booleans, arrays and flat
tables). Python 3.11+ has `tomllib`; on 3.10 a tiny reader handles that subset.
"""

from __future__ import annotations

import os

try:  # Python 3.11+
    import tomllib  # type: ignore
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    tomllib = None

CONFIG_NAME = ".import-atlas.toml"

DEFAULTS = {
    "exclude": [],
    "include": [],
    "max_nodes": 1500,
    "theme": "auto",
    "hotspots": False,
    "tests": True,
    "labels": True,
    "halos": True,
    "output": "import-atlas.html",
    "report": "",
    "badge": "",
    "fail_on_cycles": False,
}

_TYPES = {
    "exclude": (list, tuple),
    "include": (list, tuple),
    "max_nodes": int,
    "theme": str,
    "hotspots": bool,
    "tests": bool,
    "labels": bool,
    "halos": bool,
    "output": str,
    "report": str,
    "badge": str,
    "fail_on_cycles": bool,
}


def _strip_comment(line: str) -> str:
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return line[:i]
    return line


def _parse_value(raw: str):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        items, cur, quote = [], [], ""
        for ch in inner:
            if quote:
                if ch == quote:
                    quote = ""
                else:
                    cur.append(ch)
            elif ch in "\"'":
                quote = ch
            elif ch == ",":
                items.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        items.append("".join(cur).strip())
        return [i for i in items if i]
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    try:
        return int(raw)
    except ValueError:
        return raw


def load_config(path: str, seen: set | None = None) -> tuple[dict, list[str]]:
    """Return (settings, warnings) from the TOML file at `path`.

    Keys the file sets are added to `seen`, so the caller can tell a default
    apart from a deliberate setting.
    """
    settings, warnings = dict(DEFAULTS), []
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        return settings, [f"cannot read {path}: {exc.strerror}"]
    if tomllib is not None:
        try:
            data = tomllib.loads(raw.decode("utf-8", "replace"))
        except Exception as exc:  # tomllib.TOMLDecodeError
            return settings, [f"{path}: {exc}"]
    else:  # pragma: no cover - Python 3.10
        data = _fallback_toml(raw.decode("utf-8", "replace"))
    for key, value in data.items():
        if key not in DEFAULTS:
            warnings.append(f"{path}: unknown setting '{key}'")
            continue
        expected = _TYPES[key]
        if expected == (list, tuple):
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                warnings.append(f"{path}: '{key}' must be a list of strings")
                continue
        elif expected is bool:
            if not isinstance(value, bool):
                warnings.append(f"{path}: '{key}' must be true or false")
                continue
        elif expected is int:
            if not isinstance(value, int) or isinstance(value, bool):
                warnings.append(f"{path}: '{key}' must be a number")
                continue
        elif not isinstance(value, str):
            warnings.append(f"{path}: '{key}' must be a string")
            continue
        settings[key] = value
        if seen is not None:
            seen.add(key)
    return settings, warnings


def _fallback_toml(text: str):  # pragma: no cover - Python 3.10 only
    data, pending, key = {}, None, None
    for line in text.splitlines():
        line = _strip_comment(line).strip()
        if not line:
            continue
        if pending is not None:
            pending += " " + line
            if pending.count("[") <= pending.count("]"):
                data[key] = _parse_value(pending)
                pending = None
            continue
        if line.startswith("[") and line.endswith("]"):
            continue  # tables are not used yet
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().strip('"')
        value = value.strip()
        if value.startswith("[") and value.count("[") > value.count("]"):
            pending = value
            continue
        data[key] = _parse_value(value)
    return data


def find_config(root: str, explicit: str | None = None) -> str | None:
    """Return the config file to use, or None."""
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    candidate = os.path.join(root, CONFIG_NAME)
    return candidate if os.path.isfile(candidate) else None
