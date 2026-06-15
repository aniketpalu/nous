"""Nous Dashboard — Streamlit UI for project tracking, conversation binding, and metrics."""

import os
from pathlib import Path
from collections import defaultdict

import streamlit as st

from nous.state import NousState, _make_item_key
from nous.models import WorkType, Phase
from nous.lifecycle import get_lifecycle, get_phases_for
from nous.templates import create_project, create_work_item
from nous.prompt import build_session_prompt
from nous.rules import write_universal_rules
from nous.utils import merge_hooks_json
from nous.sdk import sdk_ready, start_agent


def get_root() -> Path:
    root_env = os.environ.get("NOUS_ROOT")
    if root_env:
        return Path(root_env)
    cwd = Path.cwd()
    for parent in [cwd, *cwd.parents]:
        if (parent / ".nous").is_dir() or (parent / "projects").is_dir():
            return parent
    return cwd


ROOT = get_root()
STATE = NousState(ROOT)


def _parse_item_key(item_key: str, work_type: str) -> tuple[str | None, str]:
    """Parse 'project/type/name' or 'type/name' into (project, name)."""
    parts = item_key.split("/")
    if len(parts) == 3:
        return parts[0], parts[2]
    elif len(parts) == 2:
        return None, parts[1]
    return None, item_key

st.set_page_config(page_title="Nous", page_icon="◉", layout="wide")


# --- Schema reference for SQL Explorer ---

_SCHEMA_REFERENCE = """
**work_items** — Tracked work items
| Column | Type | Description |
|--------|------|-------------|
| `project` | TEXT PK | Project name (empty if standalone) |
| `work_type` | TEXT PK | feature, bugfix, task, research, review |
| `name` | TEXT PK | Item name |
| `current_phase` | TEXT | Current lifecycle phase |
| `created_at` | TEXT | ISO timestamp |
| `updated_at` | TEXT | ISO timestamp |

**conversations** — Cursor chat conversations
| Column | Type | Description |
|--------|------|-------------|
| `conversation_id` | TEXT PK | UUID from Cursor |
| `project` | TEXT | Bound project (empty if unbound) |
| `work_type` | TEXT | Bound work type |
| `name` | TEXT | Bound item name |
| `first_seen_at` | TEXT | First response timestamp |
| `last_seen_at` | TEXT | Latest response timestamp |
| `cursor_version` | TEXT | Cursor version string |
| `workspace_root` | TEXT | Workspace path |
| `user_email` | TEXT | User email |
| `transcript_path` | TEXT | Path to NDJSON transcript |
| `total_turns` | INTEGER | Response count |

**responses** — Individual agent responses (one row per hook fire)
| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `conversation_id` | TEXT FK | Links to conversations |
| `generation_id` | TEXT UNIQUE | Dedup key from Cursor |
| `project` | TEXT | Denormalized from binding |
| `work_type` | TEXT | Denormalized from binding |
| `name` | TEXT | Denormalized from binding |
| `phase` | TEXT | Phase at time of response |
| `timestamp` | TEXT | ISO timestamp |
| `model` | TEXT | Model name (e.g. claude-4.6-opus) |
| `input_tokens` | INTEGER | Prompt tokens |
| `output_tokens` | INTEGER | Completion tokens |
| `cache_read_tokens` | INTEGER | Cached prompt tokens |
| `cache_write_tokens` | INTEGER | New cache tokens |
| `turn_number` | INTEGER | Turn index in conversation |
| `prompt_chars` | INTEGER | User prompt character count |
| `prompt_preview` | TEXT | First 200 chars of prompt |
| `response_chars` | INTEGER | Response character count |
| `response_preview` | TEXT | First 200 chars of response |
| `tool_call_count` | INTEGER | Number of tool calls |

**tool_calls** — Tools invoked per response
| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `response_id` | INTEGER FK | Links to responses |
| `tool_name` | TEXT | Read, Write, StrReplace, Grep, etc. |
| `file_path` | TEXT | File operated on (nullable) |

**file_touches** — Deduplicated file operations per response
| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `response_id` | INTEGER FK | Links to responses |
| `file_path` | TEXT | File path |
| `file_extension` | TEXT | Extension (py, ts, md, etc.) |
| `operation` | TEXT | read, write, edit, search |

**phase_history** — Phase transitions with effort tracking
| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER PK | Auto-increment |
| `project` | TEXT FK | Links to work_items |
| `work_type` | TEXT FK | Links to work_items |
| `name` | TEXT FK | Links to work_items |
| `from_phase` | TEXT | Previous phase (NULL for creation) |
| `to_phase` | TEXT | New phase |
| `changed_at` | TEXT | ISO timestamp |
| `responses_at_change` | INTEGER | Cumulative responses when phase changed |

**commits** — Synced from Cursor ai-code-tracking
| Column | Type | Description |
|--------|------|-------------|
| `commit_hash` | TEXT PK | Git commit hash |
| `branch_name` | TEXT PK | Branch name |
| `lines_added` | INTEGER | Total lines added |
| `lines_deleted` | INTEGER | Total lines deleted |
| `ai_percentage` | REAL | Percentage of AI-generated code |
| `commit_message` | TEXT | Commit message |
| `commit_date` | TEXT | Commit timestamp |
| `synced_at` | TEXT | When nous synced this row |
""".strip()


