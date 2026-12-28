# Shramii telephony architecture · Phase 4.6

Twilio is primary. The Console starts the call. There is no Twilio dialing API in Shramii. Keep PHONE_ENABLED=false until the owner authorizes a specific interactive test. The switch locks application callbacks and cannot prevent someone manually dialing in the provider console.

~~~mermaid
flowchart TD
  Console[Twilio Console] --> Entry[Static English or Hindi Gather menu]
  Entry --> Input[Twilio speech recognition or DTMF]
  Input -->|Signed form POST| Gate[Isolated FastAPI gateway 8010]
  Gate --> Auth{Signature, consent, identity, turn order}
  Auth -->|Reject| Stop[No booking changes]
  Auth -->|Accept| Calls[Calls service and LangGraph]
  Calls --> AI[Groq details and local FAQ or price retrieval]
  Calls --> SQL[PostgreSQL scheduling and event IDs]
  Calls --> Mongo[MongoDB logs and provider sessions]
  Calls --> Say[Twilio Say]
  Say -->|Continue| Input
  Say -->|End or handoff| End[Hangup]
  SQL --> API[Private FastAPI 8000]
  Mongo --> API
  API --> UI[Streamlit Live Calls 8501]
~~~

## Trial boundaries

The [trial guide](https://www.twilio.com/docs/usage/trials/try-out-voice) permits speech and keypad Gather actions, Say and Hangup, with ten action or redirect hops, a five-second TwiML fetch timeout and a ten-minute call limit. Stream is blocked. See [Gather](https://www.twilio.com/docs/voice/twiml/gather) and [Say voices](https://www.twilio.com/docs/voice/twiml/say/text-speech). Twilio performs recognition and playback. Browser Whisper and Azure are separate. The phone workflow caps the conversation at nine responses, uses a 2.2-second Groq client timeout for detail extraction and reads verified RAG quotes locally. Network and database latency can still exceed the trial deadline.

## Test procedure

1. Choose a fictional customer such as C1 with a fresh reserved visit tomorrow and stage calling. Check consent and opt-out status before dialing. Dashboard reset does not remove hashed phone suppression. Never reset during a call.
2. In the ignored .env keep PHONE_PROVIDER=twilio, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER (the Twilio trial caller), PHONE_SIGNING_SECRET and PHONE_PUBLIC_URL (exact HTTPS origin without trailing slash). Set TWILIO_DEMO_CUSTOMER_ID=C1 and PHONE_TEST_NUMBER to the verified recipient in E.164 format. Set PHONE_VERIFIED_CONSENT=true only with consent. Do not paste credentials or phone numbers into URLs.
3. Only after separate approval set PHONE_ENABLED=true for this test window. Restart the private API and isolated gateway in separate terminals. Start the dashboard if needed. Keep only the gateway behind the approved tunnel with inspection disabled.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
.\.venv\Scripts\python.exe -m uvicorn app.gateway:app --host 127.0.0.1 --port 8010 --no-proxy-headers --no-access-log --ws websockets --ws-max-size 65536
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
~~~

4. Check Live Calls for callback readiness. The application dialing lock remains on. Select Custom TwiML URL in Try out Voice. Append /twilio/voice/en/start.xml or /twilio/voice/hi/start.xml to PHONE_PUBLIC_URL. Choose POST if prompted. The static menu handles unsigned Console validation. It ignores all input, discloses AI and has no access to booking data. The earlier greeting URLs do not run this conversation.
5. If the Console offers a status callback, use /twilio/voice/status on the same HTTPS origin with POST. Otherwise use Check provider status under Live Calls. That button only retrieves the stored provider call through the authenticated Twilio REST API.
6. After approval, make one call to the consenting verified recipient. On a fresh C1 visit ask “What is the inspection fee?”, press 1, then say “Fridge is warm near Rose Park, 9 to 11.” For Hindi use “जाँच का शुल्क कितना है?”, press 1, then say “फ्रिज ठंडा नहीं करता, मंदिर के पास, सुबह 9 से 11।” Choose one language per call. Check the appointment, source P1, decision and transcript. The call uses real trial minutes.
7. Wait for final status or refresh it. Restore PHONE_ENABLED=false and PHONE_VERIFIED_CONSENT=false, then restart both APIs. Keep Exotel inactive.

## Trust and failure handling

All stateful Twilio routes require [Twilio signature validation](https://www.twilio.com/docs/usage/webhooks/webhooks-security) using the public URL and the complete form, plus exact account, source and recipient checks. The action URL contains language and turn number only. A valid CallSid binds a deterministic session ID to the active dataset and configured customer at the first Gather. An advisory lock serializes this single-recipient test. Per-turn fingerprints, cached TwiML and deterministic SQL event IDs protect against replay and conflicting inputs. Silence requests human review. The handoff queue does not transfer to a live operator.

The first signed Gather creates the dashboard entry. Calls ending before it, including unanswered dials, remain visible only in Twilio. A dialogue ending is separate from provider completion. The dashboard displays the spoken prompt alongside the graph decision. If the trial proxy omits or rewrites signed fields, the gateway rejects the request. Check Twilio call logs for the failing path and HTTP status. Never remove authentication or share webhook payloads.

## Inactive Exotel backup

The following instructions apply only if the owner separately chooses to restore the backup with PHONE_PROVIDER=exotel. Do not enable it for the Twilio test. Keep dialing locked until the account owner authorizes the specific test. A public tunnel needs separate approval. No production use or unsolicited calls.

## Private applications

Run these in separate PowerShell terminals at the project root. Keep all three listeners on loopback. Never forward ports 8000, 8501, 5432 or 27017.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --theme.base light
```

Voice Simulator uses browser audio and an editable Groq transcript. Sending the reviewed reply updates the same fictional visit as Call Simulator. Browser voices cannot send audio into a phone call.

## Preflight

1. Keep keys only in the ignored .env. Use the key and region from the same [Azure Speech resource](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/regions). Test both languages with POST /speech/synthesize on the private API. Require playable audio. The phone adapter also checks raw 16 kHz playback before it issues a dial request.
2. Ask Exotel to confirm the selected ExoPhone can place [Connect Voice AI](https://developer.exotel.com/docs/agentstream/connect-voice-ai) outbound calls with bidirectional AgentStream and plaintext keypad events. Check the trial, KYC, balance, concurrency, destination verification and applicable consent requirements. A voice-capable number alone does not establish outbound access. Confirm ActiveStreams access with support if its read endpoint fails.
3. Use only one explicitly consented, provider-verified test number in E.164 format in PHONE_TEST_NUMBER. Do not include a real phone number in seed data or screenshots. Set PHONE_VERIFIED_CONSENT and PHONE_AGENTSTREAM_CONFIRMED to true only after verification. Keep PHONE_ENABLED=false. A new install needs a random PHONE_SIGNING_SECRET of at least 40 characters. Keep it stable across restarts and resets because it also keys destination suppression. Changing the recipient requires reconfirming consent.
4. Start the isolated listener locally.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.gateway:app --host 127.0.0.1 --port 8010 --no-proxy-headers --no-access-log --ws websockets --ws-max-size 65536 --ws-max-queue 32
```

## Only after explicit tunnel approval

Expose only the isolated gateway, with traffic inspection disabled. Do not publish callback URLs, authorization headers, traces of gateway requests or dashboard screenshots containing customer information.

```powershell
ngrok http 127.0.0.1:8010 --inspect=false
```

Put the assigned HTTPS origin without a trailing slash into PHONE_PUBLIC_URL. Restart both Python APIs. Check the public /docs and /phone/calls paths return 404. Unsigned status requests and media handshakes must return 403. The adapter constructs both callback URLs per call. No Exotel applet is required for this direct API.

- POST /status/{id} uses a per-call, purpose-specific HMAC capability. The service checks the stored SID and expiry, then obtains status independently using authenticated Exotel call details. The callback body cannot set the state. This is application-level authentication, not a provider signature.
- WSS /media/{id} uses per-call Basic authentication via Exotel's [WebSocket protocol](https://developer.exotel.com/docs/agentstream/websocket-protocol). A single stream can claim a pending call using its account and call SID. The bot discloses AI use, accepts keypad choices and processes PCM in speech turns after playback marks. Pressing a key interrupts playback. Encrypted DTMF is unsupported.

## Only after separate first-call approval

Temporarily enable PHONE_ENABLED=true and restart the private API. Choose one fresh fictional visit under Live Calls. Verify the recipient privately, confirm consent and press the dial button once. Use the provider refresh button if callbacks are delayed. Never retry an uncertain submission before checking the Exotel console. Disable dialing immediately after the test, restart the private API and stop the tunnel after final status.

Exotel recording is disabled. The app sends utterances to Groq, synthesizes replies through Azure and stores transcripts and decisions locally. Human handoff means a review queue, not a live operator transfer. The display is scoped to the active dataset. Do not reset the demo during a call. A reset does not remove the phone suppression record.

