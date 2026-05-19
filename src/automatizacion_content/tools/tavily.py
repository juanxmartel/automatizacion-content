from datetime import datetime, timezone

from automatizacion_content.config import get_settings
from automatizacion_content.reliability import make_client, request_with_retry
from automatizacion_content.state import Source

TAVILY_URL = "https://api.tavily.com/search"


async def tavily_search(query: str, depth: str = "quick", max_results: int = 8) -> list[Source]:
    s = get_settings()
    payload = {
        "api_key": s.tavily_api_key,
        "query": query,
        "search_depth": "advanced" if depth == "deep" else "basic",
        "max_results": max_results,
        "include_answer": False,
    }

    async with make_client() as client:
        resp = await request_with_retry("POST", TAVILY_URL, client=client, json=payload)
        resp.raise_for_status()
        data = resp.json()

    now = datetime.now(timezone.utc).isoformat()
    sources: list[Source] = []
    for item in data.get("results", []):
        sources.append(
            Source(
                url=item["url"],
                title=item.get("title", ""),
                source_type="tavily",
                provider="tavily",
                retrieved_at=now,
                raw_ref=item.get("url", ""),
                snippet=item.get("content", ""),
            )
        )
    return sources
