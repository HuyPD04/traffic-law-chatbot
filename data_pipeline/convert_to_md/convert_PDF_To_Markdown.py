import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.rag_data_flow import (
    DEFAULT_MARKDOWN_DIR,
    DEFAULT_RAW_DIR,
    convert_pdfs_to_markdown,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert legal PDFs to Markdown.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--markdown-dir", type=Path, default=DEFAULT_MARKDOWN_DIR)
    return parser.parse_args()


def main():
    args = parse_args()
    convert_pdfs_to_markdown(args.raw_dir, args.markdown_dir)


if __name__ == "__main__":
    main()
