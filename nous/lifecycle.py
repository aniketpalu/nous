"""Phase definitions and lifecycle logic for each work type."""

from nous.models import WorkType, Phase, PhaseConfig, Lifecycle
from nous.utils import count_words


FEATURE_LIFECYCLE = Lifecycle(
    work_type=WorkType.FEATURE,
    phase_sequence=[
        PhaseConfig(
            phase=Phase.INTENT,
            focus_docs=["intent.md"],
            description="Define why this work is needed and what success looks like",
            rule_template="feature/intent",
            done_criteria="Goal, scope, and success criteria are captured",
        ),
        PhaseConfig(
            phase=Phase.EXPLORATION,
            focus_docs=["exploration.md", "intent.md"],
            description="Investigate the problem space, run experiments, gather evidence",
            rule_template="feature/exploration",
            done_criteria="Key findings and constraints documented with evidence",
        ),
        PhaseConfig(
            phase=Phase.ARCHITECTURE,
            focus_docs=["architecture.md", "exploration.md", "intent.md"],
            description="Design the solution based on exploration findings",
            rule_template="feature/architecture",
            done_criteria="Architecture with tradeoffs and decisions documented",
        ),
        PhaseConfig(
            phase=Phase.TASKS,
            focus_docs=["tasks.md", "architecture.md"],
            description="Break the architecture into concrete implementation steps",
            rule_template="feature/tasks",
            done_criteria="Task list with dependencies and ordering",
        ),
        PhaseConfig(
            phase=Phase.IMPLEMENTATION,
            focus_docs=["implementation.md", "tasks.md", "architecture.md"],
            description="Build the solution following the task breakdown",
            rule_template="feature/implementation",
            done_criteria="Working code matching the architecture",
        ),
        PhaseConfig(
            phase=Phase.TESTING,
            focus_docs=["tests.md", "intent.md", "implementation.md"],
            description="Verify the implementation against the original intent",
            rule_template="feature/testing",
            done_criteria="Tests pass and intent requirements verified",
        ),
        PhaseConfig(
            phase=Phase.COMPLETE,
            focus_docs=["artifacts.md"],
            description="Document final artifacts and outcomes",
            rule_template="feature/complete",
            done_criteria="Artifacts documented, work item closed",
        ),
    ],
    documents=[
        "checkpoint.md", "intent.md", "exploration.md", "architecture.md",
        "tasks.md", "implementation.md", "tests.md", "artifacts.md",
    ],
)


BUGFIX_LIFECYCLE = Lifecycle(
    work_type=WorkType.BUGFIX,
    phase_sequence=[
        PhaseConfig(
            phase=Phase.PROBLEM,
            focus_docs=["problem.md"],
            description="Capture the bug symptoms, reproduction steps, and impact",
            rule_template="bugfix/problem",
            done_criteria="Bug clearly described with reproduction steps",
        ),
        PhaseConfig(
            phase=Phase.INVESTIGATION,
            focus_docs=["investigation.md", "problem.md"],
            description="Dig into root cause through tracing, logging, and experiments",
            rule_template="bugfix/investigation",
            done_criteria="Root cause identified with evidence",
        ),
        PhaseConfig(
            phase=Phase.FIX_PLAN,
            focus_docs=["fix_plan.md", "investigation.md"],
            description="Design the fix approach and assess risk",
            rule_template="bugfix/fix_plan",
            done_criteria="Fix approach documented with risk assessment",
        ),
        PhaseConfig(
            phase=Phase.IMPLEMENTATION,
            focus_docs=["fix_summary.md", "fix_plan.md"],
            description="Apply the fix following the plan",
            rule_template="bugfix/implementation",
            done_criteria="Fix applied and described in fix_summary",
        ),
        PhaseConfig(
            phase=Phase.TESTING,
            focus_docs=["tests.md", "problem.md", "fix_summary.md"],
            description="Verify the fix resolves the original problem",
            rule_template="bugfix/testing",
            done_criteria="Regression test proves bug is fixed",
        ),
        PhaseConfig(
            phase=Phase.COMPLETE,
            focus_docs=["fix_summary.md"],
            description="Document the fix outcome",
            rule_template="bugfix/complete",
            done_criteria="Fix documented and closed",
        ),
    ],
    documents=[
        "checkpoint.md", "problem.md", "investigation.md",
        "fix_plan.md", "fix_summary.md", "tests.md",
    ],
)


