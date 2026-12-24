from app.models import Action, Order, Ticket


def _queue(db, ticket, type_, payload):
    a = Action(ticket_id=ticket.id, type=type_, payload=payload, rationale="test")
    db.add(a)
    ticket.status = "awaiting_approval"
    db.commit()
    return a


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_list_and_get_tickets(client):
    tickets = client.get("/api/tickets").json()
    assert len(tickets) == 3
    detail = client.get(f"/api/tickets/{tickets[0]['id']}").json()
    assert detail["actions"] == [] and detail["runs"] == []
    assert client.get("/api/tickets/9999").status_code == 404


def test_create_ticket_for_new_customer(client):
    r = client.post(
        "/api/tickets",
        json={"customer_email": "new@example.com", "subject": "Hi", "body": "Question"},
    )
    assert r.status_code == 201
    assert r.json()["customer"]["email"] == "new@example.com"


def test_webhook_secret_enforced(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "webhook_secret", "s3cret")
    body = {"customer_email": "a@example.com", "subject": "s", "body": "b"}
    assert client.post("/api/tickets", json=body).status_code == 401
    ok = client.post("/api/tickets", json=body, headers={"X-Webhook-Secret": "s3cret"})
    assert ok.status_code == 201


def test_approve_refund_executes_it(client, db):
    ticket = db.query(Ticket).filter_by(subject="Mug arrived cracked").one()
    order = db.query(Order).filter_by(customer_id=ticket.customer_id, status="delivered").one()
    a = _queue(db, ticket, "refund", {"order_id": order.id, "amount": 64.0})

    r = client.post(f"/api/actions/{a.id}/approve", json={"reviewer": "alex"})
    assert r.status_code == 200
    assert r.json()["status"] == "executed"
    db.refresh(order)
    assert float(order.refunded_amount) == 64.0 and order.status == "refunded"

    # Can't decide twice.
    again = client.post(f"/api/actions/{a.id}/approve", json={"reviewer": "alex"})
    assert again.status_code == 409


def test_reject_leaves_order_untouched(client, db):
    ticket = db.query(Ticket).filter_by(subject="Mug arrived cracked").one()
    order = db.query(Order).filter_by(customer_id=ticket.customer_id, status="processing").one()
    a = _queue(db, ticket, "cancel_order", {"order_id": order.id})

    r = client.post(f"/api/actions/{a.id}/reject", json={"reviewer": "alex", "note": "Call first"})
    assert r.json()["status"] == "rejected"
    db.refresh(order)
    assert order.status == "processing"
    assert client.get(f"/api/tickets/{ticket.id}").json()["status"] == "open"


def test_edited_reply_is_sent_and_resolves_ticket(client, db):
    ticket = db.query(Ticket).filter_by(subject="Invoice copy").one()
    a = _queue(db, ticket, "send_reply", {"message": "draft"})

    r = client.post(
        f"/api/actions/{a.id}/approve",
        json={"reviewer": "alex", "edited_message": "Edited by a human"},
    )
    assert r.json()["payload"]["message"] == "Edited by a human"
    assert client.get(f"/api/tickets/{ticket.id}").json()["status"] == "resolved"


def test_cancel_shipped_order_fails_safely(client, db):
    ticket = db.query(Ticket).filter_by(subject="Where is my blanket??").one()
    order = db.query(Order).filter_by(customer_id=ticket.customer_id).one()
    a = _queue(db, ticket, "cancel_order", {"order_id": order.id})
    r = client.post(f"/api/actions/{a.id}/approve", json={"reviewer": "alex"})
    assert r.json()["status"] == "failed"
    assert "can't be cancelled" in r.json()["result"]


def test_pending_actions_filter(client, db):
    ticket = db.query(Ticket).first()
    _queue(db, ticket, "send_reply", {"message": "x"})
    assert len(client.get("/api/actions?pending_only=true").json()) == 1


def test_customer_orders_and_churn(client, db):
    ticket = db.query(Ticket).filter_by(subject="Where is my blanket??").one()
    cid = ticket.customer_id
    assert len(client.get(f"/api/customers/{cid}/orders").json()) == 1
    churn = client.get(f"/api/customers/{cid}/churn").json()
    assert churn["source"] == "heuristic"
    assert churn["risk"] == "high"
