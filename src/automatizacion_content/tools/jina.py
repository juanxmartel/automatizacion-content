from automatizacion_content.config import get_settings
from automatizacion_content.reliability import make_client, request_with_retry, with_semaphore

JINA_READER_BASE = "https://r.jina.ai"


@with_semaphore("scrape", "scrape_max_concurrency")
async def jina_read(url: str) -> str:
    """Fetch a URL through Jina Reader, returning markdown."""
    s = get_settings()
    headers = {"Accept": "text/markdown"}
    if s.jina_api_key:
        headers["Authorization"] = f"Bearer {s.jina_api_key}"

    target = f"{JINA_READER_BASE}/{url}"
    async with make_client(read=45.0) as client:
        resp = await request_with_retry("GET", target, client=client, headers=headers)
        resp.raise_for_status()
        return resp.text
