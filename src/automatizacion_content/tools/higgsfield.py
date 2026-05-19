from datetime import datetime, timezone

from automatizacion_content.config import get_settings
from automatizacion_content.reliability import make_client, request_with_retry
from automatizacion_content.state import VisualJob

HF_BASE = "https://api.higgsfield.ai"
HF_GENERATIONS = f"{HF_BASE}/v1/generations"


def _headers(idempotency: str | None = None) -> dict[str, str]:
    s = get_settings()
    headers = {
        "Authorization": f"Bearer {s.hf_key}",
        "Content-Type": "application/json",
    }
    if idempotency:
        headers["Idempotency-Key"] = idempotency
    return headers


async def submit_video(
    prompt: str,
    *,
    input_image: str,
    idempotency: str,
) -> VisualJob:
    s = get_settings()
    body = {
        "task": "image-to-video",
        "model": s.video_model,
        "prompt": prompt,
        "input_image": input_image,
        "duration": s.video_duration,
        "aspect_ratio": s.video_aspect_ratio,
    }
    now = datetime.now(timezone.utc).isoformat()

    async with make_client(read=60.0) as client:
        resp = await request_with_retry(
            "POST",
            HF_GENERATIONS,
            client=client,
            json=body,
            headers=_headers(idempotency),
        )
        if resp.status_code >= 400:
            return VisualJob(
                job_id=idempotency,
                provider="higgsfield",
                kind="video",
                prompt=prompt,
                status="failed",
                error=f"{resp.status_code}: {resp.text[:300]}",
                created_at=now,
                updated_at=now,
            )
        data = resp.json()

    return VisualJob(
        job_id=data.get("id") or idempotency,
        provider="higgsfield",
        kind="video",
        prompt=prompt,
        status="queued",
        created_at=now,
        updated_at=now,
    )


async def poll_video(job_id: str) -> VisualJob:
    now = datetime.now(timezone.utc).isoformat()
    async with make_client() as client:
        resp = await request_with_retry(
            "GET", f"{HF_GENERATIONS}/{job_id}", client=client, headers=_headers()
        )
        resp.raise_for_status()
        data = resp.json()

    status_map = {
        "queued": "queued",
        "pending": "queued",
        "in_progress": "processing",
        "processing": "processing",
        "running": "processing",
        "completed": "succeeded",
        "succeeded": "succeeded",
        "failed": "failed",
        "error": "failed",
        "cancelled": "failed",
        "canceled": "failed",
    }
    raw_status = (data.get("status") or "processing").lower()
    mapped = status_map.get(raw_status, "processing")

    out: VisualJob = {
        "job_id": data.get("id") or job_id,
        "provider": "higgsfield",
        "kind": "video",
        "prompt": data.get("prompt") or "",
        "status": mapped,
        "created_at": data.get("created_at") or now,
        "updated_at": now,
    }

    asset = (
        data.get("output_url")
        or data.get("video_url")
        or (data.get("output") or {}).get("video_url")
        or (data.get("output") or {}).get("url")
        or (data.get("result") or {}).get("url")
    )
    if asset:
        out["asset_url"] = asset
    if mapped == "failed":
        out["error"] = str(data.get("error") or data.get("message") or "higgsfield job failed")
    return out
