from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from automatizacion_content.config import get_settings


@asynccontextmanager
async def open_checkpointer() -> AsyncIterator[AsyncPostgresSaver]:
    """Open the async Postgres checkpointer and run setup() on first use."""
    s = get_settings()
    async with AsyncPostgresSaver.from_conn_string(s.database_url) as cp:
        await cp.setup()
        yield cp
