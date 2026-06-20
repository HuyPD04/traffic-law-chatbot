
from typing import Literal
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver

from app.container import container
from app.domain.state import AgentState
from app.infrastructure.config import settings
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

def route_guardrails(state: AgentState) -> Literal["rewrite", "end_unsafe"]:
    if state.get("is_blocked", False):
        return "end_unsafe"
    return "rewrite"

def route_router(state: AgentState) -> Literal["retrieval", "generate"]:
    intent = state.get("intent", "chitchat")
    if intent in ["legal", "procedure"]:
        return "retrieval"
    return "generate"

_CHECKPOINTER_CONTEXT = None

def route_grade(state: AgentState) -> Literal["generate", "web_search", "ask_human"]:
    return state.get("next_action") or "generate"

def build_checkpointer():
    global _CHECKPOINTER_CONTEXT

    if settings.has_mongo_checkpoint():
        try:
            from pymongo import MongoClient
            client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=1500)
            client.admin.command("ping")

            from langgraph.checkpoint.mongodb import MongoDBSaver

            if hasattr(MongoDBSaver, "from_conn_string"):
                try:
                    saver = MongoDBSaver.from_conn_string(
                        settings.MONGO_URI,
                        db_name=settings.MONGO_DB_NAME
                    )
                except TypeError:
                    saver = MongoDBSaver.from_conn_string(settings.MONGO_URI)
                if hasattr(saver, "__enter__") and not hasattr(saver, "get_tuple"):
                    _CHECKPOINTER_CONTEXT = saver
                    saver = saver.__enter__()
            else:
                saver = MongoDBSaver(client, db_name=settings.MONGO_DB_NAME)

            logger.info("✅ Graph Checkpointer: MongoDBSaver")
            return saver
        except Exception as e:
            logger.warning(f"⚠️ MongoDB checkpointer unavailable: {e}. Falling back to MemorySaver.")

    logger.info("✅ Graph Checkpointer: MemorySaver (in-memory)")
    return MemorySaver()

def build_traffic_law_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("guardrails", container.guardrails_node)
    workflow.add_node("rewrite", container.rewrite_node)
    workflow.add_node("router", container.router_node)
    workflow.add_node("retrieval", container.retrieval_node)
    workflow.add_node("grade", container.grade_node)
    workflow.add_node("web_search", container.web_search_node)
    workflow.add_node("generate", container.generate_node)
    workflow.add_node("ask_human", container.ask_human_node)

    workflow.add_edge(START, "guardrails")

    workflow.add_conditional_edges(
        "guardrails",
        route_guardrails,
        {
            "rewrite": "rewrite",
            "end_unsafe": END 
        }
    )

    workflow.add_edge("rewrite", "router")

    workflow.add_conditional_edges(
        "router",
        route_router,
        {
            "retrieval": "retrieval",
            "generate": "generate",
        }
    )

    workflow.add_edge("retrieval", "grade")

    workflow.add_conditional_edges(
        "grade",
        route_grade,
        {
            "generate": "generate",
            "web_search": "web_search",
            "ask_human": "ask_human"
        }
    )

    workflow.add_edge("web_search", "grade")

    workflow.add_edge("generate", END)

    workflow.add_edge("ask_human", "rewrite")

    checkpointer = build_checkpointer()

    app = workflow.compile(
        checkpointer=checkpointer,
        interrupt_after=["ask_human"]
    )

    return app

traffic_app = None

def get_traffic_law_graph():
    global traffic_app
    if traffic_app is None:
        traffic_app = build_traffic_law_graph()
    return traffic_app
