"""Tests for nous.cli — CLI subcommands and hook handler."""

import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from nous.cli import main, build_parser, cmd_hook_response
from nous.state import NousState
from nous.models import WorkType, Phase


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """Set up a minimal brain directory and chdir into it."""
    (tmp_path / "projects").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_init(brain, capsys):
    main(["init"])
    out = capsys.readouterr().out
    assert "Nous initialized" in out
    assert (brain / ".nous" / "nous.db").exists()
    assert (brain / ".cursor" / "rules" / "nous-methodology.mdc").exists()
    assert (brain / ".cursor" / "rules" / "nous-checkpoint.mdc").exists()
    assert (brain / ".cursor" / "rules" / "nous-security.mdc").exists()

    methodology = (brain / ".cursor" / "rules" / "nous-methodology.mdc").read_text()
    assert "alwaysApply: true" in methodology
    assert "How to Work" in methodology
    assert (brain / ".cursor" / "hooks.json").exists()

    hooks = json.loads((brain / ".cursor" / "hooks.json").read_text())
    assert any(
        "nous hook response" in h.get("command", "")
        for h in hooks["hooks"].get("afterAgentResponse", [])
    )
    assert "sessionStart" not in hooks["hooks"]


def test_create_project(brain, capsys):
    main(["create", "project", "myproj"])
    out = capsys.readouterr().out
    assert "myproj" in out
    assert (brain / "projects" / "myproj" / "technical" / "features").is_dir()


def test_create_feature(brain, capsys):
    main(["init"])
    main(["create", "feature", "auth", "-p", "myproj"])
    out = capsys.readouterr().out
    assert "auth" in out
    assert (brain / "projects" / "myproj" / "technical" / "features" / "auth" / "intent.md").exists()

    state = NousState(brain)
    assert state.get_phase("myproj/feature/auth") == "intent"


def test_create_standalone_task(brain, capsys):
    main(["init"])
    main(["create", "task", "cleanup"])
    out = capsys.readouterr().out
    assert "cleanup" in out
    assert (brain / "tasks" / "cleanup" / "task.md").exists()


def test_start_session(brain, capsys):
    main(["init"])
    main(["create", "feature", "auth", "-p", "myproj"])
    capsys.readouterr()

    main(["start", "feature", "auth", "-p", "myproj"])
    out = capsys.readouterr().out
    assert "Working on: auth" in out
    assert "Project: myproj" in out
    assert "Documents:" in out
    assert "Brain" not in out


def test_phase_change(brain, capsys):
    main(["init"])
    main(["create", "feature", "auth", "-p", "myproj"])
    capsys.readouterr()

    main(["phase", "feature", "auth", "exploration", "-p", "myproj", "--force"])
    out = capsys.readouterr().out
    assert "intent → exploration" in out

    state = NousState(brain)
    assert state.get_phase("myproj/feature/auth") == "exploration"

    # Phase history recorded atomically
    history = state.execute_query(
        "SELECT from_phase, to_phase FROM phase_history "
        "WHERE project='myproj' AND work_type='feature' AND name='auth' "
        "ORDER BY changed_at"
    )
    assert any(h["to_phase"] == "exploration" for h in history)


def test_status(brain, capsys):
    main(["init"])
    main(["create", "feature", "auth", "-p", "myproj"])
    main(["create", "task", "cleanup"])
    capsys.readouterr()

    main(["status"])
    out = capsys.readouterr().out
    assert "auth" in out
    assert "cleanup" in out
    assert "Phase" in out


def test_status_empty(brain, capsys):
    main(["init"])
    capsys.readouterr()
    main(["status"])
    out = capsys.readouterr().out
    assert "No tracked work items" in out


def test_hook_response_exits_zero(brain):
    """Hook must always exit 0 regardless of state."""
    with patch("sys.stdin", io.StringIO("")):
        with pytest.raises(SystemExit) as exc:
            main(["hook", "response"])
    assert exc.value.code == 0


def test_hook_response_logs_rich_metrics(brain):
    """afterAgentResponse logs tokens, model, and conversation_id."""
    main(["init"])
    state = NousState(brain)

    payload = json.dumps({
        "conversation_id": "conv-abc",
        "model": "claude-4.6-opus",
        "text": "some response",
        "input_tokens": 1000,
        "output_tokens": 200,
        "cache_read_tokens": 800,
        "cache_write_tokens": 100,
    })
    with patch("sys.stdin", io.StringIO(payload)):
        with pytest.raises(SystemExit) as exc:
            main(["hook", "response"])
    assert exc.value.code == 0

    events = state.get_metrics()
    assert len(events) == 1
    e = events[0]
    assert e["event"] == "agent_response"
    assert e["conversation_id"] == "conv-abc"
    assert e["model"] == "claude-4.6-opus"
    assert e["input_tokens"] == 1000
    assert e["output_tokens"] == 200
    assert e["cache_read_tokens"] == 800