def page_dashboard():
    st.header("Dashboard")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        if st.button("Initialize Nous"):
            STATE.initialize()
            rules_dir = ROOT / ".cursor" / "rules"
            write_universal_rules(rules_dir)
            hooks_path = ROOT / ".cursor" / "hooks.json"
            merge_hooks_json(hooks_path, "afterAgentResponse", "nous hook response")
            st.success("Initialized!")
            st.rerun()
        return

    items = STATE.list_items()
    if not items:
        st.info("No tracked work items yet. Create one from the sidebar.")
        return

    item_stats_rows = STATE.execute_query("""
        SELECT
            r.project, r.work_type, r.name,
            COUNT(*) as response_count,
            COALESCE(SUM(r.input_tokens), 0) as total_input,
            COALESCE(SUM(r.output_tokens), 0) as total_output,
            COALESCE(SUM(r.cache_read_tokens), 0) as total_cache_read,
            COUNT(DISTINCT r.conversation_id) as conv_count,
            GROUP_CONCAT(DISTINCT r.model) as models
        FROM responses r
        WHERE r.name != ''
        GROUP BY r.project, r.work_type, r.name
    """)

    stat_lookup = {}
    for row in item_stats_rows:
        key = _make_item_key(row["project"], row["work_type"], row["name"])
        stat_lookup[key] = row

    cols = st.columns([2, 1, 1, 1, 1, 1, 1, 1])
    cols[0].markdown("**Project**")
    cols[1].markdown("**Type**")
    cols[2].markdown("**Name**")
    cols[3].markdown("**Phase**")
    cols[4].markdown("**Responses**")
    cols[5].markdown("**Input Tokens**")
    cols[6].markdown("**Output Tokens**")
    cols[7].markdown("**Model**")

    for key, info in items.items():
        s = stat_lookup.get(key, {})
        project, name = _parse_item_key(key, info["work_type"])
        cols = st.columns([2, 1, 1, 1, 1, 1, 1, 1])
        cols[0].write(project or "—")
        cols[1].write(info["work_type"])
        cols[2].write(name)
        cols[3].write(info["phase"])
        cols[4].write(s.get("response_count", 0))
        cols[5].write(f"{s.get('total_input', 0):,}")
        cols[6].write(f"{s.get('total_output', 0):,}")
        models = s.get("models", "")
        cols[7].write(models if models else "—")

    st.divider()

    totals = STATE.execute_query("""
        SELECT
            COUNT(*) as total_responses,
            COALESCE(SUM(output_tokens), 0) as total_output,
            COALESCE(SUM(input_tokens), 0) as total_input,
            COALESCE(SUM(tool_call_count), 0) as total_tools
        FROM responses
    """)
    t = totals[0] if totals else {}

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Items", len(items))
    m2.metric("Total Responses", t.get("total_responses", 0))
    m3.metric("Output Tokens", f"{t.get('total_output', 0):,}")
    m4.metric("Input Tokens", f"{t.get('total_input', 0):,}")


