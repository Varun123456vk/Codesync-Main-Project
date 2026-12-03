"""
Database initialization helper.
Predefined demonstration projects and sample repositories have been intentionally removed
so every authenticated user starts with a clean, user-owned workspace.
"""
import asyncio
from sqlalchemy import text

from app.db.database import engine, Base
import app.models  # noqa: F401


async def seed() -> None:
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
        await conn.run_sync(Base.metadata.create_all)
    print("Database schema verified. No demonstration projects are seeded.")


if __name__ == "__main__":
    asyncio.run(seed())
