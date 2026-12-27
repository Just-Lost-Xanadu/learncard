"""运行接口测试时，在指定的 PostgreSQL 库中创建独立的临时 schema。"""

import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main
from app.api import documents
from app.core.config import settings
from app.db import get_db
from app.tasks import pipeline


def test_openapi():
    assert "/api/documents/{document_id}/stream" in main.app.openapi()["paths"]


@pytest.fixture
def client(monkeypatch, tmp_path, request):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("需要配置 TEST_DATABASE_URL")
    schema = "test_" + uuid4().hex
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    def database():
        with factory() as session:
            yield session

    def enqueue(doc_id, attempt):
        pipeline.process_document.run(doc_id, attempt)
        return SimpleNamespace(id="test")

    def generate(*args):
        return [None, {"question": 12}, {"question": "什么是间隔复习？",
                "answer": "逐步延长两次复习之间的时间。"}]

    def unavailable(*args, **kwargs):
        raise RedisConnectionError()

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(settings, "llm_api_key", "test")
    monkeypatch.setattr(settings, "jwt_secret", uuid4().hex)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(documents, "SessionLocal", factory)
    monkeypatch.setattr(pipeline, "SessionLocal", factory)
    monkeypatch.setattr(pipeline, "generate_cards", generate)
    if "worker" not in request.fixturenames:
        monkeypatch.setattr(pipeline.process_document, "delay", enqueue)
        monkeypatch.setattr(pipeline.rds, "set", unavailable)
        monkeypatch.setattr(pipeline.rds, "get", unavailable)
    monkeypatch.setitem(main.app.dependency_overrides, get_db, database)
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        with TestClient(main.app) as client:
            login = {"email": "reader@example.com", "password": uuid4().hex}
            assert client.post("/api/auth/register", json=login).status_code == 201
            token = client.post("/api/auth/login", json=login).json()["access_token"]
            client.headers["Authorization"] = f"Bearer {token}"
            yield client
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def upload(client, mode="exam"):
    return client.post("/api/documents", data={"mode": mode},
                       files={"file": ("note.txt", "逐步延长两次复习之间的时间。")})


def test_document_lifecycle(client):
    doc_id = upload(client).json()["document_id"]
    path = f"/api/documents/{doc_id}"
    assert upload(client).status_code == 409
    assert client.get(path).json()["status"] == "done"
    assert "event: done" in client.get(path + "/stream").text
    assert not pipeline.process_document.run(doc_id)["ok"]
    card, = client.get(path + "/cards").json()
    item = f"/api/cards/{card['id']}"
    source = client.get(item + "/source").json()
    assert source["content"] == card["answer"]
    assert source["chunk_id"] == card["source_chunk_id"]
    assert client.patch(item, json={"answer": "   "}).status_code == 422
    assert client.patch(item, json={"answer": "修改后的答案"}).json()["edited_by_user"]
    assert client.delete(item).status_code == 204
    assert client.get(path).json()["card_count"] == 0
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


def test_concurrent_review(client):
    upload(client)
    card, = client.get("/api/review/next").json()["cards"]

    def submit(rating):
        return client.post("/api/review/submit", json={
            "card_id": card["id"], "rating": rating,
        }).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, [4, 5])) == [200, 409]
    stats = client.get("/api/stats").json()
    assert stats["due_today"] == 0
    assert stats["daily"][-1]["reviewed"] == 1
    assert stats["streak_days"] == 1


def test_outline(client):
    doc_id = upload(client, "template").json()["document_id"]
    assert "间隔复习" in client.get(f"/api/documents/{doc_id}/outline.md").text
    assert client.get("/api/review/next").json()["due_total"] == 0


def test_queue_failure(client, monkeypatch):
    def reject(doc_id, attempt):
        raise RedisConnectionError()

    monkeypatch.setattr(pipeline.process_document, "delay", reject)
    assert upload(client).status_code == 503
    doc, = client.get("/api/documents").json()
    assert doc["status"] == "failed"
    assert "event: error" in client.get(f"/api/documents/{doc['id']}/stream").text


