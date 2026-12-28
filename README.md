# Shramii Voice AI

**Confirm next-day appliance repairs in English or Hindi, collect missing details and keep technician assignments consistent.** Shramii is a local demonstration built with fictional customers. Text simulation works without a model key. Hands-free browser conversations also support Hinglish.

[Assignment matrix](docs/README.md) · [Architecture](docs/flow.md) · [One-page integration design](docs/integration.pdf) · [Test report](docs/results.md) · [Demo script](docs/demo.md) · [Security](SECURITY.md)

![Overview showing appointments, workload and promotions](docs/screenshots/overview1440.png)

## Business problem and solution

A dispatcher has ten bookings for tomorrow, three technicians and four waiting customers. A missed visit wastes a technician’s time. Cancelling the wrong reservation or promising an unavailable time creates a second problem.

Shramii holds a reservation while asking for confirmation, checks availability before moving it and promotes the first eligible waiting customer when a slot opens. Every decision carries a reason. A dispatcher can review hazards, persistent ambiguity, missed calls and unanswered questions.

## Architecture

~~~mermaid
flowchart LR
    T[Streamlit simulator] --> A[FastAPI]
    B[Voice Studio] --> W[Groq Whisper]
    W --> A
    B -->|Keypad| A
    A --> G[LangGraph turn]
    G --> C[Calling Agent]
    C -->|Details needed| D[Detail Collection Agent]
    C -->|Question| R[FAQ and price retrieval]
    D -->|Question| R
    C -->|Menu or safety| S[Decision Agent]
    D -->|Validated details| S
    R --> S
    S -->|Review required| H[Human handoff]
    H --> P[(PostgreSQL)]
    S --> P
    P -->|Event delivery| M[(MongoDB)]
    G -. Optional tracing .-> L[LangSmith]
    A -->|Voice reply| Z[Azure Speech]
    Z --> B
~~~

|Component|Responsibility|
|---|---|
|Calling Agent|Presents the 1/2/3 menu, checks opt-out and urgent signals, routes invalid keys, questions and silence.|
|Detail Collection Agent|Uses a LangChain prompt, Groq model and Pydantic schema for structured output. Retains issue and landmark across turns and asks for unclear time windows.|
|Decision Agent|Checks technician skill, capacity and appointment state. Commits a change, asks for clarification or routes to a person.|
|RAG|scikit-learn TF-IDF searches [three FAQs](data/faq.json) and [four prices](data/prices.json). Live answers must match the retrieved quote. Missing support triggers review.|
|Interfaces|Python 3.11, FastAPI, Streamlit, browser JavaScript and Web Audio. The browser uses Groq Whisper for transcription and Azure Speech or browser synthesis for replies.|
|Observability|Optional LangSmith tracing records model and workflow runs. Agent Logs shows original and normalized text, extracted fields, route when recorded, and decision reason.|

[Detailed routing and persistence diagrams](docs/flow.md) explain the conditional branches. A menu selection does not require a model call.

## Why two databases

**PostgreSQL** owns customers, visits, technicians, waiting entries, responses and the final schedule. Transactions and row locks protect a change and any promotion. A unique constraint on technician, service date and slot prevents two simultaneous requests from taking the same window.

**MongoDB** stores transcripts, structured JSON, decision logs and review events with different document shapes. Each event shares an ID with PostgreSQL. Failed document delivery leaves a pending SQL snapshot for idempotent replay. The two stores can briefly differ. See the [schema, queries and real sample results](docs/database.md).

## Install on Windows

Start local PostgreSQL and MongoDB services. Use Python 3.11 and PowerShell at the extracted project root. The tested interpreter was Python 3.11.7. Use a dedicated local PostgreSQL login with access to the maintenance database and permission to create the demo database and schemas. An administrator can pre-create the database and grant schema access. The tests need permission to create and remove isolated SQL schemas and MongoDB test databases.

~~~powershell
py -3.11 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pip check
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
~~~

Use a fresh folder for installation. Existing shell variables take precedence over [.env.example](.env.example) values copied to your local file.

