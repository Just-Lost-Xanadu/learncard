from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db import SessionLocal, get_db
from app.models import Chunk, Deck, Document, User
from app.schemas import ChunkOut, DocumentOut, UploadOut
from app.services.deepseek import key_version
from app.tasks.pipeline import ACTIVE, expire_jobs, get_progress, process_document

router = APIRouter(tags=["documents"])

ALLOWED_EXT = {".docx", ".pdf", ".md", ".txt"}
ALLOWED_MODES = {"exam", "defense", "understand", "glossary", "template", "import", "extract"}


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    response: Response,
    q: str = Query("", max_length=255),
    state: str = Query("", pattern="^(done|active|failed|cancelled)?$"),
    deck_id: int | None = Query(None, ge=0),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Document]:
    expire_jobs(db, user.id)
    query = db.query(Document).filter(Document.user_id == user.id)
    if q.strip():
        query = query.filter(Document.filename.icontains(q.strip(), autoescape=True))
    if state == "active":
        query = query.filter(Document.status.in_(["pending", "parsing", "generating"]))
    elif state:
        query = query.filter(Document.status == state)
    if deck_id is not None:
        query = query.filter(Document.deck_id == (deck_id or None))
    rows = (
        query.order_by(Document.created_at.desc(), Document.id.desc())
        .offset((page - 1) * size)
        .limit(size + 1)
        .all()
    )
    response.headers["X-Has-Next"] = "true" if len(rows) > size else "false"
    return rows[:size]


