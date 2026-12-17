"""保留原文切片，从陈述句中抽取可核对的填空题。"""
import re

from app.services.parse import ChunkData, build_chunks

MAX_CARDS = 300
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^#{1,6}\s+|^第[一二三四五六七八九十百\d]+[章节篇]")
NUMBER = re.compile(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?(?:\s?(?:%|GB|MB|KB|ms|秒|分钟|小时|天|次|个|年))?")
TERM = re.compile(r"\b[A-Za-z][A-Za-z0-9_-]{2,}\b|[「“《`][^」”》`]{2,22}[」”》`]")
RELATION = re.compile(
    r"是指|指的是|称为|定义为|意味着|用于|取决于|包括|分为|由此可见|因此|从而|导致|"
    r"需要|应当|可以|能够|必须|通常会|采用|主要是|(?<![不还只但或就总也])是(?!否)|"
    r"\b(?:is defined as|refers to|consists of|means|requires|is|are)\s+", re.I
)


CONTEXT = re.compile(r"^(?:相反|但是|不过|因此|此外|例如|比如|最后|这[种个些一点时就样里]|上述|它[们的]|你[也可]|如果你)")
DEFINITION = {"是指", "指的是", "称为", "定义为", "取决于", "分为", "包括", "意味着", "用于"}


def _cloze(sentence: str) -> tuple[int, str, str] | None:
    """优先遮住关系词后的独立成分，保留足够的上下文。"""
    if not 10 <= len(sentence) <= 180 or sentence.endswith(("?", "？", "：", ":")):
        return None
    if "://" in sentence or sentence.count("|") >= 2 or re.search(r"[{}<>]|^\s*[\[\]]", sentence):
        return None
    choices = []
    for match in RELATION.finditer(sentence):
        start = match.end()
        part = re.split(r"[,，。；;！!]|[.]\s", sentence[start:])[0].rstrip(". ")
        if start >= 4 and 3 <= len(part.strip()) <= 48 and len(part) < len(sentence) * .76:
            choices.append((8 if match[0] in DEFINITION else 6, start, start + len(part)))
    for regex, score in [(NUMBER, 5), (TERM, 4)]:
        for m in regex.finditer(sentence):
            if m.group().lower() in {"the", "for", "with", "this", "and", "that", "are", "from", "you"}:
                continue
            if m.group()[0].isdigit() and (m.start() == 0 or len(m.group()) == 1):
                continue
            choices.append((score, m.start(), m.end()))
    # 无显式关系词时，用完整分句作提示，回忆下半句。
    for m in re.finditer(r"[,，、：:]", sentence):
        if m.start() >= 6:
            end = len(sentence.rstrip("。！；;."))
            if 4 <= end - m.end() <= 42:
                choices.append((2, m.end(), end))
    for score, start, end in sorted(choices, key=lambda x: -x[0]):
        answer = sentence[start:end].strip()
        if re.fullmatch(r"第[一二三四五六七八九十\d]+步|这[一两]?点|这样|[他它这那]们?", answer):
            continue
        if not answer or len(sentence) - len(answer) < 7 or sentence.count(answer) > 1:
            continue
        if answer.startswith(("你的", "这个", "这些", "上述")):
            continue
        if answer.count("（") != answer.count("）") or answer.count("(") != answer.count(")"):
            continue
        if CONTEXT.match(sentence) or len(sentence) - len(answer) < 10:
            score -= 2
        if len(answer) > 32 or len(sentence) > 110:
            score -= 1
        suffix = sentence[end:].lstrip()
        question = sentence[:start].rstrip() + " ____" + (" " if suffix[:1].isalnum() else "") + suffix
        return score, question.strip(), answer
    return None


def _split(paragraph: str):
    for sentence in re.split(r"(?<=[。！？；;])|(?<=[.!?])\s+", paragraph):
        if len(sentence) <= 180:
            yield sentence
        else:
            # 转写稿常用逗号代替句号，避免把一整页作为一道题。
            yield from re.split(r"[,，]|\s{2,}", sentence)


def _sentences(lines: list[str]):
    # 部分 PDF 每行都带换行。只连接没有结束标点的正文行。
    paragraph = ""
    for line in lines + [""]:
        item = re.match(r"^\s*(?:[-*+•]|\d+[.)、])\s*", line)
        if not line or item or paragraph.endswith(("。", "！", "？", ".", ";", "；", "：")):
            if paragraph:
                yield from _split(paragraph)
            paragraph = ""
        if item:
            line = line[item.end():]
        if paragraph and paragraph[-1].isascii() and line and line[0].isascii():
            paragraph += " "
        paragraph += line


def extract(text: str) -> tuple[list[ChunkData], list[tuple[int, str, str]]]:
    # 标题独立成段，避免跨章节拼出问题。字符位置始终指向原文。
    starts = [0] + [m.start() for m in re.finditer(r"(?m)^(?:#{1,6}\s+|第[一二三四五六七八九十百\d]+[章节篇])", text) if m.start()]
    chunks = []
    for start, end in zip(starts, starts[1:] + [len(text)]):
        for chunk in build_chunks(text[start:end], size=640, overlap=0):
            chunk.idx = len(chunks)
            chunk.char_start += start
            chunk.char_end += start
            chunks.append(chunk)
    cards = []
    seen = set()
    fence = None
    for chunk in chunks:
        lines = []
        for raw in chunk.content.splitlines():
            line = raw.strip()
            marker = FENCE.match(line)
            if marker:
                if not fence:
                    fence = marker[1]
                elif marker[1] == fence:
                    fence = None
            heading_only = HEADING.match(line) and len(line) < 90 and not re.search(r"[。，；！？.!?]", line)
            if marker or fence or heading_only or line.count("|") >= 2 or " | " in line:
                lines.append("")
            else:
                lines.append(line.lstrip("> "))
        choices = []
        for sentence in _sentences(lines):
            candidate = _cloze(sentence.strip())
            if not candidate or candidate[1] in seen:
                continue
            score, question, answer = candidate
            if answer not in chunk.content:
                # 跨行的答案沿用原文换行，避免卡片和出处不一致。
                wrapped = r"\s*".join(re.escape(ch) for ch in answer if not ch.isspace())
                match = re.search(wrapped, chunk.content)
                if not match:
                    continue
                answer = match[0]
            choices.append((score, question, answer))
        if choices:
            _, question, answer = max(choices, key=lambda c: c[0])
            cards.append((chunk.idx, question, answer))
            seen.add(question)
    if len(cards) > MAX_CARDS:
        # 均匀保留从首章到末章的候选，原文不裁剪。
        cards = [cards[round(i * (len(cards) - 1) / (MAX_CARDS - 1))] for i in range(MAX_CARDS)]
    return chunks, cards
