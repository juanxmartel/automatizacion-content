from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from automatizacion_content.state import (
    ContentState,
    ExtractedFact,
    Source,
    VisualJob,
)


def _src(url: str) -> Source:
    return Source(
        url=url,
        title=url,
        source_type="tavily",
        provider="tavily",
        retrieved_at="2026-01-01T00:00:00Z",
        raw_ref=url,
    )


def _fact(url: str, claim: str) -> ExtractedFact:
    return ExtractedFact(
        source=_src(url),
        excerpt="ex",
        claim=claim,
        confidence=0.9,
        extract_intent="price",
    )


def _job(jid: str, status: str = "queued") -> VisualJob:
    return VisualJob(
        job_id=jid,
        provider="replicate",
        kind="image",
        prompt="p",
        status=status,  # type: ignore[typeddict-item]
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )


def _build_minimal_graph():
    """Single-node graph that lets us write to state and inspect reducer behavior."""

    g: StateGraph = StateGraph(ContentState)

    async def passthrough(state: ContentState) -> dict:
        return {}

    g.add_node("noop", passthrough)
    g.add_edge(START, "noop")
    g.add_edge("noop", END)
    return g.compile(checkpointer=MemorySaver())


async def test_raw_research_appends_via_update_state():
    graph = _build_minimal_graph()
    cfg = {"configurable": {"thread_id": "t1"}}
    base = {
        "topic": "t",
        "pipeline_config": {
            "generate_images": False,
            "generate_video": False,
            "research_depth": "quick",
            "scrape_targets": [],
        },
        "status": "running",
        "cancel_requested": False,
        "raw_research": [_src("https://a")],
        "raw_scraped": [],
        "curated_research": [],
        "curated_scraped": [],
        "draft": "",
        "final_copy": "",
        "citations": [],
        "image_prompts": [],
        "video_prompts": [],
        "image_jobs": [],
        "video_jobs": [],
        "errors": [],
    }
    await graph.ainvoke(base, cfg)

    await graph.aupdate_state(cfg, {"raw_research": [_src("https://b")]})
    snap = await graph.aget_state(cfg)
    assert [s["url"] for s in snap.values["raw_research"]] == [
        "https://a",
        "https://b",
    ], "raw_research must append, not overwrite"


async def test_curated_research_overwrites_via_update_state():
    graph = _build_minimal_graph()
    cfg = {"configurable": {"thread_id": "t2"}}
    base = {
        "topic": "t",
        "pipeline_config": {
            "generate_images": False,
            "generate_video": False,
            "research_depth": "quick",
            "scrape_targets": [],
        },
        "status": "running",
        "cancel_requested": False,
        "raw_research": [],
        "raw_scraped": [],
        "curated_research": [_src("https://a"), _src("https://b")],
        "curated_scraped": [],
        "draft": "",
        "final_copy": "",
        "citations": [],
        "image_prompts": [],
        "video_prompts": [],
        "image_jobs": [],
        "video_jobs": [],
        "errors": [],
    }
    await graph.ainvoke(base, cfg)

    await graph.aupdate_state(cfg, {"curated_research": [_src("https://only-this")]})
    snap = await graph.aget_state(cfg)
    assert [s["url"] for s in snap.values["curated_research"]] == [
        "https://only-this"
    ], "curated_research must replace, not append"


async def test_visual_jobs_upsert_by_id():
    graph = _build_minimal_graph()
    cfg = {"configurable": {"thread_id": "t3"}}
    base = {
        "topic": "t",
        "pipeline_config": {
            "generate_images": False,
            "generate_video": False,
            "research_depth": "quick",
            "scrape_targets": [],
        },
        "status": "running",
        "cancel_requested": False,
        "raw_research": [],
        "raw_scraped": [],
        "curated_research": [],
        "curated_scraped": [],
        "draft": "",
        "final_copy": "",
        "citations": [],
        "image_prompts": [],
        "video_prompts": [],
        "image_jobs": [_job("J1", "queued"), _job("J2", "queued")],
        "video_jobs": [],
        "errors": [],
    }
    await graph.ainvoke(base, cfg)

    await graph.aupdate_state(
        cfg, {"image_jobs": [_job("J1", "succeeded"), _job("J3", "queued")]}
    )
    snap = await graph.aget_state(cfg)
    by_id = {j["job_id"]: j["status"] for j in snap.values["image_jobs"]}
    assert by_id == {"J1": "succeeded", "J2": "queued", "J3": "queued"}
