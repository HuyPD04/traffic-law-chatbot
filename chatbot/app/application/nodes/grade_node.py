
from typing import Dict, Any, Literal
from pydantic import BaseModel, Field

from app.domain.state import AgentState
from app.domain.interfaces.i_llm_service import ILLMService
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class GradeResult(BaseModel):
    can_answer: bool = Field(
        description="Có thể trả lời câu hỏi dựa trên documents hiện có không"
    )
    reason: str = Field(
        description="Lý do đánh giá"
    )
    missing_info: str = Field(
        default="",
        description="Thông tin còn thiếu (nếu can_answer = False)"
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Độ tin cậy của đánh giá"
    )

class GradeNode(BaseNode):

    def __init__(self, smart_llm: ILLMService):
        super().__init__(node_name="Grade")
        self.llm = smart_llm
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["rewritten_query", "documents"])
            
            query = state["rewritten_query"]
            documents = state["documents"]
            web_searched = state.get("web_searched", False)
            
            if not documents:
                next_action = "generate" if web_searched else "web_search"
                logger.info(f"[{self.node_name}] No documents found, routing to {next_action}")
                result = {
                    "next_action": next_action,
                    "grade_result": {
                        "can_answer": False,
                        "reason": "No documents retrieved"
                    },
                    "clarification_question": None
                }
                self._log_exit(result)
                return result
            
            grade_result = self._grade_documents(query, documents)
            
            ask_human_count = state.get("ask_human_count", 0)
            next_action = self._determine_next_action(
                grade_result, 
                has_documents=bool(documents),
                ask_human_count=ask_human_count,
                web_searched=web_searched
            )
            
            logger.info(
                f"[{self.node_name}] Grade: can_answer={grade_result.can_answer} | "
                f"confidence={grade_result.confidence:.2f} | "
                f"next_action={next_action} | "
                f"ask_human_count={ask_human_count} | "
                f"web_searched={web_searched} | "
                f"reason={grade_result.reason}"
            )
            
            result = {
                "next_action": next_action,
                "grade_result": grade_result.dict(),
                "clarification_question": None
            }
            
            self._log_exit(result)
            return result
            
        except Exception as e:
            self._log_error(e)
            logger.warning(f"[{self.node_name}] Grade failed, defaulting to generate")
            return {
                "next_action": "generate",
                "grade_result": {
                    "can_answer": True,
                    "reason": "Grade failed, attempting to generate"
                },
                "clarification_question": None
            }
    
    def _grade_documents(
        self, 
        query: str, 
        documents: list
    ) -> GradeResult:
        docs_text = self._format_documents(documents)
        
        prompt = self.GRADE_PROMPT.format(
            query=query,
            documents=docs_text
        )
        
        try:
            result = self.llm.generate_structured(
                prompt=prompt,
                schema=GradeResult
            )
            return result
            
        except Exception as e:
            logger.warning(f"[{self.node_name}] Structured grading failed: {e}")
            
            return self._heuristic_grade(query, documents)
    
    def _format_documents(self, documents: list, max_chars: int = 8000) -> str:
        formatted_lines = []
        total_chars = 0

        for idx, doc in enumerate(documents, 1):
            if isinstance(doc, dict):
                content    = doc.get("content", "")
                law_name   = doc.get("law_name", "")
                law_id     = doc.get("law_id", "")
                article_id = doc.get("article_id", "")
                clause     = doc.get("clause", "")
            else:
                content    = getattr(doc, "content", "")
                law_name   = getattr(doc, "law_name", "") or ""
                law_id     = ""
                article_id = getattr(doc, "article_id", "") or ""
                meta       = getattr(doc, "metadata", {}) or {}
                law_id     = meta.get("law_id", "")
                clause     = meta.get("clause", "")

            if len(content) > 2000:
                content = content[:2000] + "..."

            header_parts = []
            if law_id:
                header_parts.append(law_id)
            if law_name:
                header_parts.append(law_name[:60])
            if article_id:
                header_parts.append(f"Điều {article_id}" + (f" Khoản {clause}" if clause else ""))
            header = " | ".join(header_parts) if header_parts else f"Văn bản {idx}"

            formatted_lines.append(f"[{idx}] {header}\n{content}\n")

            total_chars += len(content)
            if total_chars > max_chars:
                formatted_lines.append(f"... (và {len(documents) - idx} documents khác)")
                break

        return "\n".join(formatted_lines) if formatted_lines else "Không có văn bản nào."
    
    def _heuristic_grade(self, query: str, documents: list) -> GradeResult:
        if not documents:
            return GradeResult(
                can_answer=False,
                reason="No documents available",
                confidence=1.0
            )
        
        return GradeResult(
            can_answer=True,
            reason=f"Found {len(documents)} documents (heuristic fallback)",
            confidence=0.6
        )
    
    def _determine_next_action(
        self, 
        grade_result: GradeResult,
        has_documents: bool = True,
        ask_human_count: int = 0,
        web_searched: bool = False
    ) -> Literal["generate", "web_search", "ask_human"]:
        if not has_documents:
            if not web_searched:
                logger.info(f"[{self.node_name}] No documents, routing to web_search fallback")
                return "web_search"
            logger.info(f"[{self.node_name}] No documents after web search, routing to generate fallback")
            return "generate"
        
        if grade_result.can_answer:
            return "generate"
        
        missing = (grade_result.missing_info or "").strip()
        if missing:
            if ask_human_count >= 1:
                logger.info(
                    f"[{self.node_name}] Already asked human {ask_human_count} time(s), "
                    f"forcing generate instead of ask_human again"
                )
                return "generate"
            
            logger.info(
                f"[{self.node_name}] Query lacks info: '{missing}', routing to ask_human"
            )
            return "ask_human"
        
        logger.info(
            f"[{self.node_name}] Documents insufficient/irrelevant, routing to generate fallback. Reason: {grade_result.reason}"
        )
        if not web_searched:
            logger.info(f"[{self.node_name}] Trying web_search before final fallback")
            return "web_search"
        return "generate"