def page_conversations():
    st.header("Conversations")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        return

    items = STATE.list_items()

    conv_rows = STATE.execute_query("""
        SELECT
            r.conversation_id,
            c.project, c.work_type, c.name,
            COUNT(*) as response_count,
            MIN(r.timestamp) as first_seen,
            MAX(r.timestamp) as last_seen,
            COALESCE(SUM(r.output_tokens), 0) as total_output,
            GROUP_CONCAT(DISTINCT r.model) as models,
            MAX(r.response_preview) as preview
        FROM responses r
        LEFT JOIN conversations c ON r.conversation_id = c.conversation_id
        GROUP BY r.conversation_id
        ORDER BY last_seen DESC
    """)

    if not conv_rows:
        st.info("No conversations recorded yet. Start working and the hook will capture them.")
        return

    unbound = [r for r in conv_rows if not r.get("name")]
    bound = [r for r in conv_rows if r.get("name")]

    view = st.radio("View", ["All Conversations", "Grouped by Item"], horizontal=True)

    if view == "Grouped by Item":
        _render_conversations_grouped(bound, unbound, items)
    else:
        _render_conversations_flat(bound, unbound, items)


def _render_conversations_flat(bound, unbound, items):
    """Flat list: unbound first, then bound."""
    if unbound:
        st.subheader(f"Unbound ({len(unbound)})")
        st.caption("These conversations are not associated with any work item yet.")
        _render_unbound_cards(unbound, items)

    if bound:
        st.subheader(f"Bound ({len(bound)})")
        for row in bound:
            _render_bound_card(row)


def _render_conversations_grouped(bound, unbound, items):
    """Conversations grouped by work item."""
    if unbound:
        st.subheader(f"Unbound ({len(unbound)})")
        st.caption("These conversations are not associated with any work item yet.")
        _render_unbound_cards(unbound, items)

    if bound:
        grouped = defaultdict(list)
        for row in bound:
            key = _make_item_key(row.get("project", ""), row.get("work_type", ""), row.get("name", ""))
            grouped[key].append(row)

        for item_key in sorted(grouped.keys()):
            convs = grouped[item_key]
            total_responses = sum(c["response_count"] for c in convs)
            total_output = sum(c["total_output"] for c in convs)

            st.subheader(f"{item_key}")
            st.caption(f"{len(convs)} conversations  ·  {total_responses} responses  ·  {total_output:,} output tokens")

            for row in convs:
                _render_bound_card(row)


def _render_unbound_cards(unbound, items):
    item_keys = list(items.keys())
    if not item_keys:
        st.warning("No work items to bind to. Create one first.")
        return

    for row in unbound:
        cid = row["conversation_id"]
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(
                    f"**`{cid[:16]}...`**  ·  "
                    f"{row['response_count']} responses  ·  "
                    f"{row['total_output']:,} output tokens  ·  "
                    f"{row.get('models', '')}"
                )
                preview = row.get("preview") or ""
                st.caption(preview[:300] if preview else "No preview available")
            with c2:
                selected = st.selectbox(
                    "Bind to",
                    options=["—"] + item_keys,
                    key=f"bind_{cid}",
                    label_visibility="collapsed",
                )
                if st.button("Bind", key=f"btn_{cid}"):
                    if selected and selected != "—":
                        STATE.bind_conversation(cid, selected)
                        st.success(f"Bound to {selected}")
                        st.rerun()
                    else:
                        st.error("Select an item first")


def _render_bound_card(row):
    cid = row["conversation_id"]
    with st.container(border=True):
        project = row.get("project", "")
        name = row.get("name", "")
        wtype = row.get("work_type", "")
        label = f"**`{cid[:16]}...`**"
        label += f"  ·  {row['response_count']} responses  ·  {row['total_output']:,} tokens"
        if row.get("models"):
            label += f"  ·  {row['models']}"
        st.markdown(label)
        preview = row.get("preview") or ""
        if preview:
            st.caption(preview[:300])


