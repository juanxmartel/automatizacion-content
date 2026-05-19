from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from automatizacion_content.nodes.review import approve_image_prompts, review_data
from automatizacion_content.state import ContentState, Source


def _src(url: str) -> Source:
    return Source(
        url=url,
        title=url,
        source_type="tavily",
        provider="tavily",
        retrieved_at="2026-01-01T00:00:00Z",
        raw_ref=url,
    )


def _build():
    g: StateGraph = StateGraph(ContentState)

    async def writing(state: ContentState) -> dict:
        return {"draft": "written from " + str(len(state["curated_research"])) + " sources"}

    g.add_node("review_data", review_data)
    g.add_node("writing", writing)
    g.add_edge(START, "review_data")
    g.add_edge("writing", END)
    return g.compile(checkpointer=MemorySaver())


async def test_review_data_approve_keeps_curated():
    graph = _build()
    cfg = {"configurable": {"thread_id": "h1"}}
    initial = {
        "topic": "t",
        "pipeline_config": {
            "generate_images": False,
            "generate_video": False,
            "research_depth": "quick",
            "scrape_targets": [],
        },
        "status": "running",
        "cancel_requested": False,
        "raw_research": [_src("https://a"), _src("https://b")],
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
    await graph.ainvoke(initial, cfg)
    # Should be interrupted at review_data
    snap = await graph.aget_state(cfg)
    assert any("review_data" in t.name for t in snap.tasks)

    await graph.ainvoke(Command(resume={"action": "approve"}), cfg)
    snap = await graph.aget_state(cfg)
    assert snap.values["draft"] == "written from 2 sources"


async def test_review_data_edit_replaces_curated():
    graph = _build()
    cfg = {"configurable": {"thread_id": "h2"}}
    initial = {
        "topic": "t",
        "pipeline_config": {
            "generate_images": False,
            "generate_video": False,
            "research_depth": "quick",
            "scrape_targets": [],
        },
        "status": "running",
        "cancel_requested": False,
        "raw_research": [_src("https://a"), _src("https://b"), _src("https://c")],
        "raw_scraped": [],
        "curated_research": [_src("https://a"), _src("https://b"), _src("https://c")],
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
    await graph.ainvoke(initial, cfg)

    await graph.ainvoke(
        Command(resume={"action": "edit", "curated_research": [_src("https://a")]}),
        cfg,
    )
    snap = await graph.aget_state(cfg)
    assert snap.values["draft"] == "written from 1 sources"
    assert [s["url"] for s in snap.values["curated_research"]] == ["https://a"]


async def test_review_data_abort_ends_with_cancelled():
    graph = _build()
    cfg = {"configurable": {"thread_id": "h3"}}
    initial = {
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
        "image_jobs": [],
        "video_jobs": [],
        "errors": [],
    }
    await graph.ainvoke(initial, cfg)
    await graph.ainvoke(Command(resume={"action": "abort"}), cfg)
    snap = await graph.aget_state(cfg)
    assert snap.values["status"] == "cancelled"
    assert snap.values["draft"] == ""


def _build_image_prompts_review():
    """Tiny graph: approve_image_prompts → image_submit_stub. The stub captures the prompts
    actually received so we can assert that editing the prompts at the interrupt propagates."""

    g: StateGraph = StateGraph(ContentState)

    async def image_submit_stub(state: ContentState) -> dict:
        # Echo the prompts back into a field we can inspect.
        return {"final_copy": "submitted:" + "|".join(state["image_prompts"])}

    g.add_node("approve_image_prompts", approve_image_prompts)
    g.add_node("image_submit", image_submit_stub)
    g.add_edge(START, "approve_image_prompts")
    g.add_edge("image_submit", END)
    return g.compile(checkpointer=MemorySaver())


async def test_approve_image_prompts_edit_replaces_prompts():
    graph = _build_image_prompts_review()
    cfg = {"configurable": {"thread_id": "ip1"}}
    initial = {
        "topic": "t",
        "pipeline_config": {
            "generate_images": True,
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
        "image_prompts": ["original-1", "original-2", "original-3"],
        "video_prompts": [],
        "image_jobs": [],
        "video_jobs": [],
        "errors": [],
    }
    await graph.ainvoke(initial, cfg)
    # Edit at the interrupt: drop one, keep custom
    await graph.ainvoke(
        Command(resume={"action": "edit", "image_prompts": ["custom-1"]}),
        cfg,
    )
    snap = await graph.aget_state(cfg)
    # image_submit_stub echoed what it actually received
    assert snap.values["final_copy"] == "submitted:custom-1"
    assert snap.values["image_prompts"] == ["custom-1"]


async def test_approve_image_prompts_approve_keeps_original():
    graph = _build_image_prompts_review()
    cfg = {"configurable": {"thread_id": "ip2"}}
    initial = {
        "topic": "t",
        "pipeline_config": {
            "generate_images": True,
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
        "image_prompts": ["a", "b"],
        "video_prompts": [],
        "image_jobs": [],
        "video_jobs": [],
        "errors": [],
    }
    await graph.ainvoke(initial, cfg)
    await graph.ainvoke(Command(resume={"action": "approve"}), cfg)
    snap = await graph.aget_state(cfg)
    assert snap.values["final_copy"] == "submitted:a|b"
    assert snap.values["image_prompts"] == ["a", "b"]