@pytest.fixture
def worker(client, monkeypatch):
    from celery.contrib.testing.worker import start_worker

    url = os.getenv("TEST_REDIS_URL")
    if not url or url != settings.redis_url:
        pytest.skip("请将 REDIS_URL 和 TEST_REDIS_URL 指向同一个测试实例")
    queue = "test_" + uuid4().hex
    app = pipeline.celery_app
    monkeypatch.setattr(pipeline, "PROGRESS_KEY", queue + ":{doc_id}:{attempt}")
    monkeypatch.setattr(app.conf, "task_default_queue", queue)
    with start_worker(app, pool="solo", queues=[queue], perform_ping_check=False):
        yield


def test_background_processing(client, worker):
    response = upload(client).json()
    task = pipeline.celery_app.AsyncResult(response["task_id"])
    assert task.get(timeout=10) == {"ok": True, "card_count": 1}
    task.forget()
    doc_id = response["document_id"]
    assert pipeline.get_progress(doc_id, 1)["stage"] == "done"
    assert client.get(f"/api/documents/{doc_id}").json()["card_count"] == 1


def test_partial_generation_and_context(client, monkeypatch):
    def generate(text, *args):
        if text.startswith("乙"):
            raise TimeoutError()
        return [{"question": "如何安排复习？", "answer": "逐步延长两次复习之间的时间。"}]

    monkeypatch.setattr(pipeline, "generate_cards", generate)
    text = "甲" * 700 + "\n\n" + "乙" * 500
    response = client.post("/api/documents", files={"file": ("note.txt", text)})
    path = "/api/documents/" + str(response.json()["document_id"])
    assert "结果不完整" in client.get(path).json()["error_msg"]
    card, = client.get(path + "/cards").json()
    source = client.get(f"/api/cards/{card['id']}/source").json()
    assert source["before"] == ""
    assert source["after"] == "乙" * 120


def test_local_import(client, monkeypatch):
    def unexpected(*args):
        pytest.fail("本地导入不应请求模型")

    monkeypatch.setattr(settings, "llm_api_key", "")
    assert upload(client).status_code == 503
    monkeypatch.setattr(pipeline, "generate_cards", unexpected)
    text = "问：太阳从哪边升起？\n答：东方。\n\n问：从哪边落下？\n答：西方。"
    result = client.post("/api/documents", data={"mode": "import"},
                         files={"file": ("qa.txt", text)})
    path = f"/api/documents/{result.json()['document_id']}"
    cards = client.get(path + "/cards").json()
    assert [c["answer"] for c in cards] == ["东方。", "西方。"]
    assert client.get(path).json()["card_count"] == 2
    assert client.get("/api/review/next").json()["due_total"] == 2
    chunks = client.get(path + "/chunks").json()
    assert [c["source_chunk_id"] for c in cards] == [c["id"] for c in chunks]


def test_bad_import(client):
    result = client.post("/api/documents", data={"mode": "import"},
                         files={"file": ("qa.txt", "问：甲\n答：乙\n\n问：丙")})
    path = f"/api/documents/{result.json()['document_id']}"
    assert "第 2 组" in client.get(path).json()["error_msg"]
    assert client.get(path + "/cards").json() == []


def test_document_length_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "max_doc_chars", 5)
    doc_id = upload(client).json()["document_id"]
    doc = client.get(f"/api/documents/{doc_id}").json()
    assert doc["status"] == "failed"
    assert "拆分" in doc["error_msg"]
    assert doc["card_count"] == 0


MATERIALS = Path(__file__).resolve().parents[2] / "frontend/public/materials"


def test_material_catalog():
    from app.services.parse import parse_questions, read_document

    catalog = json.loads((MATERIALS / "catalog.json").read_text(encoding="utf-8"))
    assert sorted(p.stem for p in MATERIALS.glob("*.txt")) == sorted(p["id"] for p in catalog)
    sources = (MATERIALS / "sources.md").read_text(encoding="utf-8")
    questions = set()
    for pack in catalog:
        text = read_document(MATERIALS / (pack["id"] + ".txt"))
        assert len(text) <= settings.max_doc_chars
        items = parse_questions(text)
        assert len(items) == pack["count"]
        for chunk, question, answer in items:
            assert question not in questions and len(answer) >= 20
            questions.add(question)
            assert text[chunk.char_start:chunk.char_end] == chunk.content
    assert sources.count("https://developer.mozilla.org/zh-CN/docs/") == len(questions)


