# AGENTS.md — Nous

This file tells AI coding agents how to work with Nous.

## What is Nous?

Nous is a structured engineering workflow system. It gives you persistent memory
across sessions, a methodology for working through problems, and metrics tracking
for every response you produce.

When working in a Nous-managed workspace, you follow a lifecycle: each work item
(feature, bugfix, task, research, review) progresses through defined phases, with
focused documentation at each step. Your checkpoint is your memory — read it first,
update it last.

## Setup

```bash
pip install -e .            # Core
pip install -e ".[ui]"      # With Streamlit dashboard
pip install -e ".[all]"     # Everything (includes Cursor SDK)
```

## CLI Commands

| Command | Purpose |
|---------|---------|
| `nous init <path>` | Initialize a workspace with directory structure and Cursor rules |
| `nous create <project>` | Create a new project under the workspace |
| `nous start <project> <work_type> <name>` | Start a work item and print the session prompt |
| `nous phase <project> <work_type> <name> <phase>` | Advance a work item to a new phase |
| `nous status [project] [work_type] [name]` | Show current state of work items |
| `nous bind <conversation_id> <project> <work_type> <name>` | Bind a Cursor conversation to a work item |
| `nous check` | Scan workspace docs for leaked credentials |
| `nous ui` | Launch the Streamlit dashboard |
| `nous hook-response` | Called automatically by Cursor after each agent response |

## Work Types and Lifecycles

### Feature
`intent → exploration → architecture → tasks → implementation → testing → complete`

Documents: checkpoint.md, intent.md, exploration.md, architecture.md, tasks.md,
implementation.md, tests.md, artifacts.md

### Bugfix
`problem → investigation → fix_plan → implementation → testing → complete`

Documents: checkpoint.md, problem.md, investigation.md, fix_plan.md,
fix_summary.md, tests.md

### Task
`intent → implementation → complete`

Documents: checkpoint.md, task.md

### Research
`question → investigation → synthesis → complete`

Documents: checkpoint.md, research.md

### Review
`reading → analysis → findings → verdict → complete`

Documents: checkpoint.md, review.md

## Workspace Structure

After `nous init`, a workspace looks like this:

```
workspace/
├── .nous/
│   └── nous.db              # SQLite database (metrics, state)
├── .cursor/
│   ├── rules/               # Generated .mdc rules (methodology, checkpoint, security)
│   └── hooks/               # afterAgentResponse hook for metrics capture
├── projects/
│   └── <project>/
│       └── technical/
│           ├── features/
│           ├── bugfix/
│           ├── tasks/
│           ├── research/
│           ├── reviews/
│           ├── playbooks/
│           ├── system/
│           └── knowledge/
└── shared/
    ├── playbooks/           # Cross-project reusable workflows
    ├── knowledge/           # Cross-project reference material
    └── persona.md           # User preferences and shortcuts
```

## Working Protocol

1. **Read checkpoint.md first** — it tells you the current phase, what to focus on,
   and which docs to read. Don't load everything upfront.

2. **Read shared/persona.md** — respect the user's shortcuts and preferences.

3. **Do the work. Update docs as you go** — don't defer writing. The doc update IS
   the work product.

4. **Use section-level links** — when referencing other docs, link to the specific
   section: `[[exploration#Spark Connect Findings]]` not just `[[exploration]]`.

5. **Update checkpoint.md at the end** — this is your memory for the next session.
   Include: what you accomplished, what to pick up next, which docs matter now.

## Documentation Rules

- Add code references to YAML frontmatter: `code_refs: [FeatureStore.apply]`
- Add cross-feature connections: `related: ["[[OIDC exploration#Token Validation]]"]`
- Never write credentials to docs. Use env var references: `$API_KEY`
- If you spot credentials in existing docs, warn the user.
- Suggest promoting reusable patterns to `shared/` — but don't move without approval.

## Contributing to Nous Itself

The framework code lives in `nous/`:

```
nous/
├── models.py          # WorkType, Phase, Lifecycle definitions
├── lifecycle.py       # Phase sequences and document lists per work type
├── state.py           # SQLite-backed state and metrics (NousState)
├── cli.py             # All CLI commands
├── prompt.py          # Session prompt assembly
├── rules.py           # Rule template loading and .mdc generation
├── templates.py       # Workspace scaffolding
├── security.py        # Credential pattern scanning
├── sdk.py             # Cursor SDK integration
├── migrate.py         # Workspace migration utilities
├── app.py             # Streamlit dashboard
├── utils.py           # Shared utilities (word count, hooks merge)
└── rule_templates/    # Jinja-less templates ({variable} substitution)
    ├── universal/     # Always-applied rules
    └── phases/        # Phase-specific instructions per work type
```

Run tests with:

```bash
python -m pytest tests/ -v
```
