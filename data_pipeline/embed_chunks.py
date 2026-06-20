import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.rag_data_flow import DEFAULT_CHUNK_DIR, DEFAULT_EMBEDDING_MODEL, embed_chunk_files


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Add sentence-transformer embeddings to chunk JSON files.")
    parser.add_argument("--chunk-dir", type=Path, default=DEFAULT_CHUNK_DIR)
    parser.add_argument("--embedding-model", default=DEFAULT_EMBEDDING_MODEL)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    embed_chunk_files(
        args.chunk_dir,
        args.embedding_model,
        batch_size=args.batch_size,
        force=args.force,
        mirror_chunk_dir=None,
    )


if __name__ == "__main__":
    main()
