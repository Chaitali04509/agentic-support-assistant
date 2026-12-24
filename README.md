# Agentic AI Support Assistant

A full-stack support tool where an LLM agent works customer tickets. It looks up orders, checks churn risk, and drafts replies. **A human approves every action before anything happens.**

- **Frontend:** React + TypeScript (Vite). A ticket inbox, the agent's step-by-step trace, and approve/edit/reject controls.
- **Backend:** FastAPI REST API, SQLAlchemy, PostgreSQL.
- **Agent:** Claude Haiku 5.5 (`claude-haiku-5-5`, `high` effort) running a tool-use loop on the Messages API. It costs well under a cent per ticket. Set `ANTHROPIC_MODEL` to use a larger model.
- **ML:** a pretrained churn-prediction model served from a SageMaker endpoint, which the agent calls as a tool.
- **Infra:** Terraform for ECS Fargate, RDS, Lambda, API Gateway, S3, CloudFront, IAM, CloudWatch and Secrets Manager.
- **CI/CD:** GitHub Actions. On every push it runs pytest (against Postgres), lint, the frontend build and `terraform validate`. On `main` it deploys to ECS and S3 through OIDC.

```
               ┌──────────── CloudFront ────────────┐
 browser ────▶ │  /*      → S3 (React build)        │
               │  /api/*  → ALB → ECS Fargate       │──▶ RDS Postgres
               └────────────────────────────────────┘        │
                                       FastAPI + agent ──────┼──▶ Claude API
                                                             └──▶ SageMaker (churn)
 email/form ─▶ API Gateway ─▶ Lambda (ticket webhook) ─▶ POST /api/tickets
```

## How the agent works

[`backend/app/agent/runner.py`](backend/app/agent/runner.py) runs a manual tool-use loop, so the app controls every step.

| Tool | Kind | What it does |
|---|---|---|
| `get_customer`, `list_orders`, `get_order` | read | Customer and order data. **Scoped to the ticket's own customer.** |
| `predict_churn` | read | Calls the SageMaker churn endpoint (falls back to a local heuristic if it's unset or unreachable) |
| `propose_refund`, `propose_cancel_order` | write → queued | Creates a pending `Action` and validates the amount and order state up front |
| `draft_reply` | write → queued | Creates a pending reply that the reviewer can edit |

The agent never executes anything itself. Approved actions run in [`services/actions.py`](backend/app/services/actions.py), which re-checks them at execution time: refund limits, order ownership, and whether the order can still be cancelled.

Every run is stored with its tool calls, results and token usage, so reviewers can see why the agent proposed something.

Other safeguards:

- Tool schemas use `strict: true`.
- Customer text is fenced off as data, not instructions.
- The loop only runs tools when `stop_reason == "tool_use"`.
- A step limit caps each run.
- If the model declines a request (`stop_reason: "refusal"`), the run stops without running any tool calls and is marked failed.
- The system prompt tells the agent to keep to store policy even when a customer argues or claims an exception was approved.

## Run locally

```bash
# 1. Postgres + backend (seeds three demo tickets)
export ANTHROPIC_API_KEY=sk-ant-...      # or: ant auth login, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
docker compose up --build

# 2. Frontend (proxies /api to localhost:8000)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

The API docs are at http://localhost:8000/docs.

Without `SAGEMAKER_ENDPOINT`, churn scores come from the built-in heuristic. The API response says which source produced each score.

### Tests

```bash
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest                          # SQLite by default; CI uses Postgres
.venv/bin/pytest ../lambda/ticket_webhook
```

The agent tests use a scripted fake Claude client, so they are deterministic and cost nothing. They cover:

- the multi-step tool flow
- one-message-per-turn tool results
- cross-customer access being blocked
- over-refund rejection
- refusal handling
- the step limit
- API errors

## Deploy to AWS

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars      # set sagemaker_endpoint_name etc.
terraform init -backend-config="bucket=<your-state-bucket>" -backend-config="region=us-east-1"
terraform apply

# The Claude key is stored outside Terraform state:
aws secretsmanager put-secret-value --secret-id support-assistant/anthropic-api-key --secret-string "$ANTHROPIC_API_KEY"

terraform output github_variables
```

Add each value from `github_variables` as a GitHub Actions **variable** (Settings → Secrets and variables → Actions). After that, every green CI run on `main` deploys:

1. Builds the image and pushes it to ECR.
2. Registers a new task definition and rolls the ECS service (with circuit-breaker rollback).
3. Uploads the frontend to S3 and invalidates CloudFront.

The ECS service needs an image in ECR before it can start. Trigger the Deploy workflow once with **Run workflow** after `terraform apply`.

Notes:

- **No public ALB.** The ALB only accepts traffic from CloudFront's origin-facing prefix list, and RDS sits in subnets with no internet route.
- **No NAT gateway.** Tasks run in public subnets with a public IP, which saves the NAT cost.
- **Agent runs over 60 seconds.** CloudFront's default origin timeout is 60s. For longer runs, request a quota increase (up to 180s) or move `/run` to a background job.
- **Inbound tickets.** `POST <webhook_url>` with `{"email": ..., "subject": ..., "body": ...}`. The Lambda forwards the ticket with a shared secret, and the backend rejects requests without it.

### Churn endpoint contract

The model receives one CSV row: `tenure_months,monthly_spend,tickets_last_90d,plan_code` (basic=0, pro=1, enterprise=2). It returns a probability as `text/csv`. See [`services/churn.py`](backend/app/services/churn.py).

## Project layout

```
backend/            FastAPI app, agent, services, tests, Dockerfile
frontend/           React + Vite UI
lambda/             Inbound-ticket webhook (stdlib only) + tests
infra/terraform/    All AWS infrastructure
.github/workflows/  ci.yml (tests, lint, build, validate) · deploy.yml (ECS + S3)
```
