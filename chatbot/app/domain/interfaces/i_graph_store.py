
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any

from app.domain.entities import LegalDocument, Violation

class IGraphStore(ABC):
    
    @abstractmethod
    def get_penalty_info(
        self,
        violation_desc: str,
        vehicle_type: Optional[str] = None,
        limit: int = 5
    ) -> List[LegalDocument]:
        pass
    
    @abstractmethod
    def get_violation_details(
        self,
        violation_code: str
    ) -> Optional[Violation]:
        pass
    
    @abstractmethod
    def query_related_violations(
        self,
        violation_code: str,
        relationship_type: str = "SIMILAR_TO",
        max_depth: int = 2
    ) -> List[Violation]:
        pass
    
    @abstractmethod
    def run_cypher_query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        pass
    
    @abstractmethod
    def get_law_structure(
        self,
        law_name: str
    ) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def find_shortest_path(
        self,
        start_entity: str,
        end_entity: str,
        max_depth: int = 5
    ) -> List[Dict[str, Any]]:
        pass
    
    @abstractmethod
    def add_violation(
        self,
        violation: Violation,
        vehicle_types: List[str],
        article_id: str
    ) -> None:
        pass
    
    @abstractmethod
    def update_penalty(
        self,
        violation_code: str,
        penalty_min: int,
        penalty_max: int
    ) -> None:
        pass
    
    @abstractmethod
    def search_by_keywords(
        self,
        keywords: List[str],
        match_all: bool = False
    ) -> List[LegalDocument]:
        pass
    
    @abstractmethod
    def get_statistics(self) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def health_check(self) -> bool:
        pass
