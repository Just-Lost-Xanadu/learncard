from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import Card, Chunk, Document, User
from app.schemas import CardOut, CardPatch, Enrollment, Favorite, NewCard, SourceOut

router = APIRouter(tags=["cards"])

CONTEXT_CHARS = 120


@router.get("/documents/{document_id}/cards", response_model=list[CardOut])
def list_cards(
    document_id: int,
    kind: str | None = Query(None, pattern="^(qa|outline)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Card]:
    doc = db.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise HTTPException(404, "文档不存在")
    q = db.query(Card).filter(Card.document_id == document_id)
    if kind:
        q = q.filter(Card.kind == kind)
    return q.order_by(Card.id).all()


@router.get("/cards/{card_id}/source", response_model=SourceOut)
def card_source(
    card_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SourceOut:
    card = db.get(Card, card_id)
    if card is None or card.user_id != user.id:
        raise HTTPException(404, "卡片不存在")
    chunk = card.source_chunk
    if chunk is None:
        raise HTTPException(404, "这张卡没有来源（可能是手动添加的）")

    adjacent = db.query(Chunk).filter(
        Chunk.document_id == card.document_id,
        Chunk.idx.in_([chunk.idx - 1, chunk.idx + 1]),
    ).all()
    before = after = ""
    for neighbor in adjacent:
        if neighbor.idx < chunk.idx:
            before = neighbor.content[:chunk.char_start - neighbor.char_start][-CONTEXT_CHARS:]
        else:
            after = neighbor.content[max(0, chunk.char_end - neighbor.char_start):][:CONTEXT_CHARS]

    content = chunk.content
    return SourceOut(
        chunk_id=chunk.id,
        content=content,
        char_start=chunk.char_start,
        char_end=chunk.char_end,
        before=before,
        after=after,
    )


@router.patch("/cards/{card_id}", response_model=CardOut)
def patch_card(
    card_id: int,
    payload: CardPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Card:
    card = db.get(Card, card_id)
    if card is None or card.user_id != user.id:
        raise HTTPException(404, "卡片不存在")
    if payload.question is not None:
        card.question = payload.question.strip()
    if payload.answer is not None:
        card.answer = payload.answer.strip()
    card.edited_by_user = True
    db.commit()
    db.refresh(card)
    return card


@router.delete("/cards/{card_id}", status_code=204, response_model=None)
def delete_card(
    card_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    card = db.query(Card).filter_by(id=card_id, user_id=user.id).with_for_update().first()
    if card is None:
        raise HTTPException(404, "卡片不存在")
    db.delete(card)
    db.flush()
    db.query(Document).filter(Document.id == card.document_id).update(
        {Document.card_count: Document.card_count - 1}
    )
    db.commit()


@router.get("/documents/{document_id}/outline.md", response_class=PlainTextResponse)
def export_outline(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> str:
    doc = db.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise HTTPException(404, "文档不存在")

    cards = (
        db.query(Card)
        .filter(Card.document_id == document_id, Card.kind == "outline")
        .order_by(Card.id)
        .all()
    )
    if not cards:
        raise HTTPException(400, "这份文档没有结构大纲（请用「结构模板」方式重新处理）")

    lines = [f"# {doc.filename} 结构大纲", ""]
    for c in cards:
        lines.append(f"## {c.question}")
        lines.append("")
        lines.append(c.answer)
        lines.append("")
    return "\n".join(lines)


@router.post("/documents/{document_id}/cards", response_model=CardOut, status_code=201)
def add_card(
    document_id: int,
    payload: NewCard,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Card:
    doc = db.query(Document).filter_by(id=document_id, user_id=user.id).with_for_update().first()
    if not doc or doc.status != "done":
        raise HTTPException(404, "资料尚不可用")
    if not db.query(Chunk.id).filter_by(id=payload.chunk_id, document_id=document_id).first():
        raise HTTPException(404, "段落不存在")
    card = Card(document_id=document_id, user_id=user.id, source_chunk_id=payload.chunk_id,
                question=payload.question, answer=payload.answer, edited_by_user=True,
                next_review_at=datetime.now(timezone.utc))
    db.add(card)
    doc.card_count += 1
    db.commit()
    return card


@router.put("/documents/{document_id}/enrollment", status_code=204)
def enroll(document_id: int, payload: Enrollment, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    ids = set(payload.card_ids)
    cards = (db.query(Card).filter_by(document_id=document_id, user_id=user.id, kind="qa")
             .filter(Card.id.in_(ids)).order_by(Card.id).with_for_update().all())
    if len(cards) != len(ids):
        raise HTTPException(404, "部分卡片已失效，请刷新后重试")
    now = datetime.now(timezone.utc)
    for card in cards:
        card.paused = not payload.active
        if payload.active and card.next_review_at is None:
            card.next_review_at = now
    db.commit()


@router.put("/cards/{card_id}/favorite", response_model=CardOut)
def favorite(card_id: int, payload: Favorite, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    card = db.query(Card).filter_by(id=card_id, user_id=user.id, kind="qa").first()
    if not card:
        raise HTTPException(404, "卡片不存在")
    card.favorite = payload.favorite
    db.commit()
    return card
