
from typing import Dict, Any
from pydantic import BaseModel
from langchain_core.messages import AIMessage

from app.domain.state import AgentState
from app.domain.interfaces.i_llm_service import ILLMService
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class SafetyCheckResult(BaseModel):
    is_safe: bool
    reason: str
    violation_type: str = ""

class GuardrailsNode(BaseNode):

    def __init__(self, fast_llm: ILLMService):
        super().__init__(node_name="Guardrails")
        self.llm = fast_llm
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["messages"])
            
            messages = state["messages"]
            if not messages:
                logger.warning(f"[{self.node_name}] No messages in state")
                return {}
            
            last_message = messages[-1]
            user_input = last_message.content
            
            if len(user_input) > 2000:
                logger.warning(f"[{self.node_name}] Input too long: {len(user_input)} chars")
                return self._create_blocked_response(
                    "Tin nhắn quá dài. Vui lòng rút ngắn câu hỏi của bạn."
                )
            
            safety_result = self._check_safety(user_input)
            
            if not safety_result.is_safe:
                logger.warning(
                    f"[{self.node_name}] Blocked unsafe input | "
                    f"Type: {safety_result.violation_type} | "
                    f"Reason: {safety_result.reason}"
                )
                return self._create_blocked_response(
                    self._get_rejection_message(safety_result.violation_type)
                )
            
            logger.info(f"[{self.node_name}] ✅ Input is safe")
            result = {"is_blocked": False, "ask_human_count": 0}
            self._log_exit(result)
            return result
            
        except Exception as e:
            self._log_error(e)
            logger.warning(f"[{self.node_name}] Safety check failed, allowing request")
            return {"is_blocked": False}
    
    def _check_safety(self, user_input: str) -> SafetyCheckResult:
        prompt = self.SAFETY_CHECK_PROMPT.format(user_input=user_input)
        
        try:
            result = self.llm.generate_structured(
                prompt=prompt,
                schema=SafetyCheckResult
            )
            return result
            
        except Exception as e:
            logger.warning(f"Structured output failed, trying text parsing: {e}")
            
            try:
                response_text = self.llm.generate_text(prompt)
                if '"is_safe": false' in response_text or '"is_safe":false' in response_text:
                    return SafetyCheckResult(
                        is_safe=False,
                        reason="Detected unsafe content",
                        violation_type="unknown"
                    )
                else:
                    return SafetyCheckResult(
                        is_safe=True,
                        reason="Content appears safe"
                    )
            except Exception as inner_e:
                logger.error(f"Fallback parsing failed: {inner_e}")
                return SafetyCheckResult(
                    is_safe=True,
                    reason="Unable to verify, allowing by default"
                )
    
    def _create_blocked_response(self, message: str) -> Dict[str, Any]:
        return {
            "messages": [AIMessage(content=message)],
            "is_blocked": True
        }
    
    def _get_rejection_message(self, violation_type: str) -> str:
        messages = {
            "toxic": "Xin lỗi, tôi không thể xử lý nội dung có tính chất không phù hợp. Vui lòng đặt câu hỏi lịch sự.",
            "injection": "Tôi phát hiện yêu cầu không hợp lệ. Vui lòng đặt câu hỏi bình thường về luật giao thông.",
            "off_topic": "Tôi chỉ có thể tư vấn về luật giao thông Việt Nam và các thủ tục liên quan. Bạn có câu hỏi nào về chủ đề này không?"
        }
        
        return messages.get(
            violation_type,
            "Xin lỗi, tôi không thể xử lý yêu cầu này. Vui lòng thử lại với câu hỏi khác."
        )
