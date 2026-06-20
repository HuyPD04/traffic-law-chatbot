
from typing import Dict, Any
from langchain_core.messages import AIMessage

from app.domain.state import AgentState
from app.domain.interfaces.i_llm_service import ILLMService
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class AskHumanNode(BaseNode):

    def __init__(self, smart_llm: ILLMService):
        super().__init__(node_name="AskHuman")
        self.llm = smart_llm
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["rewritten_query"])
            
            query = state["rewritten_query"]
            grade_result = state.get("grade_result", {})
            missing_info = grade_result.get("missing_info", "thông tin bổ sung")
            
            clarification_question = self._generate_clarification(query, missing_info)
            
            logger.info(
                f"[{self.node_name}] Generated question: '{clarification_question}'"
            )
            
            ask_human_count = state.get("ask_human_count", 0)
            result = {
                "clarification_question": clarification_question,
                "messages": [AIMessage(content=clarification_question)],
                "ask_human_count": ask_human_count + 1
            }

            self._log_exit(result)
            logger.info(f"[{self.node_name}] 🛑 Triggering interrupt - Waiting for user response (ask_human_count={ask_human_count + 1})")
            
            return result
            
        except Exception as e:
            self._log_error(e)
            fallback_question = (
                "Em cần thêm một số thông tin để tư vấn chính xác. "
                "Anh/chị có thể cung cấp thêm chi tiết về tình huống của mình được không ạ?"
            )
            logger.warning(f"[{self.node_name}] Using fallback question")
            return {
                "clarification_question": fallback_question,
                "messages": [AIMessage(content=fallback_question)]
            }
    
    def _generate_clarification(self, query: str, missing_info: str) -> str:
        prompt = self.CLARIFICATION_PROMPT.format(
            query=query,
            missing_info=missing_info
        )
        
        try:
            question = self.llm.generate_text(prompt)
            
            question = question.strip()
            
            if question.startswith('"') and question.endswith('"'):
                question = question[1:-1]
            if question.startswith("'") and question.endswith("'"):
                question = question[1:-1]
            
            if len(question) < 10:
                logger.warning(f"[{self.node_name}] Generated question too short")
                return self._get_template_question(missing_info)
            
            if len(question) > 300:
                logger.warning(f"[{self.node_name}] Generated question too long, truncating")
                question = question[:297] + "..."
            
            return question
            
        except Exception as e:
            logger.error(f"[{self.node_name}] LLM generation failed: {e}")
            return self._get_template_question(missing_info)
    
    def _get_template_question(self, missing_info: str) -> str:
        missing_lower = missing_info.lower()
        
        if "phương tiện" in missing_lower or "xe" in missing_lower:
            return "Bạn đang hỏi về xe máy, ô tô, hay loại phương tiện khác ạ?"
        
        if "khu vực" in missing_lower or "địa điểm" in missing_lower:
            return "Vi phạm xảy ra ở khu vực nào ạ (nội thành, ngoại thành, đường cao tốc)?"
        
        if "lần" in missing_lower or "tái phạm" in missing_lower:
            return "Đây là vi phạm lần đầu hay đã từng vi phạm trước đó ạ?"
        
        if "thời gian" in missing_lower:
            return "Anh/chị có thể cho biết vi phạm xảy ra khi nào không ạ?"
        
        return (
            f"Em cần thêm thông tin về {missing_info} để tư vấn chính xác. "
            "Anh/chị có thể cung cấp thêm chi tiết được không ạ?"
        )
    
    def validate_user_response(self, response: str) -> bool:
        if not response or len(response.strip()) < 2:
            return False
        
        if len(response) > 500:
            return False
        
        return True
