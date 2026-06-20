
from typing import List, Optional, Dict, Any
from neo4j import GraphDatabase

from app.domain.interfaces import IGraphStore
from app.domain.entities import LegalDocument, Violation, DocumentSource, ViolationType
from app.domain.exceptions import GraphStoreError, DatabaseConnectionError, CypherQueryError
from app.infrastructure.config import get_logger, settings

logger = get_logger(__name__)

Q_VECTOR_SEARCH = """
CALL db.index.vector.queryNodes('clause_embedding', $limit, $embedding)
YIELD node, score
OPTIONAL MATCH (d:Document {law_id: node.law_id})
RETURN
    coalesce(node.content, '') AS content,
    coalesce(node.article_id, '') AS article_id,
    coalesce(node.clause, '') AS clause,
    coalesce(node.law_id, '') AS law_id,
    coalesce(d.law_name, node.law_name, '') AS law_name,
    coalesce(node.embed_content, node.content, '') AS embed_content,
    score
ORDER BY score DESC
LIMIT $limit
"""

Q_SEARCH_BY_LAW_ID = """
MATCH (node)
WHERE (node:Clause OR node:Article)
  AND coalesce(node.law_id, '') CONTAINS $law_num
  AND coalesce(node.content, '') <> ''
OPTIONAL MATCH (d:Document {law_id: node.law_id})
RETURN
    coalesce(node.content, '') AS content,
    coalesce(node.article_id, '') AS article_id,
    coalesce(node.clause, '') AS clause,
    coalesce(node.law_id, '') AS law_id,
    coalesce(d.law_name, node.law_name, '') AS law_name,
    coalesce(node.embed_content, node.content, '') AS embed_content,
    1.0 AS score
ORDER BY coalesce(toInteger(node.article_id), 0), coalesce(node.clause, '')
LIMIT $limit
"""

Q_ENTITY_SUBGRAPH_BY_IDS = """
MATCH (cl:Clause)
WHERE cl.id IN $doc_ids
OPTIONAL MATCH (cl)-[:HAS_ENTITY]->(e1:KGEntity)
OPTIONAL MATCH (e1)-[r]->(e2:KGEntity)
WHERE e2:KGEntity OR e2 IS NULL
RETURN
    cl.id AS clause_id,
    cl.content AS original_content,
    collect({
        e1: e1.name,
        t1: e1.type,
        rel1: 'HAS_ENTITY',
        rel2: type(r),
        e2: e2.name,
        t2: e2.type
    }) AS entity_network
"""

Q_FULLTEXT_SEARCH = """
CALL db.index.fulltext.queryNodes('clause_fulltext', $query, {limit: $limit})
YIELD node, score
OPTIONAL MATCH (d:Document {law_id: node.law_id})
RETURN
    coalesce(node.content, '') AS content,
    coalesce(node.article_id, '') AS article_id,
    coalesce(node.clause, '') AS clause,
    coalesce(node.law_id, '') AS law_id,
    coalesce(d.law_name, node.law_name, '') AS law_name,
    coalesce(node.embed_content, node.content, '') AS embed_content,
    score
ORDER BY score DESC
LIMIT $limit
"""

Q_VIOLATION_DETAILS = """
MATCH (node)
WHERE (node:Clause OR node:Article)
  AND (
    node.id = $code
    OR coalesce(node.article_id, '') = $code
    OR toLower(coalesce(node.content, '')) CONTAINS toLower($code)
  )
OPTIONAL MATCH (d:Document {law_id: node.law_id})
RETURN
    coalesce(node.content, '') AS content,
    coalesce(node.article_id, '') AS article_id,
    coalesce(node.law_id, '') AS law_id,
    coalesce(d.law_name, node.law_name, '') AS law_name
LIMIT 1
"""

