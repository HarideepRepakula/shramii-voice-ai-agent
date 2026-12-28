# Phase 7.2 end-to-end verification · 28 December 2026

Tests use fictional visits, a private PostgreSQL schema and a temporary MongoDB database per fixture. The active dashboard dataset was inspected read-only. All telephone permissions remained off.

## Mandatory cases

Each row passed both graph and API tests. An independent replay recorded node entries with a LangChain callback. C = Calling, E = Detail Collection, K = Knowledge, D = Decision, H = Handoff. A slash separates turns. Every turn produced one SQL call response, one Mongo transcript and one decision log. **X/H** counts additional extracted JSON and handoff documents. No schedule row changed in these cases.

|Input|Expected|Observed action and stage|Route|Recorded reason|SQL turns, X/H and other changes|Result|
|---|---|---|---|---|---|---|
|7|Repeat menu|wrong_key → calling|CD|Invalid menu selection|1, 0/0, retry 1|Pass|
|Empty input|Hold reservation silently|no_answer → handoff, empty reply|CDH|No answer, reservation held for follow-up|1, 0/1, review|Pass|
|1 → I will not be home|Pause and offer 2 or 3|unavailable → unavailable|CD/CD|Customer changed availability|2, 0/1, review, still accepts a choice|Pass|
|1 → sometime after lunch maybe|Ask for exact time|unclear → confirm|CD/CD|Time is ambiguous|2, 0/0, retry 1|Pass|
|C4 chooses 3 → washer leaks, Park, 09:00–11:00|Retain old slot, offer another|full → reschedule, offered 16:00–18:00|CD/CED|Requested change unavailable|2, 1/0, retry 1|Pass|
|1 → burning smell|Immediate escalation|urgent → handoff|CD/CDH|Possible appliance hazard|2, 1/1, urgent flag|Pass|
|What is the repair price?|Avoid unsupported quote|question → handoff|CKDH|No verified answer available|1, 0/1, review|Pass|
|do not call me again|Suppress future calls|opt_out → handoff|CDH|Customer declined future calls|1, 0/1, do_not_call true|Pass|

## Workflow and resilience matrix

|Area|Expected|Observed|Result|
|---|---|---|---|
|English, Hindi, Hinglish|Confirm valid details in all three|Structured fixture extraction confirmed all three, live bilingual clarification confirmed after a partial turn|Pass|
|Shared state and validation|Keep good fields, reject ambiguous windows|Corrections and time-only follow-ups retained other fields. Ambiguity prompted clarification. Repeated failures escalated|Pass|
|Cancellation|Promote only eligible customers|C1 promoted C11 once on replay. C2 left its slot open|Pass|
|Reschedule and dispatch|Validate skill, slot and capacity|Accepted alternative, verified assignments and daily SQL output in [database evidence](database.md#phase-72-dispatch-check)|Pass|
|Concurrency and duplicate IDs|One successful claim|Two washers contested T2 at 16:00. One move, one conflict. Identical events replayed, conflicting input rejected|Pass|
|FAQ and prices|Exact catalogue quotes and source IDs|Both languages for F1–F3 and P1–P4, including ₹299 inspection, ₹599 AC, ₹449 washer and ₹399 fridge cleaning. Hinglish examples retrieved P1, P2, P4 and F3|Pass|
|Unknown or compound scope|Escalate without invented terms|Rejected unsupported warranty and mixed services, including gas refill. Fabricated ₹999 model answer rejected|Pass|
|PostgreSQL operational error|Roll back partial move|Injected promotion failure left schedule unchanged and no failed turn committed|Pass|
|Mongo reconnect|Permit safe replay|Pending SQL event recovered with one transcript and pending flag cleared|Pass|
|Groq timeout|Limited retry, no unsafe booking|Two model attempts led to review. RAG timeout also escalated|Pass|
|LangSmith outage|Keep business operation independent|Injected SDK write timeouts allowed cancellation and replay with one event|Pass|
|Whisper connection and Azure timeout|Safe UI error|Mocked endpoints returned 503 without secret leakage. Browser failure recovery exercised|Pass|
|Browser controls|No overlapping turns or leaked recording|Headless Chrome with synthetic tone and mocked APIs exercised permission denial, listening, speech, playback, reminder, keypad, mute/unmute, end, terminal state, duplicates, late replies and network/TTS/STT failures|Pass|
|Signal and stale input|Bound audio, reject stale stage|Three detector tests passed. Backend rejected stale silence. First 25-second reminder stays local|Pass|
|Streamlit|Render eight pages and reconcile metrics|AppTest rendered Overview, Call Simulator, Voice Simulator, Technician Schedule, Waiting List, Human Handoffs, Agent Logs and Live Calls with zero exceptions. Dialing locked was expected|Pass|

Catalogue tests use deterministic local retrieval. Live Groq tests also exercised selected FAQ and pricing answers. Narrow price matching may route unusual wording to human review. Failure injection uses mocks at service boundaries, without interrupting running databases.

## Verified LangSmith runs

The following run IDs were read back from the configured private project. Sign in to that project to inspect them. The rejected visit deliberately raises an error. Handoff is a successful workflow outcome.

|Flow|Run ID|Observed|
|---|---|---|
|Confirmation|cc4df646-9373-4467-995c-4a495a9b5f1c|Success, confirmed|
|Missing booking|9240d4e2-7dee-4df8-979e-f7c32319d0d8|Error, unknown visit|
|FAQ or price retrieval|01a2bc8e-9c11-7652-840b-98b7d683e4ee|Success|
|Urgent handoff|b72d1521-e3d7-4b75-a093-77831ce79d4c|Success, urgent|
|English details then Hindi time|c7275eb8-9021-418d-9fab-f0b57f9ff680|Success, confirm → partial → confirmed|

## External service boundaries

The live Azure-to-Whisper replay returned HTTP 200 for both synthesis and transcription. English produced 22,608 MP3 bytes and the expected washing-machine sentence. Hindi produced 38,016 bytes. Whisper rendered छह as छे, a supported variant. This replay used generated audio.

The historical Phase 7.2 rerun reached the Groq daily request ceiling during the submission trace (HTTP 429, 100 of 100 requests). The later English and Hindi signed callback simulations returned model_error. Both use simulated telephony and live extraction. All three had passed on the preceding run. The successful trace IDs above are retained separately from the quota failure. Wait for quota before repeating live checks. The later [Phase 7.5 complete run](results.md) passed with live checks enabled.

## Manual sign-off

- [x] English physical confirmation previously reported by the user.
- [ ] Follow the [Voice Studio guide](browser-voice.md) for Hindi, including a time-only correction.
- [ ] Test Hinglish on a physical microphone and compare transcript, JSON and appointment status.
- [ ] Listen for pronunciation, playback volume and echo. Check mute and end on the recording device.

Headless audio is synthetic and muted. Telephone interaction remains unverified and disabled. See [suite results](results.md).
