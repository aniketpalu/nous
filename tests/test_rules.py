"""Tests for nous.rules — rule template loading and generation."""

from pathlib import Path

from nous.models import WorkType, Phase
from nous.rules import (
    load_rule_template,
    render_template,
    load_universal_templates,
    generate_universal_rules,
    write_universal_rules,
    generate_phase_instructions,
)


def test_load_builtin_template():
    text = load_rule_template("universal/checkpoint")
    assert text is not None
    assert "checkpoint" in text.lower()


def test_load_missing_template():
    assert load_rule_template("nonexistent/template") is None


def test_user_override_takes_priority(tmp_path):
    override_dir = tmp_path / "overrides"
    override_path = override_dir / "universal" / "checkpoint.md.tmpl"
    override_path.parent.mkdir(parents=True)
    override_path.write_text("# Custom checkpoint rules\n")

    text = load_rule_template("universal/checkpoint", user_templates=override_dir)
    assert text == "# Custom checkpoint rules\n"


def test_render_template():
    tmpl = "Working on: {project} / {feature}"
    result = render_template(tmpl, {"project": "nous", "feature": "cli"})
    assert result == "Working on: nous / cli"


def test_render_template_no_vars():
    tmpl = "No variables here."
    assert render_template(tmpl, {}) == "No variables here."


def test_load_universal_templates():
    templates = load_universal_templates()
    assert len(templates) == 4


def test_generate_universal_rules():
    text = generate_universal_rules()
    assert "checkpoint" in text.lower()
    assert "security" in text.lower()


def test_write_universal_rules(tmp_path):
    out = tmp_path / "rules"
    write_universal_rules(out)
    assert (out / "nous-methodology.mdc").exists()
    assert (out / "nous-checkpoint.mdc").exists()
    assert (out / "nous-security.mdc").exists()
    assert (out / "nous-evolution.mdc").exists()

    methodology = (out / "nous-methodology.mdc").read_text()
    assert "alwaysApply: true" in methodology
    assert "How to Work" in methodology


def test_generate_phase_instructions():
    instructions = generate_phase_instructions(
        WorkType.FEATURE,
        Phase.EXPLORATION,
        {"project": "nous", "feature": "cli"},
    )
    assert "nous" in instructions
    assert "cli" in instructions
    assert "experiment" in instructions.lower() or "investigate" in instructions.lower()


def test_generate_phase_instructions_no_conclusive_language():
    """Phase instructions should use present continuous, not conclusive verbs."""
    for wt in WorkType:
        from nous.lifecycle import get_lifecycle
        lc = get_lifecycle(wt)
        for pc in lc.phase_sequence:
            instructions = generate_phase_instructions(
                wt, pc.phase, {"project": "test", "feature": "test",
                               "bugfix": "test", "task": "test",
                               "research": "test", "review": "test"},
            )
            lower = instructions.lower()
            for word in ["confirm that", "complete the", "finish the"]:
                assert word not in lower, (
                    f"{wt.value}/{pc.phase.value} contains conclusive language: '{word}'"
                )


def test_user_override_phase_template(tmp_path):
    override_dir = tmp_path / "overrides"
    phase_path = override_dir / "phases" / "feature" / "intent.md.tmpl"
    phase_path.parent.mkdir(parents=True)
    phase_path.write_text("# Custom intent: {project}\n")

    instructions = generate_phase_instructions(
        WorkType.FEATURE,
        Phase.INTENT,
        {"project": "custom"},
        user_templates=override_dir,
    )
    assert "Custom intent: custom" in instructions
