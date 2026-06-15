"""Tests for nous.state — state management, sessions, metrics (SQLite backend)."""

import json
import os

from nous.models import WorkType, Phase
from nous.state import NousState


def test_initialize(tmp_path):
    state = NousState(tmp_path)
    assert not state.is_initialized()
    state.initialize()
    assert state.is_initialized()
    assert (tmp_path / ".nous" / "nous.db").exists()


def test_initialize_idempotent(tmp_path):
    state = NousState(tmp_path)
    state.initialize()
    state.initialize()
    assert (tmp_path / ".nous" / "nous.db").exists()
    assert state.list_items() == {}


def test_set_and_get_phase(tmp_path):
    state = NousState(tmp_path)
    state.initialize()

    state.set_phase("myproject/feature/auth", WorkType.FEATURE, Phase.EXPLORATION)
    assert state.get_phase("myproject/feature/auth") == "exploration"


def test_get_phase_missing(tmp_path):
    state = NousState(tmp_path)
    state.initialize()
    assert state.get_phase("nonexistent") is None


def test_set_phase_updates(tmp_path):
    state = NousState(tmp_path)
    state.initialize()

    state.set_phase("feature/item1", WorkType.FEATURE, Phase.INTENT)
    assert state.get_phase("feature/item1") == "intent"

    state.set_phase("feature/item1", WorkType.FEATURE, Phase.ARCHITECTURE)
    assert state.get_phase("feature/item1") == "architecture"


def test_set_phase_records_history(tmp_path):
    state = NousState(tmp_path)
    state.initialize()

    state.set_phase("myproj/feature/auth", WorkType.FEATURE, Phase.INTENT)
    state.set_phase("myproj/feature/auth", WorkType.FEATURE, Phase.EXPLORATION)
    state.set_phase("myproj/feature/auth", WorkType.FEATURE, Phase.ARCHITECTURE)

    history = state.execute_query(
        "SELECT from_phase, to_phase FROM phase_history "
        "WHERE project='myproj' AND work_type='feature' AND name='auth' "
        "ORDER BY changed_at"
    )
    assert len(history) == 3
    assert history[0]["from_phase"] is None
    assert history[0]["to_phase"] == "intent"
    assert history[1]["from_phase"] == "intent"
    assert history[1]["to_phase"] == "exploration"
    assert history[2]["from_phase"] == "exploration"
    assert history[2]["to_phase"] == "architecture"


def test_list_items(tmp_path):
    state = NousState(tmp_path)
    state.initialize()
    state.set_phase("feature/item1", WorkType.FEATURE, Phase.INTENT)
    state.set_phase("bugfix/item2", WorkType.BUGFIX, Phase.PROBLEM)

    items = state.list_items()
    assert len(items) == 2
    assert items["feature/item1"]["phase"] == "intent"
    assert items["bugfix/item2"]["work_type"] == "bugfix"


def test_register_session_is_noop(tmp_path):
    """Sessions are legacy — register_session is a no-op."""
    state = NousState(tmp_path)
    state.initialize()
    state.register_session("session-abc", "myproject/feature/auth")
    # No crash is the assertion


def test_resolve_session_returns_none(tmp_path):
    """Sessions are legacy — resolve_session always returns None."""
    state = NousState(tmp_path)
    state.initialize()
    assert state.resolve_session("nonexistent") is None


def test_bind_and_resolve_conversation(tmp_path):
    state = NousState(tmp_path)
    state.initialize()
    state.set_phase("feature/item1", WorkType.FEATURE, Phase.INTENT)

    state.bind_conversation("conv-123", "feature/item1")
    assert state.resolve_conversation("conv-123") == "feature/item1"
    assert state.resolve_conversation("conv-unknown") is None


def test_end_session_is_noop(tmp_path):
    """Sessions are legacy — end_session is a no-op."""
    state = NousState(tmp_path)
    state.initialize()
    state.end_session("s1")


def test_append_and_count_metrics(tmp_path):
    state = NousState(tmp_path)
    state.initialize()

    state.append_metric("agent_response", item_key="feature/item1", conversation_id="c1")
    state.append_metric("agent_response", item_key="feature/item1", conversation_id="c1")
    state.append_metric("agent_response", item_key="feature/item2", conversation_id="c2")

    assert state.get_prompt_count("feature/item1") == 2
    assert state.get_prompt_count("feature/item2") == 1
    assert state.get_prompt_count("feature/item3") == 0


def test_get_metrics_filtered(tmp_path):
    state = NousState(tmp_path)
    state.initialize()

    state.append_metric("agent_response", item_key="feature/item1", conversation_id="c1")
    state.append_metric("agent_response", item_key="feature/item2", conversation_id="c2")

    all_metrics = state.get_metrics()
    assert len(all_metrics) == 2

    item1_metrics = state.get_metrics(item_key="feature/item1")
    assert len(item1_metrics) == 1


