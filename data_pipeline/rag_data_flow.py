import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
CHATBOT_DIR = ROOT_DIR / "chatbot"
ENV_FILE = CHATBOT_DIR / ".env"

load_dotenv(ENV_FILE)

DATA_DIR = ROOT_DIR / "data_pipeline" / "data"
DEFAULT_SOURCE_DOC_DIR = DATA_DIR / "source_docs"
DEFAULT_RAW_DIR = DATA_DIR / "raw"
DEFAULT_MARKDOWN_DIR = DATA_DIR / "markdown"
DEFAULT_CHUNK_DIR = DATA_DIR / "chunks"
DEFAULT_COLLECTION = os.getenv("CHROMA_COLLECTION_NAME", "traffic_law")
DEFAULT_EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")


def resolve_chroma_dir() -> Path:
    configured = Path(os.getenv("CHROMA_PERSIST_DIR", "./data/chroma_db"))
    if configured.is_absolute():
        return configured
    return CHATBOT_DIR / configured


DEFAULT_CHROMA_DIR = resolve_chroma_dir()


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def grouped_pdf_files(pdf_paths: Sequence[Path]) -> Dict[str, List[Path]]:
    groups: Dict[str, List[Path]] = {}
    split_pattern = re.compile(r"(.+)_(\d+)$")

    for path in pdf_paths:
        match = split_pattern.match(path.stem)
        group_name = match.group(1) if match else path.stem
        groups.setdefault(group_name, []).append(path)

    for files in groups.values():
        files.sort(key=lambda item: item.name)
    return dict(sorted(groups.items()))


def clean_markdown(text: str) -> str:
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if re.fullmatch(r"\d+", stripped):
            continue
        if stripped.lower().startswith(("độc lập - tự do - hạnh phúc", "cộng hòa xã hội chủ nghĩa")):
            continue
        lines.append(line.rstrip())
    return "\n".join(lines).strip() + "\n"


def convert_pdfs_to_markdown(raw_dir: Path, markdown_dir: Path) -> List[Path]:
    try:
        import pymupdf4llm
    except ImportError as exc:
        raise RuntimeError("Missing dependency: install pymupdf4llm to convert PDFs") from exc

    ensure_dir(markdown_dir)
    pdf_files = sorted(raw_dir.glob("*.pdf"))
    if not pdf_files:
        print(f"Không tìm thấy PDF trong {raw_dir}")
        return []

    outputs: List[Path] = []
    for group_name, files in grouped_pdf_files(pdf_files).items():
        print(f"[convert] {group_name}: {len(files)} PDF file(s)")
        merged = []
        for pdf_path in files:
            print(f"  - {pdf_path.name}")
            merged.append(pymupdf4llm.to_markdown(str(pdf_path)))

        output_path = markdown_dir / f"{group_name}.md"
        output_path.write_text(clean_markdown("\n\n".join(merged)), encoding="utf-8")
        outputs.append(output_path)
        print(f"  -> {output_path}")

    return outputs


def markdown_inputs(markdown_dir: Path) -> List[Path]:
    fixed = sorted(markdown_dir.glob("*_fix.md"))
    return fixed if fixed else sorted(markdown_dir.glob("*.md"))


def chunk_markdown_files(markdown_dir: Path, chunk_dir: Path, mirror_chunk_dir: Path | None = None) -> List[Path]:
    sys.path.insert(0, str(ROOT_DIR))
    from data_pipeline.chunking.chunking import chunk_law_markdown

    ensure_dir(chunk_dir)
    if mirror_chunk_dir:
        ensure_dir(mirror_chunk_dir)

    md_files = markdown_inputs(markdown_dir)
    if not md_files:
        print(f"Không tìm thấy Markdown trong {markdown_dir}")
        return []

    outputs: List[Path] = []
    for md_path in md_files:
        print(f"[chunk] {md_path.name}")
        chunks = chunk_law_markdown(md_path)
        if not chunks:
            print("  ⚠️ không tạo được chunk")
            continue

        output_path = chunk_dir / f"{md_path.stem}.json"
        output_path.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
        outputs.append(output_path)
        print(f"  -> {output_path} ({len(chunks)} chunks)")

        if mirror_chunk_dir:
            shutil.copy2(output_path, mirror_chunk_dir / output_path.name)

    return outputs


def chunk_files(chunk_dir: Path) -> List[Path]:
    return sorted(chunk_dir.glob("*.json"))


