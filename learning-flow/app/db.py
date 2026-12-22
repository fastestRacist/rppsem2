import os

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def database_url():
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit
    password = os.getenv("POSTGRES_PASSWORD")
    if not password:
        raise RuntimeError("Укажите POSTGRES_PASSWORD или DATABASE_URL")
    return URL.create(
        "postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "learning"),
        password=password,
        host=os.getenv("POSTGRES_HOST", "db"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "learning"),
    )


engine = create_engine(database_url(), pool_pre_ping=True)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        yield session
