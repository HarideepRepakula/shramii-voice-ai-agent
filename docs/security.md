# Phase 7.4 · Security and privacy audit

Reviewed 28 December 2026. This is a single-operator, localhost demonstration with fictional data. Publishing source and exposing a running service are separate decisions. The application has **no user authentication, ownership checks or production authorization**. A process on the machine can read records, submit changes, reset the active dataset and use configured provider quota. Never expose the dashboard, main API or databases through a tunnel.

## Findings by priority

|Priority|Observation|Required follow-up|
|---|---|---|
|High · local environment|PostgreSQL listens on all IPv4 and IPv6 interfaces. All observed TCP access rules were loopback-specific. One narrowly scoped loopback rule uses trust for the configured role, on a different database. The app role is a superuser.|Before shared use, restrict the listener to loopback, review that trust rule and the host firewall, use a dedicated least-privilege runtime role and separate setup privileges. Remote connectivity was not tested.|
|High · deployment|No login, resource ownership, request rate limit or per-user cost limit. Streamlit and FastAPI were observed on 127.0.0.1 only.|Keep the demo private. Require authenticated sessions, server-side authorization on every read and write, CSRF protection, quotas and audit retention before deployment.|
|Medium · local environment|MongoDB listened on 127.0.0.1. Authorization was unset in server options and the demo URI has no credentials.|Use authenticated, scoped access before sharing a machine or storing real data.|
|Medium · privacy|SQL snapshots and Mongo documents hold raw and normalized transcripts and extracted details. A dataset reset switches versions and retains previous records.|Use fictional details only. Establish retention, deletion, encryption and access policies before collecting real data.|
|Medium · external services|Live audio can go to Groq, response text to Azure, workflow inputs and outputs to LangSmith, and fallback speech to browser-selected services. Configured tracing is not automatic redaction.|Keep secrets and personal data out of the UI. Review trace visibility, retention and any shared links. Disable tracing when it is unnecessary.|
|Resolved · configuration|Duplicate phone provider and enablement settings were consolidated after the audit. Local carrier credentials, destination numbers, tunnel URL and signing material were removed.|Keep calling, consent and AgentStream confirmation false. The template lists optional carrier settings separately.|

The review left database passwords, roles, listeners, access rules and service subscriptions unchanged. See [PostgreSQL connection settings](https://www.postgresql.org/docs/current/runtime-config-connection.html) for listener scope.

## Publication boundary

This repository had no commits, tracked files, reflog entries or Git objects at audit time. A first commit must be reviewed as a complete snapshot. The review included the untracked candidate set, local configuration, ignored logs, caches, a prior ZIP, virtual environment exact-value comparisons, PDF text and the eight UI screenshots. Provider keys, connection credentials and local telephone values were compared without printing their contents. Pattern matches were reviewed for placeholders, local URI defaults, runtime URL construction, mock credentials and synthetic fixture numbers. No configured secret was identified in the publication candidates. The two nonstandard wrong-recipient test literals were replaced with synthetic fixtures. Prior local archives remain excluded.

The template has blank provider credentials, dummy PostgreSQL login values and a credential-free loopback MongoDB URI. The Streamlit theme is intentionally included. Private Streamlit configuration, .env, caches, logs, dumps, recordings, temporary files and packaging artifacts are excluded. The project contains authenticated LangSmith workspace links and run IDs for assignment evidence. These are identifiers, not access tokens. Remote access permissions and previous copies outside this workspace were not audited. Local sync storage is outside Git's control. The scan does not certify every encoded value or the contents of ignored audio.

Before publishing, inspect the intended files with `git ls-files --others --exclude-standard`. After staging, review `git diff --cached --name-status` and the actual diff privately. Keep the local environment, temporary exports and old ZIP out of the submission. If a real secret is ever discovered in a shared copy, revoke or rotate it with the provider, check usage, then remove it from all affected copies. No rotation was performed.

## Application controls

|Surface|Verified controls and remaining limits|
|---|---|
|Health, stats, customers, visits, schedule, waiting list, handoffs and logs|Local client and hostname guards, forwarded-header rejection, no permissive CORS, no-store and framing restrictions. These routes still disclose demo records to local clients.|
|Start, turns and reset|POST origin and fetch metadata checks, 32 KiB control body cap including streamed requests, typed UUIDs and allowlisted modes, bounded text, generic invalid-input responses. Event replay uses visit and input identity. Browser version and expected stage checks reject stale submissions. Those fields are optional for legacy clients. Reset requires a literal confirmation, which is not authorization.|
|RAG and AI|Bounded question length, scoped catalogue lookup, exact quote verification, strict structured output and deterministic scheduling. Explicit control requests bypass retrieval and extraction for review. Conflicting confirm/cancel requests ask for clarification. Keyword filters cannot identify every possible wording. The model has no SQL, shell or dialing tools.|
|Browser assets and speech|Same-origin asset policy, no embedding, DOM text rendering and plain-text issue display. Uploads are streamed with a 10 MiB limit and format signatures. No caller-controlled file paths. Signature checks do not fully decode or validate media. TTS accepts bounded text with escaped SSML. Provider errors return safe messages.|
|PostgreSQL and MongoDB|Parameterized SQL values, trusted identifiers, typed MongoDB filters, single local connection targets, row locks, transaction rollback and a unique technician/date/slot constraint. SQL is authoritative. Mongo delivery uses idempotent upserts and pending replay. The two stores are eventually consistent.|
|Local phone history, refresh and initiation|Local controls only. Refresh can query the configured provider for a known record. The application cannot dial via Twilio. Exotel dialing requires explicit confirmation, a configured test recipient, consent, provider readiness, a valid visit, no opt-out and no conflicting active request. A configured number alone does not prove ownership.|

## Isolated telephone gateway

The gateway has no main API, database-management, Swagger or dial routes. Keep both authorization switches false. Static greeting and menu probes can be unsigned and must never open bookings. Interactive requests require authentication.

- Twilio verifies the signed configured URL and submitted fields with the provider SDK, rejects duplicate signature headers and checks account, caller, destination and call identity. Turn fingerprints and sequence checks allow identical retries while rejecting conflicts. A grant is optional. Sessions expire after 600 seconds with at most nine Gather turns. This is an application limit, not a guaranteed carrier hangup. The separate DTMF diagnostic binding is process-local.
- Exotel uses separate per-call status and media credentials. Status reconciliation uses the authenticated provider API. Media requires matching call and account identity and a valid claim. The handshake has a five-second limit, conversation processing 170 seconds and the provider request a 180-second time limit. Authorization also checks enablement, verified consent and AgentStream confirmation. Do not log signed URLs. Keep access logs off and use the documented WebSocket size cap.
- The tests use simulated requests, mock credentials and isolated databases. No current carrier entitlement, live signature delivery or real telephone conversation was verified.

## Reproduction

Use the [local test instructions](results.md) with external opt-ins disabled. The additional [security checks](../tests/test_security.py) cover local control requests, database targets, revoked gateway authorization, instruction handling, conflicting choices, opt-out and unsupported policies. Existing suites cover malformed extraction, stale turns, upload errors, signed callback fixtures, duplicate events, contention, rollback and pending-event recovery. Dependency consistency was checked with pip check. This is not a dependency advisory scan or a production security certification.
