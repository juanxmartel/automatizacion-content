from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from automatizacion_content.nodes.branch_visuals import branch_visuals
from automatizacion_content.nodes.collect import collect_node
from automatizacion_content.nodes.copywriting import copywriting_node
from automatizacion_content.nodes.image_prompts import image_prompts_node
from automatizacion_content.nodes.image_submit import image_submit_node
from automatizacion_content.nodes.init import init_node
from automatizacion_content.nodes.research import research_node
from automatizacion_content.nodes.review import (
    approve_image_prompts,
    approve_video_prompts,
    review_copy,
    review_data,
)
from automatizacion_content.nodes.scraping import scrape_one
from automatizacion_content.nodes.video_prompts import video_prompts_node
from automatizacion_content.nodes.video_submit import video_submit_node
from automatizacion_content.nodes.writing import writing_node
from automatizacion_content.state import ContentState


def _fanout_after_init(state: ContentState):
    # If init flagged a validation failure, short-circuit the whole pipeline.
    if state.get("status") == "failed":
        return END
    sends: list = [Send("research", state)]
    for target in state["pipeline_config"].get("scrape_targets", []):
        sends.append(Send("scrape_one", {"target": target, "_parent": state}))
    return sends


def _route_after_image_submit(state: ContentState) -> str:
    if state["pipeline_config"].get("generate_video"):
        return "video_prompts"
    return END


def build_graph(checkpointer: BaseCheckpointSaver | None = None):
    g: StateGraph = StateGraph(ContentState)

    g.add_node("init", init_node)
    g.add_node("research", research_node)
    g.add_node("scrape_one", scrape_one)
    g.add_node("collect", collect_node)
    g.add_node("review_data", review_data)
    g.add_node("writing", writing_node)
    g.add_node("copywriting", copywriting_node)
    g.add_node("review_copy", review_copy)
    g.add_node("branch_visuals", lambda state: {})  # router-only no-op
    g.add_node("image_prompts", image_prompts_node)
    g.add_node("approve_image_prompts", approve_image_prompts)
    g.add_node("image_submit", image_submit_node)
    g.add_node("video_prompts", video_prompts_node)
    g.add_node("approve_video_prompts", approve_video_prompts)
    g.add_node("video_submit", video_submit_node)

    g.add_edge(START, "init")
    g.add_conditional_edges("init", _fanout_after_init, ["research", "scrape_one", END])

    g.add_edge("research", "collect")
    g.add_edge("scrape_one", "collect")
    g.add_edge("collect", "review_data")
    # review_data uses Command(goto="writing"|END)
    g.add_edge("writing", "copywriting")
    g.add_edge("copywriting", "review_copy")
    # review_copy uses Command(goto="branch_visuals"|END)
    g.add_conditional_edges("branch_visuals", branch_visuals, ["image_prompts", END])
    g.add_edge("image_prompts", "approve_image_prompts")
    # approve_image_prompts uses Command(goto="image_submit"|END)
    g.add_conditional_edges(
        "image_submit", _route_after_image_submit, ["video_prompts", END]
    )
    g.add_edge("video_prompts", "approve_video_prompts")
    # approve_video_prompts uses Command(goto="video_submit"|END)
    g.add_edge("video_submit", END)

    return g.compile(checkpointer=checkpointer)
