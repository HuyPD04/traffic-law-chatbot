
import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

from ontology import NEO4J_ENTITY_LABEL

Q_DELETE_KG_ENTITIES = """
MATCH (e:KGEntity)
WITH collect(e) AS nodes, count(e) AS deleted_count
FOREACH (n IN nodes | DETACH DELETE n)
RETURN deleted_count
"""

BASE_DIR = Path(__file__).parent
ROOT_DIR = BASE_DIR.parents[1]
ENV_FILE = ROOT_DIR / "chatbot" / ".env"
load_dotenv(ENV_FILE)

NEO4J_URI      = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")

def main():
    if not all([NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD]):
        print("❌ Thiếu biến môi trường NEO4J_*.")
        return

    print("⚠️  CẢNH BÁO: Script này sẽ XÓA TOÀN BỘ Knowledge Graph Entities.")
    print("Các node gốc (Document, Chapter, Article, Clause) sẽ ĐƯỢC GIỮ NGUYÊN.")
    confirm = input("Bạn có chắc chắn muốn tiếp tục? (y/n): ")
    if confirm.lower() != 'y':
        print("Đã hủy.")
        return

    print(f"\n🔌 Kết nối Neo4j: {NEO4J_URI}")
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))
        driver.verify_connectivity()
    except Exception as e:
        print(f"❌ Không thể kết nối Neo4j: {e}")
        return

    print("🗑️  Đang xóa dữ liệu...")
    try:
        with driver.session() as session:
            record = session.run(Q_DELETE_KG_ENTITIES).single()
            deleted_count = record["deleted_count"] if record else 0
            
            print(f"✅ Đã xóa thành công {deleted_count} {NEO4J_ENTITY_LABEL} nodes (và các relationships liên quan).")
            print("Graph đã trở về trạng thái ban đầu của push_to_neo4j.py.")
    except Exception as e:
        print(f"❌ Lỗi khi xóa: {e}")
    finally:
        driver.close()

if __name__ == "__main__":
    main()
