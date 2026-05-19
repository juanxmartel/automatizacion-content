from datetime import datetime, timezone

from langgraph.graph import END
from langgraph.types import Command

from automatizacion_content.state import ContentState, ErrorEntry


def cancel_check(state: ContentState) -> Command | None:
    """Returns a Command to END if the run was cancelled, else None."""
    if state.get("cancel_requested"):
        return Command(goto=END, update={"status": "cancelled"})
    return None


def error_entry(node: str, message: str, *, recoverable: bool = False) -> ErrorEntry:
    return ErrorEntry(
        node=node,
        message=message,
        at=datetime.now(timezone.utc).isoformat(),
        recoverable=recoverable,
    )
