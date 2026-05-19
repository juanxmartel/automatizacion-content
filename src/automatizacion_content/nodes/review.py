from langgraph.graph import END
from langgraph.types import Command, interrupt

from automatizacion_content.state import ContentState


def _abort() -> Command:
    return Command(goto=END, update={"status": "cancelled"})


def review_data(state: ContentState) -> Command:
    preview = {
        "raw_research": state.get("raw_research", []),
        "raw_scraped": state.get("raw_scraped", []),
        "curated_research": state.get("curated_research", []),
        "curated_scraped": state.get("curated_scraped", []),
        "errors": state.get("errors", []),
    }
    decision: dict = interrupt(
        {"stage": "review_data", "preview": preview, "actions": ["approve", "edit", "abort"]}
    )

    if decision.get("action") == "abort":
        return _abort()

    update: dict = {"status": "running"}
    if decision.get("action") == "edit":
        if "curated_research" in decision:
            update["curated_research"] = decision["curated_research"]
        if "curated_scraped" in decision:
            update["curated_scraped"] = decision["curated_scraped"]
    return Command(goto="writing", update=update)


def review_copy(state: ContentState) -> Command:
    preview = {
        "draft": state.get("draft", ""),
        "final_copy": state.get("final_copy", ""),
        "citations": state.get("citations", []),
    }
    decision: dict = interrupt(
        {"stage": "review_copy", "preview": preview, "actions": ["approve", "edit", "abort"]}
    )

    if decision.get("action") == "abort":
        return _abort()

    update: dict = {"status": "running"}
    if decision.get("action") == "edit" and "final_copy" in decision:
        update["final_copy"] = decision["final_copy"]
    return Command(goto="branch_visuals", update=update)


def approve_image_prompts(state: ContentState) -> Command:
    preview = {
        "image_prompts": state.get("image_prompts", []),
        "final_copy": state.get("final_copy", ""),
    }
    decision: dict = interrupt(
        {
            "stage": "approve_image_prompts",
            "preview": preview,
            "actions": ["approve", "edit", "abort"],
        }
    )

    if decision.get("action") == "abort":
        return _abort()

    update: dict = {"status": "running"}
    if decision.get("action") == "edit" and "image_prompts" in decision:
        update["image_prompts"] = decision["image_prompts"]
    return Command(goto="image_submit", update=update)


def approve_video_prompts(state: ContentState) -> Command:
    preview = {
        "video_prompts": state.get("video_prompts", []),
        "final_copy": state.get("final_copy", ""),
    }
    decision: dict = interrupt(
        {
            "stage": "approve_video_prompts",
            "preview": preview,
            "actions": ["approve", "edit", "abort"],
        }
    )

    if decision.get("action") == "abort":
        return _abort()

    update: dict = {"status": "running"}
    if decision.get("action") == "edit" and "video_prompts" in decision:
        update["video_prompts"] = decision["video_prompts"]
    return Command(goto="video_submit", update=update)
