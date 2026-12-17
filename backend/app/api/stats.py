from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import Card, ReviewLog, StudyGoal, User
from app.schemas import DailyPoint, GoalIn, StatsOut

router = APIRouter(tags=["stats"])

MASTERED_INTERVAL = 21


@router.put("/stats/goal", response_model=GoalIn)
def set_goal(payload: GoalIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(insert(StudyGoal).values(user_id=user.id, daily_goal=payload.daily_goal)
               .on_conflict_do_update(index_elements=["user_id"], set_={"daily_goal": payload.daily_goal}))
    db.commit()
    return payload


@router.get("/stats", response_model=StatsOut)
def stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> StatsOut:
    now = datetime.now(timezone(timedelta(hours=8)))
    review_day = func.date(func.timezone("Asia/Shanghai", ReviewLog.reviewed_at))
    count = func.count(Card.id)
    total, due, unseen, learning, mastered = (
        db.query(count, count.filter(Card.next_review_at <= now, Card.paused.is_(False)),
                 count.filter(Card.interval_days == 0),
                 count.filter(Card.interval_days.between(1, 6)),
                 count.filter(Card.interval_days >= MASTERED_INTERVAL))
        .filter(Card.user_id == user.id, Card.kind == "qa", Card.next_review_at.isnot(None)).one()
    )
    by_day = dict(
        db.query(review_day, func.count(ReviewLog.id))
        .join(Card, Card.id == ReviewLog.card_id)
        .filter(Card.user_id == user.id, Card.kind == "qa")
        .group_by(review_day).all()
    )
    today = now.date()
    days = [today - timedelta(days=i) for i in range(181, -1, -1)]
    heatmap = [DailyPoint(date=str(d), reviewed=by_day.get(d, 0)) for d in days]
    streak = 0
    while today - timedelta(days=streak) in by_day:
        streak += 1
    goal = db.get(StudyGoal, user.id)
    return StatsOut(
        total_cards=total, due_today=due, mastered=mastered, streak_days=streak,
        unseen=unseen, learning=learning, consolidating=total - unseen - learning - mastered,
        daily=heatmap[-7:], heatmap=heatmap, daily_goal=goal.daily_goal if goal else 20,
    )
