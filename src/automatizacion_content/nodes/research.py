from langgraph.types import Command

from automatizacion_content.nodes._guard import cancel_check, error_entry
from automatizacion_content.state import ContentState
from automatizacion_content.tools.tavily import tavily_search


async def research_node(state: ContentState) -> dict | Command:
    cancelled = cancel_check(state)
    if cancelled is not None:
        return cancelled

    try:
        sources = await tavily_search(
            state["topic"],
            depth=state["pipeline_config"].get("research_depth", "quick"),
        )
        return {"raw_research": sources}
    except Exception as exc:  # noqa: BLE001 — provider boundary
        return {"errors": [error_entry("research", str(exc), recoverable=True)]}
