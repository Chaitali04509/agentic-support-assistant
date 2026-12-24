"""Churn prediction.

In AWS the pretrained model is served from a SageMaker endpoint that takes one
CSV row of features and returns a probability. Locally (or if the endpoint is
unavailable) a transparent heuristic stands in, so the agent always gets an
answer and the response says which source produced it.
"""

import logging
import math
from dataclasses import dataclass
from functools import lru_cache

from ..config import get_settings
from ..models import Customer

log = logging.getLogger(__name__)

PLAN_CODES = {"basic": 0, "pro": 1, "enterprise": 2}


@dataclass
class ChurnPrediction:
    customer_id: int
    probability: float
    source: str

    @property
    def risk(self) -> str:
        if self.probability >= 0.6:
            return "high"
        if self.probability >= 0.3:
            return "medium"
        return "low"


def features(c: Customer) -> list[float]:
    """Feature order must match the model's training columns."""
    return [
        float(c.tenure_months),
        float(c.monthly_spend),
        float(c.tickets_last_90d),
        float(PLAN_CODES.get(c.plan, 0)),
    ]


def heuristic_probability(f: list[float]) -> float:
    tenure, spend, tickets, plan = f
    z = -0.5 - 0.06 * tenure + 0.45 * tickets - 0.004 * spend - 0.3 * plan
    return round(1 / (1 + math.exp(-z)), 3)


@lru_cache
def _sagemaker_client():
    import boto3

    return boto3.client("sagemaker-runtime", region_name=get_settings().aws_region)


def predict_churn(customer: Customer) -> ChurnPrediction:
    f = features(customer)
    endpoint = get_settings().sagemaker_endpoint
    if endpoint:
        try:
            resp = _sagemaker_client().invoke_endpoint(
                EndpointName=endpoint,
                ContentType="text/csv",
                Accept="text/csv",
                Body=",".join(str(x) for x in f),
            )
            prob = float(resp["Body"].read().decode().strip().split(",")[0])
            return ChurnPrediction(customer.id, round(prob, 3), "sagemaker")
        except Exception:  # endpoint down or misconfigured: degrade, don't fail the agent
            log.exception("SageMaker churn endpoint failed; using heuristic")
    return ChurnPrediction(customer.id, heuristic_probability(f), "heuristic")
