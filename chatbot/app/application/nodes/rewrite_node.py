
from typing import Dict, Any, List
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage

from app.domain.state import AgentState
from app.domain.interfaces.i_llm_service import ILLMService
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class RewriteNode(BaseNode):

    def __init__(self, smart_llm: ILLMService):
        super().__init__(node_name="Rewrite")
        self.llm = smart_llm
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["messages"])
            
            messages = state["messages"]
            if not messages:
                logger.warning(f"[{self.node_name}] No messages to rewrite")
                return {"rewritten_query": ""}
            
            current_query = self._extract_current_query(messages)
            
            if len(messages) <= 1:
                logger.info(f"[{self.node_name}] First message, no rewrite needed")
                result = {"rewritten_query": current_query}
                self._log_exit(result)
                return result
            
            chat_history = self._format_chat_history(messages)
            
            rewritten = self._rewrite_query(current_query, chat_history)
            
            logger.info(
                f"[{self.node_name}] Original: '{current_query}' | "
                f"Rewritten: '{rewritten}'"
            )
            
            result = {"rewritten_query": rewritten}
            self._log_exit(result)
            return result
            
        except Exception as e:
            self._log_error(e)
            fallback_query = self._extract_current_query(state.get("messages", []))
            logger.warning(f"[{self.node_name}] Using original query as fallback")
            return {"rewritten_query": fallback_query}
    
    def _extract_current_query(self, messages: List[BaseMessage]) -> str:
        if not messages:
            return ""
        
        for msg in reversed(messages):
            if isinstance(msg, HumanMessage):
                return msg.content.strip()
        return messages[-1].content.strip()
    
    def _format_chat_history(
        self, 
        messages: List[BaseMessage], 
        max_pairs: int = 3
    ) -> str:
        history_messages = messages[:-1]
        
        recent_messages = history_messages[-(max_pairs * 2):]
        
        formatted_lines = []
        for msg in recent_messages:
            if isinstance(msg, HumanMessage):
                formatted_lines.append(f"User: {msg.content}")
            elif isinstance(msg, AIMessage):
                content = msg.content[:150] + "..." if len(msg.content) > 150 else msg.content
                formatted_lines.append(f"Assistant: {content}")
        
        return "\n".join(formatted_lines) if formatted_lines else "Không có lịch sử"
    
    def _rewrite_query(self, current_query: str, chat_history: str) -> str:
        prompt = self.REWRITE_PROMPT.format(
            current_query=current_query,
            chat_history=chat_history
        )
        
        try:
            rewritten = self.llm.generate_text(prompt)
            
            rewritten = rewritten.strip()
            
            if rewritten.startswith('"') and rewritten.endswith('"'):
                rewritten = rewritten[1:-1]
            if rewritten.startswith("'") and rewritten.endswith("'"):
                rewritten = rewritten[1:-1]
            
            if len(rewritten) < 5:
                logger.warning(f"[{self.node_name}] Rewritten too short, using original")
                return current_query
            
            return rewritten
            
        except Exception as e:
            logger.error(f"[{self.node_name}] LLM call failed: {e}")
            return current_query
