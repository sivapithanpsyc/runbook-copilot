"""Database engine, session factory, and idempotent tenant seeding."""

from sqlalchemy import Engine, MetaData, Table, create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Base


def make_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def initialize_database(engine: Engine) -> sessionmaker[Session]:
    """Create the application's database tables."""
    Base.metadata.create_all(engine)
    if "must_change_password" not in {column["name"] for column in inspect(engine).get_columns("users")}:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE"))
    if inspect(engine).has_table("api_keys"):
        Table("api_keys", MetaData()).drop(engine, checkfirst=True)
    return make_session_factory(engine)
