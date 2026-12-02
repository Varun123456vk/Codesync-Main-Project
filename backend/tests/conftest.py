import pytest
from app.db.database import engine


@pytest.fixture(autouse=True)
async def _dispose_db_pool():
    yield
    await engine.dispose()
