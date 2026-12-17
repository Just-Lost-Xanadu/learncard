"""用独立测试库和临时上传目录运行构建后的前端。"""
import os
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["REDIS_URL"] = os.environ["TEST_REDIS_URL"]
os.environ["JWT_SECRET"] = uuid4().hex
os.environ["LLM_API_KEY"] = ""

from app.core.config import settings
from app.main import app
from app.tasks.celery_app import celery_app

celery_app.conf.task_always_eager = True
dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
for folder in ("readings", "materials", "assets"):
    app.mount("/" + folder, StaticFiles(directory=dist / folder))


@app.get("/mark.svg")
def icon():
    return FileResponse(dist / "mark.svg")


@app.get("/{route:path}")
def index(route: str):
    return FileResponse(dist / "index.html")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        settings.upload_dir = temp
        uvicorn.run(app, host="127.0.0.1", port=4173, log_level="warning")