Q_RELATED_VIOLATIONS = """
MATCH (node)
WHERE (node:Clause OR node:Article)
  AND toLower(coalesce(node.content, '')) CONTAINS toLower($code)
OPTIONAL MATCH (d:Document {law_id: node.law_id})
RETURN
    coalesce(node.content, '') AS content,
    coalesce(node.article_id, '') AS article_id,
    coalesce(d.law_name, node.law_name, '') AS law_name
LIMIT 10
"""

Q_LAW_STRUCTURE = """
MATCH (d:Document)
WHERE toLower(coalesce(d.law_name, '')) CONTAINS toLower($name)
   OR coalesce(d.law_id, '') CONTAINS $name
OPTIONAL MATCH (d)-[:HAS_CHAPTER]->(c:Chapter)
OPTIONAL MATCH (c)-[:HAS_ARTICLE]->(a1:Article)
OPTIONAL MATCH (d)-[:HAS_ARTICLE]->(a2:Article)
WITH d, collect(DISTINCT c) AS chapters, collect(DISTINCT a1) + collect(DISTINCT a2) AS articles
RETURN
    d.law_id AS law_id,
    d.law_name AS law_name,
    [c IN chapters WHERE c IS NOT NULL | {id: c.chapter_id, name: c.chapter_name}] AS chapters,
    [a IN articles WHERE a IS NOT NULL | {id: a.article_id, title: a.article}] AS articles
LIMIT 1
"""

Q_STATISTICS = """
MATCH (n)
WITH labels(n)[0] AS label, count(n) AS count
RETURN collect({label: label, count: count}) AS node_counts
"""

_EMBED_MODEL_NAME = settings.EMBEDDING_MODEL
_embed_model = None

def _get_embed_model():
    global _embed_model
    if _embed_model is None:
        from sentence_transformers import SentenceTransformer
        logger.info(f"Loading embedding model: {_EMBED_MODEL_NAME}")
        _embed_model = SentenceTransformer(_EMBED_MODEL_NAME)
        logger.info("Embedding model loaded")
    return _embed_model

def _embed_text(text: str) -> List[float]:
    model = _get_embed_model()
    vector = model.encode(text, normalize_embeddings=True)
    return vector.tolist()

