import asyncio
import os
import sys

# psycopg async cannot use Windows' default ProactorEventLoop — switch the policy
# before pytest-asyncio creates its loop.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("TAVILY_API_KEY", "test")
# DO NOT set DATABASE_URL here — it would override the real one from .env via pydantic-settings,
# breaking integration tests that need to hit the local Postgres on port 5433.
