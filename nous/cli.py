"""CLI for Nous: thin wrapper over the package modules."""

import argparse
import json
import os
import sys
from pathlib import Path

from nous.models import WorkType, Phase
from nous.lifecycle import get_lifecycle, get_phases_for, check_promotion
from nous.state import NousState
from nous.rules import write_universal_rules
from nous.security import run_check as security_run_check
from nous.templates import create_project, create_work_item
from nous.prompt import build_session_prompt
from nous.utils import merge_hooks_json
from nous.sdk import sdk_ready, start_agent, resume_agent


def _find_root() -> Path:
    """Walk up from cwd to find the brain root (contains .nous/ or projects/)."""
    cwd = Path.cwd()
    for parent in [cwd, *cwd.parents]:
        if (parent / ".nous").is_dir() or (parent / "projects").is_dir():
            return parent
    return cwd


def _state(root: Path | None = None) -> NousState:
    return NousState(root or _find_root())


def _parse_work_type(value: str) -> WorkType:
    try:
        return WorkType(value.lower())
    except ValueError:
        valid = ", ".join(w.value for w in WorkType)
        print(f"Invalid work type: {value}. Valid: {valid}", file=sys.stderr)
        sys.exit(1)


def _parse_phase(value: str) -> Phase:
    try:
        return Phase(value.lower())
    except ValueError:
        valid = ", ".join(p.value for p in Phase)
        print(f"Invalid phase: {value}. Valid: {valid}", file=sys.stderr)
        sys.exit(1)


# --- Transcript parsing ---

_TOOL_FILE_OPS = {
    "Read": "read",
    "Write": "write",
    "StrReplace": "edit",
    "Grep": "search",
    "Glob": "search",
}


