import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
CHATBOT_DIR = ROOT_DIR / "chatbot"
ENV_FILE = CHATBOT_DIR / ".env"
sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.rag_data_flow import DEFAULT_CHUNK_DIR, make_article_node_id, make_clause_node_id


load_dotenv(ENV_FILE)

Q_CONSTRAINTS = [
    "CREATE CONSTRAINT doc_law_id IF NOT EXISTS FOR (d:Document) REQUIRE d.law_id IS UNIQUE",
    "CREATE CONSTRAINT chapter_uid IF NOT EXISTS FOR (c:Chapter) REQUIRE c.id IS UNIQUE",
    "CREATE CONSTRAINT article_uid IF NOT EXISTS FOR (a:Article) REQUIRE a.id IS UNIQUE",
    "CREATE CONSTRAINT clause_uid IF NOT EXISTS FOR (cl:Clause) REQUIRE cl.id IS UNIQUE",
]

Q_FULLTEXT_INDEX = """
CREATE FULLTEXT INDEX clause_fulltext IF NOT EXISTS
FOR (cl:Clause) ON EACH [cl.content, cl.embed_content]
"""

Q_DELETE_LEGAL_GRAPH = """
MATCH (n)
WHERE n:Document OR n:Chapter OR n:Article OR n:Clause OR n:KGEntity
DETACH DELETE n
"""


def chunk_files(chunk_dir: Path) -> List[Path]:
    return sorted(chunk_dir.glob("*.json"))


def iter_records(chunk_dir: Path) -> Iterable[Dict[str, Any]]:
    for path in chunk_files(chunk_dir):
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data:
            if item.get("law_id") and item.get("article_id") and item.get("content"):
                yield item


def first_embedding_dim(chunk_dir: Path) -> Optional[int]:
    for item in iter_records(chunk_dir):
        embedding = item.get("embedding")
        if embedding:
            return len(embedding)
    return None


def make_clause_id(law_id: str, article_id: str, clause: Optional[str]) -> str:
    if clause:
        return make_clause_node_id(law_id, article_id, str(clause))
    return f"{make_article_node_id(law_id, article_id)}::Body"


def create_schema(driver, embedding_dim: Optional[int]) -> None:
    with driver.session() as session:
        for query in Q_CONSTRAINTS:
            session.run(query).consume()

        session.run(Q_FULLTEXT_INDEX).consume()

        if embedding_dim:
            vector_index = f"""
            CREATE VECTOR INDEX clause_embedding IF NOT EXISTS
            FOR (cl:Clause) ON (cl.embedding)
            OPTIONS {{
                indexConfig: {{
                    `vector.dimensions`: {int(embedding_dim)},
                    `vector.similarity_function`: 'cosine'
                }}
            }}
            """
            try:
                session.run(vector_index).consume()
            except Exception as exc:
                print(f"Không tạo được vector index clause_embedding: {exc}")


def reset_legal_graph(driver) -> None:
    with driver.session() as session:
        session.run(Q_DELETE_LEGAL_GRAPH).consume()


def normalize_record(item: Dict[str, Any]) -> Dict[str, Any]:
    law_id = str(item["law_id"])
    article_id = str(item["article_id"])
    clause = item.get("clause")
    clause_value = str(clause) if clause is not None and str(clause).strip() else None
    chapter_id = item.get("chapter_id")
    chapter_node_id = f"{law_id}::Chap{chapter_id}" if chapter_id else None

    return {
        "law_id": law_id,
        "law_type": str(item.get("type") or ""),
        "law_name": str(item.get("law_name") or ""),
        "chapter_node_id": chapter_node_id,
        "chapter_id": str(chapter_id) if chapter_id else None,
        "chapter_name": item.get("chapter_name"),
        "section": item.get("section"),
        "article_node_id": make_article_node_id(law_id, article_id),
        "article_id": article_id,
        "article": item.get("article"),
        "clause_node_id": make_clause_id(law_id, article_id, clause_value),
        "clause": clause_value,
        "content": str(item["content"]),
        "embed_content": str(item.get("embed_content") or item["content"]),
        "embedding": item.get("embedding"),
    }