def test_material_import_queue(client, worker, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    catalog = json.loads((MATERIALS / "catalog.json").read_text(encoding="utf-8"))
    jobs = []
    for pack in catalog:
        path = MATERIALS / (pack["id"] + ".txt")
        response = client.post("/api/documents", data={"mode": "import"},
                               files={"file": (path.name, path.read_bytes())})
        assert response.status_code == 201
        jobs.append((pack, response.json()))
    for pack, job in jobs:
        task = pipeline.celery_app.AsyncResult(job["task_id"])
        assert task.get(timeout=30) == {"ok": True, "card_count": pack["count"]}
        task.forget()
        base = "/api/documents/" + str(job["document_id"])
        chunks = {item["id"]: item for item in client.get(base + "/chunks").json()}
        cards = client.get(base + "/cards").json()
        assert len(cards) == len(chunks) == pack["count"]
        for card in cards:
            source = chunks[card["source_chunk_id"]]
            assert card["question"] in source["content"] and card["answer"] in source["content"]

    total = sum(pack["count"] for pack in catalog)
    assert client.get("/api/stats").json()["due_today"] == total
    first = client.get("/api/review/next?limit=30").json()["cards"]
    for card in first:
        assert client.post("/api/review/submit", json={"card_id": card["id"], "rating": 4}).is_success
    second = client.get("/api/review/next?limit=30").json()
    assert len(first) == len(second["cards"]) == 30
    assert second["due_total"] == total - 30
    assert not {c["id"] for c in first}.intersection(c["id"] for c in second["cards"])


def test_full_last_page_has_no_next_page(client):
    upload(client)
    url = "/api/documents?size=1"
    assert client.get(url).headers.get("x-has-next") == "false"
    assert client.post("/api/documents", data={"mode": "exam"},
                       files={"file": ("second.txt", "另一份资料")}).is_success
    first = client.get(url)
    second = client.get(url + "&page=2")
    assert first.headers["x-has-next"] == "true"
    assert second.headers["x-has-next"] == "false"
    assert len(first.json()) == len(second.json()) == 1
    assert first.json()[0]["id"] != second.json()[0]["id"]
    assert client.get(url + "&q=second").headers["x-has-next"] == "false"


def test_decks_search_and_position(client):
    deck = client.post("/api/decks", json={"name": " 阅读 "}).json()
    assert deck["name"] == "阅读"
    assert client.post("/api/decks", json={"name": "阅读"}).status_code == 409
    deck_url = "/api/decks/" + str(deck["id"])
    assert client.patch(deck_url, json={"name": "随笔"}).json()["name"] == "随笔"
    doc_id = upload(client).json()["document_id"]
    base = "/api/documents/" + str(doc_id)
    assert client.patch(base + "/deck", json={"deck_id": deck["id"]}).status_code == 204
    assert len(client.get("/api/documents", params={"deck_id": deck["id"], "q": "NotE", "state": "done"}).json()) == 1
    for params in ({"q": "%"}, {"q": "_"}, {"state": "active"}, {"deck_id": 0}):
        assert client.get("/api/documents", params=params).json() == []
    assert client.delete(deck_url).status_code == 204
    assert client.get(base).json()["deck_id"] is None
    chunk, = client.get(base + "/chunks").json()
    assert client.put(base + "/position", json={"chunk_id": chunk["id"]}).status_code == 204
    assert client.get("/api/recent").json()[0]["id"] == doc_id
    assert client.delete(base).status_code == 204
    assert client.get("/api/recent").json() == []


def test_extract_and_supplement(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    text = "# 标题\n\n| 记录 | 次数 |\n|---|---|\n| 甲 | 12 |\n\n```\n列表可以被任意修改，这部分只做展示。\n```"
    res = client.post("/api/documents", data={"mode": "extract"}, files={"file": ("表.md", text)})
    base = "/api/documents/" + str(res.json()["document_id"])
    assert client.get(base).json()["status"] == "done"
    assert client.get(base + "/cards").json() == []
    chunk = next(c for c in client.get(base + "/chunks").json() if "12" in c["content"])
    payload = {"question": "甲的次数？", "answer": "12", "chunk_id": chunk["id"]}
    assert client.post(base + "/cards", json={**payload, "chunk_id": -1}).status_code == 404
    card = client.post(base + "/cards", json=payload).json()
    assert client.get(base).json()["card_count"] == 1
    assert card["source_chunk_id"] == chunk["id"]
    assert client.get("/api/stats").json()["unseen"] == 1
    assert client.put("/api/stats/goal", json={"daily_goal": 0}).status_code == 422
    assert client.put("/api/stats/goal", json={"daily_goal": 8}).is_success
    assert client.post("/api/review/submit", json={"card_id": card["id"], "rating": 4}).is_success
    stats = client.get("/api/stats").json()
    assert stats["daily_goal"] == 8
    assert len(stats["heatmap"]) == 182 and stats["heatmap"][-7:] == stats["daily"]
    assert stats["heatmap"][-1]["reviewed"] == stats["learning"] == 1
    assert stats["unseen"] == stats["consolidating"] == stats["mastered"] == 0
    assert client.get("/api/recent").json()[0]["idx"] == chunk["idx"]

    login = client.post("/api/auth/register", json={"email": "second@example.com", "password": uuid4().hex})
    client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
    assert client.get("/api/stats").json()["daily_goal"] == 20
    assert client.get("/api/recent").json() == []
    assert client.post(base + "/cards", json=payload).status_code == 404


def test_long_readings(client, worker, monkeypatch):
    from app.services.parse import read_document

    monkeypatch.setattr(settings, "llm_api_key", "")
    directory = MATERIALS.parent / "readings"
    packs = json.loads((directory / "catalog.json").read_text(encoding="utf-8"))
    assert max(pack["count"] for pack in packs) > 50000
    for pack in packs:
        path = directory / (pack["id"] + ".md")
        text = read_document(path)
        assert len(text) == pack["count"]
        response = client.post("/api/documents", files={"file": (path.name, path.read_bytes())},
                               data={"mode": "extract"}).json()
        task = pipeline.celery_app.AsyncResult(response["task_id"])
        assert task.get(timeout=30)["ok"]
        task.forget()
        base = "/api/documents/" + str(response["document_id"])
        doc = client.get(base).json()
        assert doc["char_count"] == len(text) and doc["card_count"] > 0
        chunks = {c["id"]: c for c in client.get(base + "/chunks").json()}
        pos = 0
        for chunk in chunks.values():
            assert not text[pos:chunk["char_start"]].strip()
            assert text[chunk["char_start"]:chunk["char_end"]] == chunk["content"]
            pos = chunk["char_end"]
        assert pos == len(text)
        for card in client.get(base + "/cards").json():
            assert "____" in card["question"]
            assert card["answer"] in chunks[card["source_chunk_id"]]["content"]


def test_extract_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "max_extract_chars", 20)
    result = client.post("/api/documents", files={"file": ("note.txt", "字" * 21)}, data={"mode": "extract"})
    doc = client.get("/api/documents/" + str(result.json()["document_id"])).json()
    assert doc["status"] == "failed" and "20" in doc["error_msg"]


def test_full_length_lecture(client, worker, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    raw = "".join(f"课堂记录第{i}次窗口大小取决于数据到达速度和处理时延，" for i in range(9000))
    text = raw[:200000]
    result = client.post("/api/documents", data={"mode": "extract"},
                         files={"file": ("课堂转写.txt", text)}).json()
    task = pipeline.celery_app.AsyncResult(result["task_id"])
    assert task.get(timeout=30)["ok"]
    task.forget()
    base = "/api/documents/" + str(result["document_id"])
    doc = client.get(base).json()
    chunks = client.get(base + "/chunks").json()
    assert doc["char_count"] == 200000
    assert "".join(c["content"] for c in chunks) == text
    assert 0 < doc["card_count"] <= 300
    assert client.get("/api/stats").json()["due_today"] == doc["card_count"]


def test_local_office_documents(client, monkeypatch):
    from io import BytesIO

    from docx import Document
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    monkeypatch.setattr(settings, "llm_api_key", "")
    doc = Document()
    doc.add_heading("随堂记录", 1)
    doc.add_paragraph("本次实验的完成时间取决于实验数据的采集速度。")
    doc.add_table(rows=1, cols=3).cell(0, 0).text = "实验记录"
    word = BytesIO()
    doc.save(word)

    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
    })
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 40 720 Td (Review planning requires a realistic schedule.) Tj ET")
    page[NameObject("/Contents")] = stream
    pdf = BytesIO()
    writer.write(pdf)

    for file, data, expected in [("note.docx", word, "实验数据的采集速度"), ("note.pdf", pdf, "a realistic schedule")]:
        result = client.post("/api/documents", data={"mode": "extract"},
                             files={"file": (file, data.getvalue())})
        base = "/api/documents/" + str(result.json()["document_id"])
        doc = client.get(base).json()
        assert doc["status"] == "done"
        card, = client.get(base + "/cards").json()
        assert card["answer"] == expected


