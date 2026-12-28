"""PostgreSQL owns the committed result. MongoDB receives replayable copies."""
import psycopg
from langchain_core.callbacks import BaseCallbackHandler
from langsmith.utils import tracing_is_enabled
from psycopg.types.json import Jsonb
from pymongo.errors import PyMongoError

from app.graph import build
from app.agents.details import groq
from app.windows import normalize


def publish(mongo, s):
    base = {"event_id": s["event_id"], "visit_id": s["visit_id"]}
    docs = {
        "transcripts": {"text": s["text"], "normalized_text":s.get("normalized_text",s["text"]),
                        "reply": s["reply"]},
        "decision_logs": {"reason": s["reason"], "action": s["action"],
                          "stage": s["stage"], "promotion": s.get("promotion"),
                          "source_id": s.get("source_id")},
    }
    if s["details"] and s["action"] != "blocked":
        docs["extracted_json"] = {"details": s["details"]}
    if s["review"] and s["action"] != "blocked":
        docs["human_handoffs"] = {"reason": s["reason"], "action": s["action"]}
    for name, fields in docs.items():
        mongo[name].update_one(base, {"$setOnInsert": fields}, upsert=True)


class NodeHistory(BaseCallbackHandler):
    """Collect only graph nodes, never model inputs or credentials."""
    def __init__(self):
        self.nodes = []
        self.graph_id = None

    def on_chain_start(self, serialized, inputs, *, name=None, **kwargs):
        if name == "LangGraph":
            self.graph_id = kwargs.get("run_id")
        if name in {"calling", "details_agent", "knowledge", "decision", "handoff"}:
            self.nodes.append(name)


class StaleStage(Exception):
    """The browser heard an earlier prompt for this visit."""


class Calls:
    def __init__(self, db, mongo, extract=groq, *, offline=False):
        self.db = db
        self.mongo = mongo
        self.graph = build(db, extract, offline=offline)

    def record(self, visit, event, text, expected_stage=None):
        db = self.db
        row = db.execute("""SELECT stage,retry_count,do_not_call,review_required
                            FROM visits v JOIN customers c ON v.customer_id=c.id
                            WHERE v.id=%s FOR UPDATE OF v,c""", (visit,)).fetchone()
        if not row:
            raise ValueError("Unknown visit")
        saved = db.execute("SELECT pending_payload,log_pending FROM call_responses WHERE event_id=%s",
                           (event,)).fetchone()
        if saved:
            data, pending = saved
            if not data or (data["visit_id"], data["text"]) != (visit, text):
                raise ValueError("Event ID already used for another input")
            return data, pending
        stage, retries, blocked, review = row
        # Check under the visit lock, after allowing idempotent replay.
        if expected_stage is not None and expected_stage != stage:
            raise StaleStage
        previous = db.execute("""SELECT pending_payload FROM call_responses
                                 WHERE visit_id=%s ORDER BY received_at DESC LIMIT 1""",
                              (visit,)).fetchone()
        prior = (previous and previous[0]) or {}
        history = NodeHistory()
        state = self.graph.invoke(dict(visit_id=visit, event_id=event, text=text, stage=stage,
                                       normalized_text=normalize(text),
                                       candidate_slot=prior.get("candidate_slot") if prior.get("action") in ("partial","unclear") else None,
                                       offered_slots=prior.get("offered_slots", []) if prior.get("action")=="full" else [],
                                       retries=retries, blocked=blocked, review=review,
                                       details=prior.get("details") or {}),
                                  config={"callbacks": [history]})
        state["route"] = history.nodes
        if history.graph_id and tracing_is_enabled():
            state["trace_id"] = str(history.graph_id)
        if state["action"] != "blocked":
            db.execute("""UPDATE visits SET stage=%s,retry_count=%s,reason=%s,review_required=%s
                          WHERE id=%s""", (state["stage"], state["retries"], state["reason"],
                                           state["review"], visit))
            # Keep the old position during a change, but remove it from dispatch.
            if state["review"] or state["stage"] in ("confirm", "reschedule"):
                db.execute("UPDATE schedule SET status='reserved' WHERE visit_id=%s", (visit,))
                db.execute("UPDATE visits SET status='reserved' WHERE id=%s AND status='confirmed'", (visit,))
        # Keep a snapshot for replay and multi-turn extraction even after delivery.
        db.execute("""INSERT INTO call_responses
                      (event_id,visit_id,received_at,input_type,raw_response,outcome,reply,log_pending,pending_payload)
                      VALUES (%s,%s,clock_timestamp(),%s,%s,%s,%s,true,%s)""",
                   (event, visit, "no_answer" if state["action"] == "no_answer" else "text",
                    text or None, state["action"], state["reply"], Jsonb(state)))
        return state, True

    def turn(self, visit, event, text, *, expected_stage=None):
        try:
            with self.db.transaction():
                state, pending = self.record(visit, event, text or "", expected_stage)
        except psycopg.Error:
            return dict(action="db_error", event_id=event, reason="Database operation failed",
                        reply="Could not verify this update. Retry with the same event ID.")
        if pending:
            try:
                publish(self.mongo, state)
                with self.db.transaction():
                    self.db.execute("UPDATE call_responses SET log_pending=false WHERE event_id=%s", (event,))
                pending = False
            except (PyMongoError, psycopg.Error):
                pass  # Replay the event without repeating graph or booking writes.
        return dict(state, pending=pending)

    def retry_logs(self):
        """Retry only previously committed events with unfinished MongoDB writes."""
        with self.db.transaction():
            rows = self.db.execute("""SELECT visit_id,event_id,raw_response FROM call_responses
                                      WHERE log_pending ORDER BY received_at""").fetchall()
        for row in rows:
            if self.turn(*row).get("pending", True):
                return False
        return True
