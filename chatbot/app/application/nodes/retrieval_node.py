
from typing import Dict, Any, List
import hashlib

from app.domain.state import AgentState
from app.domain.entities import LegalDocument
from app.domain.interfaces.i_graph_store import IGraphStore
from app.domain.interfaces.i_llm_service import ILLMService
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class RetrievalNode(BaseNode):

    def __init__(
        self, 
        graph_store: IGraphStore,
        vector_store: Any,
        smart_llm: ILLMService
    ):
        super().__init__(node_name="Retrieval")
        self.graph_store = graph_store
        self.vector_store = vector_store
        self.llm = smart_llm
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["rewritten_query"])
            
            query = state["rewritten_query"]
            
            if not query or len(query.strip()) < 2:
                logger.warning(f"[{self.node_name}] Empty query, returning empty results")
                return {
                    "documents": [],
                    "data_source": "none"
                }
            
            expanded_query = self.llm.generate(
                system_message=self.EXPAND_PROMPT,
                prompt=query
            )
            
            logger.info(f"[{self.node_name}] Original query: '{query}' | Expanded query: '{expanded_query}'")
            
            combined_search_term = f"{query} {expanded_query}"
            graph_docs = self._search_graph(combined_search_term)
            
            logger.info(
                f"[{self.node_name}] Retrieved: "
                f"{len(graph_docs)} from Neo4j graph"
            )
            
            result = {
                "documents": graph_docs,
                "data_source": "database"
            }
            
            self._log_exit(result)
            return result
            
        except Exception as e:
            self._log_error(e)
            logger.warning(f"[{self.node_name}] Retrieval failed, returning empty")
            return {
                "documents": [],
                "data_source": "error"
            }
    
    def _search_graph(self, query: str) -> List[LegalDocument]:
        try:
            combined_docs = []
            
            vector_docs = []
            doc_ids = []
            if getattr(self, "vector_store", None):
                logger.debug(f"[{self.node_name}] Vector search: '{query}'")
                vector_docs = self.vector_store.search(query, k=5)
                logger.debug(f"[{self.node_name}] Vector store found {len(vector_docs)} docs")
                
                for doc in vector_docs:
                    doc_id = doc.metadata.get("id") or doc.metadata.get("clause_id")
                    if doc_id and doc_id not in doc_ids:
                        doc_ids.append(doc_id)
                
                combined_docs.extend(vector_docs)
            
            if self.graph_store and doc_ids:
                logger.debug(f"[{self.node_name}] Entity Graph traversal for {len(doc_ids)} IDs")
                entity_docs = self.graph_store.get_entity_subgraph_by_ids(doc_ids)
                logger.debug(f"[{self.node_name}] Entity Graph found {len(entity_docs)} subgraphs")
                combined_docs.extend(entity_docs)
                
            if self.graph_store:
                logger.debug(f"[{self.node_name}] Fulltext/Phrase search fallback")
                sparse_docs = self.graph_store.get_penalty_info(query)
                combined_docs.extend(sparse_docs)
                
            unique_docs = []
            seen_content = set()
            for doc in combined_docs:
                h = hashlib.md5(doc.content.encode('utf-8')).hexdigest()
                if h not in seen_content:
                    seen_content.add(h)
                    unique_docs.append(doc)
            
            unique_docs.sort(key=lambda x: x.score, reverse=True)
            return unique_docs
            
        except Exception as e:
            logger.warning(
                f"[{self.node_name}] Hybrid search failed: {e}"
            )
            return []
    
    def _extract_entity_hints(self, query: str) -> Dict[str, Any]:
        hints = {}
        
        query_lower = query.lower()
        
        if any(kw in query_lower for kw in ["xe máy", "mô tô", "môtô"]):
            hints["vehicle_type"] = "motorcycle"
        elif any(kw in query_lower for kw in ["ô tô", "xe hơi", "xe con"]):
            hints["vehicle_type"] = "car"
        elif any(kw in query_lower for kw in ["xe tải", "xe tải nặng"]):
            hints["vehicle_type"] = "truck"
        
        if "đèn đỏ" in query_lower:
            hints["violation"] = "red_light"
        elif any(kw in query_lower for kw in ["nồng độ cồn", "rượu bia", "say xỉn"]):
            hints["violation"] = "alcohol"
        elif "tốc độ" in query_lower:
            hints["violation"] = "speeding"
        
        return hints
