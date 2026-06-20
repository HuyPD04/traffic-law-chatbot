
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any

from app.domain.entities import LegalDocument

class IVectorStore(ABC):
    
    @abstractmethod
    def search(
        self,
        query: str,
        k: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[LegalDocument]:
        pass
    
    @abstractmethod
    def add_documents(
        self,
        documents: List[LegalDocument],
        ids: Optional[List[str]] = None
    ) -> None:
        pass
    
    @abstractmethod
    def delete_documents(
        self,
        ids: List[str]
    ) -> None:
        pass
    
    @abstractmethod
    def get_collection_stats(self) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def similarity_search_with_score(
        self,
        query: str,
        k: int = 5,
        score_threshold: float = 0.0
    ) -> List[tuple[LegalDocument, float]]:
        pass
    
    @abstractmethod
    def max_marginal_relevance_search(
        self,
        query: str,
        k: int = 5,
        fetch_k: int = 20,
        lambda_mult: float = 0.5
    ) -> List[LegalDocument]:
        pass
    
    @abstractmethod
    def health_check(self) -> bool:
        pass
