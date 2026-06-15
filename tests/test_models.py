"""Tests for nous.models — domain types."""

from nous.models import WorkType, Phase, PhaseConfig, Lifecycle


def test_work_types_exist():
    assert WorkType.FEATURE.value == "feature"
    assert WorkType.BUGFIX.value == "bugfix"
    assert WorkType.TASK.value == "task"
    assert WorkType.RESEARCH.value == "research"
    assert WorkType.REVIEW.value == "review"


def test_shared_phases():
    assert Phase.COMPLETE.value == "complete"
    assert Phase.INVESTIGATION.value == "investigation"


def test_phase_config_construction():
    pc = PhaseConfig(
        phase=Phase.INTENT,
        focus_docs=["intent.md"],
        description="Define why this work is needed",
        rule_template="feature/intent.md.tmpl",
        done_criteria="Goal is clear",
    )
    assert pc.phase == Phase.INTENT
    assert pc.focus_docs == ["intent.md"]
    assert pc.rule_template == "feature/intent.md.tmpl"


def test_lifecycle_construction():
    pc1 = PhaseConfig(Phase.INTENT, ["intent.md"], "First", "t1", "done1")
    pc2 = PhaseConfig(Phase.EXPLORATION, ["exploration.md"], "Second", "t2", "done2")
    lc = Lifecycle(
        work_type=WorkType.FEATURE,
        phase_sequence=[pc1, pc2],
        documents=["intent.md", "exploration.md"],
    )
    assert lc.work_type == WorkType.FEATURE
    assert len(lc.phase_sequence) == 2
    assert len(lc.documents) == 2


def test_lifecycle_index_of():
    pc1 = PhaseConfig(Phase.INTENT, [], "", "", "")
    pc2 = PhaseConfig(Phase.EXPLORATION, [], "", "", "")
    pc3 = PhaseConfig(Phase.ARCHITECTURE, [], "", "", "")
    lc = Lifecycle(WorkType.FEATURE, [pc1, pc2, pc3], [])

    assert lc.index_of(Phase.INTENT) == 0
    assert lc.index_of(Phase.EXPLORATION) == 1
    assert lc.index_of(Phase.ARCHITECTURE) == 2
    assert lc.index_of(Phase.VERDICT) == -1


def test_lifecycle_is_promotion():
    pc1 = PhaseConfig(Phase.INTENT, [], "", "", "")
    pc2 = PhaseConfig(Phase.EXPLORATION, [], "", "", "")
    pc3 = PhaseConfig(Phase.ARCHITECTURE, [], "", "", "")
    lc = Lifecycle(WorkType.FEATURE, [pc1, pc2, pc3], [])

    assert lc.is_promotion(Phase.INTENT, Phase.EXPLORATION) is True
    assert lc.is_promotion(Phase.EXPLORATION, Phase.INTENT) is False
    assert lc.is_promotion(Phase.INTENT, Phase.INTENT) is False