def _parse_transcript_turn(transcript_path: str) -> dict:
    """Parse the latest turn from a transcript NDJSON file.

    Returns dict with: turn_number, prompt_chars, prompt_preview,
    response_chars, tool_calls, file_touches, tool_call_count.
    """
    result = {
        "turn_number": 0, "prompt_chars": 0, "prompt_preview": None,
        "response_chars": 0, "tool_calls": [], "file_touches": [],
        "tool_call_count": 0,
    }
    try:
        path = Path(transcript_path)
        if not path.exists():
            return result

        lines = path.read_text(encoding="utf-8").strip().split("\n")
        if not lines:
            return result

        # Count user messages for turn_number
        user_count = 0
        last_user_idx = -1
        for i, line in enumerate(lines):
            obj = json.loads(line)
            if obj.get("role") == "user":
                user_count += 1
                last_user_idx = i
        result["turn_number"] = user_count

        if last_user_idx < 0:
            return result

        # Extract user prompt from last user message
        user_obj = json.loads(lines[last_user_idx])
        user_text = ""
        for block in user_obj.get("message", {}).get("content", []):
            if block.get("type") == "text":
                user_text += block.get("text", "")

        # Strip system tags to get actual prompt
        prompt_text = user_text
        if "<user_query>" in prompt_text:
            start = prompt_text.index("<user_query>") + 12
            end = prompt_text.index("</user_query>") if "</user_query>" in prompt_text else len(prompt_text)
            prompt_text = prompt_text[start:end].strip()

        result["prompt_chars"] = len(prompt_text)
        result["prompt_preview"] = prompt_text[:200].replace("\n", " ").strip() if prompt_text else None

        # Collect all assistant lines after the last user message
        response_text_len = 0
        tool_calls = []
        file_touches_seen = set()
        file_touches = []

        for i in range(last_user_idx + 1, len(lines)):
            obj = json.loads(lines[i])
            if obj.get("role") != "assistant":
                continue
            for block in obj.get("message", {}).get("content", []):
                if block.get("type") == "text":
                    response_text_len += len(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    tool_name = block.get("name", "")
                    inp = block.get("input", {})
                    file_path = inp.get("path") if isinstance(inp, dict) else None

                    tool_calls.append({"tool_name": tool_name, "file_path": file_path})

                    if file_path and tool_name in _TOOL_FILE_OPS:
                        op = _TOOL_FILE_OPS[tool_name]
                        touch_key = (file_path, op)
                        if touch_key not in file_touches_seen:
                            file_touches_seen.add(touch_key)
                            ext = Path(file_path).suffix.lstrip(".") if file_path else None
                            file_touches.append({
                                "file_path": file_path,
                                "file_extension": ext,
                                "operation": op,
                            })

        result["response_chars"] = response_text_len
        result["tool_calls"] = tool_calls
        result["file_touches"] = file_touches
        result["tool_call_count"] = len(tool_calls)

    except Exception:
        pass

    return result


# --- Subcommands ---

def cmd_init(args):
    """Initialize Nous in the current brain."""
    root = _find_root()
    state = _state(root)
    state.initialize()

    rules_dir = root / ".cursor" / "rules"
    write_universal_rules(rules_dir)

    hooks_path = root / ".cursor" / "hooks.json"
    merge_hooks_json(hooks_path, "afterAgentResponse", "nous hook response")

    print("Nous initialized.")
    print(f"  State: {state.nous_dir}/")
    print(f"  Rules: {rules_dir}/")
    print(f"  Hook:  {hooks_path}")


def cmd_create(args):
    """Create a new work item or project."""
    root = _find_root()

    if args.type == "project":
        project_dir = create_project(root, args.name)
        print(f"Project '{args.name}' created at {project_dir}")
        return

    work_type = _parse_work_type(args.type)
    item_dir = create_work_item(root, work_type, args.name, project=args.project)

    state = _state(root)
    if state.is_initialized():
        item_key = f"{args.project}/{args.type}/{args.name}" if args.project else f"{args.type}/{args.name}"
        initial_phase = get_lifecycle(work_type).phase_sequence[0].phase
        state.set_phase(item_key, work_type, initial_phase)

    print(f"{args.type.capitalize()} '{args.name}' created at {item_dir}")


def cmd_start(args):
    """Start a session on a work item. Outputs the prompt or launches an agent."""
    root = _find_root()
    state = _state(root)

    if not state.is_initialized():
        print("Nous not initialized. Run 'nous init' first.", file=sys.stderr)
        sys.exit(1)

    work_type = _parse_work_type(args.type)
    item_key = f"{args.project}/{args.type}/{args.name}" if args.project else f"{args.type}/{args.name}"

    existing_phase = state.get_phase(item_key)
    if existing_phase:
        phase = Phase(existing_phase)
    else:
        phase = get_lifecycle(work_type).phase_sequence[0].phase
        state.set_phase(item_key, work_type, phase)

    prompt = build_session_prompt(root, work_type, phase, args.name, project=args.project)

    if sdk_ready() and not getattr(args, "no_sdk", False):
        print(f"Launching agent for {item_key}...")
        agent_id = start_agent(prompt, cwd=str(root))
        if agent_id:
            state.register_session(item_key, item_key, agent_id=agent_id)
            state.append_metric("session_start", item_key=item_key, agent_id=agent_id)
            print(f"\nAgent: {agent_id}")
            return

        print("SDK agent failed, falling back to prompt output.\n", file=sys.stderr)

    state.register_session(item_key, item_key)
    state.append_metric("session_start", item_key=item_key)
    print(prompt)


def cmd_phase(args):
    """Change the phase of a work item."""
    root = _find_root()
    state = _state(root)

    if not state.is_initialized():
        print("Nous not initialized. Run 'nous init' first.", file=sys.stderr)
        sys.exit(1)

    work_type = _parse_work_type(args.type)
    target_phase = _parse_phase(args.phase)
    item_key = f"{args.project}/{args.type}/{args.name}" if args.project else f"{args.type}/{args.name}"

    current_phase_str = state.get_phase(item_key)
    lifecycle = get_lifecycle(work_type)

    if current_phase_str:
        current_phase = Phase(current_phase_str)
        if lifecycle.is_promotion(current_phase, target_phase):
            from nous.templates import work_item_dir
            work_dir = work_item_dir(root, work_type, args.name, project=args.project)
            warnings = check_promotion(work_type, current_phase, work_dir=work_dir)
            if warnings:
                print("Promotion warnings:")
                for w in warnings:
                    print(f"  - {w}")
                if not args.force:
                    print("Use --force to proceed anyway.")
                    sys.exit(1)

    old_phase = current_phase_str or "(none)"
    # set_phase now atomically handles both work_items update AND phase_history insert
    state.set_phase(item_key, work_type, target_phase)

    prompt = build_session_prompt(root, work_type, target_phase, args.name, project=args.project)
    print(f"Phase changed: {old_phase} → {target_phase.value}\n")

    print(prompt)


def cmd_status(args):
    """Show current state of all tracked work items."""
    root = _find_root()
    state = _state(root)

    if not state.is_initialized():
        print("Nous not initialized. Run 'nous init' first.", file=sys.stderr)
        sys.exit(1)

    items = state.list_items()
    if not items:
        print("No tracked work items.")
        return

    print(f"{'Item':<45} {'Type':<10} {'Phase':<15} {'Prompts':<8}")
    print("-" * 78)
    for key, info in items.items():
        prompt_count = state.get_prompt_count(key)
        print(f"{key:<45} {info['work_type']:<10} {info['phase']:<15} {prompt_count:<8}")

    # Show bound conversations from DB
    unbound = state.list_unbound_conversations(limit=5)
    if unbound:
        print(f"\nUnbound conversations: {len(unbound)}")
        for u in unbound:
            preview = (u.get("response_preview") or "")[:60]
            print(f"  {u['conversation_id'][:12]}... ({u['response_count']} responses) {preview}")


def cmd_bind(args):
    """Bind a conversation to a work item."""
    root = _find_root()
    state = _state(root)

    if not state.is_initialized():
        print("Nous not initialized. Run 'nous init' first.", file=sys.stderr)
        sys.exit(1)

    work_type = _parse_work_type(args.type)
    item_key = f"{args.project}/{args.type}/{args.name}" if args.project else f"{args.type}/{args.name}"

    if not state.get_phase(item_key):
        print(f"Item '{item_key}' not tracked. Create it first.", file=sys.stderr)
        sys.exit(1)

    if args.conversation:
        conv_id = args.conversation
    else:
        unbound = state.list_unbound_conversations(limit=5)

        if not unbound:
            print("No unbound conversations found.", file=sys.stderr)
            sys.exit(1)

        if len(unbound) == 1:
            conv_id = unbound[0]["conversation_id"]
        else:
            print("Recent unbound conversations:")
            for i, u in enumerate(unbound, 1):
                preview = (u.get("response_preview") or "")[:60]
                print(f"  {i}. {u['conversation_id'][:12]}...  {u.get('model', '')}  {preview}")
            print(f"\nRun again with --conversation <id> to pick one.")
            sys.exit(1)

    existing = state.get_conversation_binding(conv_id)
    if existing:
        print(f"Conversation {conv_id[:12]}... already bound to '{existing}'.")
        sys.exit(1)

    state.bind_conversation(conv_id, item_key)
    print(f"Bound {conv_id[:12]}... → {item_key}")


def cmd_serve(args):
    """Launch the Nous dashboard (Streamlit UI)."""
    root = _find_root()
    port = getattr(args, "port", 8501) or 8501

    try:
        import streamlit.web.bootstrap as bootstrap
    except ImportError:
        print("Streamlit not installed. Run: pip install nous[ui]", file=sys.stderr)
        sys.exit(1)

    app_path = str(Path(__file__).parent / "app.py")
    os.environ["NOUS_ROOT"] = str(root)

    import subprocess
    subprocess.run([
        sys.executable, "-m", "streamlit", "run", app_path,
        "--server.port", str(port),
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
    ])


def cmd_check(args):
    """Run security scan on brain docs."""
    root = _find_root()
    findings = security_run_check(root)

    if not findings:
        print("No credential patterns found. All clear.")
        sys.exit(0)

    print(f"Found {len(findings)} potential credential(s):\n")
    for filepath, name, line, snippet in findings:
        print(f"  {filepath}:{line}  [{name}]  {snippet}")
    sys.exit(1)


def _read_hook_stdin() -> dict:
    """Read JSON payload from stdin (Cursor passes hook context this way)."""
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, OSError):
        return {}


