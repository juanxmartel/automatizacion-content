from automatizacion_content.state import ContentState


async def collect_node(state: ContentState) -> dict:
    """Join barrier after research + scrape fan-out. Pre-seeds curated lists with raw."""
    return {
        "curated_research": state.get("curated_research") or list(state.get("raw_research", [])),
        "curated_scraped": state.get("curated_scraped") or list(state.get("raw_scraped", [])),
    }