def page_create():
    st.header("Create")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        return

    tab_project, tab_item = st.tabs(["New Project", "New Work Item"])

    with tab_project:
        project_name = st.text_input("Project name", key="new_project")
        if st.button("Create Project", disabled=not project_name):
            try:
                project_dir = create_project(ROOT, project_name)
                st.success(f"Created project at `{project_dir}`")
            except Exception as e:
                st.error(str(e))

    with tab_item:
        existing_projects = []
        projects_dir = ROOT / "projects"
        if projects_dir.is_dir():
            existing_projects = sorted(
                p.name for p in projects_dir.iterdir()
                if p.is_dir() and not p.name.startswith(".")
            )

        work_type_str = st.selectbox("Work type", ["feature", "bugfix", "task", "research", "review"])
        item_name = st.text_input("Name", key="new_item_name")

        needs_project = work_type_str in ("feature", "bugfix")
        project = None
        if needs_project:
            if existing_projects:
                project = st.selectbox("Project", existing_projects)
            else:
                st.warning("Create a project first.")
        elif existing_projects:
            project = st.selectbox("Project (optional)", ["(standalone)"] + existing_projects)
            if project == "(standalone)":
                project = None

        if st.button("Create Item", disabled=not item_name or (needs_project and not project)):
            try:
                wt = WorkType(work_type_str)
                item_dir = create_work_item(ROOT, wt, item_name, project=project)
                item_key = f"{project}/{work_type_str}/{item_name}" if project else f"{work_type_str}/{item_name}"
                initial_phase = get_lifecycle(wt).phase_sequence[0].phase
                STATE.set_phase(item_key, wt, initial_phase)
                st.success(f"Created `{item_key}` at `{item_dir}`")
            except Exception as e:
                st.error(str(e))


def page_work():
    st.header("Work")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        return

    items = STATE.list_items()
    if not items:
        st.info("No tracked work items. Create one first.")
        return

    selected_item = st.selectbox("Work item", list(items.keys()))
    info = items[selected_item]
    current_phase = info["phase"]
    wt = WorkType(info["work_type"])
    project, name = _parse_item_key(selected_item, info["work_type"])

    st.write(f"**Type:** {info['work_type']}  ·  **Current phase:** {current_phase}")

    lifecycle = get_lifecycle(wt)
    phase_names = [pc.phase.value for pc in lifecycle.phase_sequence]

    current_idx = phase_names.index(current_phase) if current_phase in phase_names else 0
    progress = (current_idx + 1) / len(phase_names)
    st.progress(progress, text=f"Phase {current_idx + 1} of {len(phase_names)}")

    cols = st.columns(len(phase_names))
    for i, pname in enumerate(phase_names):
        with cols[i]:
            if pname == current_phase:
                st.markdown(f"**▶ {pname}**")
            elif i < current_idx:
                st.markdown(f"~~{pname}~~")
            else:
                st.write(pname)

    tab_start, tab_phase = st.tabs(["Start Work", "Change Phase"])

    with tab_start:
        prompt = build_session_prompt(ROOT, wt, Phase(current_phase), name, project=project)

        if sdk_ready():
            if st.button("Launch Agent", type="primary", use_container_width=True):
                with st.spinner("Creating agent..."):
                    agent_id = start_agent(prompt, cwd=str(ROOT))
                if agent_id:
                    st.success(f"Agent launched: `{agent_id}`")
                else:
                    st.error("Agent creation failed. Copy the prompt below instead.")

        st.caption("Copy this prompt into a new Cursor chat to start working:")
        st.code(prompt, language="markdown")

    with tab_phase:
        other_phases = [p for p in phase_names if p != current_phase]
        if not other_phases:
            st.info("No other phases available.")
        else:
            target = st.selectbox("Move to phase", other_phases)

            if st.button("Change Phase"):
                target_phase = Phase(target)
                STATE.set_phase(selected_item, wt, target_phase)
                st.success(f"Phase changed: {current_phase} → {target}")
                st.rerun()