def test_preview_and_filtered_review(client):
    deck = client.post("/api/decks", json={"name": "系统设计"}).json()["id"]
    text = "# 概念\n缓存命中率是指请求中直接命中缓存的占比。\n# 代价\n系统的性能取决于数据库访问次数。"
    result = client.post("/api/documents", data={"mode": "extract", "preview": True,
                         "card_limit": 1, "deck_id": deck}, files={"file": ("课堂.md", text)})
    doc = result.json()["document_id"]
    path = f"/api/documents/{doc}"
    card, = client.get(path + "/cards").json()
    assert card["next_review_at"] is None
    assert client.get("/api/stats").json()["total_cards"] == 0
    assert client.get("/api/review/next").json()["due_total"] == 0
    assert client.get("/api/review/scopes").json()["documents"][0]["id"] == doc
    payload = {"card_ids": [card["id"]], "active": True}
    assert client.put(path + "/enrollment", json={**payload, "card_ids": [card["id"], -1]}).status_code == 404
    assert client.put(path + "/enrollment", json=payload).status_code == 204
    url = "/api/review/next"
    assert client.get(url, params={"document_id": doc, "deck_id": deck}).json()["due_total"] == 1
    assert client.get(url, params={"deck_id": 0}).json()["due_total"] == 0
    assert client.get(url, params={"favorites": True}).json()["due_total"] == 0
    assert client.put(f"/api/cards/{card['id']}/favorite", json={"favorite": True}).json()["favorite"]
    assert client.get(url, params={"favorites": True}).json()["due_total"] == 1
    assert client.get(url, params={"difficult": True}).json()["due_total"] == 0
    rating = {"card_id": card["id"], "rating": 4}
    assert client.post("/api/review/submit", json=rating).is_success
    due = client.get(path + "/cards").json()[0]["next_review_at"]
    for active in (False, True):
        assert client.put(path + "/enrollment", json={**payload, "active": active}).is_success
        assert client.get(path + "/cards").json()[0]["next_review_at"] == due
        assert client.post("/api/review/submit", json=rating).status_code == 409


