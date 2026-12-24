from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://support:support@localhost:5432/support"

    # Claude
    anthropic_model: str = "claude-opus-5-6"
    agent_effort: str = "medium"
    agent_max_steps: int = 8

    # Churn model hosted on SageMaker. When unset, a local heuristic is used.
    sagemaker_endpoint: str | None = None
    aws_region: str = "us-east-1"

    # Shared secret the inbound-ticket Lambda sends in X-Webhook-Secret.
    webhook_secret: str | None = None

    cors_origins: list[str] = ["http://localhost:5173"]
    seed_demo_data: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
