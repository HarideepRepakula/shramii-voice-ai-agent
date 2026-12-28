# Database walkthrough

Use the dedicated local `shramii_phase1` databases. [Full DDL](../db/schema.sql) · [Schedule query](../db/demo_queries.sql) · [MongoDB sample](mongo-sample.json)

## Select the right dataset

The CLI uses PostgreSQL’s public schema and unprefixed MongoDB collections. The dashboard uses a versioned schema and collection prefix. After loading the dashboard, run this in a new SQL session for **dashboard** data only.

~~~sql
SELECT 'shramii_demo_' || replace(version::text, '-', '') AS mongo_prefix,
       set_config('search_path', 'shramii_demo_' || replace(version::text, '-', ''), false)
FROM public.shramii_demo_active WHERE singleton;
~~~

Keep this SQL session open and copy the returned prefix for mongosh. Repeat after a demo reset. For the CLI, use `SET search_path TO public` and an empty MongoDB prefix.

## PostgreSQL

| Table | Purpose and constraints |
|---|---|
| customers | Customer ID, unique fictional phone label, address and persistent do-not-call flag. |
| technicians | Technician ID, supported appliances and available fixed windows. |
| visits | Customer, service date, appliance, booking status, stage, retries, review and reason. |
| waiting_list | Preferred slot, queue position and promoted visit. One entry per customer and day. |
| call_responses | Unique event, visit, timestamp, input, outcome, reply and replayable pending payload. |
| schedule | Visit primary key, technician, service date, slot and status. Unique technician/date/slot, with the visit date enforced by foreign key. |

Tomorrow’s schedule by technician, including held reservations. Add `AND s.status='confirmed'` before ORDER BY for dispatch.

~~~sql
SELECT t.name AS technician, s.slot, c.name AS customer, v.appliance, s.status
FROM schedule s JOIN technicians t ON t.id=s.technician_id
JOIN visits v ON v.id=s.visit_id JOIN customers c ON c.id=v.customer_id
WHERE s.service_date=(now() AT TIME ZONE 'Asia/Kolkata')::date + 1
ORDER BY t.name, s.slot;
~~~

Current human review queue and a conflict check. The second query should return zero rows.

~~~sql
SELECT id, service_date, stage, reason FROM visits
WHERE review_required ORDER BY service_date, id;

SELECT technician_id, service_date, slot, count(*) FROM schedule
GROUP BY technician_id, service_date, slot HAVING count(*) > 1;
~~~

## MongoDB

[Four saved documents](mongo-sample.json) were read back from an isolated fictional C1 burning-smell test before fixture cleanup. The file groups one document per collection and omits MongoDB-generated IDs. For a fresh local example, run the guided Urgent hazard scenario. In mongosh set the prefix as described above.

~~~javascript
const demo = db.getSiblingDB("shramii_phase1");
const prefix = ""; // CLI. For dashboard paste the returned mongo_prefix here.
const collection = name => demo.getCollection(prefix ? prefix + "_" + name : name);
collection("human_handoffs").find({}, {_id:0, visit_id:1, event_id:1, action:1, reason:1});
collection("decision_logs").find({stage:"handoff"}, {_id:0});
const urgent = collection("human_handoffs").findOne({action:"urgent"});
if (urgent) {
  for (const name of ["transcripts","extracted_json","decision_logs"]) {
    printjson(collection(name).findOne({event_id:urgent.event_id}, {_id:0}));
  }
}
~~~

MongoDB records historical escalations, including review flags raised outside the handoff node. PostgreSQL shows which visits need review now. For example, a later explicit cancellation can resolve a previously flagged visit.

## Phase 7.2 dispatch check

On 28 December 2026 the isolated fixture seeded 14 customers, three technicians, ten appointments and four waiting customers. C1 confirmed, C2 cancelled and C3 reported a hazard. No eligible replacement matched C2. The [daily query](../db/demo_queries.sql) ran for 29 December IST. It lists each appointment in technician order. The same rows aggregated by technician gave the following totals.

|Technician|Confirmed|Reserved|Total|
|---|---:|---:|---:|
|T1|1|3|4|
|T2|0|2|2|
|T3|0|3|3|

All nine assignments matched technician skills and working slots. Each technician and slot pair was unique. Four SQL events matched four transcripts and four decisions by event ID, including raw १ and normalized 1. Two extracted objects and one human handoff matched the stored payloads. No pending deliveries remained. A separate C1 cancellation promoted C11 exactly once.

The active dashboard dataset was checked separately. PostgreSQL, /stats and Streamlit agreed on 11 visits (2 confirmed, 8 reserved, 1 cancelled), 0 reschedules, 3 technicians, 2 available slots, 3 waiting and 1 pending review. Six SQL responses and six Mongo transcripts remained in the active dataset.


## Phase 7.5 verified dashboard snapshot

The query above ran against the active version on 28 December 2026 for 29 December IST. These are fictional records. The earlier isolated nine-row test was a different dataset. Here ten slots remain assigned across eleven historical visits, including one cancellation and one promotion.

|Technician|Slot|Customer|Appliance|Status|
|---|---|---|---|---|
|Anil Mehta|09:00–11:00|Mira Rao|fridge|confirmed|
|Anil Mehta|11:00–13:00|Nitin Roy|washer|reserved|
|Anil Mehta|14:00–16:00|Ira Paul|AC|reserved|
|Anil Mehta|16:00–18:00|Ravi Lal|fridge|reserved|
|Farhan Ali|09:00–11:00|Neha Gul|fridge|confirmed|
|Farhan Ali|11:00–13:00|Veer Jain|fridge|reserved|
|Farhan Ali|14:00–16:00|Tara Bose|microwave|reserved|
|Priya Nair|09:00–11:00|Kabir Sen|washer|reserved|
|Priya Nair|11:00–13:00|Zoya Shah|microwave|reserved|
|Priya Nair|14:00–16:00|Dev Malik|AC|reserved|

C11 Neha Gul was promoted. C12 Aman Pal was waiting for a washer visit at 11:00–13:00. Six PostgreSQL response events and six MongoDB transcripts existed at verification time.

SQL is authoritative for capacity and opt-out. MongoDB stores variable-shaped evidence. A transcript contains original text, normalized text for newer records and reply. Extracted JSON holds the validated fields. Decision logs include action, reason, stage and source. Human handoffs preserve review history. The optional telephone adapter keeps call lifecycle records separately. Never export those records for review.
