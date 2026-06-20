import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.rag_data_flow import (
    DEFAULT_CHROMA_DIR,
    DEFAULT_CHUNK_DIR,
    DEFAULT_COLLECTION,
    upsert_chroma,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Upsert embedded legal chunks into ChromaDB.")
    parser.add_argument("--chunk-dir", type=Path, default=DEFAULT_CHUNK_DIR)
    parser.add_argument("--chroma-dir", type=Path, default=DEFAULT_CHROMA_DIR)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    return parser.parse_args()


def main():
    args = parse_args()
    upsert_chroma(args.chunk_dir, args.chroma_dir, args.collection)


if __name__ == "__main__":
    main()
