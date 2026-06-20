
from abc import ABC, abstractmethod
from typing import Dict, Any
from app.domain.state import AgentState
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class BaseNode(ABC):
    
    def __init__(self, node_name: str):
        self.node_name = node_name
    
    @abstractmethod
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        pass
    
    def _log_entry(self, state: AgentState) -> None:
        last_message = state.get("messages", [])[-1] if state.get("messages") else None
        if hasattr(last_message, "content"):
            preview = last_message.content[:50]
        elif isinstance(last_message, dict):
            preview = str(last_message.get("content", ""))[:50]
        else:
            preview = "None"
        logger.info(
            f"[{self.node_name}] 🎯 Starting | Last message: {preview}..."
        )
    
    def _log_exit(self, result: Dict[str, Any]) -> None:
        logger.info(
            f"[{self.node_name}] ✅ Completed | Updates: {list(result.keys())}"
        )
    
    def _log_error(self, error: Exception) -> None:
        logger.error(
            f"[{self.node_name}] ❌ Error: {str(error)}",
            exc_info=True
        )
    
    def _validate_state(self, state: AgentState, required_keys: list[str]) -> None:
        missing_keys = [key for key in required_keys if key not in state]
        if missing_keys:
            raise ValueError(
                f"[{self.node_name}] State thiếu các field: {missing_keys}"
            )
