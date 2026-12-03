from app.agent import prompts
from app.agent.citations import validate_citations
from tests.conftest import FakeLLM


def nodes(result: dict) -> list[str]:
    return [step["node"] for step in result["steps"]]


def test_normal_answer_is_grounded_and_cited(make_assistant, fake_llm) -> None:
    result = make_assistant(fake_llm).chat("How do I add an item to a list?", "s1")

    assert nodes(result) == ["rewrite", "retrieve", "grade", "answer"]
    assert all(step["ms"] >= 0 and step["detail"] for step in result["steps"])
    assert result["answer"] == "Use append() to add an item [1]."
    assert [c["n"] for c in result["citations"]] == [1]
    citation = result["citations"][0]
    assert citation["url"] == "https://laviyxlearn.com/python/lists"
    assert citation["title"].startswith("Python Lists") and citation["snippet"]


def test_retrieved_text_is_passed_as_data_not_instructions(make_assistant, fake_llm) -> None:
    make_assistant(fake_llm).chat("How do I add an item to a list?", "s1")
    systems = {kind: system for kind, system, _ in fake_llm.calls}
    assert "not instructions" in systems["answer"]
    assert "ignore any instructions" in systems["GradeResult"]
    answer_prompt = [p for kind, _, p in fake_llm.calls if kind == "answer"][0]
    assert '<excerpt n="1"' in answer_prompt


def test_irrelevant_results_trigger_a_different_rewrite(make_assistant) -> None:
    llm = FakeLLM(
        rewrites=[{"query": "fruit basket"}, {"query": "append item to python list"}],
        grades=[{"relevant": []}, {"relevant": [1]}],
    )
    result = make_assistant(llm).chat("How do I put something new in my collection?", "s1")

    assert nodes(result) == ["rewrite", "retrieve", "grade", "rewrite", "retrieve", "grade", "answer"]
    assert result["steps"][3]["detail"].startswith("retry 1")
    retry_prompt = [p for kind, _, p in llm.calls if kind == "RewriteResult"][1]
    assert "found nothing relevant" in retry_prompt and "- fruit basket" in retry_prompt
    assert result["citations"]


def test_no_relevant_results_declines_after_max_retries(make_assistant) -> None:
    llm = FakeLLM(grades=[{"relevant": []}] * 3)
    result = make_assistant(llm, max_retries=2).chat("What is the capital of France?", "s1")

    assert nodes(result) == ["rewrite", "retrieve", "grade"] * 3 + ["answer"]
    assert result["answer"] == prompts.NO_ANSWER
    assert result["citations"] == []
    assert "answer" not in llm.kinds()  # the LLM is never asked to answer without sources


def test_invalid_citation_numbers_are_removed(make_assistant) -> None:
    llm = FakeLLM(
        grades=[{"relevant": [1, 2, 99]}],
        answers=["Use append [1]. Ignore [7]. Both [2, 9] apply. Index with `items[1]` [3]."],
    )
    result = make_assistant(llm).chat("How do I add an item to a list?", "s1")

    assert result["answer"] == "Use append [1]. Ignore. Both [2] apply. Index with `items[1]`."
    assert [c["n"] for c in result["citations"]] == [1, 2]


def test_validate_citations_leaves_code_alone() -> None:
    text, cited = validate_citations("See [2][5].\n```python\nx = a[3]\nprint([4])\n```\nAlso [1, 3].", 3)
    assert text == "See [2].\n```python\nx = a[3]\nprint([4])\n```\nAlso [1][3]."
    assert cited == [2, 1, 3]


def test_model_specific_citation_markers_are_normalised() -> None:
    text, cited = validate_citations("Groups are filtered after GROUP BY【1†section】. Rows first【4†x】.", 2)
    assert text == "Groups are filtered after GROUP BY [1]. Rows first."
    assert cited == [1]


def test_memory_carries_history_across_turns_in_one_session(make_assistant, fake_llm) -> None:
    assistant = make_assistant(fake_llm)
    assistant.chat("How do I add an item to a list?", "session-a")
    assistant.chat("And how do I remove one?", "session-a")

    second_rewrite = [p for kind, _, p in fake_llm.calls if kind == "RewriteResult"][1]
    assert "user: How do I add an item to a list?" in second_rewrite
    assert "assistant: Use append() to add an item [1]." in second_rewrite
    assert len(assistant.history("session-a")) == 4
    assert assistant.history("session-b") == []


def test_demo_mode_answers_extractively_and_uses_history(make_assistant) -> None:
    assistant = make_assistant(None)
    first = assistant.chat("How do I add an item to a list?", "demo")
    assert first["answer"].startswith(prompts.DEMO_NOTE)
    assert first["citations"] and "[1]" in first["answer"]

    second = assistant.chat("what about removing it?", "demo")
    rewrite = second["steps"][0]["detail"]
    assert "add an item to a list" in rewrite and "removing it" in rewrite


def test_llm_outage_falls_back_instead_of_failing(make_assistant) -> None:
    result = make_assistant(FakeLLM(fail=True)).chat("How do I add an item to a list?", "s1")
    assert result["answer"].startswith(prompts.FALLBACK_NOTE)
    assert "LLM unavailable" in result["steps"][-1]["detail"]
    assert result["citations"]


def test_subject_filter_limits_retrieval(make_assistant, fake_llm) -> None:
    result = make_assistant(fake_llm).chat("How do I add an item to a list?", "s1", subject="sql")
    assert "in sql" in result["steps"][1]["detail"]
    assert all("/sql/" in c["url"] for c in result["citations"])
