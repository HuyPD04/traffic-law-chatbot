
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any

from app.domain.entities import LegalDocument

class ISearchTool(ABC):
    
    @abstractmethod
    def search(
        self,
        query: str,
        max_results: int = 5,
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None,
        search_depth: str = "basic"
    ) -> List[LegalDocument]:
        pass
    
    @abstractmethod
    def search_with_metadata(
        self,
        query: str,
        max_results: int = 5,
        **kwargs
    ) -> List[Dict[str, Any]]:
        pass
    
    @abstractmethod
    def get_page_content(
        self,
        url: str
    ) -> str:
        pass
    
    @abstractmethod
    def health_check(self) -> bool:
        pass
    
    @abstractmethod
    def get_usage_stats(self) -> Dict[str, Any]:
        pass
