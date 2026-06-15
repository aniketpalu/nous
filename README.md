# Nous

Structured engineering workflow system for AI-assisted development.

Nous gives AI coding agents a persistent memory and methodology. It tracks work items through lifecycle phases, captures metrics from every agent response, and generates context-aware prompts so agents always know where they left off.

## What it does

- **Lifecycle management** — features, bugfixes, tasks, research, and reviews each follow a defined phase progression with focused documentation at every step.
- **Persistent state** — SQLite-backed tracking of work items, conversations, phases, tool usage, and file touches across sessions.
- **Prompt generation** — builds session prompts with project context, phase instructions, and document references so agents start informed.
- **Cursor integration** — hooks into Cursor's `afterAgentResponse` event to automatically capture metrics from every agent turn.
- **Streamlit dashboard** — visual UI for managing work items, browsing conversations, exploring metrics, and running SQL queries against the database.
- **Rule templates** — generates `.mdc` rules that teach agents your methodology, checkpoint discipline, and security practices.

## Install

```bash
pip install -e .

# With UI support
pip install -e ".[ui]"

# With Cursor SDK support
pip install -e ".[sdk]"

# Everything
pip install -e ".[all]"
```

## Quick start

```bash
# Initialize a workspace
nous init /path/to/workspace

# Start working on a feature
nous start myproject feature auth-system

# Advance to the next phase
nous phase myproject feature auth-system exploration

# Launch the dashboard
nous ui
```

## How it works

1. `nous init` scaffolds a workspace with documentation structure and Cursor rules.
2. `nous start` generates a session prompt with project context and phase-specific instructions.
3. A Cursor hook (`afterAgentResponse`) calls `nous hook-response` after every agent turn to capture metrics — token usage, model, tool calls, file touches — into SQLite.
4. `nous phase` advances work through lifecycle stages, each with focused documentation and agent instructions.
5. `nous ui` launches a Streamlit dashboard for visual exploration of all captured data.

## Project structure

```
nous/
├── models.py          # Core data models (WorkType, Phase, etc.)
├── lifecycle.py       # Phase progressions and document definitions
├── state.py           # SQLite-backed state and metrics storage
├── cli.py             # Command-line interface
├── prompt.py          # Session prompt assembly
├── rules.py           # Rule template loading and generation
├── templates.py       # Workspace scaffolding
├── security.py        # Credential scanning
├── sdk.py             # Cursor SDK integration
├── migrate.py         # Workspace migration utilities
├── app.py             # Streamlit dashboard
├── utils.py           # Shared utilities
└── rule_templates/    # Methodology and phase instruction templates
    ├── universal/     # Always-applied rules (methodology, checkpoint, security)
    └── phases/        # Phase-specific instructions per work type
tests/                 # Test suite
pyproject.toml         # Package configuration
```

## Workspace structure (created by `nous init`)

```
your-workspace/
├── .nous/
│   └── nous.db            # SQLite database (metrics, state, conversations)
├── .cursor/
│   └── rules/             # Generated .mdc rules for Cursor
├── projects/
│   └── <project>/
│       └── technical/
│           └── features/  # Work item documentation
├── shared/
│   ├── playbooks/         # Reusable workflow guides
│   ├── knowledge/         # Reference material
│   └── persona.md         # User preferences and shortcuts
```

## Requirements

- Python 3.10+
- [Cursor](https://cursor.com) (for hook integration)
- Streamlit + Plotly (for `nous ui`)

## License

MIT
