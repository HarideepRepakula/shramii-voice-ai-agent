"""One graph invocation handles one reply. Waiting for input ends the run."""
from langgraph.graph import END, START, StateGraph

from app.agents.calling import calling
from app.agents.details import collect, groq
from app.agents.decision import decide, handoff
from app.schemas import Turn
from app.rag import answer


def build(db, extract=groq, *, offline=False):
    flow = StateGraph(Turn)
    flow.add_node("calling", calling)
    flow.add_node("details_agent", lambda s: collect(s, extract))
    flow.add_node("decision", lambda s: decide(s, db))
    flow.add_node("knowledge", lambda s: answer(s, offline=offline))
    flow.add_node("handoff", handoff)
    flow.add_edge(START, "calling")

    def route(s):
        return {"extract": "details_agent", "question": "knowledge"}.get(s["action"], "decision")

    flow.add_conditional_edges("calling", route, ["details_agent", "knowledge", "decision"])
    flow.add_conditional_edges("details_agent", lambda s: s["action"] == "question",
                               {True: "knowledge", False: "decision"})
    flow.add_edge("knowledge", "decision")
    flow.add_conditional_edges("decision", lambda s: s["stage"] == "handoff" and s["action"] != "blocked",
                               {True: "handoff", False: END})
    flow.add_edge("handoff", END)
    return flow.compile()
