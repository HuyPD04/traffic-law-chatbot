# Traffic Law Chatbot

AI assistant for Vietnamese traffic-law question answering, built around an Agentic RAG workflow. The system combines a FastAPI chatbot runtime, an offline legal-data pipeline, and a benchmark suite for retrieval/generation evaluation.

## Overview

The project answers questions about Vietnamese traffic regulations, penalties, procedures, and related legal documents. It is designed to keep runtime code, data processing, and evaluation separate:

- `chatbot/`: FastAPI API and LangGraph agent runtime.
- `data_pipeline/`: legal document conversion, chunking, embedding, ChromaDB ingestion, Neo4j ingestion, and Knowledge Graph extraction.
- `benchmark/`: retrieval and answer-quality evaluation.

## Key Features

- Agentic RAG workflow with LangGraph nodes for guardrails, query rewrite, routing, hybrid retrieval, grading, web fallback, clarification, and answer generation.
- Hybrid retrieval over ChromaDB vector search and Neo4j graph/full-text search.
- Optional Tavily web-search fallback when local legal data is insufficient.
- MongoDB checkpointing for conversation state, with in-memory fallback if MongoDB is unavailable.
- Data pipeline for converting legal PDFs/Word files into Markdown, chunks, embeddings, ChromaDB records, Neo4j legal hierarchy, and semantic KG entities.
- Benchmark suite for Hit Rate@3, ROUGE-L, and BERTScore.
- Dockerized FastAPI API using cloud MongoDB/Neo4j credentials from `chatbot/.env`.

## Architecture

```text
User
  -> FastAPI API
  -> LangGraph workflow
     -> Guardrails
     -> Rewrite query
     -> Route intent
     -> Hybrid retrieval: ChromaDB + Neo4j
     -> Grade retrieved context
     -> Tavily web fallback or ask clarification if needed
     -> Groq LLM answer generation
  -> Response with sources
```

Offline data flow:

```text
Word/PDF legal documents
  -> Markdown
  -> Legal chunks
  -> Embeddings
  -> ChromaDB
  -> Neo4j legal hierarchy
  -> Neo4j semantic Knowledge Graph
```

## Tech Stack

- API: FastAPI, Uvicorn
- Agent workflow: LangGraph, LangChain
- LLM: Groq
- Vector store: ChromaDB with HuggingFace/SentenceTransformers embeddings
- Graph store: Neo4j
- State/checkpointing: MongoDB
- Web fallback: Tavily
- Data processing: PyMuPDF4LLM, custom legal Markdown chunker
- Evaluation: custom benchmark scripts, ROUGE-L, BERTScore-style embedding similarity
- Deployment: Docker, Docker Compose

## Project Structure

```text
.
├── chatbot/
│   ├── app/
│   │   ├── api/                  # FastAPI routes
│   │   ├── application/          # LangGraph nodes and workflow
│   │   ├── domain/               # entities, state, schemas, interfaces
│   │   └── infrastructure/       # Groq, Tavily, Chroma, Neo4j, Mongo adapters
│   ├── data/chroma_db/           # local ChromaDB runtime data
│   ├── Dockerfile
│   ├── .env.example
│   └── main.py
├── data_pipeline/
│   ├── data/
│   │   ├── source_docs/          # original .doc/.docx files
│   │   ├── raw/                  # PDF files
│   │   ├── markdown/             # converted/fixed Markdown
│   │   └── chunks/               # embedded chunk JSON files
│   ├── chunking/
│   ├── convert_to_md/
│   ├── kg/                       # semantic KG extraction scripts
│   ├── rag_data_flow.py
│   ├── push_to_chroma.py
│   └── push_to_neo4j.py
├── benchmark/
│   └── benchmark/
│       ├── benchmark_data/
│       ├── benchmark_data_preprocessing/
│       ├── benchmark_data_visualize/
│       └── benchmark_process/
└── docker-compose.yml
```

## Environment

Create a runtime env file:

```bash
cp chatbot/.env.example chatbot/.env
```

Fill in your credentials:

```env
GROQ_API_KEY=your_groq_api_key

TAVILY_API_KEY=your_tavily_api_key
ENABLE_WEB_SEARCH=true

CHROMA_PERSIST_DIR=./data/chroma_db
CHROMA_COLLECTION_NAME=traffic_law

ENABLE_NEO4J=true
NEO4J_URI=neo4j+s://your-neo4j-aura-host.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_neo4j_password

MONGO_URI=mongodb+srv://user:password@your-cluster.mongodb.net/?retryWrites=true&w=majority
MONGO_DB_NAME=traffic_law_db
ENABLE_MONGO_CHECKPOINT=true
```

Docker Compose does not start local MongoDB or Neo4j. The API container reads cloud MongoDB/Neo4j settings from `chatbot/.env`.

## Run With Docker

From the repository root:

```bash
docker compose up --build
```

Then open:

- API root: `http://localhost:8000`
- Swagger docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

## Run Locally

```bash
cd chatbot
python -m pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

## API Usage

Start a chat:

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"Vượt đèn đỏ xe máy bị phạt bao nhiêu?"}'
```

Continue a conversation with the returned `session_id`:

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"api_xxx","message":"Nếu là ô tô thì sao?"}'
```

Reply to a clarification question:

```bash
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"api_xxx","message":"Xe máy, trong nội thành","resume":true}'
```

Clear a stored conversation/checkpoint:

```bash
curl -X DELETE http://localhost:8000/api/v1/chat/api_xxx
```

## Build RAG Data

Run these commands from the repository root.

Convert PDFs to Markdown:

```bash
python data_pipeline/rag_data_flow.py convert
```

Chunk Markdown:

```bash
python data_pipeline/rag_data_flow.py chunk
```

Embed chunks:

```bash
python data_pipeline/rag_data_flow.py embed
```

Build ChromaDB:

```bash
python data_pipeline/rag_data_flow.py chroma
```

Or run the full flow:

```bash
python data_pipeline/rag_data_flow.py all
```

Push legal hierarchy and embeddings to Neo4j:

```bash
python data_pipeline/push_to_neo4j.py --reset
```

Extract semantic KG entities and relationships:

```bash
python data_pipeline/kg/extract_entities.py --limit 5 --dry-run
python data_pipeline/kg/extract_entities.py
```

## Benchmark

Run:

```bash
cd benchmark/benchmark/benchmark_process
python run_all.py
```

Benchmark outputs are written to:

- `benchmark/benchmark/benchmark_process/results/`
- `benchmark/benchmark/benchmark_process/charts/`

Current checked-in benchmark artifacts include:

- Retrieval Hit Rate@3: `85.34%` for tri-hybrid search on 191 questions.
- Dense-search BERTScore average: `94.16%`.

## Testing

```bash
python -m pytest chatbot/tests
```

Current smoke tests validate the API contract, schema defaults, state defaults, and data-pipeline paths. Tests that require missing runtime dependencies are skipped automatically in minimal environments.

## Notes

- `chatbot/.env` is intentionally excluded from Docker image build context and should not be committed.
- `chatbot/data/chroma_db` is mounted into the Docker container at `/app/data/chroma_db`.
- If MongoDB is unreachable, the LangGraph workflow falls back to in-memory checkpointing.
- If Neo4j is disabled or unreachable, the system can still use vector retrieval, depending on available ChromaDB data.
