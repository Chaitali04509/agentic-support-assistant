"""Executes actions after a human approves them. The agent never calls this."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..models import Action, ActionStatus, ActionType, Order, Ticket, TicketStatus


class ActionError(Exception):
    pass


def _execute(db: Session, action: Action) -> str:
    p = action.payload
    if action.type == ActionType.SEND_REPLY:
        # Integrate an email provider (e.g. SES) here. The pilot sends from the UI's outbox.
        return f"Reply sent to customer ({len(p.get('message', ''))} chars)"

    order = db.get(Order, p.get("order_id"))
    if order is None:
        raise ActionError(f"Order {p.get('order_id')} not found")
    if order.customer_id != action.ticket.customer_id:
        raise ActionError("Order does not belong to this ticket's customer")

    if action.type == ActionType.REFUND:
        amount = float(p.get("amount", 0))
        remaining = float(order.total) - float(order.refunded_amount)
        if amount <= 0 or amount > remaining + 1e-9:
            raise ActionError(f"Refund {amount:.2f} exceeds refundable {remaining:.2f}")
        order.refunded_amount = float(order.refunded_amount) + amount
        if abs(float(order.refunded_amount) - float(order.total)) < 1e-9:
            order.status = "refunded"
        return f"Refunded ${amount:.2f} on order {order.id}"

    if action.type == ActionType.CANCEL_ORDER:
        if order.status not in ("processing",):
            raise ActionError(f"Order {order.id} is {order.status} and can't be cancelled")
        order.status = "cancelled"
        return f"Cancelled order {order.id}"

    raise ActionError(f"Unknown action type {action.type}")


def decide(
    db: Session,
    action: Action,
    *,
    approve: bool,
    reviewer: str,
    edited_message: str | None = None,
    note: str | None = None,
) -> Action:
    if action.status != ActionStatus.PENDING:
        raise ActionError(f"Action {action.id} is already {action.status}")

    action.decided_by = reviewer
    action.decided_at = datetime.now(UTC)

    if not approve:
        action.status = ActionStatus.REJECTED
        action.result = note or "Rejected by reviewer"
    else:
        if edited_message and action.type == ActionType.SEND_REPLY:
            action.payload = {**action.payload, "message": edited_message}
        try:
            action.result = _execute(db, action)
            action.status = ActionStatus.EXECUTED
        except ActionError as e:
            action.status = ActionStatus.FAILED
            action.result = str(e)

    _update_ticket_status(action.ticket)
    db.commit()
    db.refresh(action)
    return action


def _update_ticket_status(ticket: Ticket) -> None:
    if any(a.status == ActionStatus.PENDING for a in ticket.actions):
        ticket.status = TicketStatus.AWAITING_APPROVAL
    elif any(a.type == ActionType.SEND_REPLY and a.status == ActionStatus.EXECUTED for a in ticket.actions):
        ticket.status = TicketStatus.RESOLVED
    else:
        ticket.status = TicketStatus.OPEN
