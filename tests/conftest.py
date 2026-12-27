"""Shared fixtures: a throwaway database, a fresh playground for each test,
and the real provider SDKs with only their HTTP transport faked."""
import importlib
import json
import os
import tempfile

import pytest

# The app reads these when it is imported, so set them first. Without keys
# every feature runs on the built-in rule-based engines.
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(prefix="sql-assistant-tests-"), "t.db")
for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
    os.environ[key] = ""

from fastapi.testclient import TestClient  # noqa: E402

import ai_service  # noqa: E402
import app as app_module  # noqa: E402
import playground  # noqa: E402
from database import Base, engine, init_db  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    init_db()
    playground.reset_playground()
    with TestClient(app_module.app) as test_client:
        yield test_client


def openai_reply(text):
    return {
        "id": "resp_1", "object": "response", "created_at": 0, "status": "completed", "model": "gpt-4o-mini",
        "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        "output": [{"type": "message", "id": "msg_1", "status": "completed", "role": "assistant",
                    "content": [{"type": "output_text", "text": text, "annotations": []}]}],
        "usage": {"input_tokens": 11, "output_tokens": 7, "total_tokens": 18,
                  "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}},
    }


def claude_reply(text):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-4-6",
            "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 20, "output_tokens": 30}}


def gemini_reply(text):
    parts = [{"text": text}] if text else []
    return {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP" if text else "MAX_TOKENS"}]}


@pytest.fixture()
def ai(monkeypatch):
    """Turn one provider on: ai.use("openai" | "anthropic" | "gemini").

    ai.replies[provider] = (status, json) answers its requests, and
    ai.requests records (provider, body) for each one.
    """
    class AI:
        requests, replies = [], {}

        @staticmethod
        def use(provider):
            monkeypatch.setattr(ai_service, "OPENAI_API_KEY", "sk-test" if provider == "openai" else "")
            monkeypatch.setattr(ai_service, "ANTHROPIC_API_KEY", "sk-ant-test" if provider == "anthropic" else "")
            monkeypatch.setattr(ai_service, "GEMINI_API_KEY", "g-test" if provider == "gemini" else "")
            if provider == "openai":
                from openai import OpenAI
                monkeypatch.setattr(ai_service, "_openai_client", OpenAI(api_key="sk-test", max_retries=0))

    def provider_for(path):
        if path.endswith("/responses"):
            return "openai"
        if path.endswith("/messages"):
            return "anthropic"
        if path.endswith(":generateContent"):
            return "gemini"
        raise AssertionError(f"unexpected request to {path}")

    for name in ("httpx", "httpx2"):
        try:
            module = importlib.import_module(name)
        except ImportError:
            continue

        def handle_request(self, request, _response=module.Response):
            provider = provider_for(request.url.path)
            AI.requests.append((provider, json.loads(request.content or b"{}")))
            status, body = AI.replies[provider]
            return _response(status, json=body)

        monkeypatch.setattr(module.HTTPTransport, "handle_request", handle_request)
    return AI