def page_metrics():
    st.header("Metrics")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        return

    try:
        import plotly.express as px
        import plotly.graph_objects as go
    except ImportError:
        st.error("Plotly not installed. Run: pip install nous[ui]")
        return

    by_item = STATE.execute_query("""
        SELECT
            CASE WHEN name = '' THEN 'unbound'
                 WHEN project != '' THEN name
                 ELSE name END as item,
            project,
            COUNT(*) as responses,
            COALESCE(SUM(input_tokens), 0) as input_tokens,
            COALESCE(SUM(output_tokens), 0) as output_tokens,
            COALESCE(SUM(cache_read_tokens), 0) as cache_read
        FROM responses
        GROUP BY project, work_type, name
        ORDER BY responses DESC
    """)

    if not by_item:
        st.info("No response metrics yet.")
        return

    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Responses per Item")
        fig = px.bar(by_item, x="item", y="responses", color="project",
                     labels={"item": "Name", "project": "Project"})
        fig.update_layout(xaxis_tickangle=-45, height=350)
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        st.subheader("Token Usage per Item")
        token_data = []
        for row in by_item:
            label = row["item"]
            token_data.append({"item": label, "type": "Output", "tokens": row["output_tokens"]})
            token_data.append({"item": label, "type": "Cache Read", "tokens": row["cache_read"]})
            fresh_input = row["input_tokens"] - row["cache_read"]
            token_data.append({"item": label, "type": "Input (fresh)", "tokens": max(fresh_input, 0)})
        fig = px.bar(token_data, x="item", y="tokens", color="type", barmode="stack")
        fig.update_layout(xaxis_tickangle=-45, height=350)
        st.plotly_chart(fig, use_container_width=True)

    st.divider()

    by_model = STATE.execute_query("""
        SELECT COALESCE(model, 'unknown') as model, COUNT(*) as count
        FROM responses GROUP BY model ORDER BY count DESC
    """)

    c3, c4 = st.columns(2)

    with c3:
        st.subheader("Model Usage")
        if by_model:
            fig = px.pie(by_model, names="model", values="count", hole=0.4)
            fig.update_layout(height=300)
            st.plotly_chart(fig, use_container_width=True)

    with c4:
        st.subheader("Phase Distribution")
        by_phase = STATE.execute_query("""
            SELECT COALESCE(phase, 'unknown') as phase, COUNT(*) as count
            FROM responses WHERE name != '' GROUP BY phase ORDER BY count DESC
        """)
        if by_phase:
            fig = px.pie(by_phase, names="phase", values="count", hole=0.4)
            fig.update_layout(height=300)
            st.plotly_chart(fig, use_container_width=True)

    st.divider()
    st.subheader("Response Timeline")
    timeline = STATE.execute_query("""
        SELECT timestamp,
            CASE WHEN name = '' THEN 'unbound' ELSE name END as item,
            COALESCE(output_tokens, 0) as output_tokens
        FROM responses
        WHERE timestamp != ''
        ORDER BY timestamp
    """)
    if timeline:
        fig = px.scatter(
            timeline, x="timestamp", y="output_tokens",
            color="item", size="output_tokens",
            labels={"output_tokens": "Output Tokens", "timestamp": "Time"},
        )
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)


def page_tools():
    st.header("Tool & File Activity")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        return

    try:
        import plotly.express as px
    except ImportError:
        st.error("Plotly not installed. Run: pip install nous[ui]")
        return

    tab_tools, tab_files = st.tabs(["Tool Usage", "File Activity"])

    with tab_tools:
        tool_stats = STATE.execute_query("""
            SELECT tool_name, COUNT(*) as call_count
            FROM tool_calls
            GROUP BY tool_name
            ORDER BY call_count DESC
        """)
        if tool_stats:
            st.subheader("Tool Call Frequency")
            fig = px.bar(tool_stats, x="tool_name", y="call_count", color="tool_name")
            fig.update_layout(showlegend=False, height=350)
            st.plotly_chart(fig, use_container_width=True)

            st.subheader("Top Files by Tool")
            tool_files = STATE.execute_query("""
                SELECT tool_name, file_path, COUNT(*) as count
                FROM tool_calls
                WHERE file_path IS NOT NULL
                GROUP BY tool_name, file_path
                ORDER BY count DESC
                LIMIT 30
            """)
            if tool_files:
                st.dataframe(tool_files, use_container_width=True)
        else:
            st.info("No tool call data yet. Tool calls are captured from Cursor transcripts on each agent response.")

    with tab_files:
        file_stats = STATE.execute_query("""
            SELECT file_extension, operation, COUNT(*) as count
            FROM file_touches
            GROUP BY file_extension, operation
            ORDER BY count DESC
        """)
        if file_stats:
            st.subheader("File Operations by Extension")
            fig = px.bar(file_stats, x="file_extension", y="count", color="operation", barmode="group")
            fig.update_layout(height=350)
            st.plotly_chart(fig, use_container_width=True)

            st.subheader("Most Touched Files")
            hot_files = STATE.execute_query("""
                SELECT file_path, COUNT(*) as touch_count,
                    GROUP_CONCAT(DISTINCT operation) as operations
                FROM file_touches
                GROUP BY file_path
                ORDER BY touch_count DESC
                LIMIT 20
            """)
            if hot_files:
                st.dataframe(hot_files, use_container_width=True)
        else:
            st.info("No file touch data yet. File touches are captured from Cursor transcripts on each agent response.")


