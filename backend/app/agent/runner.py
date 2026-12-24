"""The agent loop.

A manual tool-use loop on the Claude Messages API, so the app stays in control of
every step: tools run against our database, nothing customer-facing happens
without a human approving the queued Action, and each step is recorded on the
AgentRun for the reviewer to audit.
"""

import json
import logging
from typing import Any

import anthropic
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AgentRun, Ticket
from .prompts import SYSTEM_PROMPT, ticket_message
from .tools import TOOLS, ToolContext, run_tool

log = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"

_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # ANTHROPIC_API_KEY or an `ant auth login` profile
    return _client


def _create(client: Any, messages: list) -> Any:
    s = get_settings()
    return client.beta.messages.create(
        model=s.anthropic_model,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        tools=TOOLS,
        messages=messages,
        output_config={"effort": s.agent_effort},
        # If a safety classifier declines, the API re-runs the request on a fallback model.
        betas=[FALLBACK_BETA],
        fallbacks="default",
    )


def run_agent(db: Session, ticket: Ticket, client: Any | None = None) -> AgentRun:
    client = client or get_client()
    settings = get_settings()

    run = AgentRun(ticket_id=ticket.id, status="running", steps=[])
    db.add(run)
    db.flush()

    steps: list[dict[str, Any]] = []
    ctx = ToolContext(db=db, ticket=ticket, run_id=run.id)
    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": ticket_message(ticket.subject, ticket.body, ticket.customer.email),
        }
    ]

    try:
        for _ in range(settings.agent_max_steps):
            response = _create(client, messages)
            run.input_tokens += response.usage.input_tokens
            run.output_tokens += response.usage.output_tokens

            # Keep the whole assistant turn (thinking blocks included) unchanged.
            messages.append({"role": "assistant", "content": response.content})
            for block in response.content:
                if block.type == "text" and block.text.strip():
                    steps.append({"type": "text", "text": block.text})

            if response.stop_reason == "end_turn":
                run.status = "completed"
                run.summary = next((s["text"] for s in reversed(steps) if s["type"] == "text"), "")
                break
            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason != "tool_use":
                # refusal, max_tokens, schema_enforcement_failed: run none of its tool calls
                run.status = "failed"
                run.summary = f"Agent stopped early ({response.stop_reason})."
                break

            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                output, is_error = run_tool(ctx, block.name, dict(block.input))
                steps.append(
                    {
                        "type": "tool",
                        "name": block.name,
                        "input": dict(block.input),
                        "output": json.loads(output),
                        "is_error": is_error,
                    }
                )
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": output,
                        "is_error": is_error,
                    }
                )
            # All results for one turn go back in a single user message.
            messages.append({"role": "user", "content": results})
        else:
            run.status = "failed"
            run.summary = f"Agent hit the {settings.agent_max_steps}-step limit."
    except anthropic.APIError as e:
        log.exception("Claude API error on ticket %s", ticket.id)
        run.status = "failed"
        run.summary = f"Claude API error: {e.__class__.__name__}"
    except TypeError as e:
        # The SDK raises TypeError when it finds no API key or `ant auth login` profile.
        if "authentication method" not in str(e):
            raise
        log.error("No Claude credentials configured")
        run.status = "failed"
        run.summary = "Claude credentials are not configured (set ANTHROPIC_API_KEY)."

    run.steps = steps
    db.commit()
    db.refresh(run)
    return run