def cmd_hook_response(args):
    """Handle afterAgentResponse hook. Logs rich metrics with conversation_id.

    Captures from hook payload: tokens, model, generation_id, cursor metadata.
    Captures from transcript: tool calls, file touches, prompt preview, turn number.
    """
    try:
        root = _find_root()
        state = _state(root)

        if not state.is_initialized():
            sys.exit(0)

        payload = _read_hook_stdin()
        conversation_id = payload.get("conversation_id")
        if not conversation_id:
            sys.exit(0)

        item_key = state.resolve_conversation(conversation_id)

        # Extract response preview from hook payload
        text = payload.get("text", "")
        preview = text[:200].replace("\n", " ").strip() if text else ""

        # Parse transcript for tool calls, file touches, prompt info
        transcript_path = payload.get("transcript_path", "")
        turn_data = _parse_transcript_turn(transcript_path) if transcript_path else {}

        metric = {
            "conversation_id": conversation_id,
            "generation_id": payload.get("generation_id"),
            "model": payload.get("model"),
            "input_tokens": payload.get("input_tokens"),
            "output_tokens": payload.get("output_tokens"),
            "cache_read_tokens": payload.get("cache_read_tokens"),
            "cache_write_tokens": payload.get("cache_write_tokens"),
            "cursor_version": payload.get("cursor_version"),
            "user_email": payload.get("user_email"),
            "transcript_path": transcript_path,
        }

        # Workspace root from payload (take first if array)
        ws_roots = payload.get("workspace_roots", [])
        if ws_roots:
            metric["workspace_root"] = ws_roots[0] if isinstance(ws_roots, list) else ws_roots

        # Add response preview
        if preview:
            metric["response_preview"] = preview
        metric["response_chars"] = len(text) if text else 0

        # Add transcript-derived data
        if turn_data:
            metric["turn_number"] = turn_data.get("turn_number")
            metric["prompt_chars"] = turn_data.get("prompt_chars")
            metric["prompt_preview"] = turn_data.get("prompt_preview")
            metric["tool_call_count"] = turn_data.get("tool_call_count")
            metric["tool_calls"] = turn_data.get("tool_calls", [])
            metric["file_touches"] = turn_data.get("file_touches", [])

        # Remove None values
        metric = {k: v for k, v in metric.items() if v is not None}

        if item_key:
            metric["item_key"] = item_key

        state.append_metric("agent_response", **metric)

    except Exception:
        pass

    sys.exit(0)


