"""State management for Nous: phases, sessions, metrics via SQLite."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from nous.models import WorkType, Phase


_SCHEMA_VERSION = 1


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _split_item_key(item_key: str) -> tuple[str, str, str]:
    """Split 'project/type/name' into (project, work_type, name).

    Splits on the first two '/' only, so names with slashes are safe.
    """
    parts = item_key.split("/", 2)
    if len(parts) == 3:
        return parts[0], parts[1], parts[2]
    if len(parts) == 2:
        return "", parts[0], parts[1]
    return "", "", parts[0]


def _make_item_key(project: str, work_type: str, name: str) -> str:
    if project:
        return f"{project}/{work_type}/{name}"
    return f"{work_type}/{name}"


_CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS work_items (
    project TEXT NOT NULL,
    work_type TEXT NOT NULL,
    name TEXT NOT NULL,
    current_phase TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project, work_type, name)
);

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    project TEXT NOT NULL DEFAULT '',
    work_type TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    cursor_version TEXT,
    workspace_root TEXT,
    user_email TEXT,
    transcript_path TEXT,
    total_turns INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    generation_id TEXT UNIQUE,
    project TEXT NOT NULL DEFAULT '',
    work_type TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    phase TEXT,
    timestamp TEXT NOT NULL,
    model TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cache_read_tokens INTEGER,
    cache_write_tokens INTEGER,
    turn_number INTEGER,
    prompt_chars INTEGER,
    prompt_preview TEXT,
    response_chars INTEGER,
    response_preview TEXT,
    tool_call_count INTEGER,
    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
);

CREATE TABLE IF NOT EXISTS tool_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    response_id INTEGER NOT NULL,
    tool_name TEXT NOT NULL,
    file_path TEXT,
    FOREIGN KEY (response_id) REFERENCES responses(id)
);

CREATE TABLE IF NOT EXISTS file_touches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    response_id INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    file_extension TEXT,
    operation TEXT NOT NULL,
    FOREIGN KEY (response_id) REFERENCES responses(id)
);

CREATE TABLE IF NOT EXISTS phase_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    work_type TEXT NOT NULL,
    name TEXT NOT NULL,
    from_phase TEXT,
    to_phase TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    responses_at_change INTEGER,
    FOREIGN KEY (project, work_type, name) REFERENCES work_items(project, work_type, name)
);

CREATE TABLE IF NOT EXISTS commits (
    commit_hash TEXT NOT NULL,
    branch_name TEXT NOT NULL,
    lines_added INTEGER,
    lines_deleted INTEGER,
    composer_lines_added INTEGER,
    composer_lines_deleted INTEGER,
    human_lines_added INTEGER,
    human_lines_deleted INTEGER,
    tab_lines_added INTEGER,
    tab_lines_deleted INTEGER,
    ai_percentage REAL,
    commit_message TEXT,
    commit_date TEXT,
    synced_at TEXT,
    PRIMARY KEY (commit_hash, branch_name)
);

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_responses_conversation ON responses(conversation_id);
CREATE INDEX IF NOT EXISTS idx_responses_project ON responses(project, work_type, name);
CREATE INDEX IF NOT EXISTS idx_responses_timestamp ON responses(timestamp);
CREATE INDEX IF NOT EXISTS idx_tool_calls_response ON tool_calls(response_id);
CREATE INDEX IF NOT EXISTS idx_file_touches_response ON file_touches(response_id);
CREATE INDEX IF NOT EXISTS idx_phase_history_item ON phase_history(project, work_type, name);
"""


