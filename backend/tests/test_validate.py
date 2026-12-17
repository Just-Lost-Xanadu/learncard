from app.services.generate import similar, validate


def test_reject_missing_question_mark():
    ok, reason = validate({"question": "什么是Flink", "answer": "分布式实时计算引擎，低延迟高吞吐"}, [], [])
    assert not ok and "问号" in reason


def test_reject_pronoun():
    ok, reason = validate(
        {"question": "根据上文，作者想说明什么？", "answer": "说明压缩算法很重要且有必要"},
        [],
        [],
    )
    assert not ok and "指代词" in reason


def test_reject_short_answer():
    ok, reason = validate({"question": "Flink 是什么？", "answer": "引擎"}, [], [])
    assert not ok and "答案过短" in reason


def test_accept_good_card():
    ok, _ = validate(
        {"question": "Flink 具备哪些特性？", "answer": "低延迟、高吞吐、强一致性，适配实时处理诉求。"},
        [],
        [],
    )
    assert ok


def test_reject_duplicate_question():
    prev_q = ["Flink 具备哪些特性？"]
    prev_a = ["低延迟、高吞吐、强一致性，适配实时处理诉求。"]
    ok, reason = validate(
        {"question": "Flink 具备哪些特性？", "answer": "低延迟高吞吐和强一致性，适合实时处理。"},
        prev_q,
        prev_a,
    )
    assert not ok and "重复" in reason


def test_glossary_skips_question_dedup():
    prev_q = ["Apache Flink 是什么？"]
    ok, _ = validate(
        {"question": "Kafka 是什么？", "answer": "分布式消息队列，用于高吞吐实时数据采集。"},
        prev_q,
        [],
        mode="glossary",
    )
    assert ok


def test_template_allows_non_question():
    ok, _ = validate(
        {"question": "1. 设计背景与目标", "answer": "说明研究背景与可衡量的设计目标。"},
        [],
        [],
        mode="template",
    )
    assert ok


def test_similar_scores():
    assert similar("Flink 是什么？", "Flink 是什么？") > 0.95
    assert similar("Flink 是什么？", "Kafka 是什么？") < 0.8


def test_completion_response(monkeypatch):
    import json

    import httpx
    from openai import OpenAI

    from app.generation import llm

    def reply(request):
        data = json.loads(request.content)
        assert "间隔复习" in data["messages"][0]["content"]
        assert request.url.path == "/chat/completions"
        output = {"cards": [{"question": "怎么复习？", "answer": "分散在不同时间进行复习。"}]}
        content = "```" + "json\n" + json.dumps(output) + "\n" + "```"
        return httpx.Response(200, json={
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}]
        })

    with httpx.Client(transport=httpx.MockTransport(reply)) as transport:
        client = OpenAI(api_key="test", base_url="https://example.invalid", http_client=transport)
        monkeypatch.setattr(llm, "_client", client)
        card, = llm.generate_cards("间隔复习", "exam")
        assert card["question"] == "怎么复习？"
