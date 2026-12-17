"""文档解析 + 分块。

设计要点：
- 分块以「段落」为单位，chunk.char_start/char_end 直接是原文切片，
  保证 text[start:end] == chunk.content，溯源天然对齐。
- PDF 提取常把整页连成一段，这里对超长段做二次切分（落在句末）。
- 表格行会被 python-docx 拼成 "a | b | c"，标记 is_table，默认不参与出卡。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings


@dataclass
class ChunkData:
    idx: int
    content: str
    char_start: int
    char_end: int
    is_table: bool


# ---------------------------------------------------------------- 读取

def read_document(path: Path) -> str:
    suffix = path.suffix.lower()

    if suffix == ".docx":
        text = _read_docx(path)
    elif suffix == ".pdf":
        text = _read_pdf(path)
    elif suffix in (".md", ".txt"):
        text = path.read_text(encoding="utf-8-sig")
    else:
        raise ValueError(f"不支持的文件类型：{suffix}")

    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _read_docx(path: Path) -> str:
    from docx import Document as Docx

    doc = Docx(str(path))
    parts: list[str] = []
    from docx.table import Table

    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                cells = [c.text.strip() for c in row.cells]
                if any(cells):
                    parts.append(" | ".join(cells))
        elif block.text.strip():
            parts.append(block.text.strip())
    return "\n\n".join(parts)


def _read_pdf(path: Path) -> str:
    try:
        import fitz  # pymupdf，中文提取更稳
    except ImportError:
        fitz = None
    if fitz is not None:
        with fitz.open(path) as doc:
            return "\n".join(page.get_text("text") for page in doc)

    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((p.extract_text() or "") for p in reader.pages)


# ---------------------------------------------------------------- 分块

def split_paragraphs(text: str, max_span: int = 1200) -> list[tuple[int, int]]:
    raw: list[tuple[int, int]] = []
    pos = 0
    for block in re.split(r"(\n\s*\n)", text):
        if block and not re.fullmatch(r"\n\s*\n", block) and block.strip():
            raw.append((pos, pos + len(block)))
        pos += len(block)

    spans: list[tuple[int, int]] = []
    for s, e in raw:
        if e - s <= max_span:
            spans.append((s, e))
            continue
        i = s
        while i < e:
            j = min(i + max_span, e)
            if j < e:
                cut = max(text.rfind(ch, i, j) for ch in "。！？；\n")
                if cut > i + max_span // 2:
                    j = cut + 1
            spans.append((i, j))
            i = j
    return spans


def _looks_like_table(content: str) -> bool:
    first_lines = content.strip().splitlines()[:3]
    if not first_lines:
        return False
    return any(line.count(" | ") >= 2 for line in first_lines)


def build_chunks(
    text: str,
    size: int | None = None,
    overlap: int | None = None,
) -> list[ChunkData]:
    size = size if size is not None else settings.chunk_size
    overlap = overlap if overlap is not None else settings.chunk_overlap
    if size <= 0 or overlap < 0:
        raise ValueError("分块大小必须为正，重叠长度不能为负")

    spans = split_paragraphs(text, max_span=size)
    tables = [_looks_like_table(text[s:e]) for s, e in spans]
    chunks: list[ChunkData] = []
    i = 0
    while i < len(spans):
        start = spans[i][0]
        j = i
        while j + 1 < len(spans) and tables[j + 1] == tables[i]:
            if spans[j + 1][1] - start > size:
                break
            j += 1
        end = spans[j][1]
        chunks.append(ChunkData(len(chunks), text[start:end], start, end, tables[i]))
        # 仅重用能与下一段一起放入新块的完整段落，确保每块都有新内容。
        nxt = j + 1
        if nxt < len(spans) and not tables[i] and not tables[nxt]:
            next_end = spans[nxt][1]
            while nxt > i + 1:
                candidate = spans[nxt - 1][0]
                if end - candidate > overlap or next_end - candidate > size:
                    break
                nxt -= 1
        i = nxt
    return chunks


def parse_questions(text: str) -> list[tuple[ChunkData, str, str]]:
    """每条问答保留原始位置。任一条格式错误时整批拒绝导入。"""
    result = []
    for idx, (start, end) in enumerate(split_paragraphs(text, max_span=len(text))):
        content = text[start:end]
        match = re.fullmatch(r"问[：:]([^\n]+)\n答[：:](.+)", content, re.S)
        if not match or not all(field.strip() for field in match.groups()) or re.search(
            r"\n问[：:]", content
        ):
            raise ValueError(f"第 {idx + 1} 组格式有误，请用「问：」「答：」分行书写，组间空一行")
        chunk = ChunkData(idx, content, start, end, False)
        result.append((chunk, match[1].strip(), match[2].strip()))
    return result
