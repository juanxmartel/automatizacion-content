"""Unit tests for the niche → scrape_targets resolution layer.

Uses a stub NicheRepository so we don't need Postgres for the routing logic.
"""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from automatizacion_content.api.routes import (
    _canonical_url_key,
    _resolve_scrape_targets,
)
from automatizacion_content.api.schemas import PipelineConfigIn, ScrapeTargetIn
from automatizacion_content.niches.schemas import Niche, NicheSource


def _stub_niche(slug: str, sources: list[tuple[str, str]]) -> Niche:
    return Niche(
        slug=slug,
        name=slug.title(),
        description=None,
        sources=[NicheSource(url=u, extract=e) for u, e in sources],
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 1),
    )


def test_canonical_url_key_normalises_scheme_and_host_case():
    assert _canonical_url_key("HTTPS://Example.COM/path") == "https://example.com/path"


def test_canonical_url_key_preserves_path_case():
    # Path is case-sensitive in the canonical form
    assert _canonical_url_key("https://example.com/Path") != _canonical_url_key(
        "https://example.com/path"
    )


def test_canonical_url_key_includes_query():
    assert _canonical_url_key("https://x.com/p?q=1") == "https://x.com/p?q=1"


async def test_resolves_without_niche_returns_adhoc_as_is():
    cfg = PipelineConfigIn(
        scrape_targets=[ScrapeTargetIn(url="https://x.com", extract="e")]
    )
    out = await _resolve_scrape_targets(cfg, repo=None)
    assert [t.url for t in out] == ["https://x.com"]
    assert [t.extract for t in out] == ["e"]


async def test_resolves_niche_to_its_sources():
    repo = SimpleNamespace(
        get=AsyncMock(
            return_value=_stub_niche(
                "ai-dev-tools",
                [
                    ("https://simonwillison.net", "latest posts"),
                    ("https://anthropic.com/news", "claude updates"),
                ],
            )
        ),
        list_slugs=AsyncMock(return_value=["ai-dev-tools"]),
    )
    cfg = PipelineConfigIn(niche="ai-dev-tools")
    out = await _resolve_scrape_targets(cfg, repo=repo)
    assert [t.url for t in out] == [
        "https://simonwillison.net",
        "https://anthropic.com/news",
    ]
    assert [t.extract for t in out] == ["latest posts", "claude updates"]


async def test_unknown_niche_raises_400_with_available_list():
    repo = SimpleNamespace(
        get=AsyncMock(return_value=None),
        list_slugs=AsyncMock(return_value=["ai-dev-tools", "fintech"]),
    )
    cfg = PipelineConfigIn(niche="does-not-exist")
    with pytest.raises(HTTPException) as ei:
        await _resolve_scrape_targets(cfg, repo=repo)
    assert ei.value.status_code == 400
    assert ei.value.detail["error"] == "unknown niche"
    assert ei.value.detail["available"] == ["ai-dev-tools", "fintech"]


async def test_adhoc_overrides_extract_on_url_conflict():
    repo = SimpleNamespace(
        get=AsyncMock(
            return_value=_stub_niche(
                "ai-dev-tools",
                [
                    ("https://simonwillison.net", "niche default"),
                    ("https://anthropic.com/news", "claude updates"),
                ],
            )
        )
    )
    cfg = PipelineConfigIn(
        niche="ai-dev-tools",
        scrape_targets=[
            ScrapeTargetIn(url="https://simonwillison.net", extract="custom override")
        ],
    )
    out = await _resolve_scrape_targets(cfg, repo=repo)
    # Order is stable: simon first (from niche), anthropic second (from niche)
    assert [t.url for t in out] == [
        "https://simonwillison.net",
        "https://anthropic.com/news",
    ]
    # But the extract for simon is now the ad-hoc override
    by_url = {t.url: t.extract for t in out}
    assert by_url["https://simonwillison.net"] == "custom override"
    assert by_url["https://anthropic.com/news"] == "claude updates"


async def test_adhoc_only_url_appended_after_niche():
    repo = SimpleNamespace(
        get=AsyncMock(
            return_value=_stub_niche(
                "ai-dev-tools",
                [("https://simonwillison.net", "default")],
            )
        )
    )
    cfg = PipelineConfigIn(
        niche="ai-dev-tools",
        scrape_targets=[ScrapeTargetIn(url="https://newsite.com", extract="x")],
    )
    out = await _resolve_scrape_targets(cfg, repo=repo)
    assert [t.url for t in out] == [
        "https://simonwillison.net",
        "https://newsite.com",
    ]
