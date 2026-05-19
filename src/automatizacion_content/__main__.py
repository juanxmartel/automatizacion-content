import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from uvicorn import Config, Server  # noqa: E402

from automatizacion_content.config import get_settings  # noqa: E402


async def _serve() -> None:
    s = get_settings()
    config = Config(
        "automatizacion_content.api.main:app",
        host=s.api_host,
        port=s.api_port,
        log_level="info",
        loop="none",  # don't let uvicorn override our policy on Windows
    )
    server = Server(config)
    await server.serve()


def main() -> None:
    asyncio.run(_serve())


if __name__ == "__main__":
    main()
