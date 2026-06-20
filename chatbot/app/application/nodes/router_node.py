
from typing import Dict, Any, Literal
from pydantic import BaseModel, Field

from app.domain.state import AgentState
from app.domain.interfaces.i_llm_service import ILLMService
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class IntentClassification(BaseModel):
    intent: Literal["legal", "procedure", "chitchat"] = Field(
        description="Loại intent: legal (tra cứu luật), procedure (thủ tục), chitchat (xã giao)"
    )
    confidence: float = Field(
        ge=0.0, 
        le=1.0, 
        description="Độ tin cậy của phân loại (0-1)"
    )
    reasoning: str = Field(
        description="Giải thích ngắn gọn lý do phân loại"
    )

class RouterNode(BaseNode):

    def __init__(self, smart_llm: ILLMService):
        super().__init__(node_name="Router")
        self.llm = smart_llm
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["rewritten_query"])
            
            query = state["rewritten_query"]
            
            if not query or len(query.strip()) < 2:
                logger.warning(f"[{self.node_name}] Empty query, defaulting to chitchat")
                return {"intent": "chitchat"}
            
            classification = self._classify_intent(query)
            
            logger.info(
                f"[{self.node_name}] Query: '{query[:50]}...' | "
                f"Intent: {classification.intent} | "
                f"Confidence: {classification.confidence:.2f} | "
                f"Reasoning: {classification.reasoning}"
            )
            
            result = {"intent": classification.intent}
            self._log_exit(result)
            return result
            
        except Exception as e:
            self._log_error(e)
            logger.warning(f"[{self.node_name}] Classification failed, defaulting to chitchat")
            return {"intent": "chitchat"}
    
    def _classify_intent(self, query: str) -> IntentClassification:
        prompt = self.ROUTER_PROMPT.format(query=query)
        
        try:
            result = self.llm.generate_structured(
                prompt=prompt,
                schema=IntentClassification
            )
            
            if result.confidence < 0.3:
                logger.warning(
                    f"[{self.node_name}] Low confidence ({result.confidence}), "
                    f"consider as chitchat"
                )
                if result.intent in ["legal", "procedure"]:
                    result.intent = "chitchat"
            
            return result
            
        except Exception as e:
            logger.error(f"[{self.node_name}] Structured output failed: {e}")
            
            try:
                response_text = self.llm.generate_text(prompt)
                return self._parse_intent_from_text(response_text, query)
                
            except Exception as inner_e:
                logger.error(f"[{self.node_name}] Text parsing failed: {inner_e}")
                return IntentClassification(
                    intent="chitchat",
                    confidence=0.5,
                    reasoning="Unable to classify, defaulting to chitchat"
                )
    
    def _parse_intent_from_text(
        self, 
        response: str, 
        query: str
    ) -> IntentClassification:
        response_lower = response.lower()
        
        if '"intent": "legal"' in response or '"intent":"legal"' in response:
            intent = "legal"
        elif '"intent": "procedure"' in response or '"intent":"procedure"' in response:
            intent = "procedure"
        else:
            intent = "chitchat"
        
        query_lower = query.lower()
        legal_keywords = ["phạt", "luật", "điều", "quy định", "vi phạm", "lỗi", "nồng độ"]
        procedure_keywords = ["làm thế nào", "thủ tục", "đăng ký", "giấy tờ", "nộp", "đóng"]
        
        if any(kw in query_lower for kw in legal_keywords):
            intent = "legal"
        elif any(kw in query_lower for kw in procedure_keywords):
            intent = "procedure"
        
        return IntentClassification(
            intent=intent,
            confidence=0.7,
            reasoning=f"Parsed from text response: {response[:100]}"
        )
