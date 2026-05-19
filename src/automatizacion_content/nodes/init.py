from datetime import datetime, timezone

from automatizacion_content.state import ContentState, ErrorEntry


async def init_node(state: ContentState) -> dict:
    cfg = state["pipeline_config"]
    base = {
        "cancel_requested": False,
        "raw_research": [],
        "raw_scraped": [],
        "curated_research": [],
        "curated_scraped": [],
        "image_prompts": [],
        "video_prompts": [],
        "image_jobs": [],
        "video_jobs": [],
        "citations": [],
        "errors": [],
        "draft": "",
        "final_copy": "",
    }

    if cfg.get("generate_video") and not cfg.get("generate_images"):
        # Higgsfield is image-to-video — refuse early so the fanout skips everything.
        # The fanout function reads `status` and routes to END when it's "failed".
        err = ErrorEntry(
            node="init",
            message=(
                "generate_video=True requires generate_images=True (Higgsfield is image-to-video). "
                "Enable images or disable video."
            ),
            at=datetime.now(timezone.utc).isoformat(),
            recoverable=False,
        )
        return {**base, "status": "failed", "errors": [err]}

    return {**base, "status": "running"}
