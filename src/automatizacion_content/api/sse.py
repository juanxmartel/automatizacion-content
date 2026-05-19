import asyncio
import json

from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse

router = APIRouter()


@router.get("/sessions/{thread_id}/events")
async def session_events(thread_id: str, request: Request):
    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    async def gen():
        last_checkpoint_id: str | None = None
        last_jobs: dict[str, str] = {}
        while True:
            if await request.is_disconnected():
                break
            snap = await graph.aget_state(config)
            values = snap.values or {}
            cp_id = snap.config.get("configurable", {}).get("checkpoint_id")

            if cp_id and cp_id != last_checkpoint_id:
                last_checkpoint_id = cp_id
                yield {
                    "event": "state",
                    "data": json.dumps(
                        {
                            "checkpoint_id": cp_id,
                            "next_nodes": list(snap.next or []),
                            "status": values.get("status"),
                        }
                    ),
                }

            for job in values.get("image_jobs", []) + values.get("video_jobs", []):
                prev = last_jobs.get(job["job_id"])
                if prev != job.get("status"):
                    last_jobs[job["job_id"]] = job.get("status", "")
                    yield {"event": "job", "data": json.dumps(job)}

            if values.get("status") in {"complete", "cancelled", "failed"} and not snap.next:
                yield {"event": "end", "data": json.dumps({"status": values.get("status")})}
                break

            await asyncio.sleep(1)

    return EventSourceResponse(gen())
