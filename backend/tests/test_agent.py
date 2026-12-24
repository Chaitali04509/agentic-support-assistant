import json

import anthropic

from app.agent.runner import run_agent
from app.models import Action, ActionStatus, Order, Ticket

from .conftest import FakeClaude, response, text, tool_use


def _maya_ticket(db):
    return db.query(Ticket).filter(Ticket.subject == "Mug arrived cracked").one()


def _maya_orders(db, ticket):
    return {o.item: o for o in db.query(Order).filter_by(customer_id=ticket.customer_id)}


def test_agent_looks_up_orders_and_queues_actions_for_approval(db):
    ticket = _maya_ticket(db)
    orders = _maya_orders(db, ticket)
    set_id = orders["Ceramic pour-over set"].id
    grinder_id = orders["Coffee grinder"].id

    fake = FakeClaude(
        [
            response([tool_use("t1", "list_orders", {}), tool_use("t2", "predict_churn", {})], "tool_use"),
            response(
                [
                    tool_use(
                        "t3",
                        "propose_refund",
                        {"order_id": set_id, "amount": 64.0, "rationale": "Arrived damaged"},
                    ),
                    tool_use(
                        "t4",
                        "propose_cancel_order",
                        {"order_id": grinder_id, "rationale": "Still processing"},
                    ),
                ],
                "tool_use",
            ),
            response(
                [tool_use("t5", "draft_reply", {"message": "Hi Maya, ...", "rationale": "Confirms both"})],
                "tool_use",
            ),
            response([text("Refund and cancellation queued. Reply drafted.")], "end_turn"),
        ]
    )

    run = run_agent(db, ticket, client=fake)

    assert run.status == "completed"
    assert run.summary == "Refund and cancellation queued. Reply drafted."
    assert run.input_tokens == 400

    actions = db.query(Action).filter_by(ticket_id=ticket.id).order_by(Action.id).all()
    assert [a.type for a in actions] == ["refund", "cancel_order", "send_reply"]
    assert all(a.status == ActionStatus.PENDING for a in actions)
    assert ticket.status == "awaiting_approval"

    # Nothing was executed: the order is untouched until a human approves.
    db.refresh(orders["Ceramic pour-over set"])
    assert float(orders["Ceramic pour-over set"].refunded_amount) == 0

    # All tool results for a turn go back in one user message, matched by id.
    second_request = fake.requests[1]["messages"]
    results = second_request[-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert json.loads(results[0]["content"])["orders"][0]["item"] == "Coffee grinder"


def test_request_uses_configured_model_effort_and_fallbacks(db):
    fake = FakeClaude([response([text("done")], "end_turn")])
    run_agent(db, _maya_ticket(db), client=fake)
    req = fake.requests[0]
    assert req["model"] == "claude-opus-5-6"
    assert req["output_config"] == {"effort": "medium"}
    assert req["fallbacks"] == "default"
    assert all(t["strict"] for t in req["tools"])


def test_agent_cannot_touch_another_customers_order(db):
    ticket = _maya_ticket(db)
    other = db.query(Order).filter(Order.customer_id != ticket.customer_id).first()
    fake = FakeClaude(
        [
            response(
                [tool_use("t1", "propose_refund", {"order_id": other.id, "amount": 1, "rationale": "x"})],
                "tool_use",
            ),
            response([text("ok")], "end_turn"),
        ]
    )
    run = run_agent(db, ticket, client=fake)

    tool_step = next(s for s in run.steps if s["type"] == "tool")
    assert tool_step["is_error"] is True
    assert db.query(Action).count() == 0


def test_refund_over_order_total_is_rejected_by_tool(db):
    ticket = _maya_ticket(db)
    set_id = _maya_orders(db, ticket)["Ceramic pour-over set"].id
    fake = FakeClaude(
        [
            response(
                [tool_use("t1", "propose_refund", {"order_id": set_id, "amount": 500, "rationale": "x"})],
                "tool_use",
            ),
            response([text("ok")], "end_turn"),
        ]
    )
    run = run_agent(db, ticket, client=fake)
    assert run.steps[0]["is_error"] is True
    assert "refundable" in run.steps[0]["output"]["error"]


def test_refusal_stops_without_running_tools(db):
    fake = FakeClaude(
        [response([tool_use("t1", "draft_reply", {"message": "x", "rationale": "y"})], "refusal")]
    )
    run = run_agent(db, _maya_ticket(db), client=fake)
    assert run.status == "failed"
    assert "refusal" in run.summary
    assert db.query(Action).count() == 0


def test_step_limit(db, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "agent_max_steps", 2)
    fake = FakeClaude([response([tool_use(f"t{i}", "list_orders", {})], "tool_use") for i in range(2)])
    run = run_agent(db, _maya_ticket(db), client=fake)
    assert run.status == "failed"
    assert "step limit" in run.summary


def test_api_error_marks_run_failed(db):
    class Boom:
        def __init__(self):
            self.beta = self
            self.messages = self

        def create(self, **_):
            raise anthropic.APIConnectionError(request=None)

    run = run_agent(db, _maya_ticket(db), client=Boom())
    assert run.status == "failed"
    assert "APIConnectionError" in run.summary
