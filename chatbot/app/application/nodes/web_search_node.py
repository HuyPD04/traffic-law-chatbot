
from typing import Dict, Any, List

from app.domain.state import AgentState
from app.domain.entities import LegalDocument
from app.domain.interfaces.i_search_tool import ISearchTool
from app.application.nodes.base_node import BaseNode
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class WebSearchNode(BaseNode):
    
    TRUSTED_DOMAINS = [
        "thuvienphapluat.vn",
        "luatvietnam.vn",
        "baochinhphu.vn",
        "csgt.vn",
        "cand.com.vn",
        "nhandan.vn"
    ]
    
    def __init__(self, search_tool: ISearchTool):
        super().__init__(node_name="WebSearch")
        self.search_tool = search_tool
    
    def __call__(self, state: AgentState) -> Dict[str, Any]:
        self._log_entry(state)
        
        try:
            self._validate_state(state, required_keys=["rewritten_query"])
            
            query = state["rewritten_query"]
            
            if not query or len(query.strip()) < 2:
                logger.warning(f"[{self.node_name}] Empty query, skipping web search")
                return {"documents": [], "data_source": "none", "web_searched": True}

            if self.search_tool is None:
                logger.warning(f"[{self.node_name}] No search tool configured (TAVILY_API_KEY missing)")
                return {
                    "documents": state.get("documents", []),
                    "data_source": state.get("data_source", "none"),
                    "web_searched": True
                }
            
            enhanced_query = self._enhance_query_for_legal_search(query)
            logger.info(f"[{self.node_name}] Searching web for: '{enhanced_query}'")
            
            existing_documents = state.get("documents", [])
            
            new_web_documents = self._search_web(enhanced_query)
            
            logger.info(
                f"[{self.node_name}] Found {len(new_web_documents)} web documents. "
                f"Appending to {len(existing_documents)} existing documents."
            )
            
            combined_documents = existing_documents + new_web_documents
            data_source = "internet" if not existing_documents else "database+internet"
            
            result = {
                "documents": combined_documents, 
                "data_source": data_source,
                "web_searched": True
            }
            self._log_exit(result)
            return result
            
        except Exception as e:
            self._log_error(e)
            logger.warning(f"[{self.node_name}] Web search failed, returning empty")
            return {
                "documents": state.get("documents", []),
                "data_source": "web_error",
                "web_searched": True
            }

    def _enhance_query_for_legal_search(self, query: str) -> str:
        query_lower = query.lower()
        
        if any(kw in query_lower for kw in ["luật", "quy định", "nghị định", "thông tư"]):
            return query
        
        return f"{query} luật giao thông việt nam"
    
    def _search_web(self, query: str, max_results: int = 3) -> List[LegalDocument]:
        try:
            results = self.search_tool.search(
                query=query,
                max_results=max_results,
                include_domains=self.TRUSTED_DOMAINS
            )
            
            logger.debug(f"[{self.node_name}] Search returned {len(results)} documents")
            return results
            
        except Exception as e:
            logger.error(f"[{self.node_name}] Search API call failed: {e}")
            return []
    
    def _convert_to_documents(
        self, 
        web_results: List[Dict[str, Any]]
    ) -> List[LegalDocument]:
        documents = []
        
        for result in web_results:
            try:
                title = result.get("title", "Untitled")
                content = result.get("content", result.get("snippet", ""))
                url = result.get("url", "")
                
                doc = LegalDocument(
                    content=f"{title}\n\n{content}",
                    source=url,
                    metadata={
                        "source_type": "web",
                        "title": title,
                        "url": url,
                        "search_engine": "tavily"
                    }
                )
                
                documents.append(doc)
                
            except Exception as e:
                logger.warning(f"[{self.node_name}] Failed to convert result: {e}")
                continue
        
        return documents
    
    def _filter_by_domain(
        self, 
        results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        filtered = []
        
        for result in results:
            url = result.get("url", "").lower()
            
            if any(domain in url for domain in self.TRUSTED_DOMAINS):
                filtered.append(result)
            else:
                logger.debug(
                    f"[{self.node_name}] Filtered out untrusted domain: {url}"
                )
        
        return filtered
    
    def _prioritize_official_sources(
        self, 
        documents: List[LegalDocument]
    ) -> List[LegalDocument]:
        priority_map = {
            "baochinhphu.vn": 1,
            "thuvienphapluat.vn": 2,
            "luatvietnam.vn": 2,
            "csgt.vn": 3,
        }
        
        def get_priority(doc: LegalDocument) -> int:
            source = doc.source.lower()
            for domain, priority in priority_map.items():
                if domain in source:
                    return priority
            return 99
        
        return sorted(documents, key=get_priority)
