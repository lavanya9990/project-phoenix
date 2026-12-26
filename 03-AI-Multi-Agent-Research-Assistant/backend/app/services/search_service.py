from tavily import TavilyClient

from app.config import get_settings
from app.schemas import Source


MAX_SNIPPET_CHARS = 700  # keeps all sources inside the free plan's per-minute token limit


class SearchService:
    def __init__(self) -> None:
        self.client = TavilyClient(api_key=get_settings().tavily_api_key)

    def search(self, question: str, max_results: int) -> list[Source]:
        try:
            response = self.client.search(
                query=question, search_depth="advanced", max_results=max_results
            )
        except Exception as exc:
            raise RuntimeError(f"Tavily search failed for: {question}") from exc
        return [
            Source(
                title=item.get("title") or item["url"],
                url=item["url"],
                snippet=item.get("content", "")[:MAX_SNIPPET_CHARS],
                research_question=question,
            )
            for item in response.get("results", [])
            if item.get("url")
        ]
