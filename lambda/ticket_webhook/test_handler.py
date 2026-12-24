import importlib
import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

os.environ.setdefault("BACKEND_URL", "http://backend.test")
os.environ.setdefault("WEBHOOK_SECRET", "s3cret")
sys.path.insert(0, os.path.dirname(__file__))
handler = importlib.import_module("handler")


def test_normalise_maps_email_forwarder_fields():
    t = handler.normalise({"from": " a@b.com ", "text": "hello", "subject": "Hi"})
    assert t == {"customer_email": "a@b.com", "subject": "Hi", "body": "hello"}


def test_missing_body_is_400():
    r = handler.handler({"body": json.dumps({"email": "a@b.com"})}, None)
    assert r["statusCode"] == 400


@pytest.mark.parametrize("payload", [{"email": "a@b.com", "body": "help"}])
def test_forwards_with_secret(payload):
    resp = MagicMock()
    resp.read.return_value = b'{"id": 42}'
    resp.__enter__.return_value = resp
    with patch("urllib.request.urlopen", return_value=resp) as urlopen:
        r = handler.handler({"body": json.dumps(payload)}, None)
    req = urlopen.call_args.args[0]
    assert req.get_header("X-webhook-secret") == "s3cret"
    assert req.full_url == "http://backend.test/api/tickets"
    assert r["statusCode"] == 201 and json.loads(r["body"]) == {"ticket_id": 42}
