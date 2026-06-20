import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from data_pipeline import rag_data_flow


def test_pipeline_uses_data_pipeline_data_dir():
    assert rag_data_flow.DEFAULT_RAW_DIR.parts[-3:] == ("data_pipeline", "data", "raw")
    assert rag_data_flow.DEFAULT_MARKDOWN_DIR.parts[-3:] == ("data_pipeline", "data", "markdown")
    assert rag_data_flow.DEFAULT_CHUNK_DIR.parts[-3:] == ("data_pipeline", "data", "chunks")


def test_chroma_default_stays_in_chatbot_runtime_data():
    chroma_dir = rag_data_flow.DEFAULT_CHROMA_DIR

    assert isinstance(chroma_dir, Path)
    assert "chatbot" in chroma_dir.parts
    assert chroma_dir.parts[-2:] == ("data", "chroma_db")
