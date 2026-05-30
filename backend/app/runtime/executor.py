"""LangGraph-based multi-agent workflow executor.

Each workflow is compiled into a LangGraph StateGraph at execution time.
Nodes map to agents; edges encode routing conditions.
Events are streamed to the WebSocket bus for real-time monitoring.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Any, Annotated
from typing_extensions import TypedDict

from langchain_core.messages import (
    BaseMessage, HumanMessage, SystemMessage, AIMessage, ToolMessage
)
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode

from app.core.config import get_settings
from app.core.events import manager as ws_manager
from app.runtime.tools import get_tools_for_agent

settings = get_settings()

# --------------------------------------------------------------------------- #
# State schema shared across all nodes in a workflow graph                    #
# --------------------------------------------------------------------------- #

def _merge_messages(left: list[BaseMessage], right: list[BaseMessage]) -> list[BaseMessage]:
    return left + right


class WorkflowState(TypedDict):
    messages: Annotated[list[BaseMessage], _merge_messages]
    execution_id: str
    current_node: str
    intermediate_results: dict[str, str]  # node_id → last output
    iteration: int
    error: str | None


# --------------------------------------------------------------------------- #
# LLM factory                                                                 #
# --------------------------------------------------------------------------- #

def _build_llm(provider: str, model: str, temperature: float, max_tokens: int):
    if provider == "anthropic":
        return ChatAnthropic(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            api_key=settings.anthropic_api_key or None,
        )
    # Default: openai
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        api_key=settings.openai_api_key or None,
    )


# --------------------------------------------------------------------------- #
# Per-agent node factory                                                      #
# --------------------------------------------------------------------------- #

def make_agent_node(agent_cfg: Any, execution_id: str, db_log_callback):
    """Return an async node function for use inside a StateGraph."""

    tools = get_tools_for_agent(agent_cfg.tools or [])

    llm_base = _build_llm(
        agent_cfg.provider,
        agent_cfg.model,
        agent_cfg.temperature,
        agent_cfg.max_tokens,
    )
    llm = llm_base.bind_tools(tools) if tools else llm_base

    async def _node(state: WorkflowState) -> dict:
        messages_in = state["messages"]
        system_msg = SystemMessage(content=agent_cfg.system_prompt)
        full_messages = [system_msg] + messages_in

        # Guardrail: max iterations
        if state["iteration"] >= agent_cfg.max_iterations:
            error_msg = AIMessage(content="[Max iterations reached — stopping.]")
            await _emit("agent_message", agent_cfg, execution_id, "[Max iterations reached]", db_log_callback)
            return {
                "messages": [error_msg],
                "current_node": agent_cfg.id,
                "iteration": state["iteration"] + 1,
                "error": "max_iterations",
            }

        await _emit("agent_thinking", agent_cfg, execution_id, "Thinking…", db_log_callback)

        # Agentic loop: keep calling LLM until no more tool calls
        loop_messages: list[BaseMessage] = []
        current_messages = full_messages

        for _ in range(agent_cfg.max_iterations):
            response = await llm.ainvoke(current_messages + loop_messages)

            token_usage = 0
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                token_usage = response.usage_metadata.get("total_tokens", 0)

            # Check for tool calls
            if hasattr(response, "tool_calls") and response.tool_calls:
                loop_messages.append(response)
                await _emit("agent_thinking", agent_cfg, execution_id,
                            f"Calling tools: {[tc['name'] for tc in response.tool_calls]}",
                            db_log_callback, log_type="tool_call", tokens=token_usage)

                # Execute tools
                tool_node = ToolNode(tools)
                tool_results = await tool_node.ainvoke({"messages": current_messages + loop_messages})
                tool_msgs = tool_results.get("messages", [])
                loop_messages.extend(tool_msgs)

                for tm in tool_msgs:
                    if isinstance(tm, ToolMessage):
                        await _emit("agent_thinking", agent_cfg, execution_id,
                                    f"Tool result: {str(tm.content)[:500]}",
                                    db_log_callback, log_type="tool_result")
            else:
                # Final response — no more tool calls
                loop_messages.append(response)
                content = response.content if isinstance(response.content, str) else str(response.content)

                await _emit("agent_message", agent_cfg, execution_id, content,
                            db_log_callback, tokens=token_usage)

                result_map = dict(state.get("intermediate_results", {}))
                result_map[agent_cfg.id] = content

                return {
                    "messages": loop_messages,
                    "current_node": agent_cfg.id,
                    "intermediate_results": result_map,
                    "iteration": state["iteration"] + 1,
                    "error": None,
                }

        # If we exhaust inner loop, return last message
        final = loop_messages[-1].content if loop_messages else "[No response]"
        result_map = dict(state.get("intermediate_results", {}))
        result_map[agent_cfg.id] = str(final)
        return {
            "messages": loop_messages,
            "current_node": agent_cfg.id,
            "intermediate_results": result_map,
            "iteration": state["iteration"] + 1,
            "error": None,
        }

    return _node


async def _emit(event_type: str, agent_cfg, execution_id: str, content: str,
                db_log_callback, log_type: str = "message", tokens: int = 0):
    event_data = {
        "execution_id": execution_id,
        "agent_id": agent_cfg.id,
        "agent_name": agent_cfg.name,
        "log_type": log_type,
        "content": content,
        "tokens_used": tokens,
        "timestamp": datetime.utcnow().isoformat(),
    }
    await ws_manager.emit(event_type, event_data)
    if db_log_callback:
        await db_log_callback(
            execution_id=execution_id,
            agent_id=agent_cfg.id,
            agent_name=agent_cfg.name,
            log_type=log_type,
            content=content,
            tokens_used=tokens,
        )


# --------------------------------------------------------------------------- #
# Condition router                                                             #
# --------------------------------------------------------------------------- #

def make_condition_router(edges_from_node: list[dict], node_ids: set[str]):
    """Build a router function for conditional edges leaving a node."""

    def _router(state: WorkflowState) -> str:
        last_output = (state.get("intermediate_results") or {}).get(state.get("current_node", ""), "")
        error = state.get("error")

        for edge in edges_from_node:
            condition = edge.get("condition", "always")
            target = edge.get("target", END)

            if condition == "always":
                return target if target in node_ids else END
            elif condition == "on_success" and not error:
                return target if target in node_ids else END
            elif condition == "on_failure" and error:
                return target if target in node_ids else END
            elif condition.startswith("on_keyword:"):
                keyword = condition.split(":", 1)[1].lower()
                if keyword in last_output.lower():
                    return target if target in node_ids else END

        return END

    return _router


# --------------------------------------------------------------------------- #
# Dynamic graph compiler                                                      #
# --------------------------------------------------------------------------- #

def build_graph(workflow, agents_by_id: dict[str, Any], execution_id: str, db_log_callback):
    """Compile a LangGraph StateGraph from a Workflow ORM object."""
    graph = StateGraph(WorkflowState)

    node_ids = {node["id"] for node in workflow.nodes}

    # Add all agent nodes
    for node in workflow.nodes:
        agent_cfg = agents_by_id.get(node.get("agent_id"))
        if not agent_cfg:
            continue
        node_fn = make_agent_node(agent_cfg, execution_id, db_log_callback)
        graph.add_node(node["id"], node_fn)

    if not workflow.nodes:
        raise ValueError("Workflow has no nodes")

    # Set entry point
    graph.set_entry_point(workflow.nodes[0]["id"])

    # Index edges by source
    edges_by_source: dict[str, list[dict]] = {}
    for edge in (workflow.edges or []):
        src = edge.get("source")
        if src:
            edges_by_source.setdefault(src, []).append(edge)

    # Add edges
    for node in workflow.nodes:
        nid = node["id"]
        outgoing = edges_by_source.get(nid, [])

        if not outgoing:
            # Terminal node — go to END
            graph.add_edge(nid, END)
        elif len(outgoing) == 1 and outgoing[0].get("condition", "always") == "always":
            target = outgoing[0]["target"]
            graph.add_edge(nid, target if target in node_ids else END)
        else:
            # Conditional routing
            router = make_condition_router(outgoing, node_ids)
            targets = {e["target"]: e["target"] for e in outgoing if e["target"] in node_ids}
            targets[END] = END
            graph.add_conditional_edges(nid, router, targets)

    return graph.compile()


# --------------------------------------------------------------------------- #
# Public executor interface                                                   #
# --------------------------------------------------------------------------- #

class WorkflowExecutor:
    """Async workflow executor. One instance per application."""

    def __init__(self):
        self._active: dict[str, asyncio.Task] = {}

    async def run(
        self,
        workflow,
        agents_by_id: dict[str, Any],
        input_text: str,
        execution_id: str,
        db_log_callback=None,
    ) -> str:
        """Execute workflow and return final output text."""
        compiled = build_graph(workflow, agents_by_id, execution_id, db_log_callback)

        initial_state: WorkflowState = {
            "messages": [HumanMessage(content=input_text)],
            "execution_id": execution_id,
            "current_node": "",
            "intermediate_results": {},
            "iteration": 0,
            "error": None,
        }

        await ws_manager.emit("execution_started", {
            "execution_id": execution_id,
            "workflow_id": workflow.id,
            "input": input_text,
        })

        final_state = await compiled.ainvoke(initial_state)

        # Collect all AI messages for final output
        ai_messages = [
            m.content for m in final_state.get("messages", [])
            if isinstance(m, AIMessage)
        ]
        output = ai_messages[-1] if ai_messages else "[No output]"

        await ws_manager.emit("execution_completed", {
            "execution_id": execution_id,
            "output": output,
        })

        return str(output)

    def cancel(self, execution_id: str):
        task = self._active.pop(execution_id, None)
        if task:
            task.cancel()


executor = WorkflowExecutor()
