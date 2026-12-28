# Hands-free browser call

The dedicated page runs on FastAPI’s loopback origin. Streamlit links to it from Voice Studio. No tunnel, virtual number, provider call, WebSocket service, new frontend dependency or phone permission flag is needed. Leave `PHONE_ENABLED=false` and `PHONE_VERIFIED_CONSENT=false`. The existing signed telephone adapters remain separate.

## Try it

1. Follow the [local installation guide](../README.md). Start PostgreSQL and MongoDB. Configure Groq for Whisper and live extraction and Azure for synthesis. LangSmith is optional. Keep only fictional customer information in the demo.
2. Run `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers` from the root if the private API is stopped. No build step is needed.
3. Open [Voice Studio](http://127.0.0.1:8000/voice) in a recent desktop Chrome or Edge tab. Use headphones in a quiet room. Keep the tab in front. Use only one browser session per appointment.
4. Studio prefers an unused visit. **In progress** and **Resume Call** indicate a saved conversation. Choose a fresh visit for the opening menu, which announces the appliance and reserved time before accepting a spoken or keypad choice. Select **C1 · Mira Rao**, English and **Start Call**. Allow site microphone access. Wait for **Listening**. Say “One” or press **1**. Wait for the follow-up, then say “The fridge is warm near Rose Park, nine to eleven.” Allow about 1.2 seconds of silence. Verify the reply, appointment, extracted fields and transcript. The session closes after the confirmation plays.
5. For Hindi use **C10 · Ravi Lal**, select **हिन्दी**, then say “एक” or press **1**. After the prompt say “फ्रिज बंद है, मंदिर के पास, शाम चार से छह बजे।” Confirm the 16:00–18:00 slot. If a detail is unclear, give the exact window when prompted.
6. On a separate fresh visit, ask “What is the inspection fee?” Look for P1 and the resumed menu. Press **Mute**. Verify the microphone stops and keypad still works. **Unmute** to speak again. **End Call** releases the mic without submitting a cancellation. **2** cancels the fictional booking. **3** requests another slot.
7. To test silence, leave an open visit unmuted. After 25 seconds of listening the agent asks once for a reply. The reminder is local and does not advance the graph. Another 25 seconds of listening without input submits one no-answer turn and sends it to review. Prompt generation and playback are outside both listening windows.
8. Use [Streamlit](http://127.0.0.1:8501) to inspect Agent Logs, Technician Schedule and Human Handoffs. The Call Simulator and the manual voice simulator inside Voice Studio still allow reviewed input. Reset demo creates a new version if needed. Reload Voice Studio after a reset. Do not reset during an active call.

## Bilingual speech and clarification

Select English for Indian English, हिन्दी for Hindi, or Hinglish for mixed speech with Hindi replies. The browser sends the input selection to Whisper. English and Hindi explicitly set ISO language codes. Mixed input leaves language detection automatic. Short domain prompts supply spelling context without a specific booking, address or appointment time. The manual auto setting stays unprompted. See [Groq speech-to-text guidance](https://console.groq.com/docs/speech-to-text).

In Agent Logs, the original submitted text is always visible. When normalization changes it, the normalized input is displayed below. PostgreSQL retains the original in call_responses.raw_response and normalized_text in pending_payload. MongoDB transcripts retain text and normalized_text. Earlier events remain untouched. The manual simulator stores the reviewed submission. The hands-free page submits the original recognized phrase, including spoken menu words. Audio is processed in memory.

Whitespace, Devanagari numerals and common fridge spelling variants are normalized conservatively. The time parser separately recognizes number words, Hindi and Roman Hindi connectors and supported hour ranges. It does not convert an uncertain place name into a guessed location. A time-only answer can complete an existing issue and landmark. Supply individual corrections before the final confirmation. Once the booking has been confirmed the browser session ends.

### Microphone rehearsal on open visits

Press **1** after the greeting on each visit. Wait for **Listening** between replies. Use a fresh demo if the example appointments have already closed.

| Mode | Visit | Fictional reply | Expected window |
|---|---|---|---|
| English | C4 | My washing machine is leaking near Rose Park. Please come between eleven AM and one PM. | 11:00–13:00 |
| हिन्दी | C10 | मेरा फ्रिज काम नहीं कर रहा है। मैं मंदिर के पास रहता हूँ। शाम चार से छह बजे आइए। | 16:00–18:00 |
| Hinglish | C7 | AC cooling nahi kar raha hai, park ke paas, dopahar do se chaar baje. | 14:00–16:00 |

For a clarification rehearsal, use C10 **instead of** the single-turn Hindi test. First give the problem and landmark. Then say “चार बजे से छह बजे तक”. The assistant should ask whether you meant late afternoon. Answer “हाँ” only if the window is correct, or state the complete corrected window. The existing scheduler still checks capacity. If you hear an incorrect recognition, avoid confirming it.

The demo uses daytime service hours. Unqualified short afternoon ranges such as 4–6 need readback unless they match an offered alternative. An explicit 24-hour window or clear period can resolve the time. Competing ranges, unsupported minutes and unrecognizable time fragments cannot trigger a guessed booking. A candidate is provisional until accepted. New fields and explicit corrections count as progress. Two consecutive unresolved turns escalate. Safety signals, opt-out and the separate silence policy still take priority.

## How the turn works

~~~mermaid
flowchart TD
    A[Start Call and grant microphone access] --> B[Load visit prompt]
    B --> C[Azure reply or browser synthesis]
    C --> D{Terminal stage?}
    D -->|Yes| Z[Release microphone and end]
    D -->|No| E[Wait for playback and echo tail]
    E --> F[Listen with AudioWorklet]
    F -->|Speech then silence| G[WAV to Groq Whisper]
    F -->|Keypad or second timeout| H[Submit one event ID]
    G --> H
    H --> I[Existing Calls service and LangGraph]
    I --> J[PostgreSQL and MongoDB]
    J --> C
    F -->|First timeout| C
~~~

- Static HTML, CSS and ES modules live in `app/browser/`. The backend uses `GET /visits`, `POST /calls/{visit_id}/start` and `POST /calls/{visit_id}/turns`. Optional `voice_language=en` or `hi` formats spoken replies after the graph decision. The canonical response stays in the database. API keys stay on the server.
- The AI greets automatically. Capture is half-duplex. During playback and processing the audio track is disabled and the microphone node is disconnected. A fresh detector starts 350 milliseconds after playback. There is no voice interruption during a reply.
- The detector measures mono audio energy in 20 ms frames. It retains up to 360 ms of onset audio, requires about 100 ms above threshold, and stops after 1.15 seconds of quiet. It discards overlong speech after 25 seconds instead of acting on a partial instruction. Continuous background noise can still interfere.
- The browser sends one in-memory WAV to `/speech/transcribe`. Groq processes audio and live language turns. The browser submits the suggested input automatically. The transcript updates per utterance. Use manual mode if you need to review recognition first. Azure receives reply text through `/speech/synthesize`. Browser fallback may rely on installed or cloud voices.
- Only one input is accepted at a time in this page. Each turn has a UUID. SQL event replay handles a duplicate with the same ID. The keypad sends discrete choices to the calling agent. It does not emit telephone tones. Ending cancels client work and ignores stale responses. A booking already submitted to FastAPI can still commit. Check Agent Logs before retrying.
- A denied microphone stops startup. Check browser site permission, OS privacy settings and the selected input device. A transcription failure asks for another attempt, with a three-failure limit. Azure failure attempts browser synthesis. Playback failure stops the call with the transcript visible. A failed turn request stops for reconciliation.

## Verification

### Reproduce the post-reminder booking

On a fresh C1, press 1, wait for the details prompt, then wait for “Are you there?” and the next **Listening** indicator. Say “My refrigerator is not cooling I live near Rose Park Please come between 9 and 11 in the morning.” Expect 09:00–11:00, a confirmed visit and exactly two submitted turns. The reminder appears in the on-screen conversation only. The browser sends its last known stage and dataset version. A stale stage or reset dataset returns HTTP 409 before a new booking decision. Reload before trying again.

Explicit “between … and …” times are validated against the same allowed windows as “9 to 11”. Conflicting ranges, unsupported minutes and incompatible time-of-day descriptions still require clarification.

Run the [full Python suite](results.md) plus these checks. Node 22 and a Chromium browser are development tools only. The browser check requires the running local backend and uses a temporary headless profile. Set `CHROME_BIN` to the browser executable if Chrome is installed elsewhere.

~~~powershell
node --test tests/detector.test.mjs
node tests/browser-call.mjs
~~~

The detector tests inject sample frames. The headless browser drives the real UI and Web Audio processor with a generated tone, simulated API responses and muted output. It checks greeting playback, automatic listening, silence, voice turns, keypad, mute, duplicates, late responses, terminal cleanup and failure paths. Python integration tests cover both languages, private asset delivery, replay and no-answer handling. A synthetic service check used Azure-generated customer speech, Whisper, Groq and isolated databases. None of these establishes room acoustics, physical microphone quality or audible playback on the reviewer's device.
