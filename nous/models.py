"""Domain types for Nous: work types, phases, lifecycle definitions."""

from dataclasses import dataclass, field
from enum import Enum


class WorkType(Enum):
    FEATURE = "feature"
    BUGFIX = "bugfix"
    TASK = "task"
    RESEARCH = "research"
    REVIEW = "review"


class Phase(Enum):
    # Shared across multiple work types
    COMPLETE = "complete"
    INVESTIGATION = "investigation"

    # Feature phases
    INTENT = "intent"
    EXPLORATION = "exploration"
    ARCHITECTURE = "architecture"
    TASKS = "tasks"
    IMPLEMENTATION = "implementation"
    TESTING = "testing"

    # Bugfix phases
    PROBLEM = "problem"
    FIX_PLAN = "fix_plan"

    # Research phases
    QUESTION = "question"
    SYNTHESIS = "synthesis"

    # Review phases
    READING = "reading"
    ANALYSIS = "analysis"
    FINDINGS = "findings"
    VERDICT = "verdict"


@dataclass
class PhaseConfig:
    phase: Phase
    focus_docs: list[str]
    description: str
    rule_template: str
    done_criteria: str  # displayed to USER only, NEVER to agent


@dataclass
class Lifecycle:
    work_type: WorkType
    phase_sequence: list[PhaseConfig]
    documents: list[str]

    def index_of(self, phase: Phase) -> int:
        """Position of a phase in the sequence. -1 if not found."""
        for i, pc in enumerate(self.phase_sequence):
            if pc.phase == phase:
                return i
        return -1

    def is_promotion(self, current: Phase, target: Phase) -> bool:
        """True if target comes after current in the recommended sequence."""
        ci = self.index_of(current)
        ti = self.index_of(target)
        if ci == -1 or ti == -1:
            return False
        return ti > ci