def test_append_metric_with_all_fields(tmp_path):
    state = NousState(tmp_path)
    state.initialize()

    state.append_metric(
        "agent_response",
        item_key="feature/item1",
        conversation_id="c1",
        model="claude-4.6",
        input_tokens=1000,
        output_tokens=200,
    )
    events = state.get_metrics()
    assert events[0]["model"] == "claude-4.6"
    assert events[0]["input_tokens"] == 1000
    assert events[0]["output_tokens"] == 200


def test_bind_conversation_backfills_responses(tmp_path):
    """Binding a conversation retroactively assigns responses to the work item."""
    state = NousState(tmp_path)
    state.initialize()

    state.set_phase("myproj/feature/auth", WorkType.FEATURE, Phase.INTENT)

    state.append_metric("agent_response", conversation_id="conv-abc", model="claude")
    state.append_metric("agent_response", conversation_id="conv-abc", model="claude")

    assert state.get_prompt_count("myproj/feature/auth") == 0

    state.bind_conversation("conv-abc", "myproj/feature/auth")

    assert state.get_prompt_count("myproj/feature/auth") == 2


def test_list_unbound_conversations(tmp_path):
    state = NousState(tmp_path)
    state.initialize()

    state.append_metric("agent_response", conversation_id="conv-aaa")
    state.append_metric("agent_response", conversation_id="conv-bbb")

    unbound = state.list_unbound_conversations()
    conv_ids = [u["conversation_id"] for u in unbound]
    assert "conv-aaa" in conv_ids
    assert "conv-bbb" in conv_ids


def test_generation_id_dedup(tmp_path):
    """Duplicate generation_id should not create a second response."""
    state = NousState(tmp_path)
    state.initialize()

    state.append_metric(
        "agent_response",
        conversation_id="c1",
        generation_id="gen-abc",
    )
    state.append_metric(
        "agent_response",
        conversation_id="c1",
        generation_id="gen-abc",
    )

    events = state.get_metrics()
    assert len(events) == 1


def test_tool_calls_and_file_touches(tmp_path):
    """Tool calls and file touches are stored alongside the response."""
    state = NousState(tmp_path)
    state.initialize()

    state.append_metric(
        "agent_response",
        conversation_id="c1",
        generation_id="gen-xyz",
        tool_calls=[
            {"tool_name": "Read", "file_path": "/src/main.py"},
            {"tool_name": "Write", "file_path": "/src/main.py"},
        ],
        file_touches=[
            {"file_path": "/src/main.py", "file_extension": "py", "operation": "read"},
            {"file_path": "/src/main.py", "file_extension": "py", "operation": "write"},
        ],
        tool_call_count=2,
    )

    tools = state.execute_query("SELECT * FROM tool_calls")
    assert len(tools) == 2
    assert tools[0]["tool_name"] == "Read"

    touches = state.execute_query("SELECT * FROM file_touches")
    assert len(touches) == 2
    assert touches[1]["operation"] == "write"


def test_migrate_from_json(tmp_path):
    """Legacy JSON files are migrated to SQLite on initialize()."""
    nous_dir = tmp_path / ".nous"
    nous_dir.mkdir()

    state_data = {
        "items": {
            "myproj/feature/auth": {
                "work_type": "feature",
                "phase": "exploration",
                "updated_at": "2026-01-01T00:00:00+00:00",
            }
        },
        "sessions": {},
        "conversation_map": {
            "conv-abc": "myproj/feature/auth",
        },
    }
    (nous_dir / "state.json").write_text(json.dumps(state_data))

    metrics_data = [
        {
            "event": "agent_response",
            "timestamp": "2026-01-01T01:00:00+00:00",
            "conversation_id": "conv-abc",
            "item_key": "myproj/feature/auth",
            "model": "claude-4.6",
            "input_tokens": 500,
            "output_tokens": 100,
        },
        {
            "event": "agent_response",
            "timestamp": "2026-01-01T02:00:00+00:00",
            "conversation_id": "conv-orphan",
            "model": "gpt-4",
        },
    ]
    (nous_dir / "metrics.json").write_text(json.dumps(metrics_data))

    state = NousState(tmp_path)
    state.initialize()

    assert (nous_dir / "nous.db").exists()
    assert (nous_dir / "state.json.bak").exists()
    assert (nous_dir / "metrics.json.bak").exists()
    assert not (nous_dir / "state.json").exists()
    assert not (nous_dir / "metrics.json").exists()

    assert state.get_phase("myproj/feature/auth") == "exploration"
    assert state.resolve_conversation("conv-abc") == "myproj/feature/auth"
    assert state.get_prompt_count("myproj/feature/auth") == 1

    all_responses = state.get_metrics()
    assert len(all_responses) == 2
