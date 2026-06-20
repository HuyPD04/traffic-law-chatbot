
from typing import List, Optional, Dict, Any

Q_ENTITY_GRAPH_SEARCH = """
CALL db.index.fulltext.queryNodes('kg_entity_fulltext', $query, {limit: $limit})
YIELD node, score
OPTIONAL MATCH (cl:Clause)-[:HAS_ENTITY]->(node)
OPTIONAL MATCH (node)-[r]->(related:KGEntity)
RETURN
    node.name AS entity,
    node.type AS entity_type,
    score,
    collect(DISTINCT cl.id)[0..5] AS clause_ids,
    collect(DISTINCT {type: type(r), target: related.name, target_type: related.type})[0..10] AS relationships
ORDER BY score DESC
LIMIT $limit
"""

Q_AUTHORITY_PENALTY_SEARCH = """
MATCH (a:KGEntity {type: 'AUTHORITY'})-[:CÓ_QUYỀN_PHẠT_ĐẾN]->(p:KGEntity {type: 'PENALTY_AMOUNT'})
WHERE toLower(a.name) CONTAINS toLower($keyword)
   OR toLower(p.name) CONTAINS toLower($keyword)
RETURN a.name AS authority, p.name AS penalty, p.amount_vnd AS amount_vnd
ORDER BY amount_vnd DESC
LIMIT $limit
"""

Q_VIOLATION_PENALTY_SEARCH = """
MATCH (v:KGEntity {type: 'VIOLATION'})-[:BỊ_PHẠT]->(p:KGEntity {type: 'PENALTY_AMOUNT'})
WHERE toLower(v.name) CONTAINS toLower($keyword)
   OR toLower(p.name) CONTAINS toLower($keyword)
RETURN v.name AS violation, p.name AS penalty, p.amount_vnd AS amount_vnd
ORDER BY amount_vnd DESC
LIMIT $limit
"""

Q_KG_STATS = """
MATCH (e:KGEntity)
RETURN e.type AS type, count(e) AS count
ORDER BY count DESC
"""

class KGEntitySearch:

    def __init__(self, driver):
        self.driver = driver

    def entity_graph_search(self, query: str, limit: int = 5) -> List[Dict]:
        try:
            with self.driver.session() as session:
                records = list(session.run(Q_ENTITY_GRAPH_SEARCH, {
                    "query": query,
                    "limit": limit,
                }))
            return [dict(r) for r in records]
        except Exception:
            return []

    def authority_penalty_search(self, keyword: str, limit: int = 5) -> List[Dict]:
        try:
            with self.driver.session() as session:
                records = list(session.run(Q_AUTHORITY_PENALTY_SEARCH, {
                    "keyword": keyword,
                    "limit": limit,
                }))
            return [dict(r) for r in records]
        except Exception:
            return []

    def violation_penalty_search(self, keyword: str, limit: int = 5) -> List[Dict]:
        try:
            with self.driver.session() as session:
                records = list(session.run(Q_VIOLATION_PENALTY_SEARCH, {
                    "keyword": keyword,
                    "limit": limit,
                }))
            return [dict(r) for r in records]
        except Exception:
            return []

    def get_kg_stats(self) -> List[Dict]:
        try:
            with self.driver.session() as session:
                records = list(session.run(Q_KG_STATS))
            return [dict(r) for r in records]
        except Exception:
            return []
