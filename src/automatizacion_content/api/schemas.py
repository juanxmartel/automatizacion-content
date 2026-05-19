from typing import Any, Literal

from pydantic import BaseModel, Field


class ScrapeTargetIn(BaseModel):
    url: str
    extract: str


class PipelineConfigIn(BaseModel):
    generate_images: bool = False
    generate_video: bool = False
    research_depth: Literal["quick", "deep"] = "quick"
    scrape_targets: list[ScrapeTargetIn] = Field(default_factory=list)
    niche: str | None = None


class CreateSessionIn(BaseModel):
    topic: str
    pipeline_config: PipelineConfigIn = Field(default_factory=PipelineConfigIn)


class ResumeIn(BaseModel):
    checkpoint_id: str
    command: dict[str, Any]


class SessionView(BaseModel):
    thread_id: str
    checkpoint_id: str | None
    status: str
    next_nodes: list[str]
    interrupt: dict[str, Any] | None = None
    state: dict[str, Any]
