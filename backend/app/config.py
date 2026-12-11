from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed app config. The only place that reads environment variables."""

    model_config = SettingsConfigDict(extra="ignore")

    OMNIROUTE_BASE_URL: str = "http://host.docker.internal:20128/v1"
    OMNIROUTE_API_KEY: str = ""
    MODEL_SMALL: str = ""
    MODEL_LARGE: str = ""
    MODEL_JUDGE: str = ""

    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "vrpipe-dev"
    LANGSMITH_DATASET: str = "vrpipe-eval-v1"
    LANGSMITH_DEV_DATASET: str = "vrpipe-dev-v1"

    GITHUB_TOKEN: SecretStr = SecretStr("")
    GITHUB_REPO: str = "Maaz-319/VAmPI"
    GITHUB_BASE_BRANCH: str = "master"

    DATABASE_URL: str = "postgresql://vrpipe:vrpipe@postgres:5432/vrpipe"
    RUNNER_URL: str = "http://runner:8080"
    FRONTEND_ORIGIN: str = "http://localhost:3000"
    MAX_CONCURRENT_REPORTS: int = 2
    MAX_SPEC_ATTEMPTS: int = 3
    CALIBRATE_RUNS: int = 3
    RUNNER_TIMEOUT_SECONDS: int = 60
    RUNNER_CALIBRATE_TIMEOUT_SECONDS: int = 120
    REPORT_TIMEOUT_SECONDS: int = 1200
    RAG_ENABLED: bool = True
    MAX_VALIDATE_CALLS: int = 6
    MAX_AGENT_MODEL_CALLS: int = 20
    MAX_TOKENS_SMALL: int = 1500
    MAX_TOKENS_LARGE: int = 4000
    MAX_TOKENS_JUDGE: int = 1500
    LLM_TIMEOUT_SECONDS: int = 60
    LLM_MAX_RETRIES: int = 2
    API_TOKEN: str = ""
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    FASTEMBED_CACHE_DIR: str = "/fastembed_cache"
    KNOWLEDGE_DIR: str = "/knowledge"
    VAMPI_DIR: str = "/targets/vampi"
    EVALS_DIR: str = "/evals"

    @property
    def sqlalchemy_url(self) -> str:
        """DATABASE_URL with the psycopg 3 driver, for SQLModel and Alembic."""
        return self.DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)


settings = Settings()
