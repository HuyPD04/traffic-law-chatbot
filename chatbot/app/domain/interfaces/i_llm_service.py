
from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any, Type, TypeVar
from pydantic import BaseModel

T = TypeVar('T', bound=BaseModel)

class ILLMService(ABC):
    
    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_message: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
        stop_sequences: Optional[List[str]] = None
    ) -> str:
        pass
    
    @abstractmethod
    def generate_structured(
        self,
        prompt: str,
        schema: Type[T],
        system_message: Optional[str] = None,
        temperature: float = 0.1
    ) -> T:
        pass
    
    @abstractmethod
    def generate_with_tools(
        self,
        prompt: str,
        tools: List[Dict[str, Any]],
        system_message: Optional[str] = None,
        temperature: float = 0.1
    ) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def generate_streaming(
        self,
        prompt: str,
        system_message: Optional[str] = None,
        temperature: float = 0.1
    ):
        pass
    
    @abstractmethod
    def count_tokens(
        self,
        text: str
    ) -> int:
        pass
    
    @abstractmethod
    def get_model_info(self) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def validate_api_key(self) -> bool:
        pass
