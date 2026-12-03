from app.rag.chunker import chunk_lesson, section_label, split_blocks, word_count
from app.rag.documents import clean_mdx, load_lessons, parse_lesson, split_frontmatter
from app.rag.models import Lesson


def make_lesson(body: str, slug: str = "python/demo") -> Lesson:
    return Lesson(
        subject="python", slug=slug, url=f"https://laviyxlearn.com/{slug}", title="Demo Lesson", description="", body=body
    )


def words(n: int, word: str = "word") -> str:
    return " ".join(f"{word}{i}" for i in range(n))


def test_frontmatter_is_parsed_and_removed() -> None:
    meta, body = split_frontmatter('---\ntitle: "Lists"\nkeywords: ["a", "b"]\n---\n\nBody text')
    assert meta == {"title": "Lists", "keywords": ["a", "b"]}
    assert body.strip() == "Body text"


def test_missing_or_broken_frontmatter_gives_empty_dict() -> None:
    assert split_frontmatter("No frontmatter here")[0] == {}
    assert split_frontmatter("---\ntitle: [unclosed\n---\nBody")[0] == {}


def test_slug_subject_and_url_come_from_the_path(lessons_dir) -> None:
    lessons = {lesson.slug: lesson for lesson in load_lessons(lessons_dir)}
    left_join = lessons["sql/joins/left-join"]
    assert left_join.subject == "sql"
    assert left_join.url == "https://laviyxlearn.com/sql/joins/left-join"
    assert left_join.title == "SQL LEFT JOIN Explained"


def test_cheat_sheet_without_title_gets_a_readable_one(tmp_path) -> None:
    path = tmp_path / "cheatsheets" / "python-basics.mdx"
    path.parent.mkdir()
    path.write_text('---\nupdatedAt: "2026-10-24"\n---\n\n## Strings\n\nText.', encoding="utf-8")
    assert parse_lesson(path, tmp_path, "https://laviyxlearn.com").title == "Python Basics Cheat Sheet"


def test_mdx_components_are_removed_outside_code_only() -> None:
    body = (
        '<Mistake title="Off by one">\nIndexes start at 0. See [lists](/python/lists).\n</Mistake>\n\n'
        "{/* setup: build notes */}\n\n"
        "```jsx\n<Preview>kept in code</Preview>\n{/* comment inside code */}\n```"
    )
    cleaned = clean_mdx(body)
    assert "**Common mistake: Off by one**" in cleaned
    assert "</Mistake>" not in cleaned
    assert "See lists." in cleaned  # link text kept, target dropped
    assert "setup: build notes" not in cleaned
    assert "<Preview>kept in code</Preview>\n{/* comment inside code */}" in cleaned


def test_chunks_carry_title_heading_and_metadata() -> None:
    body = f"## Adding items\n\n{words(250)}\n\n## Removing items\n\n{words(250)}"
    chunks = chunk_lesson(make_lesson(body))
    assert [c.heading for c in chunks] == ["Adding items", "Removing items"]
    assert [c.chunk_index for c in chunks] == [0, 1]
    assert chunks[1].id == "python/demo#1"
    assert chunks[0].text.startswith("Demo Lesson > Adding items\n\n")


def test_long_sections_are_split_under_the_limit_with_overlap() -> None:
    paragraphs = "\n\n".join(words(120, f"p{i}w") for i in range(6))
    chunks = chunk_lesson(make_lesson(f"## Big section\n\n{paragraphs}"))
    assert len(chunks) >= 2
    assert all(word_count(c.content) <= 350 + 45 for c in chunks)  # limit plus overlap
    last_words_of_first = chunks[0].content.split()[-5:]
    assert chunks[1].content.startswith("...")
    assert " ".join(last_words_of_first) in chunks[1].content


def test_small_sections_are_merged() -> None:
    body = "## One\n\nShort text.\n\n## Two\n\nAlso short.\n\n## Three\n\nTiny."
    chunks = chunk_lesson(make_lesson(body))
    assert len(chunks) == 1
    assert chunks[0].heading == "One"
    assert "## Two" in chunks[0].content and "Tiny." in chunks[0].content


def test_code_block_stays_whole_with_its_output_and_intro() -> None:
    code = "\n".join(f"print({i})  # line {i} of a long example" for i in range(120))
    body = (
        f"## Example\n\n{words(200)}\n\nRun this:\n\n```python\n{code}\n```\n\n```output\n0\n1\n```\n\n{words(50)}"
    )
    chunks = chunk_lesson(make_lesson(body))
    holder = [c for c in chunks if "```python" in c.content]
    assert len(holder) == 1
    content = holder[0].content
    assert "Run this:" in content and "print(119)" in content and "```output" in content
    assert all(c.content.count("```") % 2 == 0 for c in chunks)


def test_heading_inside_code_is_not_a_section() -> None:
    blocks = split_blocks("## Real\n\n```bash\n## not a heading\n```")
    assert [b.text for b in blocks if b.is_heading] == ["## Real"]


def test_section_label_lists_merged_sections() -> None:
    content = "## One\n\nShort.\n\n## Two\n\nAlso short.\n\n```bash\n## not a heading\n```"
    assert section_label("One", content) == "One · Two"
    assert section_label("Intro", "No headings here") == "Intro"
