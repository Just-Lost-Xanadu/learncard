"""LLM 调用：只做一件事——把一段文本变成卡片 JSON。"""

from __future__ import annotations

import json
import re

from openai import OpenAI

from app.generation.prompts import build_prompt
from app.core.config import settings

_client: OpenAI | None = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            timeout=settings.llm_timeout,
        )
    return _client


def _extract_json(raw: str) -> dict:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            raise ValueError("模型输出中找不到 JSON")
        return json.loads(m.group(0))


def generate_cards(chunk: str, mode: str, focus: str = "") -> list[dict]:
    """返回 [{"question": ..., "answer": ...}, ...]；结构不合法则抛 ValueError。"""
    resp = get_client().chat.completions.create(
        model=settings.llm_model,
        temperature=0.2,
        messages=[{"role": "user", "content": build_prompt(chunk, mode, focus)}],
    )
    raw = resp.choices[0].message.content or ""
    data = _extract_json(raw)
    cards = data.get("cards") if isinstance(data, dict) else None
    if not isinstance(cards, list):
        raise ValueError("JSON 结构不是 {cards: [...]}")
    return cards
