"""资料分类与最近学习位置。"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import Chunk, Deck, Document, ReadingPosition, User
from app.schemas import DeckIn, DeckOut, MoveIn, PositionIn, RecentOut

router = APIRouter(tags=["library"])


def owned(db, model, item_id, user):
    item = db.query(model).filter_by(id=item_id, user_id=user.id).first()
    if not item:
        raise HTTPException(404, "找不到资料或分类")
    return item


@router.get("/decks", response_model=list[DeckOut])
def decks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Deck).filter_by(user_id=user.id).order_by(Deck.id).all()


def save_deck(db, deck):
    try:
        db.add(deck)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "分类名称重复") from None
    return deck


@router.post("/decks", response_model=DeckOut, status_code=201)
def create_deck(payload: DeckIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return save_deck(db, Deck(user_id=user.id, name=payload.name))


@router.patch("/decks/{deck_id}", response_model=DeckOut)
def rename_deck(deck_id: int, payload: DeckIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    deck = owned(db, Deck, deck_id, user)
    deck.name = payload.name
    return save_deck(db, deck)


@router.delete("/decks/{deck_id}", status_code=204)
def delete_deck(deck_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, Deck, deck_id, user))
    db.commit()


@router.patch("/documents/{document_id}/deck", status_code=204)
def move(document_id: int, payload: MoveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = owned(db, Document, document_id, user)
    if payload.deck_id is not None:
        owned(db, Deck, payload.deck_id, user)
    doc.deck_id = payload.deck_id
    db.commit()


def remember(db, document_id, chunk_id):
    statement = insert(ReadingPosition).values(
        document_id=document_id, chunk_id=chunk_id, viewed_at=datetime.now(timezone.utc)
    )
    db.execute(statement.on_conflict_do_update(
        index_elements=["document_id"],
        set_={"chunk_id": statement.excluded.chunk_id, "viewed_at": statement.excluded.viewed_at},
        where=ReadingPosition.viewed_at <= statement.excluded.viewed_at,
    ))


@router.put("/documents/{document_id}/position", status_code=204)
def position(document_id: int, payload: PositionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = owned(db, Document, document_id, user)
    if not db.query(Chunk.id).filter_by(document_id=doc.id, id=payload.chunk_id).first():
        raise HTTPException(404, "段落不存在")
    remember(db, doc.id, payload.chunk_id)
    db.commit()


@router.get("/recent", response_model=list[RecentOut])
def recent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Document.id, Document.filename, Document.chunk_count, Document.card_count,
                 ReadingPosition.viewed_at, Chunk.idx, Chunk.id.label("chunk_id"))
        .join(ReadingPosition, Document.id == ReadingPosition.document_id)
        .join(Chunk, Chunk.id == ReadingPosition.chunk_id)
        .filter(Document.user_id == user.id, Document.status == "done")
        .order_by(ReadingPosition.viewed_at.desc()).limit(3).all()
    )
