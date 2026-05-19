from langchain_anthropic import ChatAnthropic
from langgraph.types import Command

from automatizacion_content.config import get_settings
from automatizacion_content.nodes._guard import cancel_check, error_entry
from automatizacion_content.state import ContentState


def _format_sources(state: ContentState) -> str:
    parts = []
    for src in state.get("curated_research", []):
        parts.append(f"- [{src.get('title') or src['url']}]({src['url']}): {src.get('snippet', '')}")
    for fact in state.get("curated_scraped", []):
        parts.append(
            f"- [{fact['source']['url']}] ({fact['extract_intent']}) — "
            f"{fact['claim']} ({fact['confidence']:.2f})\n  > {fact['excerpt']}"
        )
    return "\n".join(parts) or "(no sources)"


async def writing_node(state: ContentState) -> dict | Command:
    cancelled = cancel_check(state)
    if cancelled is not None:
        return cancelled

    s = get_settings()
    llm = ChatAnthropic(
        model=s.anthropic_model_writer,
        api_key=s.anthropic_api_key,
        max_tokens=4096,
    )
    prompt = (
        "You are a senior content writer. Produce a thorough draft in markdown about the topic, "
        "grounded ONLY in the sources provided. Cite each non-trivial claim inline as "
        "[url]. Do not invent facts.\n\n"
        f"Topic: {state['topic']}\n\n"
        f"Sources:\n{_format_sources(state)}\n"
    )

    try:
        response = await llm.ainvoke(prompt)
        return {"draft": response.content if isinstance(response.content, str) else str(response.content)}
    except Exception as exc:  # noqa: BLE001
        return {"errors": [error_entry("writing", str(exc))], "status": "failed"}
