from datetime import datetime, timezone

from automatizacion_content.config import get_settings
from automatizacion_content.reliability import make_client, request_with_retry, with_semaphore
from automatizacion_content.state import VisualJob

OPENAI_IMAGES_URL = "https://api.openai.com/v1/images/generations"


def _headers(idempotency: str) -> dict[str, str]:
    s = get_settings()
    return {
        "Authorization": f"Bearer {s.openai_api_key}",
        "Content-Type": "application/json",
        "Idempotency-Key": idempotency,
    }


@with_semaphore("image", "image_max_concurrency")
async def submit_image(prompt: str, *, idempotency: str) -> VisualJob:
    """OpenAI image generation is synchronous: we submit and get back the asset URL.

    The result is wrapped in a VisualJob with status="succeeded" so the rest of the
    pipeline (which is uniform over async providers) keeps working unchanged.
    """
    s = get_settings()
    body = {
        "model": s.image_model,
        "prompt": prompt,
        "n": 1,
        "size": s.image_size,
        "quality": s.image_quality,
    }
    now = datetime.now(timezone.utc).isoformat()

    async with make_client(read=120.0) as client:
        resp = await request_with_retry(
            "POST",
            OPENAI_IMAGES_URL,
            client=client,
            json=body,
            headers=_headers(idempotency),
        )
        if resp.status_code >= 400:
            return VisualJob(
                job_id=idempotency,
                provider="openai",
                kind="image",
                prompt=prompt,
                status="failed",
                error=f"{resp.status_code}: {resp.text[:300]}",
                created_at=now,
                updated_at=now,
            )
        data = resp.json()

    first = (data.get("data") or [{}])[0]
    asset = first.get("url") or first.get("b64_json")
    return VisualJob(
        job_id=idempotency,
        provider="openai",
        kind="image",
        prompt=prompt,
        status="succeeded" if asset else "failed",
        asset_url=asset,
        created_at=now,
        updated_at=now,
        **({"error": "no image returned"} if not asset else {}),
    )


async def poll_image(job_id: str) -> VisualJob:
    """OpenAI returns sync, so the job is already terminal — this is a no-op for the poller."""
    raise RuntimeError(
        "OpenAI image jobs are synchronous and terminal at submission; poll should not be called."
    )