TASK_LIFECYCLE = Lifecycle(
    work_type=WorkType.TASK,
    phase_sequence=[
        PhaseConfig(
            phase=Phase.INTENT,
            focus_docs=["task.md"],
            description="Define the goal and scope of this task",
            rule_template="task/intent",
            done_criteria="Goal and acceptance criteria defined",
        ),
        PhaseConfig(
            phase=Phase.IMPLEMENTATION,
            focus_docs=["task.md"],
            description="Execute the task",
            rule_template="task/implementation",
            done_criteria="Task completed per acceptance criteria",
        ),
        PhaseConfig(
            phase=Phase.COMPLETE,
            focus_docs=["task.md"],
            description="Record the outcome",
            rule_template="task/complete",
            done_criteria="Outcome documented in task.md",
        ),
    ],
    documents=["checkpoint.md", "task.md"],
)


RESEARCH_LIFECYCLE = Lifecycle(
    work_type=WorkType.RESEARCH,
    phase_sequence=[
        PhaseConfig(
            phase=Phase.QUESTION,
            focus_docs=["research.md"],
            description="Frame the research question and approach",
            rule_template="research/question",
            done_criteria="Clear question with planned approach",
        ),
        PhaseConfig(
            phase=Phase.INVESTIGATION,
            focus_docs=["research.md"],
            description="Gather evidence, run experiments, explore the space",
            rule_template="research/investigation",
            done_criteria="Evidence gathered and documented",
        ),
        PhaseConfig(
            phase=Phase.SYNTHESIS,
            focus_docs=["research.md"],
            description="Synthesize findings into conclusions",
            rule_template="research/synthesis",
            done_criteria="Conclusion drawn from evidence",
        ),
        PhaseConfig(
            phase=Phase.COMPLETE,
            focus_docs=["research.md"],
            description="Finalize the research document",
            rule_template="research/complete",
            done_criteria="Research question answered",
        ),
    ],
    documents=["checkpoint.md", "research.md"],
)


REVIEW_LIFECYCLE = Lifecycle(
    work_type=WorkType.REVIEW,
    phase_sequence=[
        PhaseConfig(
            phase=Phase.READING,
            focus_docs=["review.md"],
            description="Read and understand the material being reviewed",
            rule_template="review/reading",
            done_criteria="Material understood, initial notes taken",
        ),
        PhaseConfig(
            phase=Phase.ANALYSIS,
            focus_docs=["review.md"],
            description="Assess impact, assumptions, edge cases, and gaps",
            rule_template="review/analysis",
            done_criteria="Analysis of impact and edge cases documented",
        ),
        PhaseConfig(
            phase=Phase.FINDINGS,
            focus_docs=["review.md"],
            description="Organize findings into a structured review",
            rule_template="review/findings",
            done_criteria="Findings organized for verdict",
        ),
        PhaseConfig(
            phase=Phase.VERDICT,
            focus_docs=["review.md"],
            description="Present findings — verdict is set by the user",
            rule_template="review/verdict",
            done_criteria="User has set their verdict",
        ),
        PhaseConfig(
            phase=Phase.COMPLETE,
            focus_docs=["review.md"],
            description="Review is closed",
            rule_template="review/complete",
            done_criteria="Review closed",
        ),
    ],
    documents=["checkpoint.md", "review.md"],
)


_LIFECYCLES = {
    WorkType.FEATURE: FEATURE_LIFECYCLE,
    WorkType.BUGFIX: BUGFIX_LIFECYCLE,
    WorkType.TASK: TASK_LIFECYCLE,
    WorkType.RESEARCH: RESEARCH_LIFECYCLE,
    WorkType.REVIEW: REVIEW_LIFECYCLE,
}


def get_lifecycle(work_type: WorkType) -> Lifecycle:
    """Get the lifecycle definition for a work type."""
    return _LIFECYCLES[work_type]


def get_phase_config(work_type: WorkType, phase: Phase) -> PhaseConfig:
    """Look up the PhaseConfig for a given work type and phase.

    Raises ValueError if the phase is not part of this work type's lifecycle.
    """
    lifecycle = get_lifecycle(work_type)
    for pc in lifecycle.phase_sequence:
        if pc.phase == phase:
            return pc
    raise ValueError(f"Phase {phase.value} is not part of {work_type.value} lifecycle")


def get_phases_for(work_type: WorkType) -> list[Phase]:
    """Ordered list of phases for a work type."""
    lifecycle = get_lifecycle(work_type)
    return [pc.phase for pc in lifecycle.phase_sequence]


def check_promotion(work_type: WorkType, current_phase: Phase, work_dir=None):
    """Check if the current phase's focus docs have meaningful content.

    Returns a list of warning strings for empty/thin docs.
    Does NOT block promotion — just provides soft signals.
    """
    if work_dir is None:
        return []

    config = get_phase_config(work_type, current_phase)
    warnings = []

    for doc_name in config.focus_docs:
        doc_path = work_dir / doc_name
        if not doc_path.exists():
            warnings.append(f"{doc_name} does not exist yet")
        elif count_words(doc_path) < 20:
            warnings.append(f"{doc_name} has very few words ({count_words(doc_path)})")

    return warnings
