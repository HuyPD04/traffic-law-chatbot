import sys
from pathlib import Path

import pytest

CHATBOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CHATBOT_DIR))

from app.domain.schemas import ChatRequest, ChatResponse
from app.domain.state import create_initial_state


def test_root_contract():
    pytest.importorskip("fastapi")
    from main import root

    payload = root()

    assert payload["name"] == "Traffic Law Chatbot API"
    assert payload["docs"] == "/docs"
    assert payload["chat"] == "/api/v1/chat"


def test_health_contract():
    pytest.importorskip("fastapi")
    from main import health

    payload = health()

    assert payload["status"] == "ok"
    assert "llm_enabled" in payload
    assert "neo4j_enabled" in payload
    assert "mongo_checkpoint_enabled" in payload


def test_chat_request_defaults():
    request = ChatRequest(message="Vượt đèn đỏ bị phạt bao nhiêu?")

    assert request.session_id is None
    assert request.history == []
    assert request.resume is False


def test_chat_response_sources_default():
    response = ChatResponse(session_id="api_test", status="answered", answer="OK")

    assert response.sources == []


def test_initial_state_defaults():
    state = create_initial_state(session_id="api_test")

    assert state["session_id"] == "api_test"
    assert state["messages"] == []
    assert state["documents"] == []
    assert state["data_source"] == "unknown"
