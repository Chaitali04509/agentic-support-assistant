import os
import tempfile
from types import SimpleNamespace

# Must be set before the app is imported. CI overrides DATABASE_URL with Postgres.
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.gettempdir()}/support_assistant_test.db")
os.environ["SEED_DEMO_DATA"] = "false"
os.environ.pop("SAGEMAKER_ENDPOINT", None)
os.environ.pop("WEBHOOK_SECRET", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402


@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = SessionLocal()
    seed(session)
    yield session
    session.close()


@pytest.fixture
def client(db):
    with TestClient(app) as c:
        yield c


# --- A scripted stand-in for the Claude client -------------------------------


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_, name, input_):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=input_)


def response(content, stop_reason):
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=100, output_tokens=20),
    )


class FakeClaude:
    """Returns the scripted responses in order and records each request."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        # Copy the list: the runner appends to it after this call returns.
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        return self._responses.pop(0)
