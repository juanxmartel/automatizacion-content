import operator
from typing import Annotated, Literal, NotRequired, TypedDict


class Source(TypedDict):
    url: str
    title: str
    source_type: Literal["tavily", "jina", "manual"]
    provider: str
    retrieved_at: str
    raw_ref: str
    snippet: NotRequired[str]


class ScrapeTarget(TypedDict):
    url: str
    extract: str


class ExtractedFact(TypedDict):
    source: Source
    excerpt: str
    claim: str
    confidence: float
    extract_intent: str


class Citation(TypedDict):
    claim: str
    source_url: str
    excerpt: str


class PipelineConfig(TypedDict):
    generate_images: bool
    generate_video: bool
    research_depth: Literal["quick", "deep"]
    scrape_targets: list[ScrapeTarget]
    niche: NotRequired[str]   # preserved for audit; resolution happens in the API layer


class VisualJob(TypedDict):
    job_id: str
    provider: str
    kind: Literal["image", "video"]
    prompt: str
    status: Literal["queued", "processing", "succeeded", "failed"]
    asset_url: NotRequired[str]
    error: NotRequired[str]
    created_at: str
    updated_at: str


class ErrorEntry(TypedDict):
    node: str
    message: str
    at: str
    recoverable: bool


def _merge_visual_jobs(existing: list[VisualJob], new: list[VisualJob]) -> list[VisualJob]:
    """Upsert by job_id so the poller can update status without duplicating."""
    by_id: dict[str, VisualJob] = {j["job_id"]: j for j in existing}
    for job in new:
        by_id[job["job_id"]] = job
    return list(by_id.values())


class ContentState(TypedDict):
    topic: str
    pipeline_config: PipelineConfig
    status: Literal["running", "interrupted", "cancelled", "complete", "failed"]
    cancel_requested: bool

    raw_research: Annotated[list[Source], operator.add]
    raw_scraped: Annotated[list[ExtractedFact], operator.add]

    curated_research: list[Source]
    curated_scraped: list[ExtractedFact]

    draft: str
    final_copy: str
    citations: list[Citation]

    image_prompts: list[str]
    video_prompts: list[str]
    image_jobs: Annotated[list[VisualJob], _merge_visual_jobs]
    video_jobs: Annotated[list[VisualJob], _merge_visual_jobs]

    errors: Annotated[list[ErrorEntry], operator.add]