def upsert_record(tx, item: Dict[str, Any]) -> None:
    row = normalize_record(item)

    tx.run(
        """
        MERGE (d:Document {law_id: $law_id})
        SET d.law_name = $law_name,
            d.type = $law_type,
            d.updated_at = datetime()
        """,
        row,
    ).consume()

    if row["chapter_node_id"]:
        tx.run(
            """
            MATCH (d:Document {law_id: $law_id})
            MERGE (c:Chapter {id: $chapter_node_id})
            SET c.law_id = $law_id,
                c.chapter_id = $chapter_id,
                c.chapter_name = $chapter_name,
                c.updated_at = datetime()
            MERGE (d)-[:HAS_CHAPTER]->(c)
            """,
            row,
        ).consume()

    tx.run(
        """
        MERGE (a:Article {id: $article_node_id})
        SET a.law_id = $law_id,
            a.article_id = $article_id,
            a.article = $article,
            a.law_name = $law_name,
            a.section = $section,
            a.updated_at = datetime()
        """,
        row,
    ).consume()

    if row["chapter_node_id"]:
        tx.run(
            """
            MATCH (c:Chapter {id: $chapter_node_id})
            MATCH (a:Article {id: $article_node_id})
            MERGE (c)-[:HAS_ARTICLE]->(a)
            """,
            row,
        ).consume()
    else:
        tx.run(
            """
            MATCH (d:Document {law_id: $law_id})
            MATCH (a:Article {id: $article_node_id})
            MERGE (d)-[:HAS_ARTICLE]->(a)
            """,
            row,
        ).consume()

    tx.run(
        """
        MATCH (a:Article {id: $article_node_id})
        MERGE (cl:Clause {id: $clause_node_id})
        SET cl.law_id = $law_id,
            cl.article_id = $article_id,
            cl.clause = $clause,
            cl.content = $content,
            cl.embed_content = $embed_content,
            cl.law_name = $law_name,
            cl.section = $section,
            cl.embedding = $embedding,
            cl.updated_at = datetime()
        MERGE (a)-[:HAS_CLAUSE]->(cl)
        """,
        row,
    ).consume()


def ingest_chunks(driver, chunk_dir: Path, batch_log_every: int = 500) -> int:
    count = 0
    with driver.session() as session:
        for item in iter_records(chunk_dir):
            session.execute_write(upsert_record, item)
            count += 1
            if count % batch_log_every == 0:
                print(f"  upserted {count} clause/article chunks...")
    return count


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Push legal RAG chunks into Neo4j.")
    parser.add_argument("--chunk-dir", type=Path, default=DEFAULT_CHUNK_DIR)
    parser.add_argument("--uri", default=os.getenv("NEO4J_URI"))
    parser.add_argument("--username", default=os.getenv("NEO4J_USERNAME", "neo4j"))
    parser.add_argument("--password", default=os.getenv("NEO4J_PASSWORD"))
    parser.add_argument("--embedding-dim", type=int, default=None)
    parser.add_argument("--reset", action="store_true", help="Delete existing legal graph before ingesting")
    parser.add_argument("--schema-only", action="store_true", help="Create constraints/indexes and exit")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not all([args.uri, args.username, args.password]):
        raise SystemExit("Thiếu NEO4J_URI, NEO4J_USERNAME hoặc NEO4J_PASSWORD trong chatbot/.env")
    if not args.chunk_dir.exists():
        raise SystemExit(f"Không tìm thấy chunk dir: {args.chunk_dir}")

    embedding_dim = args.embedding_dim or first_embedding_dim(args.chunk_dir)
    try:
        from neo4j import GraphDatabase
    except ImportError as exc:
        raise SystemExit("Missing dependency: install neo4j to push chunks into Neo4j") from exc

    driver = GraphDatabase.driver(args.uri, auth=(args.username, args.password))

    try:
        driver.verify_connectivity()
        print(f"Kết nối Neo4j thành công: {args.uri}")

        if args.reset:
            print("Đang xóa legal graph cũ...")
            reset_legal_graph(driver)

        print("Đang tạo schema/index...")
        create_schema(driver, embedding_dim)

        if args.schema_only:
            print("Hoàn tất schema-only.")
            return

        print(f"Đang ingest chunks từ: {args.chunk_dir}")
        count = ingest_chunks(driver, args.chunk_dir)
        print(f"Hoàn tất ingest Neo4j: {count} chunk(s).")
    finally:
        driver.close()


if __name__ == "__main__":
    main()
