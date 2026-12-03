from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Lesson:
    """One parsed .mdx lesson."""

    subject: str
    slug: str  # path relative to the content folder, e.g. "python/lists"
    url: str
    title: str
    description: str
    body: str  # cleaned Markdown without frontmatter
    keywords: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Chunk:
    """A searchable piece of a lesson plus the metadata needed to cite it."""

    id: str
    subject: str
    slug: str
    url: str
    title: str
    heading: str
    chunk_index: int
    content: str

    @property
    def text(self) -> str:
        """Content prefixed with its lesson title and heading, used for embedding and search."""
        return f"{self.title} > {self.heading}\n\n{self.content}"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Hit:
    """A chunk returned by a search, with its score and (when known) cosine similarity."""

    chunk: Chunk
    score: float
    similarity: float | None = None
