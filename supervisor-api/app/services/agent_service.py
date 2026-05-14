import json
import operator
import os
from typing import Annotated, Literal

import wikipedia
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from typing_extensions import TypedDict

from config import (
    CHAT_MODEL,
    CRITIQUE_SYSTEM,
    MAX_ITERATIONS,
    REFINE_SYSTEM,
    RESEARCHER_SYSTEM,
    SUPERVISOR_SYSTEM,
    WRITER_SYSTEM,
)

_graph = None
_checkpointer = MemorySaver()


class SupervisorState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]
    next_agent: str


@tool
def search_wikipedia(query: str) -> str:
    """Search Wikipedia for factual information about a person, place, concept or event.
    Use this when you need external knowledge to answer a question accurately.
    """
    try:
        return wikipedia.summary(query, sentences=5)
    except wikipedia.PageError:
        return f"No Wikipedia page found for '{query}'. Try rephrasing."
    except wikipedia.DisambiguationError as e:
        try:
            return wikipedia.summary(e.options[0], sentences=5)
        except Exception:
            return f"Disambiguation: possible matches are {e.options[:5]}"
    except Exception as e:
        return f"Search failed: {e}"


TOOLS = [search_wikipedia]


def _supervisor_node(state: SupervisorState) -> dict:
    llm = ChatOpenAI(model=CHAT_MODEL, temperature=0)
    response = llm.invoke(
        [SystemMessage(SUPERVISOR_SYSTEM)] + state["messages"]
    )
    route = response.content.strip().lower()
    if route not in ("researcher", "writer"):
        route = "FINISH"
    return {"next_agent": route}


def _route_from_supervisor(state: SupervisorState) -> Literal["researcher", "writer", "__end__"]:
    next_a = state.get("next_agent", "researcher")
    if next_a == "researcher":
        return "researcher"
    if next_a == "writer":
        return "writer"
    return END


def _researcher_agent_node(state: SupervisorState) -> dict:
    llm = ChatOpenAI(model=CHAT_MODEL, temperature=0).bind_tools(TOOLS)
    tool_node = ToolNode(TOOLS)
    messages = [SystemMessage(RESEARCHER_SYSTEM)] + state["messages"]

    for _ in range(8):
        response = llm.invoke(messages)
        messages.append(response)
        if not response.tool_calls:
            break
        tool_results = tool_node.invoke({"messages": messages})
        messages.extend(tool_results["messages"])

    final = messages[-1] if messages else AIMessage(content="No research result.")
    summary = AIMessage(content=f"[Researcher]: {final.content}")
    return {"messages": [summary]}


def _writer_node(state: SupervisorState) -> dict:
    llm = ChatOpenAI(model=CHAT_MODEL, temperature=0.3)

    context = state["messages"]

    draft_response = llm.invoke([SystemMessage(WRITER_SYSTEM)] + context)
    draft = draft_response.content

    critique_response = llm.invoke(
        [SystemMessage(CRITIQUE_SYSTEM), HumanMessage(draft)]
    )
    critique = critique_response.content

    refined_response = llm.invoke(
        [
            SystemMessage(REFINE_SYSTEM),
            HumanMessage(
                f"Original draft:\n{draft}\n\nCritique:\n{critique}\n\nNow write the final version:"
            ),
        ]
    )

    final_message = AIMessage(
        content=refined_response.content,
        additional_kwargs={
            "reflection": {"draft": draft, "critique": critique}
        },
    )
    return {"messages": [final_message], "next_agent": "FINISH"}


def get_graph():
    global _graph
    if _graph is not None:
        return _graph

    graph = StateGraph(SupervisorState)
    graph.add_node("supervisor", _supervisor_node)
    graph.add_node("researcher", _researcher_agent_node)
    graph.add_node("writer", _writer_node)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {"researcher": "researcher", "writer": "writer", END: END},
    )
    graph.add_edge("researcher", "supervisor")
    graph.add_edge("writer", "supervisor")

    _graph = graph.compile(checkpointer=_checkpointer)
    return _graph


async def stream_supervisor_response(session_id: str, message: str):
    compiled = get_graph()
    config = {
        "configurable": {"thread_id": session_id},
        "recursion_limit": MAX_ITERATIONS,
    }
    input_state: SupervisorState = {
        "messages": [HumanMessage(message)],
        "next_agent": "researcher",
    }

    async for event in compiled.astream_events(input_state, config=config, version="v2"):
        kind = event["event"]
        name = event.get("name", "")

        if kind == "on_chain_start" and name == "_supervisor_node":
            yield f"data: {json.dumps({'type': 'routing', 'status': 'deciding'})}\n\n"

        elif kind == "on_chain_end" and name == "_supervisor_node":
            output = event.get("data", {}).get("output", {})
            next_a = output.get("next_agent", "") if isinstance(output, dict) else ""
            if next_a:
                yield f"data: {json.dumps({'type': 'routing', 'decision': next_a})}\n\n"

        elif kind == "on_tool_start":
            tool_name = event.get("name", "tool")
            inp = event.get("data", {}).get("input", {})
            yield f"data: {json.dumps({'type': 'tool_start', 'tool': tool_name, 'input': str(inp)})}\n\n"

        elif kind == "on_tool_end":
            tool_name = event.get("name", "tool")
            yield f"data: {json.dumps({'type': 'tool_end', 'tool': tool_name})}\n\n"

        elif kind == "on_chat_model_stream":
            chunk = event["data"]["chunk"]
            if hasattr(chunk, "content") and chunk.content:
                run_name = event.get("metadata", {}).get("langgraph_node", "")
                if run_name == "writer":
                    yield f"data: {json.dumps({'type': 'token', 'content': chunk.content})}\n\n"

        elif kind == "on_chain_end" and name == "_writer_node":
            output = event.get("data", {}).get("output", {})
            if isinstance(output, dict):
                msgs = output.get("messages", [])
                for msg in msgs:
                    reflection = getattr(msg, "additional_kwargs", {}).get("reflection")
                    if reflection:
                        yield f"data: {json.dumps({'type': 'reflection', 'draft': reflection['draft'], 'critique': reflection['critique']})}\n\n"

    yield f"data: {json.dumps({'type': 'done'})}\n\n"


def clear_session(session_id: str) -> None:
    _checkpointer.storage.pop(session_id, None)
