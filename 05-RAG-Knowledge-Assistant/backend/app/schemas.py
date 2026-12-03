from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")
    subject: str | None = Field(default=None, max_length=50)

    @field_validator("message")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be blank")
        return value.strip()

    @field_validator("subject")
    @classmethod
    def empty_is_none(cls, value: str | None) -> str | None:
        return value or None


class Citation(BaseModel):
    n: int
    title: str
    heading: str
    url: str
    snippet: str
    score: float


class Step(BaseModel):
    node: str
    detail: str
    ms: float


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    steps: list[Step]


class SearchResult(BaseModel):
    n: int
    title: str
    heading: str
    url: str
    subject: str
    slug: str
    snippet: str
    score: float
    similarity: float | None


class Health(BaseModel):
    status: str
    store: str
    chunks: int
    subjects: int
    embedding_model: str
    llm_mode: str
    llm_model: str | None
