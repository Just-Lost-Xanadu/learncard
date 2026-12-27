"""文档处理流水线：解析 → 分块 → 逐块生成 → 校验 → 落库。

进度写 Redis（doc:{id}:attempt:{attempt}:progress），SSE 端点轮询它推给前端。
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import redis
from cryptography.fernet import InvalidToken
from openai import APIStatusError
from celery.utils.log import get_task_logger

from app.generation.llm import generate_cards
from app.core.config import settings
from app.db import SessionLocal
from sqlalchemy import update
from app.models import Card, Chunk, Document, User
from app.services.deepseek import key_store, key_version
from app.services.extract import extract
from app.services.generate import validate
from app.services.parse import ChunkData, build_chunks, parse_questions, read_document
from app.tasks.celery_app import celery_app

logger = get_task_logger(__name__)
rds = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)

PROGRESS_KEY = "doc:{doc_id}:attempt:{attempt}:progress"


def set_progress(doc_id: int, attempt: int, stage: str, done: int = 0, total: int = 0) -> None:
    payload = json.dumps(
        {"attempt": attempt, "stage": stage, "done": done, "total": total, "ts": time.time()},
        ensure_ascii=False,
    )
    try:
        rds.set(PROGRESS_KEY.format(doc_id=doc_id, attempt=attempt), payload, ex=3600)
    except redis.RedisError:
        logger.warning("进度缓存写入失败 document=%s", doc_id)


def get_progress(doc_id: int, attempt: int) -> dict | None:
    try:
        raw = rds.get(PROGRESS_KEY.format(doc_id=doc_id, attempt=attempt))
    except redis.RedisError:
        return None
    return json.loads(raw) if raw else None


ACTIVE = ("pending", "parsing", "generating")
TIMEOUT = timedelta(minutes=30)


def expire_jobs(db, user_id):
    """在列表查询和进度轮询时回收中途退出的任务。"""
    result = db.execute(update(Document).where(
        Document.user_id == user_id, Document.status.in_(ACTIVE),
        Document.updated_at < datetime.now(timezone.utc) - TIMEOUT,
    ).values(status="failed", error_msg="处理超时，可直接重试"))
    if result.rowcount:
        db.commit()


class Interrupted(Exception):
    pass


def check_attempt(db, doc, *, lock=False):
    query = db.query(Document.status, Document.attempt).filter_by(id=doc.id)
    if lock:
        query = query.with_for_update()
    state = query.first()
    if not state or state.attempt != doc.attempt or state.status not in ACTIVE:
        raise Interrupted()
    if datetime.now(timezone.utc) - doc.updated_at > TIMEOUT:
        raise ProcessingError("处理超时，可直接重试")


@celery_app.task(name="learncard.process_document", bind=True)
def process_document(self, document_id: int, attempt: int = 1) -> dict:
    with SessionLocal() as db:
        doc = db.query(Document).filter_by(id=document_id, attempt=attempt, status="pending").with_for_update().first()
        if not doc:
            return {"ok": False, "error": "document unavailable"}
        try:
            _run_pipeline(db, doc)
            check_attempt(db, doc, lock=True)
            doc.status = "done"
            doc.updated_at = datetime.now(timezone.utc)
            db.commit()
            set_progress(doc.id, doc.attempt, "done", doc.card_count, doc.card_count)
            return {"ok": True, "card_count": doc.card_count}
        except Interrupted:
            db.rollback()
            return {"ok": False, "error": "任务已停止"}
        except Exception as exc:
            db.rollback()
            logger.exception("pipeline_failed document=%s attempt=%s", document_id, attempt)
            detail = str(exc)[:500] if isinstance(exc, ProcessingError) else "处理失败，请检查文件格式后重试"
            changed = db.query(Document).filter(
                Document.id == document_id, Document.attempt == attempt, Document.status.in_(ACTIVE)
            ).update({"status": "failed", "error_msg": detail})
            db.commit()
            if changed:
                set_progress(document_id, attempt, "failed")
            return {"ok": False, "error": detail}


class ProcessingError(ValueError):
    pass


def _run_pipeline(db, doc: Document) -> None:  # noqa: ANN001
    # ---- 1. 解析
    doc.status = "parsing"
    db.commit()
    set_progress(doc.id, doc.attempt, "parsing")

    path = Path(doc.file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{path}")

    try:
        text = read_document(path)
    except UnicodeDecodeError as exc:
        raise ProcessingError("请将文件另存为 UTF-8 后重新上传") from exc
    if not text:
        raise ProcessingError("解析结果为空：可能是扫描版 PDF（无文本层），建议上传 docx")
    limit = settings.max_extract_chars if doc.mode == "extract" else settings.max_doc_chars
    if len(text) > limit:
        raise ProcessingError(f"资料超过 {limit} 字，请拆分上传")
    check_attempt(db, doc)

    # ---- 2. 分块
    if doc.mode == "extract":
        chunks, local_cards = extract(text)
    elif doc.mode == "import":
        try:
            imported = parse_questions(text)
        except ValueError as exc:
            raise ProcessingError(str(exc)) from exc
        chunks = [item[0] for item in imported]
        local_cards = [(chunk.idx, q, a) for chunk, q, a in imported]
    elif doc.mode == "template":
        chunks = [
            ChunkData(idx=0, content=text, char_start=0, char_end=len(text), is_table=False)
        ]
    else:
        chunks = build_chunks(text)

    if not chunks:
        raise ProcessingError("没有可用的文本块")

    chunk_models = [
        Chunk(document_id=doc.id, idx=c.idx, content=c.content,
              char_start=c.char_start, char_end=c.char_end, is_table=c.is_table)
        for c in chunks
    ]
    due = None if doc.preview else datetime.now(timezone.utc)
    if doc.mode in {"extract", "import"}:
        db.add_all(chunk_models)
        doc.char_count, doc.chunk_count = len(text), len(chunks)
        if doc.card_limit and doc.mode == "extract" and len(local_cards) > doc.card_limit:
            # 保留各章节的代表段落，限制为一张时选首个候选。
            step = (len(local_cards) - 1) / max(1, doc.card_limit - 1)
            local_cards = [local_cards[round(i * step)] for i in range(doc.card_limit)]
        for idx, question, answer in local_cards:
            db.add(Card(
                user_id=doc.user_id, document_id=doc.id, source_chunk=chunk_models[idx],
                question=question, answer=answer, next_review_at=due,
            ))
        doc.card_count = len(local_cards)
        return

    # ---- 3. 逐块生成
    check_attempt(db, doc, lock=True)
    doc.status = "generating"
    db.commit()

    kind = "outline" if doc.mode == "template" else "qa"
    seen_q: list[str] = []
    seen_a: list[str] = []
    generated = []
    created = 0
    failed_chunks = 0

    for i, c in enumerate(chunks, start=1):
        if doc.card_limit and created >= doc.card_limit:
            break
        check_attempt(db, doc)
        # 每个分块前核对任务提交时的配置，移除或更换后不转用其他密钥。
        personal_key = None
        encrypted = db.query(User.deepseek_key).filter_by(id=doc.user_id).scalar()
        if key_version(encrypted) != doc.key_version:
            raise ProcessingError("AI 配置已变更，请确认密钥后重试")
        if encrypted:
            try:
                personal_key = key_store(doc.user_id).decrypt(encrypted.encode()).decode()
            except InvalidToken:
                raise ProcessingError("请重新保存 DeepSeek 密钥后重试") from None
        db.commit()  # 等待外部服务时释放连接
        set_progress(doc.id, doc.attempt, "generating", i - 1, len(chunks))

        if not c.content.strip():
            continue
        # 表格行默认不出卡（template 模式除外，因为它要提取结构）
        if c.is_table and doc.mode != "template":
            continue

        try:
            raw_cards = generate_cards(c.content, doc.mode, doc.focus or "", personal_key)
        except APIStatusError as exc:
            # 模型服务的原始错误可能包含密钥或资料片段。
            reason = {401: "密钥无效，请重新配置", 403: "请检查密钥权限",
                      402: "模型账户余额不足", 429: "请求过于频繁，请稍后重试"}.get(exc.status_code)
            if reason:
                raise ProcessingError(reason) from None
            failed_chunks += 1
            continue
        except Exception as exc:  # noqa: BLE001
            logger.warning("chunk %s failed: %s", c.idx, type(exc).__name__)
            failed_chunks += 1
            continue

        chunk_model = chunk_models[c.idx]
        for rc in raw_cards:
            ok, _reason = validate(rc, seen_q, seen_a, doc.mode)
            if not ok:
                continue
            q = (rc.get("question") or "").strip()
            a = (rc.get("answer") or "").strip()
            generated.append(
                Card(
                    user_id=doc.user_id,
                    document_id=doc.id,
                    source_chunk=chunk_model,
                    kind=kind,
                    question=q,
                    answer=a,
                    next_review_at=None if kind == "outline" else due,
                )
            )
            seen_q.append(q)
            seen_a.append(a)
            created += 1
            if doc.card_limit and created >= doc.card_limit:
                break

    # ---- 4. 收尾
    if created == 0 and failed_chunks:
        raise ProcessingError(f"{failed_chunks} 个分块生成失败，请检查模型配置和服务状态")
    if created == 0:
        raise ProcessingError(
            "未生成有效卡片。"
            "建议：换一份章节清晰的资料，或换一种处理方式"
        )
    db.add_all(chunk_models + generated)
    doc.char_count, doc.chunk_count = len(text), len(chunks)
    doc.card_count = created
    doc.error_msg = f"{failed_chunks} 个分块生成失败，结果不完整" if failed_chunks else None
    set_progress(doc.id, doc.attempt, "generating", len(chunks), len(chunks))
