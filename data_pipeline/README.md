# Data Pipeline

Thư mục này chỉ phục vụ xử lý dữ liệu luật và build dữ liệu cho RAG.

## Cấu Trúc

- `data/source_docs/`: file Word gốc (`.doc`, `.docx`)
- `data/raw/`: PDF đầu vào
- `data/markdown/`: Markdown sau khi convert và bản đã sửa (`*_fix.md`)
- `data/chunks/`: chunk JSON đã có embedding
- `chunking/`: parser Markdown luật thành chunk có metadata pháp lý
- `convert_to_md/`: tiện ích convert Word/PDF sang PDF/Markdown
- `kg/`: trích xuất semantic Knowledge Graph từ `Clause` trong Neo4j

## Flow Build RAG Data

Chạy từ root repo:

```bash
python data_pipeline/rag_data_flow.py convert
python data_pipeline/rag_data_flow.py chunk
python data_pipeline/rag_data_flow.py embed
python data_pipeline/rag_data_flow.py chroma
```

Hoặc chạy toàn bộ:

```bash
python data_pipeline/rag_data_flow.py all
```

Kết quả ChromaDB mặc định được ghi vào `chatbot/data/chroma_db` theo `CHROMA_PERSIST_DIR` trong `chatbot/.env`, để FastAPI runtime đọc trực tiếp.

## Neo4j

Bật Neo4j trong `chatbot/.env`:

```env
ENABLE_NEO4J=true
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_password
```

Ingest legal hierarchy và embedding:

```bash
python data_pipeline/push_to_neo4j.py --reset
```

Chỉ tạo constraint/index:

```bash
python data_pipeline/push_to_neo4j.py --schema-only
```

## Knowledge Graph Extraction

Sau khi đã có `Clause` trong Neo4j:

```bash
python data_pipeline/kg/extract_entities.py --limit 5 --dry-run
python data_pipeline/kg/extract_entities.py
```

Xóa riêng lớp KG semantic:

```bash
python data_pipeline/kg/cleanup_kg.py
```
