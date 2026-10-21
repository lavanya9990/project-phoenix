from langgraph.graph import END, START, StateGraph

from app.agents import analyst, fact_checker, planner, researcher, writer
from app.graph.state import ResearchState
from app.schemas import Analysis, FactCheck, PlanItem, Source


def _sources(state: ResearchState) -> list[Source]:
    return [Source.model_validate(item) for item in state["sources"]]


def planner_node(state: ResearchState) -> dict:
    plan = planner.run(state["topic"], state["research_depth"])
    return {
        "plan": [item.model_dump() for item in plan.questions],
        "research_questions": [item.question for item in plan.questions],
        "current_step": "planner",
    }


def researcher_node(state: ResearchState) -> dict:
    plan = [PlanItem.model_validate(item) for item in state["plan"]]
    sources, findings = researcher.run(plan, state["research_depth"])
    return {
        "sources": [source.model_dump() for source in sources],
        "findings": [finding.model_dump() for finding in findings],
        "current_step": "researcher",
    }


def analyst_node(state: ResearchState) -> dict:
    result = analyst.run(state["topic"], _sources(state))
    return {"analysis": result.model_dump(), "current_step": "analyst"}


def fact_checker_node(state: ResearchState) -> dict:
    analysis = Analysis.model_validate(state["analysis"])
    result = fact_checker.run(analysis, _sources(state))
    return {"fact_check_results": result.model_dump(), "current_step": "fact_checker"}


def writer_node(state: ResearchState) -> dict:
    result = writer.run(
        state["topic"],
        Analysis.model_validate(state["analysis"]),
        FactCheck.model_validate(state["fact_check_results"]),
    )
    return {"final_report": result.model_dump(), "current_step": "writer"}


NODES = (
    ("planner", planner_node),
    ("researcher", researcher_node),
    ("analyst", analyst_node),
    ("fact_checker", fact_checker_node),
    ("writer", writer_node),
)


def build_workflow():
    """START -> planner -> researcher -> analyst -> fact_checker -> writer -> END"""
    graph = StateGraph(ResearchState)
    previous = START
    for name, node in NODES:
        graph.add_node(name, node)
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    return graph.compile()


workflow = build_workflow()
