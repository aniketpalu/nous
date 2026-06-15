"""Tests for nous.templates — document scaffolding."""

from nous.models import WorkType
from nous.templates import (
    create_project,
    create_work_item,
    work_item_dir,
    list_documents,
)


def test_create_project(tmp_path):
    proj = create_project(tmp_path, "myproject")
    assert (proj / "technical" / "features").is_dir()
    assert (proj / "technical" / "bugfix").is_dir()
    assert (proj / "technical" / "playbooks").is_dir()
    assert (proj / "technical" / "knowledge").is_dir()


def test_work_item_dir_with_project(tmp_path):
    d = work_item_dir(tmp_path, WorkType.FEATURE, "auth", project="myproj")
    assert str(d).endswith("projects/myproj/technical/features/auth")


def test_work_item_dir_standalone(tmp_path):
    d = work_item_dir(tmp_path, WorkType.TASK, "cleanup")
    assert str(d).endswith("tasks/cleanup")


def test_create_feature(tmp_path):
    item_dir = create_work_item(tmp_path, WorkType.FEATURE, "auth", project="proj")

    assert (item_dir / "checkpoint.md").exists()
    assert (item_dir / "intent.md").exists()
    assert (item_dir / "exploration.md").exists()
    assert (item_dir / "architecture.md").exists()
    assert (item_dir / "tasks.md").exists()
    assert (item_dir / "implementation.md").exists()
    assert (item_dir / "tests.md").exists()
    assert (item_dir / "artifacts.md").exists()

    checkpoint = (item_dir / "checkpoint.md").read_text()
    assert "phase: intent" in checkpoint
    assert "prompt_count: 0" in checkpoint
    assert "auth" in checkpoint


def test_create_bugfix(tmp_path):
    item_dir = create_work_item(tmp_path, WorkType.BUGFIX, "crash", project="proj")

    assert (item_dir / "checkpoint.md").exists()
    assert (item_dir / "problem.md").exists()
    assert (item_dir / "investigation.md").exists()
    assert (item_dir / "fix_plan.md").exists()
    assert (item_dir / "fix_summary.md").exists()
    assert (item_dir / "tests.md").exists()

    problem = (item_dir / "problem.md").read_text()
    assert "crash" in problem


def test_create_task_standalone(tmp_path):
    item_dir = create_work_item(tmp_path, WorkType.TASK, "cleanup")
    assert str(item_dir).endswith("tasks/cleanup")
    assert (item_dir / "task.md").exists()
    assert (item_dir / "checkpoint.md").exists()


def test_create_research(tmp_path):
    item_dir = create_work_item(tmp_path, WorkType.RESEARCH, "caching", project="proj")
    assert (item_dir / "research.md").exists()
    assert (item_dir / "checkpoint.md").exists()


def test_create_review(tmp_path):
    item_dir = create_work_item(tmp_path, WorkType.REVIEW, "pr-42", project="proj")
    assert (item_dir / "review.md").exists()
    assert (item_dir / "checkpoint.md").exists()


def test_does_not_overwrite_existing(tmp_path):
    item_dir = create_work_item(tmp_path, WorkType.TASK, "mytask")
    (item_dir / "task.md").write_text("# Custom content\n")

    create_work_item(tmp_path, WorkType.TASK, "mytask")
    assert (item_dir / "task.md").read_text() == "# Custom content\n"


def test_list_documents():
    docs = list_documents(WorkType.FEATURE)
    assert "checkpoint.md" in docs
    assert "intent.md" in docs
    assert "artifacts.md" in docs


def test_checkpoint_frontmatter(tmp_path):
    item_dir = create_work_item(tmp_path, WorkType.FEATURE, "test-feat", project="proj")
    from nous.utils import read_yaml_frontmatter
    fm = read_yaml_frontmatter(item_dir / "checkpoint.md")
    assert fm["type"] == "feature"
    assert fm["name"] == "test-feat"
    assert fm["phase"] == "intent"
    assert fm["prompt_count"] == 0
