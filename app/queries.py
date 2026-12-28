"""Read-only projections for the dashboard. Scheduling stays in the decision agent."""
from psycopg.rows import dict_row
from db.seed import tomorrow


def rows(db, query, args=()):
    with db.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(query, args).fetchall()


def visits(db):
    return rows(db, """SELECT v.*,c.name,c.do_not_call,s.slot,s.technician_id,
        EXISTS(SELECT 1 FROM call_responses r WHERE r.visit_id=v.id
               AND r.outcome='rescheduled') AS rescheduled
        FROM visits v JOIN customers c ON c.id=v.customer_id
        LEFT JOIN schedule s ON s.visit_id=v.id WHERE v.service_date=%s
        ORDER BY length(c.id),c.id""", (tomorrow(),))


def windows(db):
    return rows(db, """SELECT t.id technician_id,t.name technician,t.skills,x.slot,
        coalesce(s.status,'available') status,s.visit_id,c.name customer,v.appliance,
        (SELECT pending_payload->'details'->>'issue' FROM call_responses r
         WHERE r.visit_id=s.visit_id ORDER BY received_at DESC LIMIT 1) AS issue
        FROM technicians t CROSS JOIN unnest(t.slots) x(slot)
        LEFT JOIN schedule s ON s.technician_id=t.id AND s.slot=x.slot AND s.service_date=%s
        LEFT JOIN visits v ON v.id=s.visit_id LEFT JOIN customers c ON c.id=v.customer_id
        ORDER BY t.id,x.slot""", (tomorrow(),))


def waiting(db):
    return rows(db, """SELECT w.*,c.name,w.queue_position priority,
        (w.status='waiting' AND NOT c.do_not_call AND EXISTS (
            SELECT 1 FROM technicians t WHERE w.appliance=ANY(t.skills)
            AND w.preferred_slot=ANY(t.slots)) AND NOT EXISTS (
            SELECT 1 FROM visits v WHERE v.customer_id=w.customer_id
            AND v.service_date=w.service_date AND v.status<>'cancelled')) eligible,
        (SELECT pending_payload->'promotion'->>'reason' FROM call_responses
         WHERE pending_payload->'promotion'->>'visit_id'=w.promoted_visit_id LIMIT 1) reason
        FROM waiting_list w JOIN customers c ON c.id=w.customer_id
        WHERE w.service_date=%s ORDER BY w.queue_position""", (tomorrow(),))


def logs(db, mongo, visit=None):
    events = rows(db, """SELECT r.* FROM call_responses r JOIN visits v ON v.id=r.visit_id
        WHERE v.service_date=%s AND (%s::text IS NULL OR r.visit_id=%s)
        ORDER BY received_at,event_id""", (tomorrow(), visit, visit))
    ids = [e["event_id"] for e in events]
    docs = {name: {d["event_id"]: d for d in collection.find({"event_id": {"$in": ids}}, {"_id": 0})}
            for name, collection in mongo.items()}
    result = []
    for event in events:
        key = event["event_id"]
        saved = event["pending_payload"]
        decision = docs["decision_logs"].get(key, saved)
        transcript = docs["transcripts"].get(key, saved)
        result.append(dict(event_id=key, visit_id=event["visit_id"], received_at=event["received_at"],
                           route=saved.get("route", []), trace_id=saved.get("trace_id"),
                           text=transcript["text"], reply=transcript["reply"],
                           normalized_text=transcript.get("normalized_text",transcript["text"]),
                           details=docs["extracted_json"].get(key, {}).get("details"),
                           action=decision["action"], reason=decision["reason"], stage=decision["stage"],
                           source_id=decision.get("source_id"), promotion=decision.get("promotion"),
                           handoff=key in docs["human_handoffs"], pending=event["log_pending"]))
    return result
