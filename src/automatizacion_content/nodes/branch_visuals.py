from langgraph.graph import END

from automatizacion_content.state import ContentState


def branch_visuals(state: ContentState) -> str:
    """Route to image_prompts when images are enabled (video also flows through images first).

    init already enforces that generate_video=True implies generate_images=True.
    """
    if state["pipeline_config"].get("generate_images"):
        return "image_prompts"
    return END
