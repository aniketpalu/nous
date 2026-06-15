"""Rule generation for Nous: load templates, render with variables, generate rules."""

from pathlib import Path

from nous.models import WorkType, Phase
from nous.lifecycle import get_phase_config


_BUILTIN_TEMPLATES = Path(__file__).parent / "rule_templates"


def _template_path(template_name: str, user_templates: Path | None = None) -> Path | None:
    """Find a template file. User override takes priority over built-in."""
    filename = f"{template_name}.md.tmpl"

    if user_templates:
        user_path = user_templates / filename
        if user_path.exists():
            return user_path

    builtin_path = _BUILTIN_TEMPLATES / filename
    if builtin_path.exists():
        return builtin_path

    return None


def load_rule_template(template_name: str, user_templates: Path | None = None) -> str | None:
    """Load a rule template by name. User override > built-in. Returns None if not found."""
    path = _template_path(template_name, user_templates)
    if path is None:
        return None
    return path.read_text(encoding="utf-8")


def render_template(template_text: str, variables: dict) -> str:
    """Render a template by substituting {variable} placeholders."""
    result = template_text
    for key, value in variables.items():
        result = result.replace(f"{{{key}}}", str(value))
    return result


_MDC_FRONTMATTER = "---\nalwaysApply: true\n---\n\n"

_UNIVERSAL_RULES = {
    "universal/methodology": "nous-methodology.mdc",
    "universal/checkpoint": "nous-checkpoint.mdc",
    "universal/security": "nous-security.mdc",
    "universal/evolution": "nous-evolution.mdc",
}


def load_universal_templates(user_templates: Path | None = None) -> list[str]:
    """Load all universal rule templates."""
    templates = []
    for name in _UNIVERSAL_RULES:
        text = load_rule_template(name, user_templates)
        if text:
            templates.append(text)
    return templates


def generate_universal_rules(user_templates: Path | None = None) -> str:
    """Generate combined universal rules text."""
    templates = load_universal_templates(user_templates)
    return "\n\n".join(templates)


def write_universal_rules(output_dir: Path, user_templates: Path | None = None):
    """Write universal rules as .mdc files with alwaysApply frontmatter."""
    output_dir.mkdir(parents=True, exist_ok=True)
    for template_name, filename in _UNIVERSAL_RULES.items():
        text = load_rule_template(template_name, user_templates)
        if text:
            (output_dir / filename).write_text(
                _MDC_FRONTMATTER + text, encoding="utf-8",
            )


def generate_phase_instructions(
    work_type: WorkType,
    phase: Phase,
    variables: dict,
    user_templates: Path | None = None,
) -> str:
    """Generate phase-specific instructions for an agent.

    Variables should include: project, feature/bugfix/task/research/review name.
    Returns rendered template text — no phase labels or system metadata.
    """
    config = get_phase_config(work_type, phase)
    template_name = f"phases/{config.rule_template}"
    template_text = load_rule_template(template_name, user_templates)

    if template_text is None:
        return f"You are working on the {phase.value} phase."

    return render_template(template_text, variables)
