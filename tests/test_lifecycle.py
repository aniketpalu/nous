"""Tests for nous.lifecycle — phase definitions and lifecycle logic."""

from pathlib import Path

from nous.models import WorkType, Phase
from nous.lifecycle import (
    get_lifecycle,
    get_phase_config,
    get_phases_for,
    check_promotion,
    FEATURE_LIFECYCLE,
    BUGFIX_LIFECYCLE,
    TASK_LIFECYCLE,
    RESEARCH_LIFECYCLE,
    REVIEW_LIFECYCLE,
)


def test_every_work_type_has_lifecycle():
    for wt in WorkType:
        lc = get_lifecycle(wt)
        assert lc.work_type == wt
        assert len(lc.phase_sequence) > 0
        assert len(lc.documents) > 0


def test_every_lifecycle_ends_with_complete():
    for wt in WorkType:
        phases = get_phases_for(wt)
        assert phases[-1] == Phase.COMPLETE


def test_feature_phases():
    phases = get_phases_for(WorkType.FEATURE)
    assert phases == [
        Phase.INTENT, Phase.EXPLORATION, Phase.ARCHITECTURE,
        Phase.TASKS, Phase.IMPLEMENTATION, Phase.TESTING, Phase.COMPLETE,
    ]


def test_bugfix_phases():
    phases = get_phases_for(WorkType.BUGFIX)
    assert phases == [
        Phase.PROBLEM, Phase.INVESTIGATION, Phase.FIX_PLAN,
        Phase.IMPLEMENTATION, Phase.TESTING, Phase.COMPLETE,
    ]


def test_research_phases():
    phases = get_phases_for(WorkType.RESEARCH)
    assert phases == [
        Phase.QUESTION, Phase.INVESTIGATION, Phase.SYNTHESIS, Phase.COMPLETE,
    ]


def test_review_phases():
    phases = get_phases_for(WorkType.REVIEW)
    assert phases == [
        Phase.READING, Phase.ANALYSIS, Phase.FINDINGS,
        Phase.VERDICT, Phase.COMPLETE,
    ]


def test_task_phases():
    phases = get_phases_for(WorkType.TASK)
    assert phases == [Phase.INTENT, Phase.IMPLEMENTATION, Phase.COMPLETE]


def test_get_phase_config():
    pc = get_phase_config(WorkType.FEATURE, Phase.EXPLORATION)
    assert pc.phase == Phase.EXPLORATION
    assert "exploration.md" in pc.focus_docs
    assert pc.rule_template == "feature/exploration"


def test_get_phase_config_invalid():
    try:
        get_phase_config(WorkType.TASK, Phase.ARCHITECTURE)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_investigation_shared_between_bugfix_and_research():
    bugfix_phases = get_phases_for(WorkType.BUGFIX)
    research_phases = get_phases_for(WorkType.RESEARCH)
    assert Phase.INVESTIGATION in bugfix_phases
    assert Phase.INVESTIGATION in research_phases


def test_check_promotion_missing_doc(tmp_path):
    warnings = check_promotion(WorkType.FEATURE, Phase.INTENT, work_dir=tmp_path)
    assert any("does not exist" in w for w in warnings)


def test_check_promotion_thin_doc(tmp_path):
    (tmp_path / "intent.md").write_text("---\ntype: feature\n---\n\nToo short.\n")
    warnings = check_promotion(WorkType.FEATURE, Phase.INTENT, work_dir=tmp_path)
    assert any("very few words" in w for w in warnings)


def test_check_promotion_good_doc(tmp_path):
    content = "---\ntype: feature\n---\n\n" + " ".join(["word"] * 50) + "\n"
    (tmp_path / "intent.md").write_text(content)
    warnings = check_promotion(WorkType.FEATURE, Phase.INTENT, work_dir=tmp_path)
    assert warnings == []


def test_check_promotion_no_work_dir():
    warnings = check_promotion(WorkType.FEATURE, Phase.INTENT, work_dir=None)
    assert warnings == []


def test_every_phase_config_has_rule_template():
    """Every PhaseConfig references a rule template name."""
    for wt in WorkType:
        lc = get_lifecycle(wt)
        for pc in lc.phase_sequence:
            assert pc.rule_template, f"{wt.value}/{pc.phase.value} has no rule_template"


def test_rule_templates_exist_on_disk():
    """Every rule template referenced by a PhaseConfig has a corresponding file."""
    templates_dir = Path(__file__).parent.parent / "nous" / "rule_templates" / "phases"
    for wt in WorkType:
        lc = get_lifecycle(wt)
        for pc in lc.phase_sequence:
            tmpl_path = templates_dir / f"{pc.rule_template}.md.tmpl"
            assert tmpl_path.exists(), f"Missing template: {tmpl_path}"