def test_hook_response_with_bound_conversation(brain):
    """afterAgentResponse attributes metric to item when conversation is bound."""
    main(["init"])
    state = NousState(brain)
    state.set_phase("feature/item1", WorkType.FEATURE, Phase.INTENT)
    state.bind_conversation("conv-abc", "feature/item1")

    payload = json.dumps({"conversation_id": "conv-abc", "text": "resp"})
    with patch("sys.stdin", io.StringIO(payload)):
        with pytest.raises(SystemExit) as exc:
            main(["hook", "response"])
    assert exc.value.code == 0

    assert state.get_prompt_count("feature/item1") == 1


def test_hook_response_unbound_still_logs(brain):
    """Unbound conversation still logs metrics (without item_key)."""
    main(["init"])
    state = NousState(brain)

    payload = json.dumps({"conversation_id": "conv-orphan", "text": "hello"})
    with patch("sys.stdin", io.StringIO(payload)):
        with pytest.raises(SystemExit) as exc:
            main(["hook", "response"])
    assert exc.value.code == 0

    events = state.get_metrics()
    assert len(events) == 1
    assert events[0]["conversation_id"] == "conv-orphan"
    assert "item_key" not in events[0]


def test_hook_response_multi_session(brain):
    """Two bound conversations, metrics attributed correctly."""
    main(["init"])
    state = NousState(brain)
    state.set_phase("feature/item1", WorkType.FEATURE, Phase.INTENT)
    state.set_phase("task/item2", WorkType.TASK, Phase.INTENT)
    state.bind_conversation("conv-aaa", "feature/item1")
    state.bind_conversation("conv-bbb", "task/item2")

    payload1 = json.dumps({"conversation_id": "conv-aaa", "text": "resp1"})
    with patch("sys.stdin", io.StringIO(payload1)):
        with pytest.raises(SystemExit) as exc:
            main(["hook", "response"])
    assert exc.value.code == 0

    payload2 = json.dumps({"conversation_id": "conv-bbb", "text": "resp2"})
    with patch("sys.stdin", io.StringIO(payload2)):
        with pytest.raises(SystemExit) as exc:
            main(["hook", "response"])
    assert exc.value.code == 0

    assert state.get_prompt_count("feature/item1") == 1
    assert state.get_prompt_count("task/item2") == 1


def test_hook_response_uninitialized(brain):
    """Hook on uninitialized workspace exits 0 silently."""
    with patch("sys.stdin", io.StringIO("")):
        with pytest.raises(SystemExit) as exc:
            main(["hook", "response"])
    assert exc.value.code == 0


def test_bind_single_unbound_auto(brain, capsys):
    """nous bind auto-picks when only one unbound conversation exists."""
    main(["init"])
    state = NousState(brain)
    main(["create", "feature", "auth", "-p", "myproj"])
    capsys.readouterr()

    state.append_metric("agent_response", conversation_id="conv-only")

    main(["bind", "feature", "auth", "-p", "myproj"])
    out = capsys.readouterr().out
    assert "conv-only" in out
    assert "myproj/feature/auth" in out

    assert state.resolve_conversation("conv-only") == "myproj/feature/auth"


def test_bind_multiple_unbound_requires_choice(brain, capsys):
    """nous bind exits 1 when multiple unbound conversations exist."""
    main(["init"])
    state = NousState(brain)
    main(["create", "feature", "auth", "-p", "myproj"])
    capsys.readouterr()

    state.append_metric("agent_response", conversation_id="conv-aaa")
    state.append_metric("agent_response", conversation_id="conv-bbb")

    with pytest.raises(SystemExit) as exc:
        main(["bind", "feature", "auth", "-p", "myproj"])
    assert exc.value.code == 1

    out = capsys.readouterr().out
    assert "conv-aaa" in out
    assert "conv-bbb" in out
    assert "--conversation" in out


def test_bind_explicit_conversation(brain, capsys):
    """nous bind --conversation accepts an explicit ID."""
    main(["init"])
    state = NousState(brain)
    main(["create", "feature", "auth", "-p", "myproj"])
    capsys.readouterr()

    state.append_metric("agent_response", conversation_id="conv-aaa")
    state.append_metric("agent_response", conversation_id="conv-bbb")

    main(["bind", "feature", "auth", "-p", "myproj", "-c", "conv-aaa"])
    out = capsys.readouterr().out
    assert "conv-aaa" in out

    assert state.resolve_conversation("conv-aaa") == "myproj/feature/auth"
    assert state.resolve_conversation("conv-bbb") is None


def test_bind_rejects_already_bound(brain, capsys):
    """nous bind refuses to rebind an already-bound conversation."""
    main(["init"])
    state = NousState(brain)
    main(["create", "feature", "auth", "-p", "myproj"])
    capsys.readouterr()

    state.append_metric("agent_response", conversation_id="conv-aaa")
    main(["bind", "feature", "auth", "-p", "myproj", "-c", "conv-aaa"])

    with pytest.raises(SystemExit) as exc:
        main(["bind", "feature", "auth", "-p", "myproj", "-c", "conv-aaa"])
    assert exc.value.code == 1


def test_check_clean(brain, capsys):
    (brain / "projects" / "test").mkdir(parents=True)
    (brain / "projects" / "test" / "doc.md").write_text("# Clean\n")

    with pytest.raises(SystemExit) as exc:
        main(["check"])
    assert exc.value.code == 0
    assert "All clear" in capsys.readouterr().out


def test_no_command(brain):
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 1
