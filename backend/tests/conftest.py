import pytest
from app.core.security_middleware import RateLimitMiddleware
from app.db.database import engine
from app.main import app


@pytest.fixture(autouse=True)
async def _dispose_db_pool():
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
def _reset_rate_limiter_buckets():
    # Ensure sliding-window buckets from earlier test modules do not bleed into subsequent tests.
    node = app.middleware_stack
    while node is not None:
        if isinstance(node, RateLimitMiddleware):
            node.reset()
        node = getattr(node, "app", None)
    yield
