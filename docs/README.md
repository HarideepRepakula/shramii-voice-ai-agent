# Assignment compliance matrix

Reviewed all three pages of the supplied AI/ML Intern Assignment. The original PDF is excluded from the submission. Paths are relative to the project root. “Pass” refers to the supported simulation. [Case-level evidence](end-to-end-testing.md) and the [final test report](results.md) supplement this matrix.

## Mandatory requirements

|Assignment requirement|Status|Source or artifact|Test evidence|Reviewer demonstration and limits|
|---|---|---|---|---|
|Mock data only, ten visits tomorrow, three technicians and four waiting|Pass|data/seed.json, db/seed.py|test_setup.py, test_schedule.py|Inspect the fixture or a new demo. Existing activity changes totals.|
|Calling Agent, exact 1 confirm, 2 cancel, 3 reschedule menu and suitable replies|Pass|app/agents/calling.py, app/main.py|test_api.py, test_cases.py|Start a visit in Call Simulator. Use separate open visits for different outcomes.|
|Save every valid turn including wrong key and no answer|Pass|app/storage/events.py|test_cases.py, test_api.py|Send 7 or No answer. Compare Agent Logs to call_responses.|
|Follow up confirmations and reschedules for problem, landmark and preferred time|Pass|app/agents/details.py, app/windows.py|test_bilingual_turns.py, test_phase2.py|Select 1 or 3 and supply details in turns. Inspect missing-field prompt.|
|Convert Hindi or English free text or speech to JSON|Pass|app/schemas.py, app/agents/details.py|test_details.py, test_speech.py|Live Groq accepts natural text. Offline mock uses field separators. See JSONL for exact labels.|
|Build tomorrow’s schedule and fill released slots|Pass|app/agents/decision.py|test_schedule.py|Cancel C5 with eligible C12 waiting. Check assigned technician. No match means vacancy.|
|Route unclear or urgent cases to people and explain decisions|Pass|app/agents/decision.py, app/agents/calling.py|test_cases.py|Report burning smell or repeat an ambiguous answer. Compare reason and handoff record.|
|Use LangGraph state, branching and human handoff|Pass|app/graph.py, app/schemas.py|test_api.py, test_cases.py|Expand Overview architecture. Inspect actual node history for new events.|
|Use LangChain prompts, model calls and structured output|Pass|app/agents/details.py, app/rag.py|test_details.py, test_traces.py|Open the successful trace. The offline parser is a test double.|
|Write a short FAQ and price list, retrieve grounded answers, admit unknowns and escalate|Pass|data/faq.json, data/prices.json, app/rag.py|test_rag.py, test_system_verification.py|Ask inspection fee then unknown total repair cost. Only supported items receive quotes.|
|Use LangSmith and share one success and one failure|Verified privately, access pending|[Run metadata](trace-summary.json), tests/test_traces.py|Both original runs read back, opt-in test passed|[Open trace links](results.md#genuine-langsmith-evidence). Owner must confirm reviewer access.|
|Design integration with an existing platform on one page, APIs, webhooks, storage and failures|Complete|[Integration PDF](integration.pdf), [HTML](integration.html)|One rendered A4 page visually inspected|Open PDF. External partner connector is conceptual.|
|PostgreSQL customers, visits, technicians, waiting list, responses and schedule|Pass|db/schema.sql, db/seed.py|test_setup.py, test_system_verification.py|Show DDL, select active demo schema then run db/demo_queries.sql.|
|Show SQL listing tomorrow’s schedule by technician|Pass|[Query](../db/demo_queries.sql), [observed rows](database.md)|test_system_verification.py, active readback|Rows are ordered by technician and slot. Filter confirmed rows for dispatch.|
|MongoDB transcripts, extracted JSON and decision logs. Show a document and query for human cases|Pass|app/storage/events.py, [sample](mongo-sample.json)|test_system_verification.py|Run the [mongosh queries](database.md#mongodb) with the dashboard prefix.|
|Explain database selection and prevent double booking|Pass|[Rationale](../README.md#why-two-databases), db/schema.sql|test_schedule.py concurrent requests and rollback|Show UNIQUE constraint and the one-winner test.|
|Show all eight specified edge cases|Pass, 8/8 twice|tests/test_cases.py, tests/test_api.py|[Eight outcomes](results.md#eight-mandatory-outcomes)|Run the mandatory test command or guided cases with unused customers.|
|Include ten Hindi or English input-to-JSON examples|Pass|[JSONL](../data/examples.jsonl)|test_details.py, test_setup.py|Five per language. Labels only, no training.|
|Code repository with README and setup|Prepared locally|[README](../README.md), requirements.txt, .env.example|Pinned versions and local services checked|Extract ZIP and use Windows instructions. No remote publication.|
|Flow diagram and integration design page|Complete|[Mermaid diagrams](flow.md), [PDF](integration.pdf)|Compared against compiled graph definition and database services|Use a Mermaid-compatible viewer and PDF reader.|
|Results and sample data in submission|Complete|[Report](results.md), [examples](../data/examples.jsonl)|235 Python checks passed in the final run|Show case matrix, JSONL and private evidence.|
|Three-minute demonstration video|Recording pending|[180-second script](demo.md)|Offline sequence rehearsed in isolated fixtures|Owner must record and submit the actual video.|
|Explain the system during a 20-minute technical review|Preparation provided|[Flow](flow.md), [database walkthrough](database.md)|Interview prompts below|Personal oral defence remains the candidate’s responsibility.|

## Optional enhancements and boundaries

|Enhancement|Evidence|Limit|
|---|---|---|
|Streamlit dashboard and hands-free browser simulation|[Screenshots](presentation.md), tests/browser-call.mjs|Chrome automation uses synthetic sound. Physical Hindi and Hinglish checks remain pending.|
|Hinglish and voice input/output|app/speech.py, app/browser/voice.js, test_bilingual_turns.py|Provider quota and speech recognition vary. Text simulation satisfies the assignment.|
|Trial telephony on owned or consented numbers only|[Provider notes](phone-setup.md), tests/test_phone.py, tests/test_twilio_voice.py|Disabled. Authentication and eligibility limitations prevent claiming interactive live success. No call required.|

The assignment allows a two-day simulation and AI coding tools. Its evaluation weights are logic and cases 30, working flow 25, tools and databases 20, integration design 15 and clarity 10. These weights do not constitute an awarded score.

## Interview prompts

- **Why does pressing 1 leave the slot reserved?** The customer has expressed intent. The details and a valid schedule still need confirmation.
- **What happens if two people request the last slot?** SQL uniqueness decides the winner. A savepoint protects the losing customer's original slot.
- **What if MongoDB fails?** Once SQL commits, its pending payload can be replayed without repeating a cancellation. An outage before dataset initialization can still block the request.
- **Why does RAG decline a repair total?** The list quotes individual fees. It contains no confirmed diagnosis or total.
- **Why is the failed trace useful?** It shows a real rejected booking ID and where execution stopped before any schedule change.