def test_retry_ignores_previous_attempt_progress(client, monkeypatch):
    cache = {}
    monkeypatch.setattr(pipeline.rds, "set", lambda key, value, ex: cache.update({key: value}))
    monkeypatch.setattr(pipeline.rds, "get", cache.get)
    monkeypatch.setattr(pipeline.process_document, "delay", lambda *args: SimpleNamespace(id="queued"))
    doc_id = upload(client).json()["document_id"]
    base = f"/api/documents/{doc_id}"

    def cancel_and_retry(*args):
        assert client.post(base + "/cancel").is_success
        assert client.post(base + "/retry").is_success
        return [{"question": "什么是间隔复习？", "answer": "逐步延长两次复习之间的时间。"}]

    monkeypatch.setattr(pipeline, "generate_cards", cancel_and_retry)
    assert not pipeline.process_document.run(doc_id, 1)["ok"]
    assert client.get(base).json()["status"] == "pending"
    # 让第二次轮询仍在排队，第三次取消以正常结束测试流。
    import asyncio
    sleeps = []

    async def advance(_):
        sleeps.append(1)
        if len(sleeps) == 2:
            with pipeline.SessionLocal() as db:
                db.get(pipeline.Document, doc_id).status = "cancelled"
                db.commit()

    monkeypatch.setattr(documents, "asyncio", SimpleNamespace(to_thread=asyncio.to_thread, sleep=advance))
    stream = client.get(base + "/stream").text
    assert "pending" in stream and "cancelled" in stream
    assert "generating" not in stream


