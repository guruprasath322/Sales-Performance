"""Run a sales review with an in-memory LangGraph conversation."""
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from decision import DATA, FILE_ERRORS, _check_inputs, _empty_result, request_advice
from sales_advisor.agent import Agent
from sales_advisor.sources import Playbook, SalesData, playbook_path
from tools_lookup import lookup_tools


class Review(TypedDict, total=False):
    update: dict
    request: dict
    scope: dict
    result: dict
    evidence: list


def build_workflow(data_dir=DATA):
    folder = Path(data_dir)
    data, book = SalesData(folder), Playbook(playbook_path(folder))
    sales, campaigns, guidance = lookup_tools(data, book)

    def validate(state):
        request = {**state.get("request", {}), **state.get("update", {})}
        scope, _, issues = _check_inputs(data, request, request.get("discount"))
        result = _empty_result()
        if issues:
            result.update(message="Please clarify these details before the review.", missing_information=issues)
        return dict(request=request, scope=scope, result=result, evidence=[])

    def retrieve(state):
        scope = state["scope"]
        sales_scope = {k: v for k, v in scope.items() if k != "channel"}
        rows = sales.invoke(sales_scope)
        references = []
        for row in rows:
            for field in ("sales", "prior", "target", "cost"):
                item, gap = row[field]
                if item:
                    blank = field == "cost" and item["values"]["unit_cost"] is None
                    references.extend(dict(source=source, grade="Partly relevant" if blank else "Relevant",
                                           reason="Product matches but cost is blank." if blank else "Matches the requested scope and provides this input.")
                                      for source in item["sources"])
                elif gap:
                    references.append(dict(source=None, grade="Not relevant", reason=gap))
        campaign = campaigns.invoke(scope) if scope.get("channel") else None
        if campaign:
            for entry in campaign["rows"]:
                for period in entry["periods"].values():
                    references.extend(dict(source=source, grade="Relevant", reason="Matches the selected channel and comparison.")
                                      for source in period["sources"])
            if campaign["gap"]:
                references.append(dict(source=None, grade="Partly relevant" if campaign["rows"] else "Not relevant",
                                       reason=campaign["gap"]))

        class RetrievedData:
            def __getattr__(self, name):
                return getattr(data, name)

            def lookup(self, _scope):
                return rows

            def lookup_campaigns(self, _scope):
                return campaign

        class RetrievedPlaybook:
            def retrieve(self, topic, product=None, channel=None):
                result = guidance.invoke(dict(topic=topic, product=product, channel=channel))
                references.append(dict(source=result["source"],
                                       grade="Relevant" if result["source"] else "Not relevant",
                                       reason=f"Verified guidance for {topic}." if result["source"] else
                                       f"No verified guidance for {topic} after the allowed general lookup."))
                return result

        # Keep live objects out of the checkpoint. Evaluate the exact records read by the tools.
        result = request_advice(**scope, discount=state["request"].get("discount"),
                                _agent=Agent(RetrievedData(), RetrievedPlaybook(), None))
        return dict(result=result, evidence=list({(r["source"], r["reason"]): r for r in references}.values()))

    def prepare(state):
        return {"result": {
            **state["result"], "evidence_review": state["evidence"],
            "assumptions": ["The selected periods and scope come from the request.",
                            "Money amounts use the supplied synthetic data's demo units."],
        }}

    graph = StateGraph(Review)
    graph.add_node("validate_request", validate)
    graph.add_node("retrieve_and_decide", retrieve)
    graph.add_node("prepare_result", prepare)
    graph.add_edge(START, "validate_request")
    graph.add_conditional_edges("validate_request", lambda s: "prepare_result" if s["result"]["missing_information"]
                                else "retrieve_and_decide", ["prepare_result", "retrieve_and_decide"])
    graph.add_edge("retrieve_and_decide", "prepare_result")
    graph.add_edge("prepare_result", END)
    return graph.compile(checkpointer=InMemorySaver())


def run_request(graph, thread_id, update):
    return graph.invoke({"update": update}, {"configurable": {"thread_id": thread_id}})["result"]
