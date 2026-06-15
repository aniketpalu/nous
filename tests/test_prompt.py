"""Tests for nous.prompt — session and phase prompt assembly."""

from nous.models import WorkType, Phase
from nous.templates import create_work_item, create_project
from nous.prompt import build_session_prompt


def test_prompt_contains_context(tmp_path):
    create_project(tmp_path, "proj")
    create_work_item(tmp_path, WorkType.FEATURE, "auth", project="proj")

    prompt = build_session_prompt(
        tmp_path, WorkType.FEATURE, Phase.INTENT, "auth", project="proj",
    )

    assert "Project: proj" in prompt
    assert "Working on: auth" in prompt
    assert "Documents:" in prompt


def test_prompt_contains_phase_instructions(tmp_path):
    create_project(tmp_path, "proj")
    create_work_item(tmp_path, WorkType.FEATURE, "auth", project="proj")

    prompt = build_session_prompt(
        tmp_path, WorkType.FEATURE, Phase.EXPLORATION, "auth", project="proj",
    )

    assert "experiment" in prompt.lower() or "investigate" in prompt.lower()
    assert "Focus documents:" in prompt
    assert "exploration.md" in prompt


def test_prompt_has_no_phase_labels(tmp_path):
    """The agent should not see phase system labels."""
    create_work_item(tmp_path, WorkType.TASK, "cleanup")

    prompt = build_session_prompt(
        tmp_path, WorkType.TASK, Phase.INTENT, "cleanup",
    )

    assert "Phase.INTENT" not in prompt
    assert "phase_sequence" not in prompt


def test_prompt_standalone_item(tmp_path):
    create_work_item(tmp_path, WorkType.RESEARCH, "caching")

    prompt = build_session_prompt(
        tmp_path, WorkType.RESEARCH, Phase.QUESTION, "caching",
    )

    assert "Working on: caching" in prompt
    assert "(standalone)" in prompt or "caching" in prompt


def test_prompt_lists_persona(tmp_path):
    (tmp_path / "shared").mkdir(parents=True)
    (tmp_path / "shared" / "persona.md").write_text("# Preferences\n")
    create_work_item(tmp_path, WorkType.TASK, "mytask")

    prompt = build_session_prompt(
        tmp_path, WorkType.TASK, Phase.INTENT, "mytask",
    )

    assert "persona.md" in prompt


def test_prompt_lists_shared_playbooks(tmp_path):
    (tmp_path / "shared" / "playbooks").mkdir(parents=True)
    (tmp_path / "shared" / "playbooks" / "deploy.md").write_text("# Deploy\n")
    create_work_item(tmp_path, WorkType.TASK, "mytask")

    prompt = build_session_prompt(
        tmp_path, WorkType.TASK, Phase.INTENT, "mytask",
    )

    assert "deploy.md" in prompt
