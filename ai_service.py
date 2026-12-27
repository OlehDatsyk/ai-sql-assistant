"""
ai_service.py
Thin wrapper around external LLM providers (OpenAI Responses API, with optional
Anthropic / Gemini support). All AI features degrade gracefully to the local
rule-based engines (sql_generator, sql_explainer, etc.) when no API key is
configured, so the application is fully functional out of the box.
"""

import os
import json
import logging
from typing import Optional

logger = logging.getLogger("ai_sql_assistant.ai_service")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
# Gemini 3.x models think before answering and those thinking tokens count
# against max_output_tokens, so a small cap can leave no room for the reply.
GEMINI_MIN_MAX_TOKENS = 16000

_openai_client = None
if OPENAI_API_KEY:
    try:
        from openai import OpenAI
        _openai_client = OpenAI(api_key=OPENAI_API_KEY)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Failed to initialize OpenAI client: %s", exc)
        _openai_client = None


def is_ai_configured() -> bool:
    """Whether at least one external AI provider is configured."""
    return bool(OPENAI_API_KEY or ANTHROPIC_API_KEY or GEMINI_API_KEY)


def active_engine_name() -> str:
    if OPENAI_API_KEY:
        return "openai"
    if ANTHROPIC_API_KEY:
        return "anthropic"
    if GEMINI_API_KEY:
        return "gemini"
    return "rule-based"


def ask_ai(system_prompt: str, user_prompt: str, max_tokens: int = 800) -> Optional[str]:
    """
    Send a prompt to the configured AI provider and return raw text output.
    Returns None if no provider is configured or the call fails, allowing
    callers to fall back to deterministic local logic.
    """
    if _openai_client is not None:
        try:
            response = _openai_client.responses.create(
                model=OPENAI_MODEL,
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_output_tokens=max_tokens,
            )
            return response.output_text.strip()
        except Exception as exc:
            logger.warning("OpenAI call failed, falling back to rule-based engine: %s", exc)
            return None

    # Anthropic and Gemini are optional integrations. They are intentionally
    # not wired to hard dependencies so the base requirements.txt stays lean;
    # if keys are present but SDKs are not installed, we fail soft.
    if ANTHROPIC_API_KEY:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
            message = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            return "".join(block.text for block in message.content if hasattr(block, "text")).strip()
        except Exception as exc:
            logger.warning("Anthropic call failed, falling back: %s", exc)
            return None

    if GEMINI_API_KEY:
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=GEMINI_API_KEY)
            result = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=max(max_tokens, GEMINI_MIN_MAX_TOKENS),
                ),
            )
            text = (result.text or "").strip()
            if not text:
                finish = result.candidates[0].finish_reason if result.candidates else None
                logger.warning("Gemini returned no text (finish reason: %s), falling back", finish)
                return None
            return text
        except Exception as exc:
            logger.warning("Gemini call failed, falling back: %s", exc)
            return None

    return None


def text_or(value, default: str) -> str:
    """value if the model returned a non-empty string for it, else default."""
    return value.strip() if isinstance(value, str) and value.strip() else default


def number_or(value, default: float) -> float:
    """value as a float if the model returned something numeric, else default."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def list_of_dicts(value) -> bool:
    return isinstance(value, list) and all(isinstance(item, dict) for item in value)


def ask_ai_json(system_prompt: str, user_prompt: str, max_tokens: int = 800) -> Optional[dict]:
    """Same as ask_ai but attempts to parse the result as JSON."""
    raw = ask_ai(system_prompt, user_prompt, max_tokens=max_tokens)
    if raw is None:
        return None
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
    try:
        return json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        logger.warning("AI response was not valid JSON, ignoring: %s", raw[:200])
        return None
