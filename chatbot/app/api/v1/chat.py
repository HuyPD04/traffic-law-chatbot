from __future__ import annotations

from typing import Any, Dict, List
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path
from langchain_core.messages import AIMessage, HumanMessage

from app.container import container
from app.domain.entities import LegalDocument
from app.domain.schemas.chat_dto import (
    ChatMessageDTO,
    ChatRequest,
    ChatResponse,
    SourceDocumentDTO,
)
from app.domain.state import create_initial_state
from app.infrastructure.config import settings
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


def _to_langchain_messages(history: List[ChatMessageDTO]):
    messages = []
    for item in history:
        if item.role == "user":
            messages.append(HumanMessage(content=item.content))
        else:
            messages.append(AIMessage(content=item.content))
    return messages


def _stream_graph(initial_state, config: Dict[str, Any]):
    final_state = None
    for event in container.graph.stream(initial_state, config=config, stream_mode="values"):
        final_state = event
    return final_state


def _serialize_document(doc: Any) -> SourceDocumentDTO:
    if isinstance(doc, LegalDocument):
        source = doc.source.value if hasattr(doc.source, "value") else str(doc.source)
        return SourceDocumentDTO(
            content=doc.content,
            source=source,
            article_id=doc.article_id,
            law_name=doc.law_name,
            score=doc.score,
            metadata=doc.metadata,
        )

    metadata = doc.get("metadata", {}) if isinstance(doc, dict) else {}
    return SourceDocumentDTO(
        content=doc.get("content", "") if isinstance(doc, dict) else str(doc),
        source=metadata.get("source_type", "unknown"),
        article_id=doc.get("article_id") if isinstance(doc, dict) else None,
        law_name=doc.get("law_name") if isinstance(doc, dict) else None,
        score=doc.get("score") if isinstance(doc, dict) else None,
        metadata=metadata,
    )


def _latest_answer(final_state: Dict[str, Any]) -> str:
    messages = final_state.get("messages", [])
    if not messages:
        return ""

    latest = messages[-1]
    if hasattr(latest, "content"):
        return latest.content
    if isinstance(latest, dict):
        return latest.get("content", "")
    return str(latest)


def _response_from_state(session_id: str, final_state: Dict[str, Any]) -> ChatResponse:
    answer = _latest_answer(final_state)
    sources = [
        _serialize_document(doc)
        for doc in final_state.get("documents", [])[:8]
    ]

    if final_state.get("is_blocked"):
        return ChatResponse(
            session_id=session_id,
            status="blocked",
            answer=answer or "Nội dung không phù hợp hoặc nằm ngoài phạm vi hỗ trợ.",
            intent=final_state.get("intent"),
            data_source=final_state.get("data_source"),
            web_searched=final_state.get("web_searched", False),
            sources=sources,
        )

    clarification = final_state.get("clarification_question")
    if clarification:
        return ChatResponse(
            session_id=session_id,
            status="needs_clarification",
            answer=clarification,
            intent=final_state.get("intent"),
            data_source=final_state.get("data_source"),
            web_searched=final_state.get("web_searched", False),
            clarification_question=clarification,
            sources=sources,
        )

    return ChatResponse(
        session_id=session_id,
        status="answered",
        answer=answer,
        intent=final_state.get("intent"),
        data_source=final_state.get("data_source"),
        web_searched=final_state.get("web_searched", False),
        sources=sources,
    )


@router.post(
    "",
    response_model=ChatResponse,
    summary="Send a chat message",
    description="Send a user question. Leave session_id empty for a new conversation.",
)
def chat(request: ChatRequest) -> ChatResponse:
    session_id = request.session_id or f"api_{uuid4().hex}"
    config = {"configurable": {"thread_id": session_id}}
    human_message = HumanMessage(content=request.message)

    try:
        if request.resume:
            container.graph.update_state(config, {"messages": [human_message]})
            final_state = _stream_graph(None, config)
        else:
            messages = _to_langchain_messages(request.history)
            messages.append(human_message)
            initial_state = create_initial_state(
                session_id=session_id,
                user_id=request.user_id,
                initial_messages=messages,
            )
            final_state = _stream_graph(initial_state, config)

        if not final_state:
            return ChatResponse(
                session_id=session_id,
                status="error",
                answer="Không nhận được kết quả từ agent workflow.",
            )

        return _response_from_state(session_id, final_state)
    except Exception as e:
        logger.exception(f"Chat request failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.delete(
    "/{session_id}",
    summary="Clear a conversation session",
    description=(
        "Deletes stored MongoDB history/checkpoints for a conversation id. "
        "This is not the user question input."
    ),
)
def clear_chat(
    session_id: str = Path(
        ...,
        description="Conversation id returned by POST /api/v1/chat, for example api_abc123.",
    )
):
    if not settings.has_mongo_checkpoint():
        return {
            "session_id": session_id,
            "status": "skipped",
            "reason": "Mongo checkpoint/history is disabled",
        }

    try:
        from pymongo import MongoClient

        client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=1500)
        client.admin.command("ping")
        client.close()
    except Exception as e:
        logger.warning(f"MongoDB is unavailable; cannot clear session {session_id}: {e}")
        return {
            "session_id": session_id,
            "status": "skipped",
            "reason": "MongoDB is not reachable",
        }

    try:
        if hasattr(container.mongo_history, "clear_session"):
            result = container.mongo_history.clear_session(session_id)
        else:
            container.mongo_history.clear_history(session_id)
            result = {"history_deleted": 1, "checkpoints_deleted": 0}
        return {"session_id": session_id, "status": "cleared", **result}
    except Exception as e:
        logger.warning(f"Could not clear Mongo history for {session_id}: {e}")
        return {"session_id": session_id, "status": "not_cleared", "reason": str(e)}
