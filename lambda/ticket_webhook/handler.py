"""Inbound ticket webhook.

API Gateway (POST /webhook/ticket) -> this Lambda -> backend POST /api/tickets.
Accepts a form or email-forwarder payload, normalises it, and forwards it with
the shared webhook secret. Standard library only, so there's nothing to package.
"""

import json
import logging
import os
import urllib.error
import urllib.request

log = logging.getLogger()
log.setLevel(logging.INFO)

BACKEND_URL = os.environ["BACKEND_URL"].rstrip("/")
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def normalise(payload: dict) -> dict:
    """Map common field names (web form, email forwarders) to the ticket schema."""
    email = payload.get("customer_email") or payload.get("from") or payload.get("email")
    subject = payload.get("subject") or "(no subject)"
    body = payload.get("body") or payload.get("text") or payload.get("message")
    if not email or not body:
        raise ValueError("email and body are required")
    return {"customer_email": email.strip(), "subject": subject.strip()[:200], "body": body.strip()}


def handler(event, _context):
    try:
        raw = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            import base64

            raw = base64.b64decode(raw).decode()
        ticket = normalise(json.loads(raw))
    except (ValueError, json.JSONDecodeError) as e:
        return _response(400, {"error": str(e)})

    req = urllib.request.Request(
        f"{BACKEND_URL}/api/tickets",
        data=json.dumps(ticket).encode(),
        headers={"Content-Type": "application/json", "X-Webhook-Secret": WEBHOOK_SECRET},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            created = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        log.error("Backend rejected ticket: %s %s", e.code, e.read()[:500])
        return _response(502, {"error": "backend rejected the ticket"})
    except urllib.error.URLError as e:
        log.error("Backend unreachable: %s", e)
        return _response(502, {"error": "backend unreachable"})

    log.info("Created ticket %s", created.get("id"))
    return _response(201, {"ticket_id": created.get("id")})
