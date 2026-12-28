"""All scheduling writes run inside the caller's PostgreSQL transaction."""
import psycopg

from app.agents.calling import outcome
from app.schemas import Turn


def promote(db, tech, day, slot):
    row = db.execute("""
        SELECT w.id,w.customer_id,w.appliance FROM waiting_list w
        JOIN customers c ON c.id=w.customer_id JOIN technicians t ON t.id=%s
        WHERE w.service_date=%s AND w.preferred_slot=%s AND w.status='waiting'
          AND NOT c.do_not_call AND w.appliance=ANY(t.skills) AND w.preferred_slot=ANY(t.slots)
          AND NOT EXISTS (SELECT 1 FROM visits v WHERE v.customer_id=w.customer_id
                          AND v.service_date=w.service_date AND v.status <> 'cancelled')
        ORDER BY w.queue_position,w.id LIMIT 1 FOR UPDATE OF w,c""", (tech, day, slot)).fetchone()
    if not row:
        return {"reason": "No eligible waiting customer for the released slot"}
    wait, customer, appliance = row
    visit = "wait-" + wait
    db.execute("""INSERT INTO visits(id,customer_id,service_date,appliance,status,stage)
                  VALUES (%s,%s,%s,%s,'confirmed','confirmed')""", (visit, customer, day, appliance))
    db.execute("INSERT INTO schedule VALUES (%s,%s,%s,%s,'confirmed')", (visit, tech, day, slot))
    db.execute("UPDATE waiting_list SET status='promoted',promoted_visit_id=%s WHERE id=%s",
               (visit, wait))
    return {"visit_id": visit, "reason": f"First eligible waiting customer {customer} took {tech} {slot}"}


def schedule(db, s):
    vid = s["visit_id"]
    row = db.execute("""SELECT technician_id,s.service_date,slot,appliance FROM schedule s
                        JOIN visits v ON s.visit_id=v.id WHERE visit_id=%s FOR UPDATE OF s""",
                     (vid,)).fetchone()
    if not row:
        return outcome("conflict", "Reservation missing", "I couldn't verify the booking.")
    tech, day, old, appliance = row
    if s["action"] == "cancel":
        db.execute("DELETE FROM schedule WHERE visit_id=%s", (vid,))
        result = outcome("cancelled", "Customer explicitly cancelled", "Your visit has been cancelled.")
    else:
        slot = s["details"]["preferred_slot"]
        choices = db.execute("""
            SELECT t.id,x.slot FROM technicians t CROSS JOIN unnest(t.slots) AS x(slot)
            WHERE %s=ANY(t.skills) AND NOT EXISTS (
              SELECT 1 FROM schedule b WHERE b.service_date=%s AND b.slot=x.slot
              AND b.technician_id=t.id AND b.visit_id<>%s)
            ORDER BY (t.id=%s) DESC,t.id""", (appliance, day, vid, tech)).fetchall()
        target = next((tid for tid, window in choices if window == slot), None)
        moving = s["stage"] == "reschedule" or s["details"]["intent"] == "reschedule"
        if not target or (slot == old and moving):
            alternatives = sorted({window for _, window in choices if window != old})
            reply = "Your current booking is held. "
            if not alternatives:
                return outcome("conflict", "No suitable alternative", reply)
            return dict(outcome("full", "Requested change unavailable",
                                reply + "Available alternatives: " + ", ".join(alternatives)),
                        offered_slots=alternatives)
        db.execute("""UPDATE schedule SET technician_id=%s,slot=%s,status='confirmed'
                      WHERE visit_id=%s""", (target, slot, vid))
        moved = (tech, old) != (target, slot)
        result = outcome("rescheduled" if moved else "confirmed",
                         f"{target} is available and trained for {appliance} at {slot}",
                         f"Your visit is confirmed for {slot}.")
        if not moved:
            return result
    result["promotion"] = promote(db, tech, day, old)
    return result


def decide(s: Turn, db):
    action = s["action"]
    if s.get("opt_out"):
        db.execute("UPDATE customers SET do_not_call=true WHERE id=(SELECT customer_id FROM visits WHERE id=%s)",
                   (s["visit_id"],))
    if action in ("cancel", "schedule"):
        try:
            with db.transaction():  # savepoint protects the original booking on a race
                result = schedule(db, s)
        except psycopg.errors.UniqueViolation:
            result = outcome("conflict", "Another booking won the slot", "The slot was just taken.")
        s = {**s, **result}
        action = s["action"]
    if action in ("blocked", "answered"):
        return s
    if action in ("confirmed", "rescheduled", "cancelled"):
        status = "cancelled" if action == "cancelled" else "confirmed"
        db.execute("UPDATE visits SET status=%s WHERE id=%s", (status, s["visit_id"]))
        return dict(s, stage=status, retries=0, review=False)
    if action in ("urgent", "question", "restricted", "opt_out", "conflict", "no_answer"):
        return dict(s, stage="handoff")
    if action in ("confirm", "reschedule"):
        return dict(s, stage=action, retries=0, details={}, review=False,
                    candidate_slot=None, offered_slots=[])
    if s.get("details", {}).get("intent") == "reschedule" and action in ("partial", "missing", "full"):
        s = dict(s, stage="reschedule")
    if action == "partial":
        return dict(s, retries=0)
    if s["retries"] >= 1:
        return dict(s, stage="handoff", reason="Retry limit reached. " + s["reason"],
                    reply="I couldn't resolve this.")
    stage = "unavailable" if action == "unavailable" else s["stage"]
    return dict(s, stage=stage, retries=1, review=s["review"] or action == "unavailable")


def handoff(s: Turn):
    reply = s["reply"]
    if s["action"] not in ("no_answer", "opt_out", "blocked"):
        reply += " A human will review your case."
    return dict(review=True, reply=reply)