def test_cancel_during_generation_and_retry(client, monkeypatch):
    original = pipeline.generate_cards
    monkeypatch.setattr(pipeline.process_document, "delay", lambda *args: SimpleNamespace(id="queued"))
    doc_id = upload(client).json()["document_id"]
    base = f"/api/documents/{doc_id}"

    def interrupted(*args):
        assert client.post(base + "/cancel").json()["status"] == "cancelled"
        assert "cancelled" in client.get(base + "/stream").text
        assert client.post(base + "/retry").is_success
        return original(*args)

    monkeypatch.setattr(pipeline, "generate_cards", interrupted)
    assert not pipeline.process_document.run(doc_id, 1)["ok"]
    assert client.get(base + "/cards").json() == []
    assert client.get(base + "/chunks").json() == []
    assert client.get(base).json()["attempt"] == 2
    assert client.post(base + "/retry").status_code == 409
    monkeypatch.setattr(pipeline, "generate_cards", original)
    assert pipeline.process_document.run(doc_id, 2)["ok"]
    assert client.get(base).json()["card_count"] == 1
    assert client.post(base + "/retry").status_code == 409
    assert client.post(base + "/cancel").status_code == 409


def test_stale_task_recovery(client, monkeypatch):
    from datetime import datetime, timezone, timedelta
    monkeypatch.setattr(pipeline.process_document, "delay", lambda *args: SimpleNamespace(id="queued"))
    doc_id = upload(client).json()["document_id"]
    with pipeline.SessionLocal() as db:
        doc = db.get(pipeline.Document, doc_id)
        doc.updated_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    assert client.get("/api/documents?state=failed").json()[0]["id"] == doc_id
    assert client.post(f"/api/documents/{doc_id}/retry").is_success
    assert not pipeline.process_document.run(doc_id, 1)["ok"]
    assert pipeline.process_document.run(doc_id, 2)["ok"]


def test_guest_isolation_and_registration(client):
    def open_guest():
        created = client.post("/api/auth/guest")
        assert created.status_code == 201
        client.headers["Authorization"] = "Bearer " + created.json()["access_token"]
        return client.headers["Authorization"]

    first = open_guest()
    profile = client.get("/api/me").json()
    assert profile["is_guest"] and profile["guest_expires_at"] and not profile["model_enabled"]
    docs = client.get("/api/documents").json()
    assert len(docs) == 1 and docs[0]["status"] == "done"
    doc_id = docs[0]["id"]
    cards = client.get("/api/review/next").json()["cards"]
    assert len(cards) == 3
    assert client.post("/api/review/submit", json={"card_id": cards[0]["id"], "rating": 4}).status_code == 200
    assert upload(client).status_code == 403
    assert upload(client, "extract").status_code == 201
    assert client.post("/api/auth/claim", json={"email": "reader@example.com", "password": "example"}).status_code == 409
    assert client.get("/api/me").json()["is_guest"]

    open_guest()
    assert client.get(f"/api/documents/{doc_id}").status_code == 404
    assert client.delete(f"/api/documents/{doc_id}").status_code == 404
    assert client.get("/api/review/next").json()["due_total"] == 3
    assert client.post("/api/review/submit", json={"card_id": cards[0]["id"], "rating": 3}).status_code == 404
    client.headers["Authorization"] = first
    body = {"email": "new@example.com", "password": uuid4().hex}
    saved = client.post("/api/auth/claim", json=body)
    assert saved.status_code == 201
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/claim", json=body).status_code == 401
    client.headers["Authorization"] = "Bearer " + saved.json()["access_token"]
    account = client.get("/api/me").json()
    assert not account["is_guest"] and account["id"] == profile["id"]
    assert account["model_enabled"] and account["email"] == body["email"]
    assert client.post("/api/auth/claim", json=body).status_code == 409
    assert client.get("/api/stats").json()["daily"][-1]["reviewed"] == 1
    assert client.post("/api/auth/login", json=body).status_code == 200
    assert len(client.get("/api/documents").json()) == 2


def test_guest_limits_and_expiry(client, tmp_path):
    from datetime import datetime, timedelta, timezone
    from app.models import User, Document

    regular = client.headers["Authorization"]
    token = client.post("/api/auth/guest").json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    uid = client.get("/api/me").json()["id"]
    assert client.post("/api/documents", data={"mode": "extract"}, files={
        "file": ("large.txt", b"x" * (5 * 1024 * 1024 + 1))}).status_code == 413
    for i in range(5):
        assert client.post("/api/documents", data={"mode": "extract"}, files={
            "file": ("sample.txt", f"复习间隔为 {i + 1} 天。")}).status_code == 201
    assert upload(client, "extract").status_code == 429
    assert len(list((tmp_path / str(uid)).glob("*"))) == 5
    with documents.SessionLocal() as db:
        db.get(User, uid).guest_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/guest").status_code == 201
    with documents.SessionLocal() as db:
        assert db.get(User, uid) is None
        assert db.query(Document).filter_by(user_id=uid).count() == 0
    assert not list((tmp_path / str(uid)).glob("*"))
    client.headers["Authorization"] = regular
    assert client.get("/api/me").status_code == 200


