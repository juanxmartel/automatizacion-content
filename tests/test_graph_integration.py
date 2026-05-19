"""End-to-end smoke test of the compiled graph with all provider calls mocked.

Skipped by default unless RUN_INTEGRATION=1. Run with: RUN_INTEGRATION=1 pytest -k integration
"""
import os
from unittest.mock import AsyncMock, patch

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from automatizacion_content.graph import build_graph
from automatizacion_content.state import ExtractedFact, Source, VisualJob

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 to run"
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


async def _fake_extract(payload):
    target = payload["target"]
    fact = ExtractedFact(
        source=Source(
            url=target["url"],
            title=target["url"],
            source_type="jina",
            provider="jina",
            retrieved_at="2026-01-01T00:00:00Z",
            raw_ref=target["url"],
        ),
        excerpt="ex",
        claim=f"extracted {target['extract']}",
        confidence=0.9,
        extract_intent=target["extract"],
    )
    return {"raw_scraped": [fact]}


async def test_full_pipeline_no_visuals():
    graph = build_graph(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "int1"}}

    fake_draft = type("R", (), {"content": "DRAFT"})()
    fake_copy = type("R", (), {"final_copy": "FINAL", "citations": []})()

    with (
        patch(
            "automatizacion_content.nodes.research.tavily_search",
            AsyncMock(return_value=[_src("https://a")]),
        ),
        patch(
            "automatizacion_content.nodes.scraping.scrape_one",
            side_effect=_fake_extract,
        ),
        patch("automatizacion_content.nodes.writing.ChatAnthropic") as Wm,
        patch("automatizacion_content.nodes.copywriting.ChatAnthropic") as Cm,
    ):
        Wm.return_value.ainvoke = AsyncMock(return_value=fake_draft)
        Cm.return_value.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=fake_copy
        )

        initial = {
            "topic": "ai agents",
            "pipeline_config": {
                "generate_images": False,
                "generate_video": False,
                "research_depth": "quick",
                "scrape_targets": [{"url": "https://x", "extract": "pricing"}],
            },
        }
        await graph.ainvoke(initial, cfg)
        # First interrupt: review_data
        await graph.ainvoke(Command(resume={"action": "approve"}), cfg)
        # Second interrupt: review_copy
        await graph.ainvoke(Command(resume={"action": "approve"}), cfg)

    snap = await graph.aget_state(cfg)
    assert snap.values["draft"] == "DRAFT"
    assert snap.values["final_copy"] == "FINAL"
    assert snap.values["status"] in {"running", "complete"}


async def test_cancellation_short_circuits():
    graph = build_graph(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "int2"}}

    with patch(
        "automatizacion_content.nodes.research.tavily_search",
        AsyncMock(return_value=[_src("https://a")]),
    ):
        initial = {
            "topic": "x",
            "pipeline_config": {
                "generate_images": False,
                "generate_video": False,
                "research_depth": "quick",
                "scrape_targets": [],
            },
        }
        await graph.ainvoke(initial, cfg)
        await graph.aupdate_state(cfg, {"cancel_requested": True})
        await graph.ainvoke(Command(resume={"action": "approve"}), cfg)

    snap = await graph.aget_state(cfg)
    # writing should have hit the cancel guard
    assert snap.values["status"] == "cancelled"