class Neo4jRepo(IGraphStore):

    def __init__(
        self,
        uri: str,
        username: str,
        password: str,
        database: Optional[str] = None
    ):
        self.uri = uri
        self.database = database

        try:
            logger.info(f"Connecting to Neo4j: {uri} (db={database})")
            self.driver = GraphDatabase.driver(uri, auth=(username, password))
            with self.driver.session() as session:
                session.run("RETURN 1").single()
            logger.info(f"Neo4j connection established: {uri}")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {type(e).__name__}: {e}")
            raise DatabaseConnectionError(
                f"Failed to connect to Neo4j: {e}",
                database_type="Neo4j",
                connection_string=uri
            ) from e

    def _record_to_legal_document(
        self,
        record: Dict[str, Any],
        search_type: str,
        default_score: float = 0.7
    ) -> LegalDocument:
        score = record.get("score")
        try:
            score_value = float(score) if score is not None else default_score
        except (TypeError, ValueError):
            score_value = default_score
        score_value = max(0.0, min(1.0, score_value))

        return LegalDocument(
            content=record.get("content") or "",
            source=DocumentSource.GRAPH_STORE,
            metadata={
                "search_type": search_type,
                "article_id": record.get("article_id") or "",
                "clause": record.get("clause") or "",
                "law_id": record.get("law_id") or "",
                "score": score,
                "embed_content": record.get("embed_content") or "",
            },
            article_id=record.get("article_id") or "",
            law_name=record.get("law_name") or "",
            score=score_value,
        )

    def _vector_search(self, query: str, limit: int = 5) -> List[LegalDocument]:
        try:
            embedding = _embed_text(query)
            with self.driver.session(database=self.database) as session:
                records = list(session.run(
                    Q_VECTOR_SEARCH,
                    {"embedding": embedding, "limit": limit}
                ))

            docs = [
                self._record_to_legal_document(r.data(), "vector", default_score=0.8)
                for r in records
                if r.get("content")
            ]
            logger.debug(f"Neo4j vector search complete: {len(docs)} docs")
            return docs
        except Exception as e:
            logger.warning(f"Neo4j vector search failed: {e}")
            return []

    def get_penalty_info(
        self,
        violation_desc: str,
        vehicle_type: Optional[str] = None,
        limit: int = 10,
    ) -> List[LegalDocument]:
        logger.debug(f"Searching Neo4j: {violation_desc[:80]}")

        results = []
        search_terms = self._extract_keywords(violation_desc)
        logger.debug(f"Search terms: {search_terms}")

        seen: set = set()

        def add_docs(docs):
            for doc in docs:
                key = doc.content[:100]
                if key not in seen:
                    results.append(doc)
                    seen.add(key)

        try:
            law_num = self._detect_law_number(violation_desc)
            if law_num:
                law_docs = self._search_by_law_id(law_num, limit=10)
                add_docs(law_docs)
                logger.debug(f"Law-specific '{law_num}': {len(law_docs)} docs")

            vector_docs = self._vector_search(search_terms, limit=10)
            add_docs(vector_docs)

            phrase_docs = self._phrase_search(search_terms, limit=10)
            add_docs(phrase_docs)

            keyword_docs = self._fulltext_search(search_terms, limit=10)
            add_docs(keyword_docs)

            results.sort(key=lambda x: getattr(x, "score", 0.0) or 0.0, reverse=True)

            logger.debug(f"Neo4j textual search complete: {len(results)} docs (excluding vector), returning top {limit}")
            return results[:limit]

        except Exception as e:
            logger.error(f"Neo4j search failed: {e}")
            raise GraphStoreError(f"Failed to search: {str(e)}") from e

    def _extract_keywords(self, query: str) -> str:
        import re
        patterns = [
            r'\bcó sao không\??',
            r'\bcó bị phạt không\??',
            r'\bphạt bao nhiêu\??',
            r'\bquy định (gì|điều gì|như thế nào)\??',
            r'\bnhư thế nào\??',
            r'\bcó được không\??',
            r'\blà gì\??',
            r'\bcho tôi biết\b',
            r'\bhãy cho biết\b',
            r'\bcho hỏi\b',
        ]
        cleaned = query
        for p in patterns:
            cleaned = re.sub(p, ' ', cleaned, flags=re.IGNORECASE)
            
        synonyms = {
            r'\b(uống|nhậu|xỉn|say) (rượu|bia)\b': 'nồng độ cồn',
            r'\b(lấn|chèn|đè) vạch\b': 'vạch kẻ đường',
            r'\b(vượt đèn|đèn đỏ|đèn vàng)\b': 'tín hiệu đèn giao thông',
            r'\b(quay đầu|quẹo)\b': 'chuyển hướng',
            r'\b(bắn tốc độ|chạy quá tốc độ|chạy nhanh)\b': 'tốc độ',
            r'\b(ngược chiều)\b': 'đi ngược chiều',
            r'\b(kẹp 3|chở 3)\b': 'chở quá số người',
            r'\b(kẹp nách|vỉa hè)\b': 'trên hè phố',
            r'\b(bỏ chạy|tẩu thoát)\b': 'gây tai nạn giao thông không dừng lại',
            r'\b(bốc đầu|bốc đít|đánh võng|lạng lách)\b': 'lạng lách đánh võng',
            r'\b(không nhường đường)\b': 'không nhường đường', 
            r'\b(xe ưu tiên|cứu thương|cứu hỏa|cảnh sát)\b': 'xe ưu tiên',
        }
        for pattern, replacement in synonyms.items():
            cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)
            
        cleaned = ' '.join(cleaned.split())
        return cleaned.strip() or query

    def _detect_law_number(self, query: str) -> Optional[str]:
        import re
        match = re.search(r'(?:nghị định|nd|nđ|decree)\s*(\d{2,4})', query, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

    def _search_by_law_id(self, law_num: str, limit: int = 5) -> List[LegalDocument]:
        try:
            with self.driver.session(database=self.database) as session:
                records = list(session.run(Q_SEARCH_BY_LAW_ID, {"law_num": law_num, "limit": limit}))

            return [
                self._record_to_legal_document(r.data(), "law_specific", default_score=0.95)
                for r in records
                if r.get("content")
            ]
        except Exception as e:
            logger.warning(f"Law-specific search for '{law_num}' failed: {e}")
            return []

    def get_entity_subgraph_by_ids(self, doc_ids: List[str]) -> List[LegalDocument]:
        if not doc_ids:
            return []
            
        try:
            
            with self.driver.session(database=self.database) as session:
                records = list(session.run(Q_ENTITY_SUBGRAPH_BY_IDS, {"doc_ids": doc_ids}))
                
            docs = []
            for r in records:
                clause_id = r["clause_id"]
                original = r["original_content"]
                network = r["entity_network"]
                
                if not network or not network[0].get("e1"):
                    continue
                
                synthesis = f"[GRAPH KNOWLEDGE cho {clause_id}]\nNội dung gốc: {original}\nPhân tích Mạng Lưới Kiến Thức:\n"
                seen_relations = set()
                
                for rel in network:
                    if not rel.get("e1"):
                        continue
                    
                    rel1_str = f"- Trích xuất {rel['t1']}: '{rel['e1']}' ({rel['rel1']})"
                    if rel1_str not in seen_relations:
                        synthesis += f"{rel1_str}\n"
                        seen_relations.add(rel1_str)
                    
                    if rel.get("e2"):
                        rel2_str = f"  L> {rel['e1']} --[{rel['rel2']}]--> {rel['e2']} ({rel['t2']})"
                        if rel2_str not in seen_relations:
                            synthesis += f"{rel2_str}\n"
                            seen_relations.add(rel2_str)
                            
                docs.append(LegalDocument(
                    content=synthesis,
                    source=DocumentSource.GRAPH_STORE,
                    metadata={"search_type": "entity_graph", "clause_id": clause_id},
                    score=1.0
                ))
                
            logger.debug(f"Entity Graph search found {len(docs)} subgraphs for {len(doc_ids)} IDs")
            return docs
            
        except Exception as e:
            logger.error(f"Failed to extract entity subgraph: {e}")
            return []

    def _phrase_search(self, keywords: str, limit: int = 5) -> List[LegalDocument]:
        try:
            words = keywords.split()
            phrases = []
            for i in range(len(words) - 2):
                phrases.append(f'"{words[i]} {words[i+1]} {words[i+2]}"')
            for i in range(len(words) - 1):
                phrase = f'"{words[i]} {words[i+1]}"'
                if phrase not in phrases:
                    phrases.append(phrase)

            if not phrases: return []
            lucene_query = " OR ".join(phrases)

            with self.driver.session(database=self.database) as session:
                records = list(session.run(Q_FULLTEXT_SEARCH, {"query": lucene_query, "limit": limit}))

            return [
                self._record_to_legal_document(r.data(), "phrase", default_score=0.5)
                for r in records
                if r.get("content")
            ]
        except Exception as e:
            logger.warning(f"Phrase search failed: {e}")
            return []

    def _fulltext_search(self, query: str, limit: int = 5) -> List[LegalDocument]:
        try:
            safe_query = query.replace('"', '\\"').replace("'", "\\'")

            with self.driver.session(database=self.database) as session:
                records = list(session.run(Q_FULLTEXT_SEARCH, {"query": safe_query, "limit": limit}))

            return [
                self._record_to_legal_document(r.data(), "fulltext", default_score=0.5)
                for r in records
                if r.get("content")
            ]
        except Exception as e:
            logger.warning(f"Fulltext search failed: {e}")
            return []

    def get_violation_details(self, violation_code: str) -> Optional[Violation]:
        try:
            with self.driver.session(database=self.database) as session:
                record = session.run(Q_VIOLATION_DETAILS, {"code": violation_code}).single()
            if record:
                content = record["content"] or ""
                return Violation(
                    violation_name=content[:100] or violation_code,
                    violation_type=ViolationType.OTHER,
                    penalty_min=0,
                    penalty_max=0,
                    law_article=record["article_id"] or violation_code,
                    law_name=record["law_name"] or record["law_id"] or "Văn bản pháp luật",
                    description=content
                )
            return None
        except Exception as e:
            logger.error(f"get_violation_details failed: {e}")
            return None

    def query_related_violations(
        self,
        violation_code: str,
        relationship_type: str = "SIMILAR_TO",
        max_depth: int = 2
    ) -> List[Violation]:
        try:
            with self.driver.session(database=self.database) as session:
                records = list(session.run(Q_RELATED_VIOLATIONS, {"code": violation_code}))

            return [
                Violation(
                    violation_name=(r["content"] or "")[:100] or violation_code,
                    violation_type=ViolationType.OTHER,
                    penalty_min=0,
                    penalty_max=0,
                    law_article=r["article_id"] or violation_code,
                    law_name=r["law_name"] or "Văn bản pháp luật",
                    description=r["content"] or ""
                )
                for r in records
            ]
        except Exception as e:
            logger.warning(f"query_related_violations failed: {e}")
            return []

    def run_cypher_query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        try:
            with self.driver.session() as session:
                result = session.run(query, parameters or {})
                return [record.data() for record in result]
        except Exception as e:
            raise CypherQueryError(f"Cypher failed: {str(e)}", cypher=query) from e

    def get_law_structure(self, law_name: str) -> Dict[str, Any]:
        try:
            with self.driver.session(database=self.database) as session:
                record = session.run(Q_LAW_STRUCTURE, {"name": law_name}).single()
            return record.data() if record else {}
        except Exception as e:
            logger.error(f"get_law_structure failed: {e}")
            return {}

    def find_shortest_path(
        self,
        start_entity: str,
        end_entity: str,
        max_depth: int = 5
    ) -> List[Dict[str, Any]]:
        try:
            depth = max(1, min(int(max_depth), 10))
            query = f"""
            MATCH (start:KGEntity), (end:KGEntity)
            WHERE toLower(start.name) CONTAINS toLower($start)
              AND toLower(end.name) CONTAINS toLower($end)
            MATCH p = shortestPath((start)-[*..{depth}]-(end))
            RETURN
                [n IN nodes(p) | coalesce(n.name, n.id)] AS nodes,
                [r IN relationships(p) | type(r)] AS relationships
            LIMIT 5
            """
            return self.run_cypher_query(query, {
                "start": start_entity,
                "end": end_entity
            })
        except Exception as e:
            logger.warning(f"find_shortest_path failed: {e}")
            return []

    def add_violation(self, violation: Violation, vehicle_types: List[str], article_id: str) -> None:
        logger.warning("add_violation not implemented — use ingest_to_neo4j.py instead")

    def update_penalty(self, violation_code: str, penalty_min: int, penalty_max: int) -> None:
        logger.warning("update_penalty not implemented")

    def search_by_keywords(self, keywords: List[str], match_all: bool = False) -> List[LegalDocument]:
        query = " AND ".join(keywords) if match_all else " OR ".join(keywords)
        return self._fulltext_search(query, limit=10)

    def get_statistics(self) -> Dict[str, Any]:
        try:
            with self.driver.session(database=self.database) as session:
                record = session.run(Q_STATISTICS).single()
            return record.data() if record else {}
        except Exception as e:
            logger.error(f"get_statistics failed: {e}")
            return {}

    def health_check(self) -> bool:
        try:
            with self.driver.session(database=self.database) as session:
                session.run("RETURN 1").single()
            return True
        except Exception:
            return False

    def close(self):
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    @classmethod
    def from_settings(cls) -> "Neo4jRepo":
        return cls(
            uri=settings.NEO4J_URI,
            username=settings.NEO4J_USERNAME,
            password=settings.NEO4J_PASSWORD
        )
