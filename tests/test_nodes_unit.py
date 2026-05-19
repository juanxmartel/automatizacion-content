from unittest.mock import AsyncMock, patch

from automatizacion_content.nodes.branch_visuals import branch_visuals
from automatizacion_content.nodes.collect import collect_node
from automatizacion_content.nodes.image_submit import image_submit_node
from automatizacion_content.nodes.init import init_node
from automatizacion_content.nodes.research import research_node
from automatizacion_content.state import Source, VisualJob


def _empty_state(**overrides):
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
        "image_jobs": [],
        "video_jobs": [],
        "errors": [],
    }
    base.update(overrides)
    return base


def test_branch_visuals_skips_to_end_when_no_visuals():
    assert branch_visuals(_empty_state()) == "__end__"


def test_branch_visuals_routes_to_image_prompts_when_images_enabled():
    state = _empty_state()
    state["pipeline_config"]["generate_images"] = True
    assert branch_visuals(state) == "image_prompts"


def test_branch_visuals_routes_to_image_prompts_when_both_enabled():
    state = _empty_state()
    state["pipeline_config"]["generate_images"] = True
    state["pipeline_config"]["generate_video"] = True
    # branch_visuals always goes to image_prompts first; the route after image_submit
    # decides whether video runs (init already enforces video requires images).
    assert branch_visuals(state) == "image_prompts"


async def test_collect_seeds_curated_from_raw():
    raw = [
        Source(
            url="https://x",
            title="x",
            source_type="tavily",
            provider="tavily",
            retrieved_at="2026-01-01T00:00:00Z",
            raw_ref="x",
        )
    ]
    state = _empty_state(raw_research=raw)
    out = await collect_node(state)
    assert out["curated_research"] == raw
    assert out["curated_scraped"] == []


async def test_collect_preserves_user_curation():
    raw = [
        Source(
            url="https://raw",
            title="r",
            source_type="tavily",
            provider="tavily",
            retrieved_at="2026-01-01T00:00:00Z",
            raw_ref="r",
        )
    ]
    curated = [
        Source(
            url="https://curated",
            title="c",
            source_type="tavily",
            provider="tavily",
            retrieved_at="2026-01-01T00:00:00Z",
            raw_ref="c",
        )
    ]
    state = _empty_state(raw_research=raw, curated_research=curated)
    out = await collect_node(state)
    assert out["curated_research"] == curated


async def test_init_resets_all_workspaces():
    out = await init_node(_empty_state())
    assert out["status"] == "running"
    assert out["cancel_requested"] is False
    assert out["raw_research"] == []
    assert out["draft"] == ""


async def test_research_node_uses_tavily_and_writes_raw():
    fake_sources = [
        Source(
            url="https://x",
            title="x",
            source_type="tavily",
            provider="tavily",
            retrieved_at="2026-01-01T00:00:00Z",
            raw_ref="x",
        )
    ]
    state = _empty_state(topic="rag systems")
    with patch(
        "automatizacion_content.nodes.research.tavily_search",
        return_value=fake_sources,
    ) as m:
        out = await research_node(state)
    assert out == {"raw_research": fake_sources}
    m.assert_awaited_once()


async def test_research_node_respects_cancel():
    state = _empty_state(cancel_requested=True)
    out = await research_node(state)
    # Command(goto=END, update={"status": "cancelled"}); we just check it is a Command-like object
    assert getattr(out, "goto", None) == "__end__"
    assert out.update == {"status": "cancelled"}


async def test_image_submit_uses_curated_prompts():
    """image_submit must fan out exactly the prompts present in state.image_prompts,
    not regenerate them — the human's edits at approve_image_prompts must win."""
    edited = ["only this one", "and this"]
    state = _empty_state(image_prompts=edited, topic="t")

    fake_jobs = [
        VisualJob(
            job_id=f"job-{i}",
            provider="openai",
            kind="image",
            prompt=p,
            status="succeeded",
            asset_url=f"https://img/{i}",
            created_at="2026-01-01T00:00:00Z",
            updated_at="2026-01-01T00:00:00Z",
        )
        for i, p in enumerate(edited)
    ]

    async def fake_submit(prompt, *, idempotency):
        for j in fake_jobs:
            if j["prompt"] == prompt:
                return j
        raise AssertionError(f"unexpected prompt: {prompt}")

    with patch(
        "automatizacion_content.nodes.image_submit.submit_image",
        AsyncMock(side_effect=fake_submit),
    ):
        out = await image_submit_node(state)

    assert [j["prompt"] for j in out["image_jobs"]] == edited
    assert out["errors"] == []


async def test_image_submit_errors_when_no_prompts():
    state = _empty_state(image_prompts=[])
    out = await image_submit_node(state)
    assert "image_jobs" not in out
    assert any("no image_prompts" in e["message"] for e in out["errors"])