def page_phases():
    st.header("Phase Timeline")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        return

    try:
        import plotly.express as px
    except ImportError:
        st.error("Plotly not installed. Run: pip install nous[ui]")
        return

    history = STATE.execute_query("""
        SELECT project, work_type, name,
            from_phase, to_phase, changed_at, responses_at_change
        FROM phase_history
        ORDER BY changed_at
    """)

    if not history:
        st.info("No phase transitions recorded yet.")
        return

    st.caption("Phase history is recorded each time you change phase via CLI or dashboard. "
               "Responses at change shows how many agent responses occurred before the transition.")

    view = st.radio("View", ["Per Feature", "All Features"], horizontal=True, key="phase_view")

    if view == "Per Feature":
        _render_phases_per_feature(history)
    else:
        _render_phases_grouped(history)

    # Effort chart (shared)
    phase_effort = STATE.execute_query("""
        SELECT
            name as item, project,
            COALESCE(phase, 'unknown') as phase,
            COUNT(*) as responses,
            COALESCE(SUM(output_tokens), 0) as output_tokens
        FROM responses
        WHERE name != ''
        GROUP BY project, work_type, name, phase
        ORDER BY project, name, responses DESC
    """)

    if phase_effort:
        st.divider()
        st.subheader("Effort per Phase")
        fig = px.bar(
            phase_effort, x="item", y="responses",
            color="phase", barmode="stack",
            labels={"responses": "Responses", "item": "Name"},
        )
        fig.update_layout(xaxis_tickangle=-45, height=400)
        st.plotly_chart(fig, use_container_width=True)


def _render_phases_per_feature(history):
    """Show phase transitions grouped by each feature separately."""
    grouped = defaultdict(list)
    for row in history:
        key = f"{row['project']}/{row['name']}" if row["project"] else row["name"]
        grouped[key].append(row)

    items = STATE.list_items()
    filter_options = sorted(grouped.keys())
    selected = st.selectbox("Select item", filter_options, key="phase_item_filter")

    if selected and selected in grouped:
        st.subheader(selected)
        rows = grouped[selected]
        display = []
        for row in rows:
            display.append({
                "When": row["changed_at"],
                "From": row["from_phase"] or "(created)",
                "To": row["to_phase"],
                "Responses at change": row["responses_at_change"],
            })
        st.dataframe(display, use_container_width=True)

        # Per-feature effort breakdown
        parts = selected.split("/", 1)
        if len(parts) == 2:
            project, name = parts[0], parts[1]
        else:
            project, name = "", parts[0]

        effort = STATE.execute_query("""
            SELECT COALESCE(phase, 'unknown') as phase,
                COUNT(*) as responses,
                COALESCE(SUM(output_tokens), 0) as output_tokens
            FROM responses
            WHERE project = ? AND name = ? AND name != ''
            GROUP BY phase ORDER BY responses DESC
        """, (project, name))

        if effort:
            try:
                import plotly.express as px
                fig = px.pie(effort, names="phase", values="responses", hole=0.4,
                             title="Responses by Phase")
                fig.update_layout(height=300)
                st.plotly_chart(fig, use_container_width=True)
            except ImportError:
                pass