@router.post("/documents", response_model=UploadOut, status_code=201)
def upload_document(
    file: UploadFile = File(...),
    mode: str = Form("exam"),
    preview: bool = Form(False),
    card_limit: int | None = Form(None, ge=1, le=300),
    focus: str | None = Form(None),
    deck_id: int | None = Form(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadOut:
    if mode not in ALLOWED_MODES:
        raise HTTPException(422, f"不支持的处理方式：{mode}")

    if user.is_guest:
        if mode not in {"extract", "import"}:
            raise HTTPException(403, "体验模式仅支持本地摘录和问答导入")
        # 并发上传先串行核对配额，注册后不再受游客限制。
        db.query(User.id).filter_by(id=user.id).with_for_update().one()
        if db.query(Document).filter_by(user_id=user.id).count() >= 6:
            raise HTTPException(429, "体验资料已满，请先删除一份资料或注册保存进度")
    suffix = Path(file.filename or "").suffix.lower()
    if mode == "import" and suffix not in {".md", ".txt"}:
        raise HTTPException(422, "导入已有问答仅支持 Markdown 和 TXT")
    if suffix not in ALLOWED_EXT:
        raise HTTPException(422, f"不支持的文件类型：{suffix}（支持 docx/pdf/md/txt）")

    if len(file.filename or "") > 255:
        raise HTTPException(422, "文件名过长")
    if deck_id is not None:
        deck = db.get(Deck, deck_id)
        if deck is None or deck.user_id != user.id:
            raise HTTPException(404, "卡片集不存在")
    if mode not in {"import", "extract"} and not (user.deepseek_key or settings.llm_api_key.strip()):
        raise HTTPException(503, "请先配置 DeepSeek 密钥，或选择「长文摘录」或「导入已有问答」")
    limit = min(settings.max_upload_mb, 5) if user.is_guest else settings.max_upload_mb
    raw = file.file.read(limit * 1024 * 1024 + 1)
    if not raw:
        raise HTTPException(422, "文件为空")
    if len(raw) > limit * 1024 * 1024:
        raise HTTPException(413, f"文件超过 {limit}MB")

    file_hash = hashlib.sha256(raw).hexdigest()
    duplicated = (
        db.query(Document)
        .filter(Document.user_id == user.id, Document.file_hash == file_hash)
        .first()
    )
    if duplicated:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"这份文件已经上传过（文档 #{duplicated.id}），换一种处理方式请先删除原文档",
        )

    # 每次上传使用独立路径，避免并发请求清理同一文件。
    user_dir = Path(settings.upload_dir) / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    file_path = user_dir / f"{uuid4().hex}{suffix}"

    doc = Document(
        user_id=user.id,
        deck_id=deck_id,
        filename=file.filename or f"upload{suffix}",
        file_hash=file_hash,
        file_path=str(file_path),
        file_type=suffix.lstrip("."),
        mode=mode,
        key_version=key_version(user.deepseek_key) if mode not in {"import", "extract"} else None,
        preview=preview and mode != "template",
        card_limit=card_limit if mode not in {"template", "import"} else None,
        focus=(focus or "").strip() or None,
        status="pending",
    )
    try:
        file_path.write_bytes(raw)
        db.add(doc)
        db.commit()
    except IntegrityError:
        db.rollback()
        file_path.unlink(missing_ok=True)
        raise HTTPException(409, "文件已上传或卡片集已被删除") from None
    except Exception:
        db.rollback()
        file_path.unlink(missing_ok=True)
        raise

    return enqueue(db, doc)


def enqueue(db, doc):
    try:
        task = process_document.delay(doc.id, doc.attempt)
    except Exception:
        db.query(Document).filter_by(id=doc.id, attempt=doc.attempt, status="pending").update(
            {"status": "failed", "error_msg": "任务未能入队，请稍后重试"}
        )
        db.commit()
        raise HTTPException(503, "队列暂不可用，请检查资料状态") from None
    return UploadOut(document_id=doc.id, task_id=task.id)


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise HTTPException(404, "文档不存在")
    return doc


@router.delete("/documents/{document_id}", status_code=204, response_model=None)
def delete_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    doc = db.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise HTTPException(404, "文档不存在")
    path = Path(doc.file_path)
    db.delete(doc)
    db.commit()
    if path.is_file():
        path.unlink(missing_ok=True)


@router.get("/documents/{document_id}/chunks", response_model=list[ChunkOut])
def list_chunks(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Chunk]:
    doc = db.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise HTTPException(404, "文档不存在")
    return (
        db.query(Chunk)
        .filter(Chunk.document_id == document_id)
        .order_by(Chunk.idx)
        .all()
    )


def _snapshot(document_id: int, user_id: int) -> dict:
    with SessionLocal() as db:
        expire_jobs(db, user_id)
        doc = db.query(Document).filter_by(id=document_id, user_id=user_id).first()
        if doc is None:
            return {"stage": "failed", "message": "文档已删除"}
        if doc.status == "done":
            return {"stage": "done", "document_id": doc.id, "card_count": doc.card_count}
        if doc.status in ("failed", "cancelled"):
            return {"stage": doc.status, "message": doc.error_msg}
        return {"stage": doc.status, "attempt": doc.attempt}


@router.get("/documents/{document_id}/stream")
def stream_progress(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    get_document(document_id, user, db)
    user_id = user.id
    db.close()

    async def event_gen():
        last = None
        attempt = None
        for tick in range(600):
            # 缓存只提供中间进度。断线重连、缓存过期和最终结果以数据库为准。
            progress = await asyncio.to_thread(get_progress, document_id, attempt) if attempt is not None else None
            if not progress or progress["stage"] in ("done", "failed", "cancelled") or tick % 10 == 0:
                state = await asyncio.to_thread(_snapshot, document_id, user_id)
                if state["stage"] in ("done", "failed", "cancelled"):
                    event = "done" if state["stage"] == "done" else "error"
                    yield f"event: {event}\ndata: {json.dumps(state, ensure_ascii=False)}\n\n"
                    return
                attempt = state["attempt"]
                if not progress or progress["attempt"] != attempt or state["stage"] != progress["stage"]:
                    progress = state
            if progress != last:
                last = progress
                yield f"event: progress\ndata: {json.dumps(progress, ensure_ascii=False)}\n\n"
            elif tick % 15 == 0:
                yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/documents/{document_id}/cancel", response_model=DocumentOut)
def cancel(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).filter_by(id=document_id, user_id=user.id).with_for_update().first()
    if not doc:
        raise HTTPException(404, "文档不存在")
    if doc.status not in ACTIVE:
        raise HTTPException(409, "任务已结束，请刷新")
    doc.status = "cancelled"
    doc.error_msg = None
    db.commit()
    return doc


@router.post("/documents/{document_id}/retry", response_model=UploadOut)
def retry(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    expire_jobs(db, user.id)
    doc = db.query(Document).filter_by(id=document_id, user_id=user.id).with_for_update().first()
    if not doc:
        raise HTTPException(404, "文档不存在")
    if doc.status not in ("failed", "cancelled"):
        raise HTTPException(409, "只允许重试失败或已取消的任务")
    if not Path(doc.file_path).is_file():
        raise HTTPException(409, "原文件已丢失，请重新上传")
    if doc.mode not in {"import", "extract"} and not (user.deepseek_key or settings.llm_api_key.strip()):
        raise HTTPException(503, "请先配置模型服务")
    # 兼容旧版本生成失败后已经提交的分块。已完成的资料禁止重试。
    db.query(Chunk).filter_by(document_id=doc.id).delete()
    doc.chunk_count = doc.char_count = 0
    if doc.mode not in {"import", "extract"}:
        doc.key_version = key_version(user.deepseek_key)
    doc.attempt += 1
    doc.status, doc.error_msg = "pending", None
    db.commit()
    return enqueue(db, doc)
