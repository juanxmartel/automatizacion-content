from langchain_anthropic import ChatAnthropic
from langgraph.types import Command
from pydantic import BaseModel, Field

from automatizacion_content.config import get_settings
from automatizacion_content.nodes._guard import cancel_check, error_entry
from automatizacion_content.state import Citation, ContentState


class _CitationModel(BaseModel):
    claim: str = Field(description="The claim being cited, in one sentence.")
    source_url: str = Field(description="URL the claim was drawn from.")
    excerpt: str = Field(description="Verbatim excerpt from the source supporting the claim.")


class _CopyResult(BaseModel):
    final_copy: str = Field(description="Polished, hook-driven copy in markdown.")
    citations: list[_CitationModel] = Field(
        default_factory=list,
        description="Each non-trivial claim mapped to its source url + supporting excerpt.",
    )


async def copywriting_node(state: ContentState) -> dict | Command:
    cancelled = cancel_check(state)
    if cancelled is not None:
        return cancelled

    s = get_settings()
    llm = ChatAnthropic(
        model=s.anthropic_model_copy,
        api_key=s.anthropic_api_key,
        max_tokens=16384,
    ).with_structured_output(_CopyResult)

    prompt = (
        "You are a senior conversion copywriter. Refine the draft into final copy that is clear, "
        "specific, and honest. Preserve every cited claim and map it to its source.\n\n"
        "Style rules (non-negotiable):\n"
        "- Specific over vague. Replace abstractions with concrete numbers, outcomes, or actions.\n"
        "- Benefits over features: connect every capability to what it means for the reader.\n"
        "- Simple over complex: 'use' not 'utilize', 'help' not 'facilitate'.\n"
        "- Active over passive: 'we generate reports' not 'reports are generated'.\n"
        "- Confident over qualified: remove 'very', 'really', 'almost', 'could possibly'.\n"
        "- No exclamation points. No buzzwords ('streamline', 'leverage', 'innovative', "
        "'cutting-edge', 'best-in-class').\n"
        "- Customer language over company language: use the words the audience uses.\n"
        "- Honesty: never invent numbers, testimonials, or claims absent from the draft.\n\n"
        "Examples of the specific-over-vague principle:\n"
        "  Bad:  'Slack lets you share files instantly, from documents to images, directly in "
        "your conversations.'\n"
        "  Good: 'Need to share a screenshot? Send as many documents, images, and audio files "
        "as your heart desires.'\n\n"
        "  Bad:  'Save time on your workflow.'\n"
        "  Good: 'Cut your weekly reporting from 4 hours to 15 minutes.'\n\n"
        "Structure:\n"
        "- Lead with one specific hook that names the outcome or pain.\n"
        "- One idea per section; logical progression down the piece.\n"
        "- End with a clear next action when the format calls for it. If you include a CTA, "
        "use the formula [Action verb] + [what they get] + [qualifier]. Avoid 'Submit', 'Sign Up', "
        "'Learn More', 'Click Here'.\n\n"
        "Quality check before returning: any jargon outsiders would not understand? Any passive "
        "voice you can flip? Any exclamation points? Any sentence trying to do too much?\n\n"
        f"Topic: {state['topic']}\n\nDraft:\n{state.get('draft', '')}\n"
    )

    try:
        result: _CopyResult = await llm.ainvoke(prompt)  # type: ignore[assignment]
        citations: list[Citation] = [
            Citation(claim=c.claim, source_url=c.source_url, excerpt=c.excerpt)
            for c in result.citations
        ]
        return {"final_copy": result.final_copy, "citations": citations}
    except Exception as exc:  # noqa: BLE001
        return {"errors": [error_entry("copywriting", str(exc))], "status": "failed"}
