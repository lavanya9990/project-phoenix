"""Citation post-validation: only [n] markers that point at a retrieved excerpt survive."""

import re

# A run of markers like [1], [2, 3] or [1][4] that is not glued to a word, so indexing
# such as items[1] or grid[0][2] is left alone.
CITATION_RUN = re.compile(r"(?<![\w\]\)])(?:\[\d+(?:\s*,\s*\d+)*\])+")
CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)
# Some models (e.g. gpt-oss) write citations as 【1†source】; they are normalised to [1].
MODEL_CITATION = re.compile(r"\s*【(\d+)(?:†[^】]*)?】")


def validate_citations(answer: str, source_count: int) -> tuple[str, list[int]]:
    """Remove citation numbers outside 1..source_count. Returns (clean answer, cited numbers in order)."""
    cited: list[int] = []

    def fix(match: re.Match) -> str:
        numbers = [int(n) for n in re.findall(r"\d+", match.group(0))]
        valid = [n for n in numbers if 1 <= n <= source_count]
        for n in valid:
            if n not in cited:
                cited.append(n)
        return "".join(f"[{n}]" for n in valid)

    def clean_prose(part: str) -> str:
        part = MODEL_CITATION.sub(r" [\1]", part)
        fixed = CITATION_RUN.sub(fix, part)
        if fixed == part:
            return part
        return re.sub(r"[ \t]+([.,;:!?])", r"\1", fixed)  # "word [9]." became "word ." -> "word."

    # Even indexes are prose, odd indexes are code, which is left untouched.
    parts = CODE.split(answer)
    text = "".join(clean_prose(part) if i % 2 == 0 else part for i, part in enumerate(parts))
    return text.strip(), cited
