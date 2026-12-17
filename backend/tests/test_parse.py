from app.services.parse import build_chunks, split_paragraphs


def test_chunks_align_with_source():
    text = "第一段内容。\n\n第二段内容，稍微长一点。\n\n第三段。"
    chunks = build_chunks(text, size=40, overlap=10)
    assert chunks, "应当至少产生一个块"
    for c in chunks:
        assert text[c.char_start : c.char_end] == c.content


def test_long_paragraph_is_split():
    long_para = "这是一个很长的句子。" * 200  # 2000 字，超过 max_span
    spans = split_paragraphs(long_para, max_span=1200)
    assert len(spans) > 1
    for s, e in spans:
        assert long_para[s:e].strip()


def test_no_tiny_chunks():
    text = "\n\n".join(["段落" + str(i) * 50 for i in range(10)])
    chunks = build_chunks(text, size=300, overlap=50)
    tiny = [c for c in chunks if len(c.content) < 50]
    assert not tiny, f"不应产生碎片块：{[len(c.content) for c in tiny]}"


def test_table_detection():
    text = "姓名 | 学号 | 专业 | 班级\n\n这是一段正常的正文内容，用来对比。"
    chunks = build_chunks(text, size=500)
    assert any(c.is_table for c in chunks)


def test_overlap_reuses_paragraphs_without_stalling():
    text = "aaaa\n\nbb\n\ncccc"
    chunks = build_chunks(text, size=8, overlap=2)
    assert [c.content for c in chunks] == ["aaaa\n\nbb", "bb\n\ncccc"]
    assert all(text[c.char_start:c.char_end] == c.content for c in chunks)


def test_docx_table_does_not_hide_adjacent_text(tmp_path):
    from docx import Document
    from app.services.parse import read_document

    doc = Document()
    doc.add_paragraph("首段")
    row = doc.add_table(rows=1, cols=3).rows[0]
    for cell, value in zip(row.cells, ["甲", "乙", "丙"]):
        cell.text = value
    doc.add_paragraph("末段")
    path = tmp_path / "sample.docx"
    doc.save(path)
    chunks = build_chunks(read_document(path))
    assert [(c.content, c.is_table) for c in chunks] == [
        ("首段", False), ("甲 | 乙 | 丙", True), ("末段", False)
    ]


def test_extract_skips_tables_and_prefers_definitions():
    from app.services.extract import extract

    text = "相反，这个过程可以用其他方法替代。缓存命中率是指请求中直接命中缓存的占比。"
    _, cards = extract(text + "\n\n说明 | 这个参数是指程序可以使用的最大容量。")
    assert len(cards) == 1 and cards[0][2] == "请求中直接命中缓存的占比"


def test_extract_wrapped_lines():
    from app.services.extract import extract

    text = "缓存命中率是指请求中直接\n命中缓存的占比。"
    _, cards = extract(text)
    assert len(cards) == 1 and cards[0][2] == "请求中直接\n命中缓存的占比"


def test_extract_repeated_content():
    from app.services.extract import extract

    text = "缓存命中率是指请求中直接命中缓存的占比。" * 500
    _, cards = extract(text)
    assert len(cards) == 1


def test_extract_heading_joined_with_body():
    from app.services.extract import extract

    _, cards = extract("第一节 复习间隔取决于上一次的评分和连续成功次数。")
    assert cards[0][2] == "上一次的评分和连续成功次数"
