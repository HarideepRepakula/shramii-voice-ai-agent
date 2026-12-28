CREATE TABLE IF NOT EXISTS customers (
 id text PRIMARY KEY, name text NOT NULL, mock_phone text UNIQUE NOT NULL,
 address text NOT NULL, do_not_call boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS technicians (
 id text PRIMARY KEY, name text NOT NULL, skills text[] NOT NULL, slots text[] NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
 id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
 service_date date NOT NULL, appliance text NOT NULL,
 status text NOT NULL DEFAULT 'reserved', stage text DEFAULT 'calling',
 retry_count integer DEFAULT 0, reason text, review_required boolean DEFAULT false,
 UNIQUE(id, service_date)
);
CREATE TABLE IF NOT EXISTS waiting_list (
 id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
 service_date date NOT NULL, appliance text NOT NULL, preferred_slot text NOT NULL,
 queue_position integer NOT NULL, status text DEFAULT 'waiting',
 promoted_visit_id text UNIQUE REFERENCES visits,
 UNIQUE(customer_id,service_date)
);
CREATE TABLE IF NOT EXISTS call_responses (
 event_id text PRIMARY KEY, visit_id text NOT NULL REFERENCES visits,
 received_at timestamptz DEFAULT now(), input_type text NOT NULL,
 raw_response text, outcome text, reply text, log_pending boolean DEFAULT false,
 pending_payload jsonb
);
CREATE TABLE IF NOT EXISTS schedule (
 visit_id text PRIMARY KEY, technician_id text NOT NULL REFERENCES technicians,
 service_date date NOT NULL, slot text NOT NULL CHECK
 (slot IN ('09:00-11:00','11:00-13:00','14:00-16:00','16:00-18:00')),
 status text NOT NULL DEFAULT 'reserved' CHECK(status IN ('reserved','confirmed')),
 FOREIGN KEY(visit_id,service_date) REFERENCES visits(id,service_date),
 UNIQUE(technician_id, service_date, slot)
);