# --- Argument parser ---

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nous", description="Nous — structured engineering knowledge system")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Initialize Nous in the current brain")

    create_p = sub.add_parser("create", help="Create a work item or project")
    create_p.add_argument("type", help="Work type: feature, bugfix, task, research, review, project")
    create_p.add_argument("name", help="Name of the item")
    create_p.add_argument("--project", "-p", help="Project name (required for features/bugfixes)")

    start_p = sub.add_parser("start", help="Start a session on a work item")
    start_p.add_argument("type", help="Work type: feature, bugfix, task, research, review")
    start_p.add_argument("name", help="Name of the item")
    start_p.add_argument("--project", "-p", help="Project name")
    start_p.add_argument("--no-sdk", action="store_true", help="Print prompt instead of launching agent")

    phase_p = sub.add_parser("phase", help="Change the phase of a work item")
    phase_p.add_argument("type", help="Work type")
    phase_p.add_argument("name", help="Item name")
    phase_p.add_argument("phase", help="Target phase")
    phase_p.add_argument("--project", "-p", help="Project name")
    phase_p.add_argument("--force", "-f", action="store_true", help="Skip promotion warnings")

    sub.add_parser("status", help="Show tracked work items")
    sub.add_parser("check", help="Security scan for credentials")

    serve_p = sub.add_parser("serve", help="Launch Nous dashboard UI")
    serve_p.add_argument("--port", type=int, default=8501, help="Port (default: 8501)")

    bind_p = sub.add_parser("bind", help="Bind a conversation to a work item")
    bind_p.add_argument("type", help="Work type: feature, bugfix, task, research, review")
    bind_p.add_argument("name", help="Item name")
    bind_p.add_argument("--project", "-p", help="Project name")
    bind_p.add_argument("--conversation", "-c", help="Explicit conversation ID (default: latest unbound)")

    hook_p = sub.add_parser("hook", help="Hook handlers")
    hook_sub = hook_p.add_subparsers(dest="hook_command")
    hook_sub.add_parser("response", help="Handle afterAgentResponse")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    commands = {
        "init": cmd_init,
        "create": cmd_create,
        "start": cmd_start,
        "phase": cmd_phase,
        "status": cmd_status,
        "check": cmd_check,
        "serve": cmd_serve,
        "bind": cmd_bind,
        "hook": lambda a: cmd_hook_response(a) if getattr(a, "hook_command", None) == "response" else parser.parse_args(["hook", "--help"]),
    }

    handler = commands.get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)

    handler(args)


if __name__ == "__main__":
    main()
