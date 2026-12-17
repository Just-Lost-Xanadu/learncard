from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.library import remember
from app.db import get_db
from app.models import Card, Deck, Document, ReviewLog, User
from app.schemas import CardOut, ReviewNextOut, ReviewSubmitIn, ReviewSubmitOut
from app.services.srs import next_review_at, next_state

router = APIRouter(tags=["review"])


@router.get("/review/next", response_model=ReviewNextOut)
def review_next(
    limit: int = Query(20, ge=1, le=100),
    document_id: int | None = None,
    deck_id: int | None = None,
    favorites: bool = False,
    difficult: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewNextOut:
    now = datetime.now(timezone.utc)
    base = db.query(Card).filter(
        Card.user_id == user.id,
        Card.kind == "qa",
        Card.paused.is_(False),
        Card.next_review_at.isnot(None),
        Card.next_review_at <= now,
    )
    if deck_id is not None:
        base = base.join(Document).filter(Document.deck_id == (deck_id or None))
    if document_id is not None:
        base = base.filter(Card.document_id == document_id)
    if favorites:
        base = base.filter(Card.favorite.is_(True))
    if difficult:
        base = base.filter(Card.lapses >= 2)
    due_total = base.count()
    cards = base.order_by(Card.next_review_at.asc(), Card.id).limit(limit).all()
    return ReviewNextOut(
        cards=[CardOut.model_validate(c) for c in cards], due_total=due_total
    )


@router.post("/review/submit", response_model=ReviewSubmitOut)
def review_submit(
    payload: ReviewSubmitIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewSubmitOut:
    card = (
        db.query(Card)
        .filter(Card.id == payload.card_id, Card.user_id == user.id)
        .with_for_update()
        .one_or_none()
    )
    if card is None:
        raise HTTPException(404, "卡片不存在")
    if card.kind != "qa":
        raise HTTPException(400, "结构条目不参与复习")

    if card.paused or card.next_review_at is None or card.next_review_at > datetime.now(timezone.utc):
        raise HTTPException(409, "该卡已复习或尚未到期，请刷新队列")

    prev_interval = card.interval_days
    ease, interval, reps, lapses = next_state(
        card.ease, card.interval_days, card.reps, card.lapses, payload.rating
    )
    due = next_review_at(interval)

    card.ease = ease
    card.interval_days = interval
    card.reps = reps
    card.lapses = lapses
    card.next_review_at = due

    db.add(
        ReviewLog(
            card_id=card.id,
            rating=payload.rating,
            prev_interval=prev_interval,
            new_interval=interval,
        )
    )
    if card.source_chunk_id:
        remember(db, card.document_id, card.source_chunk_id)
    db.commit()

    return ReviewSubmitOut(
        card_id=card.id, interval_days=interval, next_review_at=due
    )


@router.get("/review/scopes")
def scopes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    documents = (db.query(Document.id, Document.filename).filter_by(user_id=user.id, status="done")
                 .order_by(Document.created_at.desc()).all())
    decks = db.query(Deck.id, Deck.name).filter_by(user_id=user.id).order_by(Deck.id).all()
    return {"documents": [{"id": i, "name": name} for i, name in documents],
            "decks": [{"id": i, "name": name} for i, name in decks]}
