
from typing import Dict, Any, List
from langchain_core.messages import AIMessage

from app.domain.state import AgentState
from app.domain.entities import LegalDocument
from app.domain.interfaces.i_llm_service import ILLMService
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class GenerateNode(BaseNode):

    def __init__(self, smart_llm: ILLMService):
        super().__init__(node_name="Generate")
        self.llm = smart_llm
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["rewritten_query"])
            
            query = state["rewritten_query"]
            documents = state.get("documents", [])
            data_source = state.get("data_source", "unknown")
            intent = state.get("intent", "legal")
            
            if not documents and intent not in ["legal", "procedure"]:
                logger.info(f"[{self.node_name}] Chitchat detected, generating conversational response")
                answer = self._generate_chitchat_response(query)
            elif not documents:
                logger.warning(f"[{self.node_name}] No documents, generating fallback answer")
                answer = self._generate_fallback_answer(query)
            else:
                answer = self._generate_from_documents(query, documents, data_source)
                if data_source in {"internet", "database+internet"}:
                    answer = self._add_web_disclaimer(answer)
            
            logger.info(
                f"[{self.node_name}] Generated answer: {len(answer)} chars | "
                f"Source: {data_source}"
            )
            
            result = {
                "messages": [AIMessage(content=answer)]
            }
            
            self._log_exit(result)
            return result
            
        except Exception as e:
            self._log_error(e)
            error_message = (
                "Xin lỗi anh/chị, em gặp lỗi khi xử lý câu hỏi. "
                "Anh/chị vui lòng thử lại hoặc diễn đạt câu hỏi theo cách khác ạ."
            )
            return {
                "messages": [AIMessage(content=error_message)]
            }
    
    def _generate_from_documents(
        self, 
        query: str, 
        documents: List[LegalDocument], 
        data_source: str
    ) -> str:
        docs_text = self._format_documents_for_prompt(documents)
        
        user_prompt = self.GENERATE_USER_PROMPT.format(
            query=query,
            documents=docs_text
        )
        
        try:
            answer = self.llm.generate_text(
                prompt=user_prompt,
                system_message=self.GENERATE_SYSTEM_PROMPT
            )
            
            answer = answer.strip()

            return answer
            
        except Exception as e:
            logger.error(f"[{self.node_name}] LLM generation failed: {e}")
            return self._generate_fallback_answer(query)
    
    def _format_documents_for_prompt(
        self, 
        documents: List[LegalDocument],
        max_docs: int = 6
    ) -> str:
        web_docs = []
        db_docs = []
        for doc in documents:
            source_type = "db"
            if isinstance(doc, dict):
                if doc.get("metadata", {}).get("source_type") == "web":
                    source_type = "web"
            elif hasattr(doc, "metadata") and doc.metadata.get("source_type") == "web":
                source_type = "web"
                
            if source_type == "web":
                web_docs.append(doc)
            else:
                db_docs.append(doc)
                
        docs_to_use = db_docs + web_docs
        docs_to_use = docs_to_use[:max_docs]
        
        formatted_lines = []

        for idx, doc in enumerate(docs_to_use, 1):
            if isinstance(doc, dict):
                content    = doc.get("content", "")
                law_name   = doc.get("law_name", "")
                article_id = doc.get("article_id", "")
                clause     = doc.get("clause", "")
            else:
                content    = getattr(doc, "content", "")
                
                doc_meta = getattr(doc, "metadata", {}) or {}
                law_name   = getattr(doc, "law_name", None) or doc_meta.get("law_name", "")
                article_id = getattr(doc, "article_id", None) or doc_meta.get("article_id", "")
                clause     = doc_meta.get("clause", "")

            max_len = 2000
            if len(content) > max_len:
                content = content[:max_len] + "..."

            if isinstance(doc, dict):
                law_id = doc.get("law_id", "") or doc.get("metadata", {}).get("law_id", "")
            else:
                doc_meta = getattr(doc, "metadata", {}) or {}
                law_id = getattr(doc, "law_id", None) or doc_meta.get("law_id", "")

            source_type = "DATABASE"
            if isinstance(doc, dict):
                if doc.get("metadata", {}).get("source_type") == "web":
                    source_type = "WEB_REFERENCE"
            elif hasattr(doc, "metadata") and doc.metadata.get("source_type") == "web":
                source_type = "WEB_REFERENCE"

            header_parts = [f"Source: {source_type}"]
            if law_id:
                header_parts.append(law_id)
            if law_name:
                header_parts.append(law_name[:100])
            if article_id:
                header_parts.append(f"Điều {article_id}" + (f" Khoản {clause}" if clause else ""))
            header = " | ".join(header_parts) if header_parts else f"Văn bản {idx}"

            formatted_lines.append(
                f"--- [{idx}] {header} ---\n"
                f"{content}\n"
            )

        return "\n".join(formatted_lines)

    def _generate_fallback_answer(self, query: str) -> str:
        return (
            f"Xin lỗi anh/chị, em không tìm thấy thông tin cụ thể về '{query}' "
            "trong cơ sở dữ liệu hiện tại.\n\n"
            "Anh/chị có thể:\n"
            "- Diễn đạt lại câu hỏi với nhiều chi tiết hơn\n"
            "- Hỏi về các quy định luật giao thông cụ thể\n"
            "- Liên hệ trực tiếp cơ quan chức năng để được tư vấn chính xác nhất ạ."
        )
    
    def _add_web_disclaimer(self, answer: str) -> str:
        disclaimer = (
            "\n\n---\n"
            "📌 *Lưu ý*: Những thông tin trên vẫn chỉ mang tính chất tham khảo, "
            "hãy kiểm tra lại từ các văn bản chính thống."
        )
        
        return answer + disclaimer
    
    def _is_query_chitchat(self, query: str) -> bool:
        chitchat_keywords = [
            "xin chào", "hello", "hi", "chào bạn",
            "cảm ơn", "thank", "tạm biệt", "bye",
            "bạn là ai", "tên gì", "how are you"
        ]
        
        query_lower = query.lower()
        return any(kw in query_lower for kw in chitchat_keywords)
    
    def _generate_chitchat_response(self, query: str) -> str:
        query_lower = query.lower()
        
        if any(kw in query_lower for kw in ["xin chào", "hello", "hi", "chào"]):
            return (
                "Xin chào anh/chị! Em là trợ lý tư vấn luật giao thông. "
                "Anh/chị có câu hỏi gì về luật giao thông Việt Nam ạ?"
            )
        
        if any(kw in query_lower for kw in ["cảm ơn", "thank"]):
            return (
                "Rất vui được hỗ trợ anh/chị! Nếu có thắc mắc gì thêm, "
                "đừng ngại hỏi em nhé ạ."
            )
        
        if any(kw in query_lower for kw in ["tạm biệt", "bye"]):
            return (
                "Tạm biệt anh/chị! Hy vọng là em đã giúp ích được cho anh/chị. "
                "Hẹn gặp lại! 👋"
            )
        else:
            return (
                "Câu hỏi của anh/chị không thuộc lĩnh vực luật giao thông mà em có thể hỗ trợ. "
                "Anh/chị có muốn hỏi về các quy định, mức phạt hoặc thủ tục giao thông không ạ? 🚦"
            )
        
