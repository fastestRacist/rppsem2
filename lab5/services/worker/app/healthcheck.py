import asyncio

from sqlalchemy import text

from .db import engine


async def main() -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1 FROM accounts LIMIT 1"))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
