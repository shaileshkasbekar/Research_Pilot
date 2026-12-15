"""Database engine and session management (SQLAlchemy 2.0)."""
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

_connect_args = {"check_same_thread": False} if settings.is_sqlite else {}
engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,  # detect dropped connections before using them
    pool_recycle=3600,  # MySQL closes idle connections after `wait_timeout`; recycle before that
)

if settings.is_sqlite:
    # SQLite does not enforce foreign keys unless asked to.
    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _):  # pragma: no cover - trivial
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


BASELINE_REVISION = "0001"


def migrate(target_engine) -> None:
    """Bring a database schema up to date with Alembic migrations.

    Three cases:
    - empty database            -> run every migration from scratch;
    - database created by v1    -> tables exist but Alembic has never run, so the
      (`create_all`, no history)   v1 schema is recorded as the baseline first,
                                   then only the newer migrations are applied;
    - migrated database         -> apply any migrations that are still missing.
    Existing data is never dropped.
    """
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect

    from app.database import models  # noqa: F401  (registers models on Base)

    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.attributes["skip_logging"] = True  # keep the app's own logging configuration
    with target_engine.begin() as conn:
        cfg.attributes["connection"] = conn
        tables = set(inspect(conn).get_table_names())
        if "users" in tables and "alembic_version" not in tables:
            command.stamp(cfg, BASELINE_REVISION)
        command.upgrade(cfg, "head")


def init_db() -> None:
    migrate(engine)
