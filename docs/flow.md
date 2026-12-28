# System architecture and routing

[System overview](../README.md#architecture) · [Compiled graph](../app/graph.py) · [State and output types](../app/schemas.py) · [Storage](../app/storage/events.py)

## One graph invocation per input

~~~mermaid
flowchart TD
    U[Submitted event] --> V{Matching event ID?}
    V -->|Identical| Replay[Return saved result and retry pending logs]
    V -->|Same ID with different text or visit| Reject[Reject]
    V -->|New| Load[Lock visit and load state]
    Load -->|Stale expected stage| Reject
    Load --> C[Calling Agent]
    C -->|Repair details| D[Detail Collection Agent]
    C -->|Question| K[Knowledge retrieval]
    C -->|Menu, silence, hazard or opt-out| A[Decision Agent]
    D -->|Question| K
    D -->|Partial, complete or invalid| A
    K -->|Verified answer or unsupported| A
    A -->|Review stage unless blocked| H[Human handoff]
    A -->|Other outcomes| Commit[Save outcome in SQL]
    H --> Commit
    Commit --> M[Publish MongoDB documents by event ID]
    M --> Response[Reply and wait or end]
    C -. instrumented run .-> L[LangSmith when enabled]
    D -. live branch .-> LC[LangChain prompt and Groq structured output]
    LC -. Pydantic and source checks .-> D
~~~

The persisted stage, retries, previous details, proposed time, offered alternatives and opt-out flag shape the next invocation. A new browser session also carries the active dataset version. The graph ends after every turn. The browser continues until confirmation, cancellation, review or manual stop. An availability change can flag review while still offering choices 2 and 3.

## Speech loop

~~~mermaid
flowchart LR
    Start[Start Call] --> Permission[Microphone permission and greeting]
    Permission --> Play[Azure playback or browser fallback]
    Play --> Done{Terminal?}
    Done -->|Yes| Stop[Release microphone]
    Done -->|No| Listen[AudioWorklet listening]
    Listen -->|Voice then pause| Upload[WAV to Groq Whisper]
    Listen -->|Keypad| Input[FastAPI turn]
    Upload --> Input
    Listen -->|First 25 seconds silent| Remind[Local reminder]
    Remind --> Play
    Listen -->|Second silent window| Empty[One no-answer turn]
    Empty --> Input
    Input --> Reply[LangGraph result]
    Reply --> Play
~~~

Capture disconnects during playback. English and Hindi select transcription hints. Hinglish uses automatic language detection and Hindi replies. End Call cancels local work. After an uncertain submitted turn, inspect Agent Logs before retrying.

## Scheduling and persistence

~~~mermaid
flowchart TD
    A{Decision} -->|Clarify| Hold[Keep reservation and save reason]
    A -->|Cancel| Free[Release previous slot]
    A -->|Complete details| Check{Trained technician and free slot?}
    Check -->|No| Hold
    Check -->|Yes| Reserve[Update unique technician date slot]
    Reserve -->|Moved| Free
    Reserve -->|Unchanged| Save[Commit SQL transaction]
    Free --> Match{Eligible waiting customer?}
    Match -->|First by queue position| Promote[Create confirmed visit and assignment]
    Promote --> Save
    Match -->|None| Save
    Hold --> Save
    Save --> Snapshot[Pending SQL event snapshot]
    Snapshot --> Docs[Mongo transcripts, details, decisions and review]
    Docs -->|Success| Clear[Clear pending flag]
    Docs -->|Failure| Retry[Retry delivery using event ID]
    Retry --> Docs
~~~

A uniqueness conflict rolls back the scheduling savepoint, preserving the original assignment. Promotion must match the released technician and window. Opted-out or already booked customers are excluded.

## Grounded answers

The [retriever](../app/rag.py) indexes English and Hindi catalogue entries with TF-IDF. It checks topic scope and requires a single matching record. When generation is enabled, the proposed answer must equal the stored quote. A verified reply includes the source ID and resumes the prior stage. Unsupported scope or failed lookup goes to review. A provider cannot issue scheduling commands.