def _render_phases_grouped(history):
    """Show all phase transitions in a single timeline table."""
    st.subheader("All Phase Transitions")
    display = []
    for row in history:
        display.append({
            "When": row["changed_at"],
            "Project": row["project"] or "—",
            "Type": row["work_type"],
            "Name": row["name"],
            "From": row["from_phase"] or "(created)",
            "To": row["to_phase"],
            "Responses": row["responses_at_change"],
        })
    st.dataframe(display, use_container_width=True)


def page_sql():
    st.header("SQL Explorer")

    if not STATE.is_initialized():
        st.warning("Nous not initialized.")
        return

    st.caption("Run read-only SQL queries against the Nous database.")

    with st.expander("Database Schema Reference", expanded=False):
        st.markdown(_SCHEMA_REFERENCE)

    _SQL_PRESETS = {
        "(custom)": "",
        "Response count by model": "SELECT model, COUNT(*) as count FROM responses GROUP BY model ORDER BY count DESC",
        "Token usage by day": (
            "SELECT DATE(timestamp) as day, COUNT(*) as responses, "
            "SUM(input_tokens) as input_tokens, SUM(output_tokens) as output_tokens "
            "FROM responses GROUP BY day ORDER BY day"
        ),
        "Conversations summary": (
            "SELECT conversation_id, project, work_type, name, total_turns, "
            "first_seen_at, last_seen_at FROM conversations ORDER BY last_seen_at DESC"
        ),
        "Top tools": "SELECT tool_name, COUNT(*) as count FROM tool_calls GROUP BY tool_name ORDER BY count DESC",
        "Hot files": (
            "SELECT file_path, COUNT(*) as touches, GROUP_CONCAT(DISTINCT operation) as ops "
            "FROM file_touches GROUP BY file_path ORDER BY touches DESC LIMIT 20"
        ),
        "Phase history": "SELECT * FROM phase_history ORDER BY changed_at DESC",
        "All tables": "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",
    }

    def _on_preset_change():
        selected = st.session_state.sql_preset_select
        if selected in _SQL_PRESETS and _SQL_PRESETS[selected]:
            st.session_state.sql_input = _SQL_PRESETS[selected]

    st.selectbox(
        "Preset queries", list(_SQL_PRESETS.keys()),
        key="sql_preset_select", on_change=_on_preset_change,
    )

    query = st.text_area("SQL", height=100, key="sql_input")

    col_run, col_clear = st.columns([1, 5])
    with col_run:
        run_clicked = st.button("Run", disabled=not (query and query.strip()))
    with col_clear:
        if st.button("Clear"):
            st.session_state.sql_input = ""
            st.rerun()

    if run_clicked and query and query.strip():
        if query.strip().upper().startswith(("INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE")):
            st.error("Only SELECT queries are allowed.")
        else:
            results = STATE.execute_query(query.strip())
            if results:
                st.dataframe(results, use_container_width=True)
                st.caption(f"{len(results)} rows returned")
            else:
                st.info("No results (empty result set or query error).")


PAGES = {
    "◉ Dashboard": page_dashboard,
    "▶ Work": page_work,
    "💬 Conversations": page_conversations,
    "➕ Create": page_create,
    "📊 Metrics": page_metrics,
    "🔧 Tools & Files": page_tools,
    "⏱ Phases": page_phases,
    "🔍 SQL Explorer": page_sql,
}

with st.sidebar:
    st.title("Nous")
    st.caption(f"Workspace: `{ROOT.name}`")

    if STATE.is_initialized():
        sidebar_stats = STATE.execute_query("""
            SELECT
                (SELECT COUNT(*) FROM work_items) as items,
                (SELECT COUNT(*) FROM responses) as responses,
                (SELECT COUNT(DISTINCT conversation_id) FROM responses
                 WHERE name = '' OR name IS NULL) as unbound_convs
        """)
        s = sidebar_stats[0] if sidebar_stats else {}

        st.metric("Work Items", s.get("items", 0))
        st.metric("Total Responses", s.get("responses", 0))
        unbound_count = s.get("unbound_convs", 0)
        if unbound_count:
            st.metric("Unbound Conversations", unbound_count)

    st.divider()
    page = st.radio("Navigate", list(PAGES.keys()), label_visibility="collapsed")

PAGES[page]()
