"""Migration from brain.py to Nous: generate state.json from existing checkpoints."""

import re
from pathlib import Path

from nous.models import WorkType, Phase
from nous.state import NousState
from nous.utils import read_yaml_frontmatter


_TYPE_MAP = {
    "feature": WorkType.FEATURE,
    "bugfix": WorkType.BUGFIX,
    "task": WorkType.TASK,
    "research": WorkType.RESEARCH,
    "review": WorkType.REVIEW,
}

_PHASE_MAP = {p.value: p for p in Phase}

_SUBDIR_TYPE = {
    "features": "feature",
    "bugfix": "bugfix",
    "tasks": "task",
    "research": "research",
    "reviews": "review",
}


def discover_checkpoints(root: Path) -> list[dict]:
    """Find all checkpoint.md files and extract their metadata.

    Returns a list of dicts with: path, project, work_type, name, phase.
    """
    found = []

    for checkpoint in root.rglob("checkpoint.md"):
        rel = checkpoint.relative_to(root)
        parts = rel.parts

        fm = read_yaml_frontmatter(checkpoint)
        if not fm:
            continue

        item_type = fm.get("type", "")
        item_name = fm.get("name", "")
        phase_str = fm.get("phase", "")
        project = fm.get("project", "")

        if not item_type or not phase_str:
            if len(parts) >= 5 and parts[0] == "projects":
                project = project or parts[1]
                subdir = parts[3] if len(parts) > 3 else ""
                item_type = item_type or _SUBDIR_TYPE.get(subdir, "")
                item_name = item_name or parts[4] if len(parts) > 4 else ""

        if not item_type:
            continue

        found.append({
            "path": str(checkpoint),
            "project": project,
            "work_type": item_type,
            "name": item_name or checkpoint.parent.name,
            "phase": phase_str,
        })

    return found


def migrate(root: Path, dry_run: bool = False) -> list[str]:
    """Migrate existing brain docs to Nous state.

    Returns a list of action descriptions. If dry_run is True,
    state is not actually written.
    """
    state = NousState(root)
    if not dry_run:
        state.initialize()

    checkpoints = discover_checkpoints(root)
    actions = []

    for cp in checkpoints:
        work_type_str = cp["work_type"]
        phase_str = cp["phase"]
        project = cp["project"]
        name = cp["name"]

        wt = _TYPE_MAP.get(work_type_str)
        if not wt:
            actions.append(f"SKIP {cp['path']}: unknown type '{work_type_str}'")
            continue

        phase = _PHASE_MAP.get(phase_str)
        if not phase:
            actions.append(f"SKIP {cp['path']}: unknown phase '{phase_str}'")
            continue

        item_key = f"{project}/{work_type_str}/{name}" if project else f"{work_type_str}/{name}"
        actions.append(f"IMPORT {item_key} → {phase_str}")

        if not dry_run:
            state.set_phase(item_key, wt, phase)

    return actions


def main():
    """CLI entry point for migration."""
    import argparse

    parser = argparse.ArgumentParser(description="Migrate brain docs to Nous")
    parser.add_argument("--root", default=".", help="Brain root directory")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done")
    args = parser.parse_args()

    root = Path(args.root)
    actions = migrate(root, dry_run=args.dry_run)

    mode = "DRY RUN" if args.dry_run else "MIGRATED"
    print(f"\n  Nous Migration ({mode})\n")
    for action in actions:
        print(f"  {action}")
    print(f"\n  Total: {len(actions)} items\n")


if __name__ == "__main__":
    main()
