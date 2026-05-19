from datetime import datetime, timezone

from langchain_anthropic import ChatAnthropic
from langgraph.types import Send
from pydantic import BaseModel, Field

from automatizacion_content.config import get_settings
from automatizacion_content.nodes._guard import cancel_check, error_entry
from automatizacion_content.state import ContentState, ExtractedFact, ScrapeTarget, Source
from automatizacion_content.tools.jina import jina_read


class _Extraction(BaseModel):
    claim: str = Field(description="Normalized claim that answers the extract intent.")
    excerpt: str = Field(description="Verbatim excerpt from the page that supports the claim.")
    confidence: float = Field(ge=0.0, le=1.0)


def scrape_dispatcher(state: ContentState) -> list[Send]:
    """Fan out one Send per scrape target. Empty list short-circuits to the join."""
    targets: list[ScrapeTarget] = state["pipeline_config"].get("scrape_targets", [])
    if not targets or state.get("cancel_requested"):
        return []
    return [Send("scrape_one", {"target": t, "_parent": state}) for t in targets]


async def scrape_one(payload: dict) -> dict:
    target: ScrapeTarget = payload["target"]
    parent: ContentState = payload.get("_parent", {})

    cancelled = cancel_check(parent)
    if cancelled is not None:
        return {}

    s = get_settings()
    try:
        markdown = await jina_read(target["url"])
    except Exception as exc:  # noqa: BLE001
        return {"errors": [error_entry("scrape_one", f"{target['url']}: {exc}", recoverable=True)]}

    llm = ChatAnthropic(
        model=s.anthropic_model_extractor,
        api_key=s.anthropic_api_key,
        max_tokens=1024,
    ).with_structured_output(_Extraction)
    prompt = (
        "You are a precise extractor. Given page content and an extraction intent, "
        "return one claim that directly answers the intent, with a verbatim excerpt.\n\n"
        f"Intent: {target['extract']}\n\n"
        f"Page content (truncated):\n{markdown[:12000]}"
    )

    try:
        result: _Extraction = await llm.ainvoke(prompt)  # type: ignore[assignment]
    except Exception as exc:  # noqa: BLE001
        return {"errors": [error_entry("scrape_one", f"extract {target['url']}: {exc}", True)]}

    now = datetime.now(timezone.utc).isoformat()
    source = Source(
        url=target["url"],
        title=target["url"],
        source_type="jina",
        provider="jina",
        retrieved_at=now,
        raw_ref=target["url"],
    )
    fact = ExtractedFact(
        source=source,
        excerpt=result.excerpt,
        claim=result.claim,
        confidence=result.confidence,
        extract_intent=target["extract"],
    )
    return {"raw_scraped": [fact]}
