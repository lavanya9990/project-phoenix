"""Load Laviyx Learn .mdx lessons: frontmatter, slug, URL and cleaned Markdown."""

import re
from pathlib import Path

import yaml

from app.rag.models import Lesson

FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
FENCE = re.compile(r"^\s*(```|~~~)")
# MDX components such as <Exercise id="x">, </Hint> or <Preview height={110} />.
COMPONENT_TAG = re.compile(r"</?([A-Z][A-Za-z]*)([^<>]*?)/?>")
TITLE_ATTR = re.compile(r'title=["\']([^"\']+)["\']')
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\([^)]+\)")
JSX_COMMENT = re.compile(r"\{/\*.*?\*/\}")  # {/* setup: ... */} notes for the site's build

# Components whose opening tag becomes a short label so the text keeps its meaning.
COMPONENT_LABELS = {
    "Mistake": "Common mistake",
    "Exercise": "Exercise",
    "Hint": "Hint",
    "Solution": "Solution",
    "KeyTakeaway": "Key takeaways",
    "Warning": "Warning",
    "Note": "Note",
    "Tip": "Tip",
}


def split_frontmatter(raw: str) -> tuple[dict, str]:
    """Return (frontmatter dict, body). Invalid or missing frontmatter gives an empty dict."""
    match = FRONTMATTER.match(raw)
    if not match:
        return {}, raw
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    return (meta if isinstance(meta, dict) else {}), raw[match.end():]


def _replace_tag(match: re.Match) -> str:
    name, attrs = match.group(1), match.group(2)
    if match.group(0).startswith("</"):
        return ""
    label = COMPONENT_LABELS.get(name)
    if not label:
        return ""
    title = TITLE_ATTR.search(attrs)
    return f"**{label}: {title.group(1)}**" if title else f"**{label}:**"


def clean_mdx(body: str) -> str:
    """Turn MDX into plain Markdown: drop component tags, JSX comments and link targets outside code."""
    lines: list[str] = []
    in_code = False
    for line in body.splitlines():
        if FENCE.match(line):
            in_code = not in_code
            lines.append(line)
            continue
        if in_code:
            lines.append(line)
            continue
        line = JSX_COMMENT.sub("", line)
        line = COMPONENT_TAG.sub(_replace_tag, line)
        line = LINK.sub(r"\1", line)
        lines.append(line.rstrip())
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def title_from_slug(slug: str) -> str:
    """Fallback title for files without one, e.g. "cheatsheets/python-basics" -> "Python Basics Cheat Sheet"."""
    name = slug.rsplit("/", 1)[-1].replace("-", " ").title()
    return f"{name} Cheat Sheet" if slug.startswith("cheatsheets/") else name


def parse_lesson(path: Path, content_dir: Path, site_url: str) -> Lesson:
    """Parse one lesson file. Its slug is the path relative to the content folder."""
    relative = path.relative_to(content_dir).with_suffix("")
    slug = relative.as_posix()
    meta, body = split_frontmatter(path.read_text(encoding="utf-8"))
    keywords = meta.get("keywords") or []
    return Lesson(
        subject=relative.parts[0] if len(relative.parts) > 1 else "general",
        slug=slug,
        url=f"{site_url.rstrip('/')}/{slug}",
        title=str(meta.get("title") or title_from_slug(slug)),
        description=str(meta.get("description") or ""),
        body=clean_mdx(body),
        keywords=[str(k) for k in keywords] if isinstance(keywords, list) else [],
    )


def load_lessons(content_dir: Path, site_url: str = "https://laviyxlearn.com") -> list[Lesson]:
    """Load every .mdx lesson below content_dir, sorted by slug."""
    content_dir = Path(content_dir)
    if not content_dir.is_dir():
        raise FileNotFoundError(f"Content folder not found: {content_dir}")
    paths = sorted(content_dir.rglob("*.mdx"))
    return [parse_lesson(path, content_dir, site_url) for path in paths]
