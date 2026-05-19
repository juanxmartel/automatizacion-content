import asyncio

from langgraph.types import Command

from automatizacion_content.nodes._guard import cancel_check, error_entry
from automatizacion_content.reliability import idempotency_key
from automatizacion_content.state import ContentState
from automatizacion_content.tools.openai_images import submit_image


async def image_submit_node(state: ContentState) -> dict | Command:
    cancelled = cancel_check(state)
    if cancelled is not None:
        return cancelled

    prompts: list[str] = state.get("image_prompts") or []
    if not prompts:
        return {"errors": [error_entry("image_submit", "no image_prompts to submit")]}

    topic = state["topic"]
    submit_tasks = [
        submit_image(p, idempotency=idempotency_key(topic, "image", p)) for p in prompts
    ]
    results = await asyncio.gather(*submit_tasks, return_exceptions=True)

    jobs = []
    errors = []
    for prompt, res in zip(prompts, results, strict=True):
        if isinstance(res, Exception):
            errors.append(
                error_entry("image_submit", f"{prompt[:40]}: {res}", recoverable=True)
            )
        else:
            jobs.append(res)

    return {"image_jobs": jobs, "errors": errors}
