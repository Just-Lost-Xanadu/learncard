"""游客使用和正式账号相同的数据模型，注册时保留主键和学习记录。"""
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Card, Chunk, Document, User


LESSON = (
    ("主动回忆", "读完一小节后，先合上笔记，用自己的话复述关键观点，再对照原文补上遗漏。"
     "例如，学习一个新算法后，可以先试着写出它解决的问题和适用条件。",
     "读完笔记后，怎样检验自己是否记住了？", "先合上笔记，独立复述，再对照原文检查遗漏。"),
    ("一张卡只问一件事", "把一个大问题拆成能单独回答的小问题。"
     "例如，学习数据库索引时，把“索引是什么”和“为什么它会加快查询”分成两张卡，评分会更准确。",
     "为什么要把复杂问题拆成多张卡？", "每张卡只检验一个知识点，容易判断哪里还需要复习。"),
    ("间隔复习", "把练习分散到不同日期。能顺利回忆时逐渐延长间隔，忘记时缩短间隔。"
     "今天不妨先挑三张卡，明天再看系统安排了哪些内容。",
     "遇到忘记的卡片，该如何调整复习间隔？", "缩短复习间隔，等能独立回忆后再逐渐延长。"),
)


def seed_guest(db: Session) -> User:
    now = datetime.now(timezone.utc)
    user = User(email=f"{uuid4().hex}@guest.invalid", password_hash="!",
                guest_expires_at=now + timedelta(minutes=settings.jwt_expire_minutes))
    db.add(user)
    db.flush()
    passages = [f"{title}\n{body}" for title, body, _, _ in LESSON]
    text = "\n\n".join(passages)
    doc = Document(user_id=user.id, filename="学习方法 · 怎样记得更久.md",
                   file_hash=hashlib.sha256(text.encode()).hexdigest(), file_path="",
                   file_type="md", mode="extract", status="done", char_count=len(text),
                   chunk_count=len(LESSON), card_count=len(LESSON))
    db.add(doc)
    db.flush()
    start = 0
    for i, (_, _, question, answer) in enumerate(LESSON):
        body = passages[i]
        chunk = Chunk(document_id=doc.id, idx=i, content=body,
                      char_start=start, char_end=start + len(body))
        db.add(chunk)
        db.flush()
        db.add(Card(user_id=user.id, document_id=doc.id, source_chunk_id=chunk.id,
                    question=question, answer=answer, next_review_at=now))
        start += len(body) + 2
    db.commit()
    return user


def prune_guests(db: Session) -> None:
    # 新访客到达时小批量回收，不增加定时任务服务。
    ids = [uid for uid, in db.query(User.id)
           .filter(User.guest_expires_at <= datetime.now(timezone.utc))
           .order_by(User.guest_expires_at).limit(10).with_for_update(skip_locked=True)]
    if not ids:
        return
    paths = db.query(Document.file_path, Document.user_id).filter(Document.user_id.in_(ids)).all()
    db.query(User).filter(User.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    for name, uid in paths:
        if not name:
            continue
        try:
            path = Path(name)
            if path.resolve().parent == (Path(settings.upload_dir) / str(uid)).resolve():
                path.unlink(missing_ok=True)
        except OSError:
            logging.getLogger(__name__).warning("无法清理游客附件，用户 %s", uid)
