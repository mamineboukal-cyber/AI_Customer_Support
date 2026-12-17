"""The agent as a LangGraph state machine: the nodes, the routes between them and the limits."""
import logging
import time
from functools import lru_cache
from typing import TypedDict

from google.genai import types
from langgraph.graph import END, START, StateGraph

from app.agent import llm
from app.agent.guards import (
    NUMBERS_WITHOUT_SEARCH,
    invented_numbers,
    invented_numbers_note,
    repeats_instructions,
    without_arabizi,
)
from app.agent.results import AnswerResult, error_result, handoff_result
from app.agent.tools import INQUIRY_RESULT, _run_lookup, _run_search
from app.core.plain_text import plain_text
from app.retrieval.sources import merge, plain_sources
from app.services.inquiries import normalize_question

log = logging.getLogger(__name__)

MAX_TURNS = 6
# a reply that fails a number check is sent back to the model this many times with the
# reason, before the turn gives up with the error_message text (no handoff: a failed
# check must not leave the customer waiting for the team)
MAX_CORRECTIONS = 1

# ----------------------------------------------------------------- the agent graph
#
# respond() runs this LangGraph state machine. Each node does one thing; the edges say
# what comes next, so the whole flow is visible in one place (and drawn in the README):
#
#   agent ──tool calls──> tools ──> agent        (search, lookup, inquiry)
#     │                     └─────> handoff      (an inquiry with no usable topic)
#     ├──transfer_to_human──> handoff
#     ├──too many turns─────> handoff
#     ├──past the deadline──> done (error message)
#     └──text reply───────> check ──ok──> done
#                             ├──fixable, one retry left──> agent
#                             ├──numbers still wrong──────> error
#                             └──empty or leaks the rules─> handoff


class AgentState(TypedDict, total=False):
    contents: list  # the turns sent to the model (types.Content)
    config: types.GenerateContentConfig
    conversation: list[str]  # the customer's texts: numbers they may repeat
    documents: list[str]  # texts the reply may take its numbers from
    retrieved: list[str]  # only the search and lookup results: AnswerResult.contexts
    sources: list[dict]  # where they come from: AnswerResult.sources
    searched: bool
    topic: str | None  # the first inquiry topic
    corrections: int
    turns: int  # model calls so far
    response: object  # the model's last answer
    deadline: float  # time.monotonic() by which the reply must be ready
    reply: str
    result: AnswerResult  # set by the node that ends the run


def _agent(state):
    if time.monotonic() >= state["deadline"]:
        log.warning("no reply within %ss", llm.CHAT_DEADLINE_SECONDS)
        return {"result": error_result()}
    token = llm._DEADLINE.set(state["deadline"])
    try:
        response = llm._generate(state["contents"], state["config"])
    except llm.DeadlineExceeded:
        log.warning("no reply within %ss", llm.CHAT_DEADLINE_SECONDS)
        return {"result": error_result()}
    finally:
        llm._DEADLINE.reset(token)
    return {"response": response, "turns": state["turns"] + 1}


def _after_agent(state):
    if "result" in state:
        return "end"
    calls = state["response"].function_calls
    if not calls:
        return "check"
    if any(call.name == "transfer_to_human" for call in calls):
        return "handoff"
    return "tools"


def _tools(state):
    """Run every tool the model asked for, and send the results back to it."""
    response = state["response"]
    documents, retrieved = list(state["documents"]), list(state["retrieved"])
    sources = list(state.get("sources", []))
    searched, topic = state["searched"], state["topic"]
    result_parts = []
    for call in response.function_calls:
        args = call.args or {}
        if call.name in ("search_documents", "lookup_products"):
            searched = True
            run = _run_search if call.name == "search_documents" else _run_lookup
            result, found, *found_sources = run(args.get("query", ""))
            documents += found
            retrieved += found
            sources += found_sources[0] if found_sources else plain_sources(found)
        elif call.name == "raise_admin_inquiry":
            asked = (args.get("topic") or "").strip()
            if not normalize_question(asked):
                return {"result": handoff_result()}
            # one inquiry per message: the first topic is kept
            topic = topic or asked
            result = INQUIRY_RESULT
        else:
            result = "Unknown tool."
        result_parts.append(
            types.Part.from_function_response(name=call.name, response={"result": result})
        )
    contents = state["contents"] + [
        # the model's turn exactly as it came back, then the results
        response.candidates[0].content,
        types.Content(role="user", parts=result_parts),
    ]
    return {"contents": contents, "documents": documents, "retrieved": retrieved,
            "sources": sources, "searched": searched, "topic": topic}


def _after_tools(state):
    if "result" in state:
        return "end"
    # the model kept asking for tools without giving an answer
    return "agent" if state["turns"] < MAX_TURNS else "handoff"


def _check(state):
    """The guards on a text reply, before anything reaches the customer."""
    # the chat shows text as it is: markdown stars would reach the customer raw
    reply = plain_text((state["response"].text or "").strip())
    if not reply or "HANDOFF" in reply or repeats_instructions(reply):
        return {"result": handoff_result()}
    searched, topic = state["searched"], state["topic"]
    problem = None
    # heuristic: a reply with numbers but no search is probably invented;
    # not after an inquiry, where it is a promise ("within 24 hours")
    if not searched and topic is None and any(ch.isdigit() for ch in without_arabizi(reply)):
        problem = NUMBERS_WITHOUT_SEARCH
    # after a search, every number must come from what the bot was given:
    # a "100% discount" that no document states is never sent
    elif searched and topic is None:
        invented = invented_numbers(reply, state["documents"], state["conversation"])
        if invented:
            log.warning("invented numbers: %s", sorted(invented))
            problem = invented_numbers_note(invented)
    if problem is None:
        return {"result": AnswerResult(reply, topic, contexts=tuple(state["retrieved"]),
                                       sources=tuple(merge(state.get("sources", []))))}
    if state["corrections"] >= MAX_CORRECTIONS or state["turns"] >= MAX_TURNS:
        return {"result": error_result()}
    # one more chance: the model sees its reply and why it was not sent
    return {
        "corrections": state["corrections"] + 1,
        "contents": state["contents"] + [llm._text_content("model", reply),
                                         llm._text_content("user", problem)],
    }


def _after_check(state):
    return "end" if "result" in state else "agent"


def _handoff(state):
    return {"result": handoff_result()}


@lru_cache(maxsize=1)
def agent_graph():
    """The compiled graph (built once). agent_graph().get_graph().draw_mermaid() draws it."""
    graph = StateGraph(AgentState)
    graph.add_node("agent", _agent)
    graph.add_node("tools", _tools)
    graph.add_node("check", _check)
    graph.add_node("handoff", _handoff)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent", _after_agent,
        {"tools": "tools", "check": "check", "handoff": "handoff", "end": END},
    )
    graph.add_conditional_edges(
        "tools", _after_tools, {"agent": "agent", "handoff": "handoff", "end": END}
    )
    graph.add_conditional_edges("check", _after_check, {"agent": "agent", "end": END})
    graph.add_edge("handoff", END)
    return graph.compile()


# each model call is at most three steps (agent, tools or check, back): room for all
GRAPH_STEP_LIMIT = 4 * (MAX_TURNS + MAX_CORRECTIONS) + 4
