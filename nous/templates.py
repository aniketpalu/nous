"""Document scaffolding for Nous: create projects, work items, and their files."""

from datetime import date, datetime
from pathlib import Path

from nous.models import WorkType, Phase
from nous.lifecycle import get_lifecycle


def _now_hhmm() -> str:
    return datetime.now().strftime("%H:%M")


def _frontmatter(doc_type: str, project: str | None = None,
                  name: str | None = None, code_refs: bool = False) -> str:
    """Generate YAML frontmatter block for a brain doc."""
    lines = ["---", f"type: {doc_type}"]
    if project:
        lines.append(f"project: {project}")
    if name:
        lines.append(f"name: {name}")
    if code_refs:
        lines.append("code_refs: []")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def _checkpoint(name: str, work_type: str, first_step: str,
                project: str | None = None, initial_phase: str = "intent") -> str:
    """Build a checkpoint.md string."""
    today = date.today().isoformat()
    now = _now_hhmm()
    fm_lines = [
        "---",
        f"type: {work_type}",
        f"name: {name}",
    ]
    if project:
        fm_lines.append(f"project: {project}")
    fm_lines.extend([
        f"phase: {initial_phase}",
        "prompt_count: 0",
        f"created: {today}",
        f"last_updated: {today} {now}",
        "code_refs: []",
        "related: []",
        "tags: []",
        "---",
    ])
    frontmatter = "\n".join(fm_lines)
    return (
        f"{frontmatter}\n\n"
        f"# Checkpoint\n\n"
        f"## Current Phase\n"
        f"{initial_phase}\n\n"
        f"## Last Updated\n"
        f"{today} {now}\n\n"
        f"## Prompt Count\n"
        f"0\n\n"
        f"## Summary\n"
        f"New {work_type} — no work done yet.\n\n"
        f"## Active Focus\n"
        f"{first_step}\n\n"
        f"## Next Steps\n"
        f"1. {first_step}\n\n"
        f"## Relevant Docs\n"
        f"- (none yet)\n\n"
        f"## Dependencies\n"
        f"- (none yet)\n\n"
        f"## Session Log\n"
        f"| # | Date | Time | Summary |\n"
        f"|---|------|------|---------|\n"
    )


# --- Document templates per work type ---

_FEATURE_DOCS = {
    "intent.md": lambda p, n: (
        _frontmatter("intent", p, n) +
        f"# Feature Intent\n\n"
        f"Feature: {n}\n\n"
        f"## Goal\n\n"
        f"## Why Needed\n\n"
        f"## Constraints\n\n"
        f"## Source Repositories\n\n"
        f"| Repo | Local Path | Branch |\n"
        f"|------|------------|--------|\n"
        f"| | | |\n\n"
        f"## Questions\n"
    ),
    "exploration.md": lambda p, n: (
        _frontmatter("exploration", p, n, code_refs=True) +
        "# Code Exploration\n\n"
        "## Relevant Modules\n\n"
        "## Current Flow\n\n"
        "## Observations\n"
    ),
    "architecture.md": lambda p, n: (
        _frontmatter("architecture", p, n, code_refs=True) +
        "# Architecture Decision\n\n"
        "## Options Considered\n\n"
        "## Selected Approach\n\n"
        "## Tradeoffs\n"
    ),
    "tasks.md": lambda p, n: (
        _frontmatter("tasks", p, n) +
        "# Task Breakdown\n\n"
        "## Overview\n\n"
        "## Tasks\n\n"
        "1.\n2.\n3.\n\n"
        "## Implementation Order\n"
    ),
    "implementation.md": lambda p, n: (
        _frontmatter("implementation", p, n, code_refs=True) +
        "# Implementation Summary\n\n"
        "## Files Changed\n\n"
        "## Code Flow\n\n"
        "## Design Decisions\n"
    ),
    "tests.md": lambda p, n: (
        _frontmatter("tests", p, n, code_refs=True) +
        "# Tests\n\n"
        "## Test Strategy\n\n"
        "## Test Cases\n\n"
        "## Edge Cases\n\n"
        "## Results\n"
    ),
    "artifacts.md": lambda p, n: (
        _frontmatter("artifacts", p, n) +
        "# Artifacts\n\n"
        "## GitHub Links\n\n"
        "- PR:\n- Issue:\n- Branch:\n\n"
        "## Config Examples\n\n"
        "## Other\n"
    ),
}

