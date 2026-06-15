"""Prompt assembly for Nous: build session context and phase instructions."""

from pathlib import Path

from nous.models import WorkType, Phase
from nous.lifecycle import get_lifecycle, get_phase_config
from nous.rules import generate_phase_instructions
from nous.templates import work_item_dir


def build_session_prompt(
    root: Path,
    work_type: WorkType,
    phase: Phase,
    name: str,
    project: str | None = None,
    user_templates: Path | None = None,
) -> str:
    """Build the full session prompt: context block + phase instructions.

    This is what gets injected into the agent's conversation.
    No phase labels or system metadata are visible — the agent sees
    natural working instructions.
    """
    context = _build_context_block(root, work_type, name, project)
    instructions = _build_phase_block(work_type, phase, name, project, user_templates)
    return f"{context}\n\n---\n\n{instructions}"


def _build_context_block(root: Path, work_type: WorkType,
                         name: str, project: str | None = None) -> str:
    """Session context: what you're working on, where docs live."""
    item_dir = work_item_dir(root, work_type, name, project)
    lifecycle = get_lifecycle(work_type)

    lines = []
    if project:
        lines.append(f"Project: {project}")
    lines.append(f"Working on: {name}")
    lines.append(f"Docs path: {item_dir}/")

    lines.append("\nDocuments:")
    for doc_name in lifecycle.documents:
        doc_path = item_dir / doc_name
        marker = "  " if doc_path.exists() else "  (not yet created) "
        lines.append(f"{marker}{item_dir}/{doc_name}")

    if project:
        project_tech = root / "projects" / project / "technical"
        _append_resource_list(lines, "Project playbooks", project_tech / "playbooks")
        _append_resource_list(lines, "Project knowledge", project_tech / "knowledge")

    _append_resource_list(lines, "Shared playbooks", root / "shared" / "playbooks")
    _append_resource_list(lines, "Shared knowledge", root / "shared" / "knowledge")

    persona = root / "shared" / "persona.md"
    if persona.is_file():
        lines.append("\nPersona: shared/persona.md")

    return "\n".join(lines)


def _append_resource_list(lines: list[str], label: str, directory: Path):
    """Append a list of markdown files from a directory if it exists."""
    if not directory.is_dir():
        return
    md_files = sorted(directory.glob("*.md"))
    if not md_files:
        return
    lines.append(f"\n{label}: {directory}/")
    for f in md_files:
        lines.append(f"  {f.name}")


def _build_phase_block(work_type: WorkType, phase: Phase, name: str,
                       project: str | None = None,
                       user_templates: Path | None = None) -> str:
    """Phase instructions — what the agent should focus on right now."""
    config = get_phase_config(work_type, phase)

    variables = {
        "project": project or "(standalone)",
        "feature": name,
        "bugfix": name,
        "task": name,
        "research": name,
        "review": name,
    }

    instructions = generate_phase_instructions(
        work_type, phase, variables, user_templates
    )

    focus_section = "Focus documents: " + ", ".join(config.focus_docs)

    return f"{instructions}\n\n{focus_section}"
