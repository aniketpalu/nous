"""Standardized file I/O for Nous: YAML frontmatter, JSON, word/link counts."""

import json
import re
from pathlib import Path
from typing import Any


_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)


def read_yaml_frontmatter(path: Path) -> dict:
    """Parse YAML frontmatter between first --- and second ---.

    Uses a simple key: value parser (no PyYAML dependency for reading).
    Handles single-line values and simple lists like [a, b, c].
    """
    text = path.read_text(encoding="utf-8")
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return {}

    result = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()

        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1]
            items = [item.strip().strip('"').strip("'") for item in inner.split(",") if item.strip()]
            result[key] = items
        elif value.isdigit():
            result[key] = int(value)
        else:
            result[key] = value
    return result


def write_yaml_frontmatter(path: Path, frontmatter: dict):
    """Replace YAML frontmatter in a file, preserving the body below it."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    m = _FRONTMATTER_RE.match(text)
    body = text[m.end():] if m else text

    lines = ["---"]
    for key, value in frontmatter.items():
        if isinstance(value, list):
            formatted = ", ".join(f'"{v}"' if isinstance(v, str) else str(v) for v in value)
            lines.append(f"{key}: [{formatted}]")
        else:
            lines.append(f"{key}: {value}")
    lines.append("---\n")

    path.write_text("\n".join(lines) + body, encoding="utf-8")


def read_body(path: Path) -> str:
    """Read file content below YAML frontmatter."""
    text = path.read_text(encoding="utf-8")
    m = _FRONTMATTER_RE.match(text)
    return text[m.end():] if m else text


def count_words(path: Path) -> int:
    """Word count of markdown body (excluding frontmatter)."""
    if not path.exists():
        return 0
    body = read_body(path)
    return len(body.split())


def count_links(path: Path) -> int:
    """Count [[ wiki-link occurrences in a file."""
    if not path.exists():
        return 0
    text = path.read_text(encoding="utf-8")
    return text.count("[[")


def read_json(path: Path, default: Any = None) -> Any:
    """Read JSON file. Returns default if missing or malformed."""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def write_json(path: Path, data: Any):
    """Write data as formatted JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def append_json_event(path: Path, event: dict):
    """Append a JSON object to an array file (metrics.json pattern).

    Creates the file with [event] if it doesn't exist.
    """
    events = read_json(path, default=[])
    if not isinstance(events, list):
        events = []
    events.append(event)
    write_json(path, events)


def merge_hooks_json(path: Path, hook_event: str, hook_command: str):
    """Merge a nous hook entry into an existing hooks.json.

    Preserves all other hooks. Adds or updates the nous entry
    in the specified event's hook array.
    """
    data = read_json(path, default={"version": 1, "hooks": {}})

    if "hooks" not in data:
        data["hooks"] = {}
    if hook_event not in data["hooks"]:
        data["hooks"][hook_event] = []

    hooks_list = data["hooks"][hook_event]
    nous_entry = {"command": hook_command}

    for i, entry in enumerate(hooks_list):
        if isinstance(entry, dict) and "nous" in entry.get("command", ""):
            hooks_list[i] = nous_entry
            break
    else:
        hooks_list.append(nous_entry)

    write_json(path, data)