_BUGFIX_DOCS = {
    "problem.md": lambda p, n: (
        _frontmatter("problem", p, n) +
        f"# Bug Problem\n\nBug: {n}\n\n"
        "## Description\n\n"
        "## Expected Behavior\n\n"
        "## Actual Behavior\n"
    ),
    "investigation.md": lambda p, n: (
        _frontmatter("investigation", p, n, code_refs=True) +
        "# Investigation\n\n"
        "## Logs\n\n"
        "## Reproduction Steps\n\n"
        "## Observations\n"
    ),
    "fix_plan.md": lambda p, n: (
        _frontmatter("fix_plan", p, n, code_refs=True) +
        "# Fix Plan\n\n"
        "## Root Cause\n\n"
        "## Proposed Fix\n"
    ),
    "fix_summary.md": lambda p, n: (
        _frontmatter("fix_summary", p, n, code_refs=True) +
        "# Fix Summary\n\n"
        "## Files Changed\n\n"
        "## Reasoning\n"
    ),
    "tests.md": lambda p, n: (
        _frontmatter("tests", p, n, code_refs=True) +
        "# Tests\n\n"
        "## Test Strategy\n\n"
        "## Test Cases\n\n"
        "## Results\n"
    ),
}

_TASK_DOCS = {
    "task.md": lambda p, n: (
        _frontmatter("task", p, n, code_refs=True) +
        f"# Task: {n}\n\n"
        "## Goal\n\n"
        "## Notes\n\n"
        "## Outcome\n"
    ),
}

_RESEARCH_DOCS = {
    "research.md": lambda p, n: (
        _frontmatter("research", p, n, code_refs=True) +
        f"# Research: {n}\n\n"
        "## Question / Hypothesis\n\n"
        "## Approach\n\n"
        "## Findings\n\n"
        "## Conclusion\n\n"
        "## Reusable Knowledge\n"
    ),
}

_REVIEW_DOCS = {
    "review.md": lambda p, n: (
        _frontmatter("review", p, n, code_refs=True) +
        f"# Review: {n}\n\n"
        "## PR Link\n\n"
        "## Intent\n\n"
        "## Changes Summary\n\n"
        "## Impact Assessment\n\n"
        "## Edge Cases\n\n"
        "## Findings\n\n"
        "## Verdict\n"
    ),
}

_DOCS_BY_TYPE = {
    WorkType.FEATURE: _FEATURE_DOCS,
    WorkType.BUGFIX: _BUGFIX_DOCS,
    WorkType.TASK: _TASK_DOCS,
    WorkType.RESEARCH: _RESEARCH_DOCS,
    WorkType.REVIEW: _REVIEW_DOCS,
}

_FIRST_STEPS = {
    WorkType.FEATURE: "Fill out [[intent]]: goal, motivation, constraints",
    WorkType.BUGFIX: "Fill out [[problem]]: description, expected vs actual behavior",
    WorkType.TASK: "Define the goal: what needs to be done and why?",
    WorkType.RESEARCH: "Define the question: what are we trying to find out?",
    WorkType.REVIEW: "Read the material and capture initial observations",
}

_SUBDIRS = {
    WorkType.FEATURE: "features",
    WorkType.BUGFIX: "bugfix",
    WorkType.TASK: "tasks",
    WorkType.RESEARCH: "research",
    WorkType.REVIEW: "reviews",
}


def work_item_dir(root: Path, work_type: WorkType, name: str,
                  project: str | None = None) -> Path:
    """Compute the directory for a work item."""
    subdir = _SUBDIRS[work_type]
    if project:
        return root / "projects" / project / "technical" / subdir / name
    return root / subdir / name


def create_project(root: Path, project_name: str):
    """Create a project directory with technical subdirectories."""
    project_dir = root / "projects" / project_name / "technical"
    for subdir in ["features", "bugfix", "tasks", "research", "reviews",
                   "playbooks", "knowledge", "system"]:
        (project_dir / subdir).mkdir(parents=True, exist_ok=True)
    return project_dir.parent


def create_work_item(root: Path, work_type: WorkType, name: str,
                     project: str | None = None) -> Path:
    """Scaffold a work item with all its documents and checkpoint.

    Returns the created directory path.
    """
    item_dir = work_item_dir(root, work_type, name, project)
    item_dir.mkdir(parents=True, exist_ok=True)

    lifecycle = get_lifecycle(work_type)
    initial_phase = lifecycle.phase_sequence[0].phase.value

    doc_templates = _DOCS_BY_TYPE.get(work_type, {})
    for filename, builder in doc_templates.items():
        filepath = item_dir / filename
        if not filepath.exists():
            filepath.write_text(builder(project, name), encoding="utf-8")

    checkpoint_path = item_dir / "checkpoint.md"
    if not checkpoint_path.exists():
        first_step = _FIRST_STEPS.get(work_type, "Start working")
        checkpoint_path.write_text(
            _checkpoint(name, work_type.value, first_step, project, initial_phase),
            encoding="utf-8",
        )

    return item_dir


def list_documents(work_type: WorkType) -> list[str]:
    """List expected document names for a work type (including checkpoint)."""
    lifecycle = get_lifecycle(work_type)
    return lifecycle.documents
