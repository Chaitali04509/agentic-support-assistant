"""Tools the support agent can call.

Read tools return data scoped to the ticket's own customer. "propose_*" tools
never change anything: they queue an Action for a human to approve or reject.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Action, ActionType, Order, Ticket, TicketStatus
from ..services.churn import predict_churn


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


RATIONALE = {"type": "string", "description": "One or two sentences on why, for the reviewer."}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_customer",
        "description": "Get the profile of the customer who opened this ticket: plan, tenure, spend and recent ticket count.",
        "input_schema": _schema({}, []),
        "strict": True,
    },
    {
        "name": "list_orders",
        "description": "List this customer's orders, newest first, with status, total, tracking number and amount already refunded.",
        "input_schema": _schema({}, []),
        "strict": True,
    },
    {
        "name": "get_order",
        "description": "Look up one of this customer's orders by its numeric id.",
        "input_schema": _schema({"order_id": {"type": "integer"}}, ["order_id"]),
        "strict": True,
    },
    {
        "name": "predict_churn",
        "description": "Get the churn-model probability (0-1) that this customer cancels in the next 90 days, with a low/medium/high risk band.",
        "input_schema": _schema({}, []),
        "strict": True,
    },
    {
        "name": "propose_refund",
        "description": "Queue a refund on one of this customer's orders for human approval. Nothing is refunded until a reviewer approves.",
        "input_schema": _schema(
            {
                "order_id": {"type": "integer"},
                "amount": {"type": "number", "description": "Amount in USD."},
                "rationale": RATIONALE,
            },
            ["order_id", "amount", "rationale"],
        ),
        "strict": True,
    },
    {
        "name": "propose_cancel_order",
        "description": "Queue cancellation of an order that is still processing, for human approval.",
        "input_schema": _schema(
            {"order_id": {"type": "integer"}, "rationale": RATIONALE},
            ["order_id", "rationale"],
        ),
        "strict": True,
    },
    {
        "name": "draft_reply",
        "description": "Draft the reply email to the customer. A reviewer can edit it before it is sent. Call this exactly once, last.",
        "input_schema": _schema(
            {
                "message": {"type": "string", "description": "The full email body."},
                "rationale": RATIONALE,
            },
            ["message", "rationale"],
        ),
        "strict": True,
    },
]


class ToolError(Exception):
    pass


@dataclass
class ToolContext:
    db: Session
    ticket: Ticket
    run_id: int | None


def _order_dict(o: Order) -> dict[str, Any]:
    return {
        "order_id": o.id,
        "item": o.item,
        "total": float(o.total),
        "status": o.status,
        "tracking_number": o.tracking_number,
        "refunded_amount": float(o.refunded_amount),
        "created_at": o.created_at.isoformat(),
    }


def _own_order(ctx: ToolContext, order_id: int) -> Order:
    order = ctx.db.get(Order, order_id)
    if order is None or order.customer_id != ctx.ticket.customer_id:
        raise ToolError(f"No order {order_id} for this customer")
    return order


def _queue(ctx: ToolContext, type_: ActionType, payload: dict, rationale: str) -> dict:
    action = Action(
        ticket_id=ctx.ticket.id,
        run_id=ctx.run_id,
        type=type_,
        payload=payload,
        rationale=rationale,
    )
    ctx.db.add(action)
    ctx.ticket.status = TicketStatus.AWAITING_APPROVAL
    ctx.db.flush()
    return {"action_id": action.id, "status": "pending_human_approval"}


def get_customer(ctx: ToolContext, _: dict) -> dict:
    c = ctx.ticket.customer
    return {
        "name": c.name,
        "email": c.email,
        "plan": c.plan,
        "tenure_months": c.tenure_months,
        "monthly_spend": float(c.monthly_spend),
        "tickets_last_90d": c.tickets_last_90d,
    }


def list_orders(ctx: ToolContext, _: dict) -> dict:
    orders = ctx.db.scalars(
        select(Order).where(Order.customer_id == ctx.ticket.customer_id).order_by(Order.created_at.desc())
    ).all()
    return {"orders": [_order_dict(o) for o in orders]}


def get_order(ctx: ToolContext, args: dict) -> dict:
    return _order_dict(_own_order(ctx, int(args["order_id"])))


def churn(ctx: ToolContext, _: dict) -> dict:
    p = predict_churn(ctx.ticket.customer)
    return {"probability": p.probability, "risk": p.risk, "source": p.source}


def propose_refund(ctx: ToolContext, args: dict) -> dict:
    order = _own_order(ctx, int(args["order_id"]))
    amount = round(float(args["amount"]), 2)
    refundable = float(order.total) - float(order.refunded_amount)
    if amount <= 0 or amount > refundable + 1e-9:
        raise ToolError(f"Amount must be between 0 and the refundable {refundable:.2f}")
    return _queue(ctx, ActionType.REFUND, {"order_id": order.id, "amount": amount}, args["rationale"])


def propose_cancel_order(ctx: ToolContext, args: dict) -> dict:
    order = _own_order(ctx, int(args["order_id"]))
    if order.status != "processing":
        raise ToolError(f"Order {order.id} is {order.status}; only processing orders can be cancelled")
    return _queue(ctx, ActionType.CANCEL_ORDER, {"order_id": order.id}, args["rationale"])


def draft_reply(ctx: ToolContext, args: dict) -> dict:
    return _queue(ctx, ActionType.SEND_REPLY, {"message": args["message"]}, args["rationale"])


HANDLERS: dict[str, Callable[[ToolContext, dict], dict]] = {
    "get_customer": get_customer,
    "list_orders": list_orders,
    "get_order": get_order,
    "predict_churn": churn,
    "propose_refund": propose_refund,
    "propose_cancel_order": propose_cancel_order,
    "draft_reply": draft_reply,
}


def run_tool(ctx: ToolContext, name: str, args: dict) -> tuple[str, bool]:
    """Returns (json result, is_error)."""
    handler = HANDLERS.get(name)
    if handler is None:
        return json.dumps({"error": f"Unknown tool {name}"}), True
    try:
        return json.dumps(handler(ctx, args)), False
    except (ToolError, KeyError, ValueError, TypeError) as e:
        return json.dumps({"error": str(e)}), True
