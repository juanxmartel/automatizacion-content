import asyncio
import uuid
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from langgraph.types import Command

from automatizacion_content.api.schemas import (
    CreateSessionIn,
    PipelineConfigIn,
    ResumeIn,
    ScrapeTargetIn,
    SessionView,
)
from automatizacion_content.niches.repository import NicheRepository
from automatizacion_content.niches.security import URLValidationError, validate_sources

router = APIRouter()

# Per-thread lock to prevent concurrent runs on the same thread.
_thread_locks: dict[str, asyncio.Lock] = {}


def _lock_for(thread_id: str) -> asyncio.Lock:
    if thread_id not in _thread_locks:
        _thread_locks[thread_id] = asyncio.Lock()
    return _thread_locks[thread_id]


def _derive_status(snap, values: dict[str, Any], has_interrupt: bool) -> str:
    """Derive surfaced status from LangGraph snapshot.

    LangGraph does NOT auto-flip state['status'] to 'interrupted' when interrupt()
    fires, and there is no built-in 'complete' write either. We must derive both.
    """
    if has_interrupt:
        return "interrupted"
    state_status = values.get("status")
    if not snap.next:
        # Terminal — respect explicit failed/cancelled, default to complete.
        if state_status in {"failed", "cancelled"}:
            return state_status
        return "complete"
    # Mid-flight (e.g. lock briefly held by a tool call). Trust state if set.
    return state_status or "running"


async def _snapshot(graph, thread_id: str) -> dict[str, Any]:
    config = {"configurable": {"thread_id": thread_id}}
    snap = await graph.aget_state(config)
    values = snap.values or {}
    interrupt_payload = None
    for task in snap.tasks or []:
        for itr in getattr(task, "interrupts", []) or []:
            interrupt_payload = getattr(itr, "value", None) or itr
            break
        if interrupt_payload:
            break
    return {
        "checkpoint_id": snap.config.get("configurable", {}).get("checkpoint_id"),
        "next_nodes": list(snap.next or []),
        "status": _derive_status(snap, values, interrupt_payload is not None),
        "interrupt": interrupt_payload,
        "state": values,
    }


def _canonical_url_key(url: str) -> str:
    """Normalise scheme + host (case-insensitive) for dedupe; preserve path/query exactly."""
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return f"{p.scheme.lower()}://{host}{p.path}{('?' + p.query) if p.query else ''}"


async def _resolve_scrape_targets(
    cfg: PipelineConfigIn, repo: NicheRepository | None
) -> list[ScrapeTargetIn]:
    """Expand niche.sources + ad-hoc scrape_targets into a deduped list.

    Order: niche.sources first (persisted order), then ad-hoc. On URL conflict,
    ad-hoc wins (its `extract` overrides the niche's).
    """
    if not cfg.niche:
        return list(cfg.scrape_targets)

    if repo is None:
        raise HTTPException(status_code=503, detail="niches subsystem not initialised")

    niche = await repo.get(cfg.niche)
    if niche is None:
        available = await repo.list_slugs()
        raise HTTPException(
            status_code=400,
            detail={"error": "unknown niche", "available": available},
        )

    # Re-validate at resolution time (defence in depth — policy may have tightened).
    try:
        await validate_sources([s.model_dump() for s in niche.sources])
    except URLValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail={"error": "niche has sources that no longer pass validation", "reason": str(exc)},
        ) from exc

    merged: dict[str, ScrapeTargetIn] = {}
    order: list[str] = []
    for src in niche.sources:
        key = _canonical_url_key(src.url)
        merged[key] = ScrapeTargetIn(url=src.url, extract=src.extract)
        order.append(key)
    for adhoc in cfg.scrape_targets:
        key = _canonical_url_key(adhoc.url)
        merged[key] = adhoc  # ad-hoc wins on conflict
        if key not in order:
            order.append(key)
    return [merged[k] for k in order]


@router.post("/sessions", response_model=SessionView)
async def create_session(body: CreateSessionIn, request: Request) -> SessionView:
    graph = request.app.state.graph
    repo: NicheRepository | None = getattr(request.app.state, "niche_repo", None)
    resolved_targets = await _resolve_scrape_targets(body.pipeline_config, repo)

    pipeline_dict = body.pipeline_config.model_dump()
    pipeline_dict["scrape_targets"] = [t.model_dump() for t in resolved_targets]
    # Drop niche from the runtime config if None so state stays clean; preserve if set.
    if not pipeline_dict.get("niche"):
        pipeline_dict.pop("niche", None)

    thread_id = str(uuid.uuid4())
    initial = {"topic": body.topic, "pipeline_config": pipeline_dict}
    config = {"configurable": {"thread_id": thread_id}}
    async with _lock_for(thread_id):
        await graph.ainvoke(initial, config)
    snap = await _snapshot(graph, thread_id)
    return SessionView(thread_id=thread_id, **snap)


@router.get("/sessions/{thread_id}", response_model=SessionView)
async def get_session(thread_id: str, request: Request) -> SessionView:
    graph = request.app.state.graph
    snap = await _snapshot(graph, thread_id)
    return SessionView(thread_id=thread_id, **snap)


@router.post("/sessions/{thread_id}/resume", response_model=SessionView)
async def resume_session(thread_id: str, body: ResumeIn, request: Request) -> SessionView:
    graph = request.app.state.graph
    lock = _lock_for(thread_id)
    if lock.locked():
        raise HTTPException(status_code=409, detail="run already in progress for this thread")

    snap_before = await _snapshot(graph, thread_id)
    if snap_before["checkpoint_id"] and snap_before["checkpoint_id"] != body.checkpoint_id:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "stale checkpoint",
                "current_checkpoint_id": snap_before["checkpoint_id"],
            },
        )

    config = {"configurable": {"thread_id": thread_id}}
    async with lock:
        await graph.ainvoke(Command(resume=body.command), config)

    snap = await _snapshot(graph, thread_id)
    return SessionView(thread_id=thread_id, **snap)


@router.post("/sessions/{thread_id}/cancel", response_model=SessionView)
async def cancel_session(thread_id: str, request: Request) -> SessionView:
    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}
    await graph.aupdate_state(config, {"cancel_requested": True})
    snap = await _snapshot(graph, thread_id)
    return SessionView(thread_id=thread_id, **snap)
