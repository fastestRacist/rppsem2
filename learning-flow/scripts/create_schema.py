from sqlalchemy import text

from app import models  # noqa: F401
from app.db import Base, engine


def main():
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
        if engine.dialect.name == "postgresql":
            conn.execute(text("""
                CREATE OR REPLACE FUNCTION protect_request_history()
                RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'request_history is append-only';
                END;
                $$;
            """))
            conn.execute(text("DROP TRIGGER IF EXISTS history_append_only ON request_history"))
            conn.execute(text("""
                CREATE TRIGGER history_append_only
                BEFORE UPDATE OR DELETE ON request_history
                FOR EACH ROW EXECUTE FUNCTION protect_request_history()
            """))
        elif engine.dialect.name == "sqlite":
            for action in ("UPDATE", "DELETE"):
                conn.execute(text(f"""
                    CREATE TRIGGER IF NOT EXISTS history_no_{action.lower()}
                    BEFORE {action} ON request_history
                    BEGIN SELECT RAISE(ABORT, 'request_history is append-only'); END
                """))
    print(f"Схема создана: {engine.dialect.name}")


if __name__ == "__main__":
    main()
