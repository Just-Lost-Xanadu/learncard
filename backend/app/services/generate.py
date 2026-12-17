"""卡片校验与去重。"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.generation.prompts import (
    BAD_PHRASES,
    DUP_ANSWER_THRESHOLD,
    DUP_QUESTION_THRESHOLD,
    MAX_ANSWER_CHARS,
    MIN_ANSWER_CHARS,
)


def _normalize(s: str) -> str:
    return re.sub(r"[\s，。？！,.?!、；;：:（）()\"'「」]", "", s)


def similar(a: str, b: str) -> float:
    sa, sb = _normalize(a), _normalize(b)
    if not sa or not sb:
        return 0.0
    return SequenceMatcher(None, sa, sb).ratio()


def validate(
    card: dict,
    seen_questions: list[str],
    seen_answers: list[str],
    mode: str = "exam",
) -> tuple[bool, str]:
    if not isinstance(card, dict) or any(
        not isinstance(card.get(key, ""), str) for key in ("question", "answer")
    ):
        return False, "卡片字段格式不正确"
    q = (card.get("question") or "").strip()
    a = (card.get("answer") or "").strip()

    if not q or not a:
        return False, "问题或答案为空"
    if mode != "template" and len(q) < 5:
        return False, "问题过短"
    if len(a) < MIN_ANSWER_CHARS:
        return False, "答案过短"
    if len(a) > MAX_ANSWER_CHARS:
        return False, "答案过长"
    if mode != "template" and not q.endswith(("？", "?")):
        return False, "问题未以问号结尾"
    for phrase in BAD_PHRASES:
        if phrase in q or phrase in a:
            return False, f"含指代词「{phrase}」"

    # glossary 模式问题都是「X 是什么？」，问题相似度天然高，只看答案
    if mode != "glossary":
        for prev in seen_questions:
            if similar(q, prev) > DUP_QUESTION_THRESHOLD:
                return False, "与已有卡片问题重复"
    for prev in seen_answers:
        if similar(a, prev) > DUP_ANSWER_THRESHOLD:
            return False, "与已有卡片答案重复"

    return True, ""
