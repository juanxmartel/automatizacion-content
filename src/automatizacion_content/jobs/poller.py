import asyncio
import logging
from collections.abc import Iterable
from dataclasses import dataclass

from langgraph.checkpoint.base import BaseCheckpointSaver

from automatizacion_content.state import VisualJob
from automatizacion_content.tools.higgsfield import poll_video

logger = logging.getLogger(__name__)

TERMINAL = {"succeeded", "failed"}


@dataclass
class PollerHandle:
    task: asyncio.Task
    stop_event: asyncio.Event

    async def aclose(self) -> None:
        self.stop_event.set()
        try:
            await asyncio.wait_for(self.task, timeout=5)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            self.task.cancel()


async def _poll_one(job: VisualJob) -> VisualJob:
    # OpenAI image jobs are terminal at submission, so the poller never sees them as pending.
    # Only Higgsfield video jobs require polling.
    if job["provider"] == "higgsfield" and job["kind"] == "video":
        return await poll_video(job["job_id"])
    return job


def _pending(jobs: Iterable[VisualJob]) -> list[VisualJob]:
    return [j for j in jobs if j.get("status") not in TERMINAL]


async def _poll_loop(
    graph,
    checkpointer: BaseCheckpointSaver,
    interval_seconds: float,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        try:
            threads = await _list_active_threads(checkpointer)
            for thread_id in threads:
                config = {"configurable": {"thread_id": thread_id}}
                snapshot = await graph.aget_state(config)
                values = snapshot.values or {}
                pending = _pending(values.get("image_jobs", [])) + _pending(
                    values.get("video_jobs", [])
                )
                if not pending:
                    continue

                updates = await asyncio.gather(
                    *(_poll_one(j) for j in pending), return_exceptions=True
                )
                image_updates: list[VisualJob] = []
                video_updates: list[VisualJob] = []
                for original, updated in zip(pending, updates, strict=True):
                    if isinstance(updated, Exception):
                        logger.warning("poll failed for %s: %s", original["job_id"], updated)
                        continue
                    if updated["kind"] == "image":
                        image_updates.append(updated)
                    else:
                        video_updates.append(updated)

                patch: dict = {}
                if image_updates:
                    patch["image_jobs"] = image_updates
                if video_updates:
                    patch["video_jobs"] = video_updates
                if patch:
                    await graph.aupdate_state(config, patch)
        except Exception:  # noqa: BLE001 — keep the poller alive
            logger.exception("poller iteration crashed; continuing")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            pass


async def _list_active_threads(checkpointer: BaseCheckpointSaver) -> list[str]:
    """Best-effort enumeration of threads with pending checkpoints.

    LangGraph's PostgresSaver exposes alist() to iterate over all checkpoint tuples.
    We collect distinct thread_ids; in production replace with a dedicated index/table.
    """
    seen: set[str] = set()
    async for tup in checkpointer.alist(None):  # type: ignore[attr-defined]
        tid = tup.config.get("configurable", {}).get("thread_id")
        if tid:
            seen.add(tid)
    return list(seen)


def start_poller(graph, checkpointer: BaseCheckpointSaver, interval_seconds: float = 5.0) -> PollerHandle:
    stop_event = asyncio.Event()
    task = asyncio.create_task(_poll_loop(graph, checkpointer, interval_seconds, stop_event))
    return PollerHandle(task=task, stop_event=stop_event)
