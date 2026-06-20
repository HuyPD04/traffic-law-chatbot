from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class ChatMessageDTO(BaseModel):
    role: Literal["user", "assistant"] = Field(..., description="Message author")
    content: str = Field(..., min_length=1, description="Message content")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User message")
    session_id: Optional[str] = Field(
        default=None,
        description=(
            "Conversation/thread id. Leave empty on the first chat turn; "
            "the API returns one for follow-up or resume requests."
        ),
    )
    user_id: Optional[str] = Field(default=None, description="Optional caller id")
    history: List[ChatMessageDTO] = Field(default_factory=list)
    resume: bool = Field(
        default=False,
        description="Set true when replying to a clarification question for an existing session",
    )


class SourceDocumentDTO(BaseModel):
    content: str
    source: str
    article_id: Optional[str] = None
    law_name: Optional[str] = None
    score: Optional[float] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    session_id: str
    status: Literal["answered", "needs_clarification", "blocked", "error"]
    answer: str
    intent: Optional[str] = None
    data_source: Optional[str] = None
    web_searched: bool = False
    clarification_question: Optional[str] = None
    sources: List[SourceDocumentDTO] = Field(default_factory=list)