| Setting | Configuration |
|---|---|
| `POSTGRES_URL` | Supply your own login in the template, URL-encode special characters, use localhost or 127.0.0.1 and keep the dedicated database name `shramii_phase1`. |
| `MONGO_URI`, `MONGO_DB` | Local MongoDB, same database name. Tests also need permission to create and remove isolated test databases. |
| `GROQ_API_KEY`, `GROQ_MODEL` | Optional for live turns. The recorded runs used `openai/gpt-oss-120b`. Speech input uses `whisper-large-v3-turbo`. |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, `LANGSMITH_ENDPOINT` | Keep tracing false for private practice. Set true with your project and matching regional endpoint for remote traces. Use fictional inputs only. |
| `TTS_PROVIDER`, `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Optional Azure synthesis. Use the region of the same resource. Browser speech depends on installed voices. |
| `PHONE_PROVIDER`, `PHONE_ENABLED`, `PHONE_VERIFIED_CONSENT`, `PHONE_AGENTSTREAM_CONFIRMED` | Keep the provider selector at `twilio` and all three flags false. Leave the optional carrier fields empty for browser and text demonstrations. |

### Initialize and start

Run the following once from the configured project root. Seeding initializes the CLI tables and MongoDB collections. The dashboard creates its separate versioned dataset when first accessed.

~~~powershell
.\.venv\Scripts\python.exe -m db.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
~~~

Open a second PowerShell terminal in the same directory.

~~~powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
~~~

Check [health](http://127.0.0.1:8000/health) for both databases. Open the [dashboard](http://127.0.0.1:8501). Configuration indicators do not measure provider quota.

## Demonstrate a booking

1. Choose **Call Simulator → Offline mock** and select an unused visit such as Nitin Roy (C4). Press **1**, then enter `washer leaks | Rose Park | 11:00-13:00`.
2. Inspect Agent Logs and Technician Schedule. A fresh matching reservation becomes confirmed. Use **Guided demo** on unused visits to exercise the eight assignment cases.
3. For speech, open [Voice Studio](http://127.0.0.1:8000/voice) with a different open appointment, choose a language, press Start Call and allow microphone access. Wait for **Listening** after the appliance and time announcement. Say or press **1** to confirm and provide details, **2** to cancel or **3** to reschedule. Studio prefers a fresh visit. **Resume Call** continues a saved conversation from its current step. Use fictional details only. [Voice guide](docs/browser-voice.md) · [Presentation guide](docs/presentation.md)
4. For the separate CLI dataset, run `.\.venv\Scripts\python.exe -m app.simulate C1 --offline`. A blank reply simulates no answer. Use `/exit` to stop.

![Hands-free browser simulation with keypad and transcript](docs/screenshots/voice1440.png)

## API overview

The [local OpenAPI interface](http://127.0.0.1:8000/docs) shows request schemas. The application uses an isolated optional gateway for carrier callbacks.

|Method and route|Purpose|
|---|---|
|GET /health, /stats, /visits, /customers|Check local services and view tomorrow’s workload.|
|POST /calls/{visit_id}/start|Return the simulated greeting without dialing.|
|POST /calls/{visit_id}/turns|Submit text, mode and event UUID. Browser clients also send stage and dataset version.|
|GET /schedule, /waiting-list, /handoffs, /logs|Inspect dispatch, queue and review evidence.|
|GET /rag?q=...|Inspect local retrieval results.|
|POST /speech/transcribe, /speech/synthesize|Transcribe audio or synthesize a reply. These may use provider quota.|

## Tests and assignment results

With the local databases running, use the following commands. The JavaScript checks require Node 22 and Chrome. The headless test needs the local backend. Set `CHROME_BIN` if Chrome is elsewhere.

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/detector.test.mjs
node tests/browser-call.mjs
~~~

The default Python suite skips eight external checks. **The 29 December 2026 run passed all 253 Python tests with both external test options enabled, zero failures and zero skips. Three detector tests and the synthetic Chrome workflow passed separately.** See [results and private trace access](docs/results.md) for the exact distinction between live and simulated checks.

|Mandatory input|Observed response|Result|
|---|---|---|
|7|Repeat menu|Pass|
|No answer|Hold booking for follow-up|Pass|
|Confirmed, then unavailable|Pause and offer cancellation or a move|Pass|
|After lunch, maybe|Request an exact window|Pass|
|Full slot|Preserve original and offer another|Pass|
|Burning smell|Urgent human review|Pass|
|Unknown repair price|Decline to quote and escalate|Pass|
|Do not call again|Persist opt-out and block contact|Pass|

The [ten JSONL examples](data/examples.jsonl) contain five English and five Hindi replies. They are labelled assignment examples. No model was fine-tuned.

## Security, limitations and next steps

This is a **localhost demonstration without user authentication**. Keep secrets in the ignored local environment and never expose databases or the main API. Use fictional data, including in private traces. Read [SECURITY.md](SECURITY.md) before sharing.

Live voice depends on provider availability and microphone quality. English physical confirmation was reported by the operator. Hindi and Hinglish physical sign-off remains pending. Interactive telephone calls are disabled and unverified. [Carrier limitations](docs/phone-setup.md) are separate from the assignment’s simulation path.

Before any shared deployment, add scoped user authentication and quotas, restrict database privileges, establish retention rules and evaluate speech recognition across devices. Reviewer trace access and the recorded video still require the owner’s action.