def embed_chunk_files(
    chunk_dir: Path,
    embedding_model: str,
    batch_size: int = 64,
    force: bool = False,
    mirror_chunk_dir: Path | None = None,
) -> List[Path]:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError("Missing dependency: install sentence-transformers to embed chunks") from exc

    files = chunk_files(chunk_dir)
    if not files:
        print(f"Không tìm thấy chunk JSON trong {chunk_dir}")
        return []

    model = SentenceTransformer(embedding_model)
    updated: List[Path] = []

    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        targets = [
            index for index, item in enumerate(data)
            if force or not item.get("embedding")
        ]

        if not targets:
            print(f"[embed] {path.name}: đã có embedding")
            if mirror_chunk_dir:
                ensure_dir(mirror_chunk_dir)
                shutil.copy2(path, mirror_chunk_dir / path.name)
            continue

        print(f"[embed] {path.name}: {len(targets)} chunk(s)")
        texts = [
            data[index].get("embed_content") or data[index].get("content") or ""
            for index in targets
        ]

        for start in range(0, len(texts), batch_size):
            end = start + batch_size
            batch_embeddings = model.encode(
                texts[start:end],
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            for offset, embedding in enumerate(batch_embeddings):
                data[targets[start + offset]]["embedding"] = embedding.tolist()

        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        updated.append(path)

        if mirror_chunk_dir:
            ensure_dir(mirror_chunk_dir)
            shutil.copy2(path, mirror_chunk_dir / path.name)

    return updated


def make_article_node_id(law_id: str, article_id: str) -> str:
    return f"{law_id}::Art{article_id}"


def make_clause_node_id(law_id: str, article_id: str, clause: str) -> str:
    return f"{law_id}::Art{article_id}::Cl{clause}"


def iter_embedded_records(chunk_dir: Path) -> Iterable[Dict]:
    for file_path in chunk_files(chunk_dir):
        data = json.loads(file_path.read_text(encoding="utf-8"))
        for item in data:
            if item.get("embedding") and item.get("content") and item.get("law_id") and item.get("article_id"):
                yield item


def upsert_chroma(chunk_dir: Path, chroma_dir: Path, collection_name: str, batch_size: int = 1000) -> int:
    try:
        import chromadb
    except ImportError as exc:
        raise RuntimeError("Missing dependency: install chromadb to build the vector store") from exc

    ensure_dir(chroma_dir)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_or_create_collection(name=collection_name)

    ids: List[str] = []
    documents: List[str] = []
    embeddings: List[List[float]] = []
    metadatas: List[Dict[str, str]] = []
    seen_ids = set()

    for item in iter_embedded_records(chunk_dir):
        law_id = str(item["law_id"])
        article_id = str(item["article_id"])
        clause = item.get("clause")
        doc_id = (
            make_clause_node_id(law_id, article_id, str(clause))
            if clause
            else make_article_node_id(law_id, article_id)
        )

        base_id = doc_id
        counter = 1
        while doc_id in seen_ids:
            doc_id = f"{base_id}_{counter}"
            counter += 1
        seen_ids.add(doc_id)

        metadata = {
            "id": doc_id,
            "clause_id": doc_id,
            "law_id": law_id,
            "type": str(item.get("type", "")),
            "article_id": article_id,
            "law_name": str(item.get("law_name", "")),
        }
        if clause:
            metadata["clause"] = str(clause)

        ids.append(doc_id)
        documents.append(item["content"])
        embeddings.append(item["embedding"])
        metadatas.append(metadata)

    for start in range(0, len(ids), batch_size):
        end = start + batch_size
        collection.upsert(
            ids=ids[start:end],
            documents=documents[start:end],
            embeddings=embeddings[start:end],
            metadatas=metadatas[start:end],
        )

    print(f"[chroma] upserted={len(ids)} collection_count={collection.count()} path={chroma_dir}")
    return len(ids)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build local RAG data from legal documents.")
    parser.add_argument(
        "stage",
        choices=["convert", "chunk", "embed", "chroma", "all"],
        help="Pipeline stage to run",
    )
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--markdown-dir", type=Path, default=DEFAULT_MARKDOWN_DIR)
    parser.add_argument("--chunk-dir", type=Path, default=DEFAULT_CHUNK_DIR)
    parser.add_argument("--mirror-chunk-dir", type=Path, default=None)
    parser.add_argument("--chroma-dir", type=Path, default=DEFAULT_CHROMA_DIR)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--embedding-model", default=DEFAULT_EMBEDDING_MODEL)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--force-embed", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    mirror = args.mirror_chunk_dir

    print(f"ROOT            : {ROOT_DIR}")
    print(f"raw_dir         : {args.raw_dir}")
    print(f"markdown_dir    : {args.markdown_dir}")
    print(f"chunk_dir       : {args.chunk_dir}")
    print(f"chroma_dir      : {args.chroma_dir}")
    print(f"embedding_model : {args.embedding_model}")
    print()

    if args.stage in {"convert", "all"}:
        convert_pdfs_to_markdown(args.raw_dir, args.markdown_dir)

    if args.stage in {"chunk", "all"}:
        chunk_markdown_files(args.markdown_dir, args.chunk_dir, mirror)

    if args.stage in {"embed", "all"}:
        embed_chunk_files(
            args.chunk_dir,
            args.embedding_model,
            batch_size=args.batch_size,
            force=args.force_embed,
            mirror_chunk_dir=mirror,
        )

    if args.stage in {"chroma", "all"}:
        upsert_chroma(args.chunk_dir, args.chroma_dir, args.collection)


if __name__ == "__main__":
    main()