class NousState:
    """Manages .nous/nous.db — single SQLite database for all Nous state and metrics."""

    def __init__(self, root: Path):
        self.root = root
        self.nous_dir = root / ".nous"
        self.db_path = self.nous_dir / "nous.db"
        self._conn: sqlite3.Connection | None = None

        # Legacy paths for migration detection
        self._legacy_state = self.nous_dir / "state.json"
        self._legacy_metrics = self.nous_dir / "metrics.json"

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path), timeout=10)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    def is_initialized(self) -> bool:
        return self.db_path.exists() or self._legacy_state.exists()

    def initialize(self):
        """Create .nous/ with SQLite database. Migrates JSON if present."""
        self.nous_dir.mkdir(parents=True, exist_ok=True)

        if not self.db_path.exists() and self._legacy_state.exists():
            self._create_tables()
            self._migrate_from_json()
            return

        if not self.db_path.exists():
            self._create_tables()

    def _create_tables(self):
        conn = self._get_conn()
        conn.executescript(_CREATE_TABLES)
        conn.execute(
            "INSERT OR IGNORE INTO schema_meta (key, value) VALUES (?, ?)",
            ("schema_version", str(_SCHEMA_VERSION)),
        )
        conn.commit()

    # --- Migration from legacy JSON ---

    def _migrate_from_json(self):
        """Import state.json + metrics.json into nous.db, then rename old files."""
        conn = self._get_conn()

        state_data = {}
        if self._legacy_state.exists():
            try:
                state_data = json.loads(self._legacy_state.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                state_data = {}

        metrics_data = []
        if self._legacy_metrics.exists():
            try:
                metrics_data = json.loads(self._legacy_metrics.read_text(encoding="utf-8"))
                if not isinstance(metrics_data, list):
                    metrics_data = []
            except (json.JSONDecodeError, OSError):
                metrics_data = []

        now = _now_iso()

        # 1. Migrate work items
        for item_key, info in state_data.get("items", {}).items():
            project, wtype, name = _split_item_key(item_key)
            conn.execute(
                "INSERT OR IGNORE INTO work_items (project, work_type, name, current_phase, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (project, wtype, name, info.get("phase"), info.get("updated_at", now), info.get("updated_at", now)),
            )
            # Create synthetic initial phase_history entry
            conn.execute(
                "INSERT INTO phase_history (project, work_type, name, from_phase, to_phase, changed_at, responses_at_change) "
                "VALUES (?, ?, ?, NULL, ?, ?, 0)",
                (project, wtype, name, info.get("phase"), info.get("updated_at", now)),
            )

        # 2. Migrate conversation map
        conv_map = state_data.get("conversation_map", {})
        for conv_id, item_key in conv_map.items():
            project, wtype, name = _split_item_key(item_key)
            conn.execute(
                "INSERT OR IGNORE INTO conversations (conversation_id, project, work_type, name, first_seen_at, last_seen_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (conv_id, project, wtype, name, now, now),
            )

        # 3. Migrate phase_change events (real transitions with history)
        for event in metrics_data:
            if event.get("event") == "phase_change":
                item_key = event.get("item_key", "")
                project, wtype, name = _split_item_key(item_key)
                conn.execute(
                    "INSERT INTO phase_history (project, work_type, name, from_phase, to_phase, changed_at, responses_at_change) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (project, wtype, name, event.get("old"), event.get("new"), event.get("timestamp", now), 0),
                )

        # 4. Migrate agent_response events → responses table
        # First pass: resolve item_key for unbound responses using conversation_map
        for event in metrics_data:
            if event.get("event") != "agent_response":
                continue

            conv_id = event.get("conversation_id")
            item_key = event.get("item_key")

            # Backfill: if response had no item_key but conversation is now mapped
            if not item_key and conv_id and conv_id in conv_map:
                item_key = conv_map[conv_id]

            project, wtype, name = ("", "", "")
            phase = None
            if item_key:
                project, wtype, name = _split_item_key(item_key)
                # Look up current phase for this item (best effort for historical data)
                item_info = state_data.get("items", {}).get(item_key, {})
                phase = item_info.get("phase")

            # Ensure conversation row exists
            if conv_id:
                conn.execute(
                    "INSERT OR IGNORE INTO conversations (conversation_id, project, work_type, name, first_seen_at, last_seen_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (conv_id, project, wtype, name,
                     event.get("timestamp", now), event.get("timestamp", now)),
                )
                conn.execute(
                    "UPDATE conversations SET last_seen_at = MAX(last_seen_at, ?) WHERE conversation_id = ?",
                    (event.get("timestamp", now), conv_id),
                )

            conn.execute(
                "INSERT INTO responses (conversation_id, project, work_type, name, phase, timestamp, model, "
                "input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, response_preview) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    conv_id,
                    project, wtype, name,
                    phase,
                    event.get("timestamp", now),
                    event.get("model"),
                    event.get("input_tokens"),
                    event.get("output_tokens"),
                    event.get("cache_read_tokens"),
                    event.get("cache_write_tokens"),
                    event.get("preview"),
                ),
            )

        conn.commit()

        # Rename old files (don't delete — user can verify and remove later)
        self._legacy_state.rename(self._legacy_state.with_suffix(".json.bak"))
        self._legacy_metrics.rename(self._legacy_metrics.with_suffix(".json.bak"))

    # --- Item Phase Management ---

    def get_phase(self, item_key: str) -> str | None:
        """Get the current phase for a work item. Returns None if not tracked."""
        if not self.db_path.exists():
            return None
        project, wtype, name = _split_item_key(item_key)
        conn = self._get_conn()
        row = conn.execute(
            "SELECT current_phase FROM work_items WHERE project=? AND work_type=? AND name=?",
            (project, wtype, name),
        ).fetchone()
        return row["current_phase"] if row else None

    def set_phase(self, item_key: str, work_type: WorkType, phase: Phase):
        """Set phase for a work item. Atomically updates work_items AND inserts phase_history."""
        project, wtype, name = _split_item_key(item_key)
        wt_val = work_type.value
        now = _now_iso()
        conn = self._get_conn()

        with conn:
            # Get old phase before update (use wt_val for consistency with upsert)
            row = conn.execute(
                "SELECT current_phase FROM work_items WHERE project=? AND work_type=? AND name=?",
                (project, wt_val, name),
            ).fetchone()
            old_phase = row["current_phase"] if row else None

            # Upsert work item
            conn.execute(
                "INSERT INTO work_items (project, work_type, name, current_phase, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project, work_type, name) DO UPDATE SET current_phase=?, updated_at=?",
                (project, wt_val, name, phase.value, now, now, phase.value, now),
            )

            # Record phase transition
            response_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM responses WHERE project=? AND work_type=? AND name=?",
                (project, wt_val, name),
            ).fetchone()["cnt"]

            conn.execute(
                "INSERT INTO phase_history (project, work_type, name, from_phase, to_phase, changed_at, responses_at_change) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (project, wt_val, name, old_phase, phase.value, now, response_count),
            )

    def list_items(self) -> dict:
        """All tracked work items with their phases. Returns dict keyed by item_key for backward compat."""
        if not self.db_path.exists():
            return {}
        conn = self._get_conn()
        rows = conn.execute("SELECT project, work_type, name, current_phase, updated_at FROM work_items").fetchall()
        result = {}
        for r in rows:
            key = _make_item_key(r["project"], r["work_type"], r["name"])
            result[key] = {
                "work_type": r["work_type"],
                "phase": r["current_phase"],
                "updated_at": r["updated_at"],
            }
        return result

    # --- Session Management ---

    def register_session(self, session_id: str, item_key: str, agent_id: str | None = None):
        """Register a session. For backward compat — stores as a conversation entry."""
        pass

    def resolve_conversation(self, conversation_id: str) -> str | None:
        """Look up which item a conversation_id is bound to. Returns None if unbound."""
        if not self.db_path.exists():
            return None
        conn = self._get_conn()
        row = conn.execute(
            "SELECT project, work_type, name FROM conversations WHERE conversation_id=? AND name != ''",
            (conversation_id,),
        ).fetchone()
        if row:
            return _make_item_key(row["project"], row["work_type"], row["name"])
        return None

    def resolve_session(self, session_id: str) -> str | None:
        """Legacy method — sessions are now tracked via conversations."""
        return None

    def end_session(self, session_id: str):
        """Legacy method — no-op in SQLite backend."""
        pass

    def bind_conversation(self, conversation_id: str, item_key: str):
        """Bind a conversation to a work item. Backfills item attribution on existing responses."""
        project, wtype, name = _split_item_key(item_key)
        now = _now_iso()
        conn = self._get_conn()

        # For items created via set_phase, work_type comes from enum value
        # Try to resolve the actual work_type from work_items if the split gave empty
        if not wtype:
            row = conn.execute(
                "SELECT work_type FROM work_items WHERE project=? AND name=?",
                (project, name),
            ).fetchone()
            if row:
                wtype = row["work_type"]

        with conn:
            # Upsert conversation binding
            conn.execute(
                "INSERT INTO conversations (conversation_id, project, work_type, name, first_seen_at, last_seen_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(conversation_id) DO UPDATE SET project=?, work_type=?, name=?",
                (conversation_id, project, wtype, name, now, now, project, wtype, name),
            )

            # Backfill responses: set project/work_type/name for all responses in this conversation
            conn.execute(
                "UPDATE responses SET project=?, work_type=?, name=? WHERE conversation_id=?",
                (project, wtype, name, conversation_id),
            )

            # Backfill phase on responses using phase_history
            conn.execute("""
                UPDATE responses SET phase = (
                    SELECT ph.to_phase FROM phase_history ph
                    WHERE ph.project = ? AND ph.work_type = ? AND ph.name = ?
                      AND ph.changed_at <= responses.timestamp
                    ORDER BY ph.changed_at DESC LIMIT 1
                )
                WHERE conversation_id = ? AND project = ? AND work_type = ? AND name = ?
            """, (project, wtype, name, conversation_id, project, wtype, name))

            # Fallback: responses that couldn't get a phase from history get current phase
            current_phase = conn.execute(
                "SELECT current_phase FROM work_items WHERE project=? AND work_type=? AND name=?",
                (project, wtype, name),
            ).fetchone()
            if current_phase:
                conn.execute(
                    "UPDATE responses SET phase = ? WHERE conversation_id = ? AND phase IS NULL "
                    "AND project = ? AND work_type = ? AND name = ?",
                    (current_phase["current_phase"], conversation_id, project, wtype, name),
                )

    def get_conversation_binding(self, conversation_id: str) -> str | None:
        """Check if a conversation is already bound. Returns item_key or None."""
        return self.resolve_conversation(conversation_id)

    def list_unbound_conversations(self, limit: int = 10) -> list[dict]:
        """List recent conversations that are not bound to any work item."""
        if not self.db_path.exists():
            return []
        conn = self._get_conn()
        rows = conn.execute("""
            SELECT r.conversation_id, MAX(r.timestamp) as last_ts, r.model,
                   r.response_preview, COUNT(*) as response_count
            FROM responses r
            WHERE r.name = '' OR r.name IS NULL
            GROUP BY r.conversation_id
            ORDER BY last_ts DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # --- Metrics ---

    def append_metric(self, event: str, item_key: str | None = None, **extra):
        """Append a metric event. Routes to appropriate table based on event type."""
        if not self.db_path.exists():
            return
        conn = self._get_conn()

        if event == "agent_response":
            self._insert_response(conn, item_key, extra)
        elif event == "session_start":
            pass
        elif event == "conversation_bound":
            pass
        elif event == "phase_change":
            pass
        # phase_change is now handled atomically inside set_phase()
        # conversation_bound is now handled by bind_conversation()
        # session_start is a legacy event, no longer stored separately

    def _insert_response(self, conn: sqlite3.Connection, item_key: str | None, data: dict):
        """Insert a response event into the responses table."""
        conv_id = data.get("conversation_id")
        if not conv_id:
            return

        project, wtype, name = ("", "", "")
        phase = None
        if item_key:
            project, wtype, name = _split_item_key(item_key)
            row = conn.execute(
                "SELECT current_phase FROM work_items WHERE project=? AND work_type=? AND name=?",
                (project, wtype, name),
            ).fetchone()
            phase = row["current_phase"] if row else None

        generation_id = data.get("generation_id")
        now = _now_iso()

        with conn:
            # Ensure conversation row exists (empty strings for unbound fields)
            conn.execute(
                "INSERT INTO conversations (conversation_id, project, work_type, name, first_seen_at, last_seen_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(conversation_id) DO UPDATE SET last_seen_at=?, "
                "total_turns = total_turns + 1",
                (conv_id, project, wtype, name, now, now, now),
            )

            # Update conversation metadata if provided
            cursor_version = data.get("cursor_version")
            workspace_root = data.get("workspace_root")
            user_email = data.get("user_email")
            transcript_path = data.get("transcript_path")
            if any([cursor_version, workspace_root, user_email, transcript_path]):
                updates = []
                params = []
                if cursor_version:
                    updates.append("cursor_version=?")
                    params.append(cursor_version)
                if workspace_root:
                    updates.append("workspace_root=?")
                    params.append(workspace_root)
                if user_email:
                    updates.append("user_email=?")
                    params.append(user_email)
                if transcript_path:
                    updates.append("transcript_path=?")
                    params.append(transcript_path)
                params.append(conv_id)
                conn.execute(
                    f"UPDATE conversations SET {', '.join(updates)} WHERE conversation_id=?",
                    params,
                )

            # Insert response (generation_id UNIQUE prevents duplicates)
            try:
                cursor = conn.execute(
                    "INSERT INTO responses (conversation_id, generation_id, project, work_type, name, phase, "
                    "timestamp, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, "
                    "turn_number, prompt_chars, prompt_preview, response_chars, response_preview, tool_call_count) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        conv_id, generation_id,
                        project, wtype, name, phase,
                        now,
                        data.get("model"),
                        data.get("input_tokens"), data.get("output_tokens"),
                        data.get("cache_read_tokens"), data.get("cache_write_tokens"),
                        data.get("turn_number"), data.get("prompt_chars"), data.get("prompt_preview"),
                        data.get("response_chars"), data.get("response_preview"),
                        data.get("tool_call_count"),
                    ),
                )
                response_id = cursor.lastrowid
            except sqlite3.IntegrityError:
                return

            # Insert tool calls if provided
            tool_calls = data.get("tool_calls", [])
            for tc in tool_calls:
                conn.execute(
                    "INSERT INTO tool_calls (response_id, tool_name, file_path) VALUES (?, ?, ?)",
                    (response_id, tc.get("tool_name"), tc.get("file_path")),
                )

            # Insert file touches if provided
            file_touches = data.get("file_touches", [])
            for ft in file_touches:
                conn.execute(
                    "INSERT INTO file_touches (response_id, file_path, file_extension, operation) VALUES (?, ?, ?, ?)",
                    (response_id, ft.get("file_path"), ft.get("file_extension"), ft.get("operation")),
                )

    def get_prompt_count(self, item_key: str) -> int:
        """Count responses for an item."""
        if not self.db_path.exists():
            return 0
        project, wtype, name = _split_item_key(item_key)
        conn = self._get_conn()
        row = conn.execute(
            "SELECT COUNT(*) as cnt FROM responses WHERE project=? AND work_type=? AND name=?",
            (project, wtype, name),
        ).fetchone()
        return row["cnt"] if row else 0

    def get_metrics(self, item_key: str | None = None) -> list[dict]:
        """Get response events, optionally filtered by item_key. Backward-compat format."""
        if not self.db_path.exists():
            return []
        conn = self._get_conn()

        if item_key:
            project, wtype, name = _split_item_key(item_key)
            rows = conn.execute(
                "SELECT * FROM responses WHERE project=? AND work_type=? AND name=? ORDER BY timestamp",
                (project, wtype, name),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM responses ORDER BY timestamp").fetchall()

        result = []
        for r in rows:
            entry = {"event": "agent_response", "timestamp": r["timestamp"]}
            project = r["project"] or ""
            wtype = r["work_type"] or ""
            name = r["name"] or ""
            if name:
                entry["item_key"] = _make_item_key(project, wtype, name)
            if r["conversation_id"]:
                entry["conversation_id"] = r["conversation_id"]
            if r["model"]:
                entry["model"] = r["model"]
            if r["input_tokens"] is not None:
                entry["input_tokens"] = r["input_tokens"]
            if r["output_tokens"] is not None:
                entry["output_tokens"] = r["output_tokens"]
            if r["cache_read_tokens"] is not None:
                entry["cache_read_tokens"] = r["cache_read_tokens"]
            if r["cache_write_tokens"] is not None:
                entry["cache_write_tokens"] = r["cache_write_tokens"]
            if r["response_preview"]:
                entry["preview"] = r["response_preview"]
            result.append(entry)
        return result

    # --- Direct SQL access for dashboard / user queries ---

    def execute_query(self, sql: str, params: tuple = ()) -> list[dict]:
        """Execute a read-only SQL query and return results as list of dicts."""
        if not self.db_path.exists():
            return []
        conn = self._get_conn()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error:
            return []

    def get_db_path(self) -> Path:
        return self.db_path
