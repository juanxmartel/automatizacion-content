"""CRUD tests against the local Postgres (port 5433).

Gated by RUN_INTEGRATION=1 since they hit a real DB.
Each test uses a unique slug (uuid) and cleans up after itself.
"""
import os
import uuid

import pytest
from psycopg_pool import AsyncConnectionPool

from automatizacion_content.config import get_settings
from automatizacion_content.niches.migrations import ensure_niches_table
from automatizacion_content.niches.repository import (
    NicheConflictError,
    NicheRepository,
)
from automatizacion_content.niches.schemas import (
    NicheCreate,
    NichePatch,
    NicheSource,
)

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="set RUN_INTEGRATION=1 to run"
)


@pytest.fixture
async def repo():
    db_url = get_settings().database_url
    pool = AsyncConnectionPool(db_url, open=False, min_size=1, max_size=2)
    await pool.open(wait=True)
    await ensure_niches_table(pool)
    yield NicheRepository(pool)
    await pool.close()


def _unique_slug() -> str:
    return f"test-{uuid.uuid4().hex[:10]}"


async def test_create_and_get(repo):
    slug = _unique_slug()
    created = await repo.create(
        NicheCreate(
            slug=slug,
            name="Test Niche",
            description="for tests",
            sources=[NicheSource(url="https://example.com/a", extract="thing")],
        )
    )
    try:
        assert created.slug == slug
        assert created.name == "Test Niche"
        assert len(created.sources) == 1
        assert created.sources[0].url == "https://example.com/a"

        fetched = await repo.get(slug)
        assert fetched is not None
        assert fetched.slug == slug
        assert fetched.sources[0].extract == "thing"
    finally:
        await repo.delete(slug)


async def test_create_duplicate_slug_raises_conflict(repo):
    slug = _unique_slug()
    payload = NicheCreate(
        slug=slug,
        name="First",
        sources=[NicheSource(url="https://example.com/x", extract="x")],
    )
    await repo.create(payload)
    try:
        with pytest.raises(NicheConflictError):
            await repo.create(payload)
    finally:
        await repo.delete(slug)


async def test_get_returns_none_for_missing(repo):
    assert await repo.get(_unique_slug()) is None


async def test_list_all_summary_includes_source_count(repo):
    slug = _unique_slug()
    await repo.create(
        NicheCreate(
            slug=slug,
            name="L",
            sources=[
                NicheSource(url="https://example.com/1", extract="a"),
                NicheSource(url="https://example.com/2", extract="b"),
            ],
        )
    )
    try:
        all_niches = await repo.list_all()
        match = next((n for n in all_niches if n.slug == slug), None)
        assert match is not None
        assert match.source_count == 2
    finally:
        await repo.delete(slug)


async def test_update_partial_replaces_sources(repo):
    slug = _unique_slug()
    await repo.create(
        NicheCreate(
            slug=slug,
            name="N",
            sources=[NicheSource(url="https://example.com/orig", extract="o")],
        )
    )
    try:
        updated = await repo.update(
            slug,
            NichePatch(sources=[NicheSource(url="https://example.com/new", extract="n")]),
        )
        assert updated is not None
        assert len(updated.sources) == 1
        assert updated.sources[0].url == "https://example.com/new"
    finally:
        await repo.delete(slug)


async def test_update_only_name_keeps_sources(repo):
    slug = _unique_slug()
    await repo.create(
        NicheCreate(
            slug=slug,
            name="Original",
            sources=[NicheSource(url="https://example.com/keep", extract="k")],
        )
    )
    try:
        updated = await repo.update(slug, NichePatch(name="Renamed"))
        assert updated is not None
        assert updated.name == "Renamed"
        assert updated.sources[0].url == "https://example.com/keep"
    finally:
        await repo.delete(slug)


async def test_update_missing_returns_none(repo):
    out = await repo.update(_unique_slug(), NichePatch(name="x"))
    assert out is None


async def test_delete_missing_returns_false(repo):
    assert (await repo.delete(_unique_slug())) is False


async def test_create_rejects_unsafe_url(repo):
    from automatizacion_content.niches.security import URLValidationError

    slug = _unique_slug()
    with pytest.raises(URLValidationError):
        await repo.create(
            NicheCreate(
                slug=slug,
                name="bad",
                sources=[NicheSource(url="http://localhost:5432", extract="x")],
            )
        )
    # Confirm nothing was inserted
    assert await repo.get(slug) is None
