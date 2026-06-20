
from typing import TypedDict, Annotated, List, Optional, Literal, Any
from langgraph.graph.message import add_messages

from app.domain.entities import LegalDocument

class AgentState(TypedDict):

    messages: Annotated[List[Any], add_messages]

    rewritten_query: str
    
    intent: Literal["legal", "procedure", "chitchat"]

    documents: List[LegalDocument]
    
    data_source: Literal["database", "internet", "database+internet", "general_knowledge", "unknown", "none", "error", "web_error"]

    clarification_question: Optional[str]

    session_id: str
    
    user_id: Optional[str]

    metadata: dict

    next_action: Optional[Literal["generate", "web_search", "ask_human"]]

    web_searched: bool
    
    grade_result: Optional[dict]

    ask_human_count: int

class PartialAgentState(TypedDict, total=False):
    
    messages: Annotated[List[Any], add_messages]
    rewritten_query: str
    intent: Literal["legal", "procedure", "chitchat"]
    documents: List[LegalDocument]
    data_source: Literal["database", "internet", "database+internet", "general_knowledge", "unknown", "none", "error", "web_error"]
    clarification_question: Optional[str]
    session_id: str
    user_id: Optional[str]
    metadata: dict
    next_action: Optional[Literal["generate", "web_search", "ask_human"]]
    grade_result: Optional[dict]
    ask_human_count: int
    web_searched: bool

def create_initial_state(
    session_id: str,
    user_id: Optional[str] = None,
    initial_messages: Optional[List[Any]] = None
) -> AgentState:
    return AgentState(
        messages=initial_messages or [],
        rewritten_query="",
        intent="legal",
        documents=[],
        data_source="unknown",
        clarification_question=None,
        session_id=session_id,
        user_id=user_id,
        metadata={},
        next_action=None,
        grade_result=None,
        ask_human_count=0,
        web_searched=False
    )

def get_last_user_message(state: AgentState) -> Optional[str]:
    if not state["messages"]:
        return None
    
    for message in reversed(state["messages"]):
        if hasattr(message, "type") and message.type == "human":
            return message.content
        elif isinstance(message, dict) and message.get("type") == "human":
            return message.get("content")
    
    return None

def get_conversation_history(
    state: AgentState,
    max_messages: int = 10
) -> List[Any]:
    return state["messages"][-max_messages:] if state["messages"] else []

def update_metadata(
    state: AgentState,
    key: str,
    value: Any
) -> PartialAgentState:
    updated_metadata = state.get("metadata", {}).copy()
    updated_metadata[key] = value
    return PartialAgentState(metadata=updated_metadata)

def has_sufficient_context(state: AgentState) -> bool:
    if not state.get("documents"):
        return False
    
    relevant_docs = [
        doc for doc in state["documents"]
        if doc.is_relevant(threshold=0.7)
    ]
    
    return len(relevant_docs) > 0

def should_interrupt(state: AgentState) -> bool:
    return state.get("clarification_question") is not None

StateUpdate = PartialAgentState
MessageList = Annotated[List[Any], add_messages]
