"""Tests for nous.utils — file I/O primitives."""

import json
from pathlib import Path

from nous.utils import (
    read_yaml_frontmatter,
    write_yaml_frontmatter,
    read_body,
    count_words,
    count_links,
    read_json,
    write_json,
    append_json_event,
    merge_hooks_json,
)


def test_read_yaml_frontmatter(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("---\ntype: feature\nname: test\nprompt_count: 5\n---\n\n# Body\n")

    fm = read_yaml_frontmatter(f)
    assert fm["type"] == "feature"
    assert fm["name"] == "test"
    assert fm["prompt_count"] == 5


def test_read_yaml_frontmatter_with_list(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text('---\ntags: [modular, hooks]\nrelated: ["[[a]]", "[[b]]"]\n---\n\nBody\n')

    fm = read_yaml_frontmatter(f)
    assert fm["tags"] == ["modular", "hooks"]
    assert fm["related"] == ["[[a]]", "[[b]]"]


def test_read_yaml_frontmatter_missing(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("# No frontmatter\n\nJust text.\n")

    assert read_yaml_frontmatter(f) == {}


def test_write_yaml_frontmatter_roundtrip(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("---\nold: value\n---\n\n# Keep this body\n")

    write_yaml_frontmatter(f, {"type": "feature", "count": 3})
    text = f.read_text()

    assert "type: feature" in text
    assert "count: 3" in text
    assert "# Keep this body" in text
    assert "old: value" not in text


def test_read_body(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("---\nkey: val\n---\n\n# Body here\nSome text.\n")

    body = read_body(f)
    assert body.strip().startswith("# Body here")
    assert "key: val" not in body


def test_count_words(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("---\ntype: test\n---\n\nOne two three four five.\n")
    assert count_words(f) == 5


def test_count_words_missing():
    assert count_words(Path("/nonexistent/file.md")) == 0


def test_count_links(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("See [[intent]] and [[exploration]] for details.\n")
    assert count_links(f) == 2


def test_read_json_missing(tmp_path):
    assert read_json(tmp_path / "nope.json", default={"empty": True}) == {"empty": True}


def test_read_json_valid(tmp_path):
    f = tmp_path / "data.json"
    f.write_text('{"key": "value"}')
    assert read_json(f) == {"key": "value"}


def test_read_json_malformed(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("not json at all")
    assert read_json(f, default=[]) == []


def test_write_json(tmp_path):
    f = tmp_path / "sub" / "data.json"
    write_json(f, {"hello": "world"})
    assert json.loads(f.read_text()) == {"hello": "world"}


def test_append_json_event_new_file(tmp_path):
    f = tmp_path / "metrics.json"
    append_json_event(f, {"event": "response", "ts": "2026-01-01"})
    data = json.loads(f.read_text())
    assert len(data) == 1
    assert data[0]["event"] == "response"


def test_append_json_event_existing(tmp_path):
    f = tmp_path / "metrics.json"
    f.write_text('[{"event": "first"}]')
    append_json_event(f, {"event": "second"})
    data = json.loads(f.read_text())
    assert len(data) == 2
    assert data[1]["event"] == "second"


def test_merge_hooks_json_new_file(tmp_path):
    f = tmp_path / "hooks.json"
    merge_hooks_json(f, "afterAgentResponse", "nous hook response")
    data = json.loads(f.read_text())
    assert data["version"] == 1
    assert len(data["hooks"]["afterAgentResponse"]) == 1
    assert data["hooks"]["afterAgentResponse"][0]["command"] == "nous hook response"


def test_merge_hooks_json_preserves_existing(tmp_path):
    f = tmp_path / "hooks.json"
    f.write_text(json.dumps({
        "version": 1,
        "hooks": {
            "beforeShellExecution": [{"command": "other-hook.sh"}],
        },
    }))
    merge_hooks_json(f, "afterAgentResponse", "nous hook response")
    data = json.loads(f.read_text())
    assert len(data["hooks"]["beforeShellExecution"]) == 1
    assert len(data["hooks"]["afterAgentResponse"]) == 1


def test_merge_hooks_json_updates_existing_nous(tmp_path):
    f = tmp_path / "hooks.json"
    f.write_text(json.dumps({
        "version": 1,
        "hooks": {
            "afterAgentResponse": [{"command": "nous hook old"}],
        },
    }))
    merge_hooks_json(f, "afterAgentResponse", "nous hook response")
    data = json.loads(f.read_text())
    hooks = data["hooks"]["afterAgentResponse"]
    assert len(hooks) == 1
    assert hooks[0]["command"] == "nous hook response"
