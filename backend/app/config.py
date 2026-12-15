"""Central application configuration.

All settings are read from environment variables (or a local `.env` file).
Secrets such as API keys are NEVER hard-coded in source files.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- General ---
    app_name: str = "ResearchPilot"
    environment: str = "development"  # development | production | test
    log_level: str = "INFO"
    log_format: str = "text"  # text | json (structured logs for log collectors)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Database ---
    # Main database: MySQL 8, e.g.
    #   mysql+pymysql://researchpilot:password@localhost:3306/researchpilot?charset=utf8mb4
    # SQLite (the fallback default) needs no setup and is used by the automated tests.
    database_url: str = "sqlite:///./researchpilot.db"

    # --- Auth ---
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    # --- LLM (Groq) ---
    groq_api_key: str = ""
    # Check https://console.groq.com/docs/models for the models currently offered.
    groq_model: str = "openai/gpt-oss-120b"  # planning, analysis, report writing
    groq_fast_model: str = "openai/gpt-oss-20b"  # extraction, verification
    llm_reasoning_effort: str = "low"  # for reasoning models (gpt-oss, qwen3): low | medium | high
    llm_temperature: float = 0.1
    llm_max_retries: int = 4

    # --- Search ---
    search_provider: str = "auto"  # auto | tavily | duckduckgo
    tavily_api_key: str = ""

    # --- Web fetching ---
    fetch_timeout_seconds: float = 15.0
    fetch_max_bytes: int = 3_000_000
    user_agent: str = "ResearchPilot/1.0 (autonomous research assistant)"
    respect_robots_txt: bool = True

    # --- RAG / vector store ---
    chroma_path: str = "./data/chroma"
    embedding_backend: str = "default"  # default (Chroma ONNX MiniLM) | sentence-transformers
    embedding_model: str = "all-MiniLM-L6-v2"

    # --- Background tasks ---
    task_backend: str = "thread"  # thread | celery
    redis_url: str = "redis://localhost:6379/0"
    thread_workers: int = 2

    # --- Usage limits ---
    max_research_per_day: int = 20
    max_follow_ups_per_project: int = 3

    # --- Rate limiting (requests per minute per client IP; 0 disables) ---
    auth_rate_limit_per_minute: int = 10
    research_rate_limit_per_minute: int = 6
    trust_proxy_headers: bool = False  # true behind nginx (docker-compose sets it)

    # --- Live updates (Server-Sent Events) ---
    stream_token_ttl_seconds: int = 120
    stream_poll_interval_seconds: float = 1.0

    # --- Evaluation results (written by `python -m eval.run_eval`) ---
    eval_results_dir: str = "./eval/results"
    # Celery backend: runs with no new log for this long are considered stuck at startup.
    stale_run_minutes: int = 45

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