def test_personal_deepseek_flow(client, monkeypatch):
    import httpx
    from app.models import User
    from app.services import deepseek
    from app.generation import llm

    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "llm_base_url", "https://example.invalid")
    first = client.headers["Authorization"]
    uid = client.get("/api/me").json()["id"]
    url = "/api/me/deepseek"
    key = "sk-" + uuid4().hex
    calls = []

    def verify(url, headers, **kwargs):
        assert url == deepseek.ENDPOINT + "/models" and not kwargs["follow_redirects"]
        request = httpx.Request("GET", url)
        if headers["Authorization"] != "Bearer " + key:
            return httpx.Response(401, request=request, text=key)
        return httpx.Response(200, request=request, json={"data": [{"id": deepseek.MODEL}]})

    monkeypatch.setattr(deepseek.httpx, "get", verify)
    assert client.put(url, json={"api_key": "abc"}).status_code == 400
    result = client.put(url, json={"api_key": " " + key + " "})
    assert result.is_success and result.json()["personal_key"] and result.json()["model_enabled"]
    assert key not in result.text and key not in client.get("/api/me").text
    with documents.SessionLocal() as db:
        saved = db.get(User, uid).deepseek_key
        assert key not in saved and deepseek.key_store(uid).decrypt(saved.encode()).decode() == key
    failed = client.put(url, json={"api_key": "sk-" + uuid4().hex})
    assert failed.status_code == 400 and key not in failed.text

    def reply(request):
        calls.append((str(request.url), request.headers["Authorization"], json.loads(request.content)["model"]))
        content = json.dumps({"cards": [{"question": "怎样安排复习？", "answer": "逐步延长两次复习之间的时间。"}]})
        return httpx.Response(200, json={"choices": [{"index": 0, "message": {"role":"assistant", "content":content}}]})

    real_client = httpx.Client
    monkeypatch.setattr(llm, "httpx", SimpleNamespace(Client=lambda **kw: real_client(transport=httpx.MockTransport(reply), **kw)))
    monkeypatch.setattr(pipeline, "generate_cards", llm.generate_cards)
    doc_id = upload(client).json()["document_id"]
    assert client.get(f"/api/documents/{doc_id}").json()["card_count"] == 1
    assert calls == [(deepseek.ENDPOINT + "/chat/completions", "Bearer " + key, deepseek.MODEL)]

    other = client.post("/api/auth/register", json={"email":"other@example.com","password":uuid4().hex})
    client.headers["Authorization"] = "Bearer " + other.json()["access_token"]
    assert not client.get("/api/me").json()["model_enabled"]
    assert upload(client).status_code == 503
    assert client.delete(url).is_success
    guest = client.post("/api/auth/guest")
    client.headers["Authorization"] = "Bearer " + guest.json()["access_token"]
    assert client.put(url, json={"api_key": key}).status_code == 403
    assert client.delete(url).status_code == 403
    client.headers["Authorization"] = first
    assert client.get("/api/me").json()["personal_key"]
    assert not client.delete(url).json()["model_enabled"]
    with documents.SessionLocal() as db:
        assert db.get(User, uid).deepseek_key is None


def test_deepseek_removed_while_pending(client, monkeypatch):
    from app.api import auth
    monkeypatch.setattr(auth, "verify_key", lambda key: None)
    monkeypatch.setattr(pipeline.process_document, "delay", lambda *args: SimpleNamespace(id="queued"))
    monkeypatch.setattr(pipeline, "generate_cards", lambda *args: pytest.fail("密钥删除后不应改用共享密钥"))
    url = "/api/me/deepseek"
    assert client.put(url, json={"api_key": "sk-" + uuid4().hex}).is_success
    doc_id = upload(client).json()["document_id"]
    assert client.delete(url).json()["model_enabled"]
    assert "配置已变更" in pipeline.process_document.run(doc_id)["error"]
