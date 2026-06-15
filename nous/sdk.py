"""Cursor SDK integration for Nous — programmatic agent control."""

import os
import sys
from pathlib import Path

try:
    from cursor_sdk import Agent, AgentOptions, LocalAgentOptions, CursorAgentError
    SDK_AVAILABLE = True
except ImportError:
    SDK_AVAILABLE = False


def sdk_ready() -> bool:
    """True if cursor-sdk is installed and CURSOR_API_KEY is set."""
    return SDK_AVAILABLE and bool(os.environ.get("CURSOR_API_KEY"))


def start_agent(prompt: str, cwd: str, model: str = "composer-2.5") -> str | None:
    """Create a Cursor agent, send the prompt, stream output. Returns agent_id."""
    if not SDK_AVAILABLE:
        return None

    api_key = os.environ.get("CURSOR_API_KEY")
    if not api_key:
        return None

    with Agent.create(
        model=model,
        api_key=api_key,
        local=LocalAgentOptions(cwd=cwd),
    ) as agent:
        agent_id = agent.agent_id
        run = agent.send(prompt)

        for message in run.messages():
            if message.type == "assistant":
                for block in message.message.content:
                    if block.type == "text":
                        print(block.text, end="", flush=True)
        print()

        result = run.wait()
        if result.status == "error":
            print(f"\nAgent run failed: {result.id}", file=sys.stderr)

        return agent_id


def resume_agent(agent_id: str, prompt: str) -> bool:
    """Resume an existing agent and send a follow-up prompt. Returns success."""
    if not SDK_AVAILABLE:
        return False

    api_key = os.environ.get("CURSOR_API_KEY")
    if not api_key:
        return False

    try:
        with Agent.resume(
            agent_id,
            AgentOptions(api_key=api_key),
        ) as agent:
            run = agent.send(prompt)

            for message in run.messages():
                if message.type == "assistant":
                    for block in message.message.content:
                        if block.type == "text":
                            print(block.text, end="", flush=True)
            print()

            result = run.wait()
            return result.status != "error"

    except (CursorAgentError, Exception) as e:
        print(f"Failed to resume agent: {e}", file=sys.stderr)
        return False
