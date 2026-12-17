"""What respond() returns. A module of its own because both the graph's nodes and respond()
make these results: respond.py imports the graph, so the graph cannot import respond.py."""
from dataclasses import dataclass, field

from app.services.settings import ui_text


@dataclass(frozen=True)
class AnswerResult:
    reply: str
    # set only when the model raised an inquiry and the reply promises to come back
    inquiry_topic: str | None = None
    # "normal", "handoff" or "error": decided where the reply is made, never by
    # comparing the reply's text (the handoff and error texts are editable settings)
    kind: str = "normal"
    # the search results the reply was built from, in order. Read by the RAGAS
    # evaluation (evaluation/run_ragas.py); left out of == so tests compare replies only
    contexts: tuple[str, ...] = field(default=(), compare=False)
    # where those results come from (app/retrieval/sources.py), stored with the reply and
    # shown under it on the admin conversation page; left out of == like contexts
    sources: tuple[dict, ...] = field(default=(), compare=False)


def handoff_result():
    """The support team takes over: the handoff_notice text, read now."""
    return AnswerResult(ui_text("handoff_notice"), None, "handoff")


def error_result():
    """Something failed: the error_message text, read now."""
    return AnswerResult(ui_text("error_message"), None, "error")
