from langchain_anthropic import ChatAnthropic
from langgraph.types import Command
from pydantic import BaseModel, Field

from automatizacion_content.config import get_settings
from automatizacion_content.nodes._guard import cancel_check, error_entry
from automatizacion_content.state import ContentState


class _ImagePrompts(BaseModel):
    prompts: list[str] = Field(min_length=1, max_length=5)


async def image_prompts_node(state: ContentState) -> dict | Command:
    cancelled = cancel_check(state)
    if cancelled is not None:
        return cancelled

    s = get_settings()
    llm = ChatAnthropic(
        model=s.anthropic_model_copy,
        api_key=s.anthropic_api_key,
        max_tokens=1024,
    ).with_structured_output(_ImagePrompts)

    try:
        result: _ImagePrompts = await llm.ainvoke(  # type: ignore[assignment]
            "Given the final copy, write 3 concise, visual image prompts (one sentence each, "
            "specific subject + style + composition) that illustrate distinct sections.\n\n"
            f"Final copy:\n{state.get('final_copy', '')}"
        )
    except Exception as exc:  # noqa: BLE001
        return {"errors": [error_entry("image_prompts", str(exc))]}

    return {"image_prompts": result.prompts}
