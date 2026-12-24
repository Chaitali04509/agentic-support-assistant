import io
from unittest.mock import MagicMock

from app.config import get_settings
from app.models import Customer
from app.services import churn


def _customer(**kw):
    defaults = dict(
        id=1,
        name="x",
        email="x@example.com",
        plan="basic",
        tenure_months=12,
        monthly_spend=50,
        tickets_last_90d=1,
    )
    return Customer(**{**defaults, **kw})


def test_heuristic_orders_risk_sensibly():
    loyal = churn.predict_churn(_customer(tenure_months=40, plan="enterprise", tickets_last_90d=0))
    unhappy = churn.predict_churn(_customer(tenure_months=2, tickets_last_90d=5))
    assert loyal.probability < unhappy.probability
    assert loyal.risk == "low" and unhappy.risk == "high"
    assert loyal.source == "heuristic"


def test_uses_sagemaker_when_configured(monkeypatch):
    fake = MagicMock()
    fake.invoke_endpoint.return_value = {"Body": io.BytesIO(b"0.734\n")}
    monkeypatch.setattr(get_settings(), "sagemaker_endpoint", "churn-xgb")
    monkeypatch.setattr(churn, "_sagemaker_client", lambda: fake)

    p = churn.predict_churn(_customer())
    assert (p.probability, p.source, p.risk) == (0.734, "sagemaker", "high")
    kwargs = fake.invoke_endpoint.call_args.kwargs
    assert kwargs["EndpointName"] == "churn-xgb"
    assert kwargs["Body"] == "12.0,50.0,1.0,0.0"


def test_falls_back_when_sagemaker_errors(monkeypatch):
    fake = MagicMock()
    fake.invoke_endpoint.side_effect = RuntimeError("endpoint down")
    monkeypatch.setattr(get_settings(), "sagemaker_endpoint", "churn-xgb")
    monkeypatch.setattr(churn, "_sagemaker_client", lambda: fake)
    assert churn.predict_churn(_customer()).source == "heuristic"
