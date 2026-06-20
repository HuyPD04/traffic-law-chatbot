
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

class IChatHistory(ABC):

    @abstractmethod
    def get_history(self, session_id: str) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def add_message(self, session_id: str, message: Dict[str, Any]) -> None:
        pass

    @abstractmethod
    def clear_history(self, session_id: str) -> None:
        pass
        
    @abstractmethod
    def get_checkpoint(self, thread_id: str) -> Optional[Dict[str, Any]]:
        pass
