from contextlib import asynccontextmanager

from fastapi import FastAPI
from psycopg_pool import AsyncConnectionPool

from automatizacion_content.api.niches_routes import router as niches_router
from automatizacion_content.api.routes import router as api_router
from automatizacion_content.api.sse import router as sse_router
from automatizacion_content.checkpointer import open_checkpointer
from automatizacion_content.config import get_settings
from automatizacion_content.graph import build_graph
from automatizacion_content.jobs.poller import start_poller
from automatizacion_content.niches.migrations import ensure_niches_table
from automatizacion_content.niches.repository import NicheRepository


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    pool = AsyncConnectionPool(s.database_url, open=False, min_size=1, max_size=4)
    await pool.open(wait=True)
    try:
        await ensure_niches_table(pool)
        app.state.niche_pool = pool
        app.state.niche_repo = NicheRepository(pool)

        async with open_checkpointer() as checkpointer:
            graph = build_graph(checkpointer=checkpointer)
            app.state.graph = graph
            app.state.checkpointer = checkpointer
            handle = start_poller(graph, checkpointer, interval_seconds=5.0)
            app.state.poller = handle
            try:
                yield
            finally:
                await handle.aclose()
    finally:
        await pool.close()


app = FastAPI(title="Automatización Content", lifespan=lifespan)
app.include_router(api_router)
app.include_router(sse_router)
app.include_router(niches_router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
