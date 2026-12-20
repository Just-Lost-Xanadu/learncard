from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.services.guest import prune_guests, seed_guest
from app.core.security import create_access_token, hash_password, verify_password
from app.db import get_db
from app.models import User
from app.services.deepseek import KeyCheckError, key_store, verify_key
from app.schemas import DeepSeekIn, LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)) -> TokenOut:
    return save_account(db, payload)


@router.post("/auth/guest", response_model=TokenOut, status_code=201)
def guest(db: Session = Depends(get_db)) -> TokenOut:
    prune_guests(db)
    user = seed_guest(db)
    token, seconds = create_access_token(user.id, guest=True)
    return TokenOut(access_token=token, expires_in=seconds)


@router.post("/auth/claim", response_model=TokenOut, status_code=201)
def claim(payload: RegisterIn, user: User = Depends(get_current_user),
          db: Session = Depends(get_db)) -> TokenOut:
    # 重新加载锁定的行，两个标签页同时提交时只有首次注册有效。
    locked = db.query(User).filter_by(id=user.id).populate_existing().with_for_update().one_or_none()
    if not locked or not locked.is_guest or locked.guest_expires_at <= datetime.now(timezone.utc):
        raise HTTPException(409, "当前体验已结束，请重新登录")
    return save_account(db, payload, locked)


def save_account(db: Session, payload: RegisterIn, user: User | None = None) -> TokenOut:
    exists = db.query(User).filter(User.email == payload.email).first()
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "该邮箱已注册")
    user = user or User()
    user.email = payload.email
    user.password_hash = hash_password(payload.password)
    user.nickname = payload.nickname
    user.guest_expires_at = None
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "该邮箱已注册") from None
    db.refresh(user)
    token, expires_in = create_access_token(user.id)
    return TokenOut(access_token=token, expires_in=expires_in)


@router.post("/auth/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or user.is_guest or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "邮箱或密码错误")
    token, expires_in = create_access_token(user.id)
    return TokenOut(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    result = UserOut.model_validate(user)
    result.personal_key = not user.is_guest and bool(user.deepseek_key)
    result.model_enabled = not user.is_guest and (result.personal_key or bool(settings.llm_api_key.strip()))
    return result


@router.put("/me/deepseek", response_model=UserOut)
def set_deepseek(payload: DeepSeekIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> UserOut:
    if user.is_guest:
        raise HTTPException(403, "请先注册或登录，再设置个人密钥")
    key = payload.api_key.get_secret_value().strip()
    db.commit()  # 验证时不占用数据库连接
    try:
        verify_key(key)
    except KeyCheckError as exc:
        raise HTTPException(400, str(exc)) from None
    user.deepseek_key = key_store(user.id).encrypt(key.encode()).decode()
    db.commit()
    return me(user)


@router.delete("/me/deepseek", response_model=UserOut)
def remove_deepseek(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    if user.is_guest:
        raise HTTPException(403, "请先注册或登录")
    user.deepseek_key = None
    db.commit()
    return me(user)
