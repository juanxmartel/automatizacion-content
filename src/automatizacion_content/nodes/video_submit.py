import asyncio

from langgraph.types import Command

from automatizacion_content.nodes._guard import cancel_check, error_entry
from automatizacion_content.reliability import idempotency_key
from automatizacion_content.state import ContentState
from automatizacion_content.tools.higgsfield import submit_video


def _first_image_url(state: ContentState) -> str | None:
    """Higgsfield is image-to-video — we need an input image URL from a succeeded image job."""
    for job in state.get("image_jobs", []):
        if job.get("status") == "succeeded" and job.get("asset_url"):
            return job["asset_url"]
    return None


async def video_submit_node(state: ContentState) -> dict | Command:
    cancelled = cancel_check(state)
    if cancelled is not None:
        return cancelled

    input_image = _first_image_url(state)
    if not input_image:
        return {
            "errors": [
                error_entry(
                    "video_submit",
                    "no succeeded image asset available — higgsfield is image-to-video, "
                    "wait for image_submit to complete with at least one succeeded job",
                )
            ],
            "status": "failed",
        }

    prompts: list[str] = state.get("video_prompts") or []
    if not prompts:
        return {"errors": [error_entry("video_submit", "no video_prompts to submit")]}

    topic = state["topic"]
    submit_tasks = [
        submit_video(
            p,
            input_image=input_image,
            idempotency=idempotency_key(topic, "video", input_image, p),
        )
        for p in prompts
    ]
    results = await asyncio.gather(*submit_tasks, return_exceptions=True)

    jobs = []
    errors = []
    for prompt, res in zip(prompts, results, strict=True):
        if isinstance(res, Exception):
            errors.append(
                error_entry("video_submit", f"{prompt[:40]}: {res}", recoverable=True)
            )
        else:
            jobs.append(res)

    return {"video_jobs": jobs, "errors": errors}
