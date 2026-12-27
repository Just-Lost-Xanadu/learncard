from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, cards, documents, library, review, stats
from app.core.config import settings
from app.db import engine
from alembic import command
from alembic.config import Config
from fastapi.responses import JSONResponse
import logging

logger = logging.getLogger("uvicorn.error")


def migrate():
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.jwt_secret.strip() or settings.jwt_secret.startswith('change-me'):
        raise RuntimeError('请在 .env 中配置 JWT_SECRET')
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    migrate()
    yield


app = FastAPI(title="learncard", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Has-Next"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(library.router, prefix="/api")
app.include_router(cards.router, prefix="/api")
app.include_router(review.router, prefix="/api")
app.include_router(stats.router, prefix="/api")


@app.exception_handler(Exception)
async def unexpected(request, exc):
    logger.exception("request_failed method=%s path=%s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "服务暂时不可用，请稍后重试"})


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
