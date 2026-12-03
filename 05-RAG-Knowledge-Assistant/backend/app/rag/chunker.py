"""Split a lesson into heading-aware chunks of roughly 200-350 words.

Rules:
- Chunks never cross a heading unless the current chunk is still small, so short
  sections are merged with the next one instead of becoming tiny chunks.
- A fenced code block (and the ```output block right after it) is never split and
  stays in the same chunk as the sentence that introduces it.
- When a long section is split, the next chunk starts with the last few words of the
  previous one (small overlap) so a sentence on the boundary is not lost.
"""

import re
from dataclasses import dataclass

from app.rag.models import Chunk, Lesson

HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

MAX_WORDS = 350
MIN_WORDS = 200
OVERLAP_WORDS = 40
INTRO_HEADING = "Introduction"


@dataclass
class Block:
    text: str
    heading: str
    is_code: bool = False
    is_heading: bool = False

    @property
    def words(self) -> int:
        return len(self.text.split())


def word_count(text: str) -> int:
    return len(text.split())


def _split_long_prose(text: str, max_words: int) -> list[str]:
    """Split an oversized paragraph or table into pieces under max_words."""
    units = text.splitlines() if "\n" in text else SENTENCE_END.split(text)
    pieces: list[str] = []
    current: list[str] = []
    for unit in units:
        if current and word_count(" ".join(current + [unit])) > max_words:
            pieces.append("\n".join(current) if "\n" in text else " ".join(current))
            current = []
        current.append(unit)
    if current:
        pieces.append("\n".join(current) if "\n" in text else " ".join(current))
    return pieces


def split_blocks(body: str, max_words: int = MAX_WORDS) -> list[Block]:
    """Turn Markdown into ordered blocks: headings, code fences and prose paragraphs."""
    blocks: list[Block] = []
    path: dict[int, str] = {}
    heading = INTRO_HEADING
    paragraph: list[str] = []
    code: list[str] = []
    in_code = False

    def flush_paragraph() -> None:
        text = "\n".join(paragraph).strip()
        paragraph.clear()
        if not text:
            return
        if word_count(text) > max_words:
            blocks.extend(Block(piece, heading) for piece in _split_long_prose(text, max_words))
        else:
            blocks.append(Block(text, heading))

    for line in body.splitlines():
        if in_code:
            code.append(line)
            if FENCE.match(line):
                in_code = False
                text = "\n".join(code)
                code.clear()
                previous = blocks[-1] if blocks else None
                # Attach ```output to the code that produced it, and code to "...like this:" lines.
                if previous and not previous.is_heading and previous.heading == heading and (
                    text.lstrip().startswith("```output") and previous.is_code
                    or not previous.is_code and previous.text.rstrip().endswith(":")
                ):
                    previous.text = f"{previous.text}\n\n{text}"
                    previous.is_code = True
                else:
                    blocks.append(Block(text, heading, is_code=True))
            continue
        if FENCE.match(line):
            flush_paragraph()
            in_code = True
            code.append(line)
            continue
        match = HEADING.match(line)
        if match:
            flush_paragraph()
            level = len(match.group(1))
            path = {lvl: text for lvl, text in path.items() if lvl < level}
            path[level] = match.group(2).strip()
            heading = " > ".join(path[lvl] for lvl in sorted(path) if lvl > 1) or path[level]
            blocks.append(Block(f"{match.group(1)} {match.group(2).strip()}", heading, is_heading=True))
            continue
        if line.strip():
            paragraph.append(line)
        else:
            flush_paragraph()
    flush_paragraph()
    if code:  # unclosed fence: keep the text anyway
        blocks.append(Block("\n".join(code), heading, is_code=True))
    return blocks


def _overlap(block: Block, size: int) -> str:
    if block.is_code or block.is_heading or size <= 0:
        return ""
    words = block.text.split()
    return "... " + " ".join(words[-size:]) if len(words) > size else block.text


def chunk_lesson(
    lesson: Lesson,
    max_words: int = MAX_WORDS,
    min_words: int = MIN_WORDS,
    overlap_words: int = OVERLAP_WORDS,
) -> list[Chunk]:
    """Split one lesson into chunks with citation metadata."""
    groups: list[tuple[str, list[str]]] = []  # (heading, block texts)
    current: list[Block] = []
    words = 0

    def flush() -> Block | None:
        """Emit the current chunk. Headings with no content yet move on to the next chunk."""
        nonlocal words
        trailing: list[Block] = []
        while current and current[-1].is_heading:
            trailing.insert(0, current.pop())
        if any(not b.is_heading for b in current):
            first = next(b for b in current if not b.is_heading)
            groups.append((first.heading, [b.text for b in current]))
        last = current[-1] if current else None
        current[:] = trailing
        words = sum(b.words for b in trailing)
        return last

    for block in split_blocks(lesson.body, max_words):
        if block.is_heading:
            if words >= min_words:
                flush()
            elif words + block.words > max_words:
                flush()
            current.append(block)
            words += block.words
            continue
        if current and words + block.words > max_words and any(not b.is_heading for b in current):
            last = flush()
            if last is not None and last.heading == block.heading:
                tail = _overlap(last, overlap_words)
                if tail:
                    current.append(Block(tail, block.heading))
                    words += word_count(tail)
        current.append(block)
        words += block.words
    flush()

    # A tiny last chunk (often the key takeaways) reads better merged into the one before it.
    if len(groups) > 1:
        tail_words = word_count(" ".join(groups[-1][1]))
        prev_words = word_count(" ".join(groups[-2][1]))
        if tail_words < min_words // 2 and prev_words + tail_words <= max_words + max_words // 4:
            heading, texts = groups.pop()
            groups[-1][1].extend(texts)

    return [
        Chunk(
            id=f"{lesson.slug}#{index}",
            subject=lesson.subject,
            slug=lesson.slug,
            url=lesson.url,
            title=lesson.title,
            heading=heading,
            chunk_index=index,
            content="\n\n".join(texts).strip(),
        )
        for index, (heading, texts) in enumerate(groups)
    ]


def chunk_lessons(lessons: list[Lesson], **options) -> list[Chunk]:
    return [chunk for lesson in lessons for chunk in chunk_lesson(lesson, **options)]


def section_label(heading: str, content: str, limit: int = 3) -> str:
    """Heading to show for a chunk: its first heading plus any sections merged into it."""
    titles = [heading] + [b.text.lstrip("#").strip() for b in split_blocks(content) if b.is_heading]
    unique = [t for t in dict.fromkeys(titles) if not heading.endswith(f"> {t}")]
    label = " · ".join(unique[:limit])
    return label + (" · …" if len(unique) > limit else "")
