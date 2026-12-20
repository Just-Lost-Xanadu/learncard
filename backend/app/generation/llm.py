"""LLM 调用：只做一件事——把一段文本变成卡片 JSON。"""

from __future__ import annotations

import json
import re

import httpx
from openai import OpenAI

from app.services.deepseek import ENDPOINT, MODEL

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


def generate_cards(chunk: str, mode: str, focus: str = "", personal_key: str | None = None) -> list[dict]:
    """返回 [{"question": ..., "answer": ...}, ...]；结构不合法则抛 ValueError。"""
    messages = [{"role": "user", "content": build_prompt(chunk, mode, focus)}]
    if personal_key:
        # 个人凭据不进入共享的 SDK 客户端，也不跟随重定向。
        with OpenAI(api_key=personal_key, base_url=ENDPOINT, timeout=settings.llm_timeout,
                    max_retries=0, http_client=httpx.Client(follow_redirects=False)) as client:
            resp = client.chat.completions.create(
                model=MODEL, messages=messages, extra_body={"thinking": {"type": "disabled"}},
            )
    else:
        resp = get_client().chat.completions.create(
            model=settings.llm_model, temperature=0.2, messages=messages,
        )
    raw = resp.choices[0].message.content or ""
    data = _extract_json(raw)
    cards = data.get("cards") if isinstance(data, dict) else None
    if not isinstance(cards, list):
        raise ValueError("JSON 结构不是 {cards: [...]}")
    return cards
