"""Tests for nous.migrate — migration from brain.py checkpoints."""

import json
from pathlib import Path

from nous.migrate import discover_checkpoints, migrate
from nous.state import NousState


def _make_checkpoint(path: Path, work_type: str, name: str,
                     phase: str, project: str = ""):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        f"type: {work_type}",
        f"name: {name}",
    ]
    if project:
        lines.append(f"project: {project}")
    lines.extend([
        f"phase: {phase}",
        "prompt_count: 3",
        "---",
        "",
        "# Checkpoint",
        "",
        "## Summary",
        "Some work done.",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def test_discover_checkpoints(tmp_path):
    _make_checkpoint(
        tmp_path / "projects" / "myproj" / "technical" / "features" / "auth" / "checkpoint.md",
        "feature", "auth", "exploration", "myproj",
    )
    _make_checkpoint(
        tmp_path / "tasks" / "cleanup" / "checkpoint.md",
        "task", "cleanup", "intent",
    )

    found = discover_checkpoints(tmp_path)
    assert len(found) == 2
    names = {cp["name"] for cp in found}
    assert "auth" in names
    assert "cleanup" in names


def test_migrate_dry_run(tmp_path):
    _make_checkpoint(
        tmp_path / "projects" / "proj" / "technical" / "features" / "feat" / "checkpoint.md",
        "feature", "feat", "architecture", "proj",
    )

    actions = migrate(tmp_path, dry_run=True)
    assert len(actions) == 1
    assert "IMPORT" in actions[0]
    assert "architecture" in actions[0]

    assert not (tmp_path / ".nous").exists()


def test_migrate_writes_state(tmp_path):
    _make_checkpoint(
        tmp_path / "projects" / "proj" / "technical" / "features" / "auth" / "checkpoint.md",
        "feature", "auth", "exploration", "proj",
    )
    _make_checkpoint(
        tmp_path / "tasks" / "cleanup" / "checkpoint.md",
        "task", "cleanup", "implementation",
    )

    actions = migrate(tmp_path, dry_run=False)
    assert len(actions) == 2

    state = NousState(tmp_path)
    assert state.get_phase("proj/feature/auth") == "exploration"
    assert state.get_phase("task/cleanup") == "implementation"


def test_migrate_skips_unknown_type(tmp_path):
    _make_checkpoint(
        tmp_path / "other" / "checkpoint.md",
        "unknown_type", "test", "intent",
    )

    actions = migrate(tmp_path, dry_run=True)
    assert len(actions) == 1
    assert "SKIP" in actions[0]


def test_migrate_idempotent(tmp_path):
    _make_checkpoint(
        tmp_path / "tasks" / "t1" / "checkpoint.md",
        "task", "t1", "intent",
    )

    migrate(tmp_path, dry_run=False)
    migrate(tmp_path, dry_run=False)

    state = NousState(tmp_path)
    assert state.get_phase("task/t1") == "intent"
