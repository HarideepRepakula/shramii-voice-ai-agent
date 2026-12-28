# Final verification · 29 December 2026

[Sanitized counts from the final pytest XML](python-results.json) · [Detailed case evidence](end-to-end-testing.md)

## Results by test boundary

|Run|Passed|Failed|Skipped|Evidence|
|---|---:|---:|---:|---|
|Voice Studio greeting regression, full Python suite|253|0|0|126.66 seconds, one warning. Both live opt-ins enabled.|
|Phase 7.5 full Python suite|235|0|0|90.98 seconds, one warning. Both live opt-ins enabled once.|
|Phase 7.4 local Python baseline|227|0|8|74.63 seconds, one warning. External tests disabled.|
|Node detector|3|0|0|Generated frames, onset, silence, bounded capture|
|Headless Chrome|1|0|0|Synthetic input and mocked service responses|

The latest run adds 18 menu cases to the previous suite. These cover three choices, two input methods (transcript or digit) and three language modes. Hinglish uses Hindi playback. The API tests check that starting creates no turn, cancellation closes the visit, and confirmation and rescheduling resume from the saved stage before completing with offline repair details. Chrome checks fresh selection, the resume label and waiting for input. Physical microphone testing of this change is pending. The current full run includes eight opt-in checks. The Phase 7.2 quota error described in the [detailed matrix](end-to-end-testing.md) was historical. Both Groq and LangSmith tests passed in the latest run.

- **Local automation** used isolated PostgreSQL schemas and MongoDB fixtures for workflow tests, including rollback, duplicate and concurrent bookings, waiting-list eligibility, synchronization and retry. The setup tests also check the dedicated CLI database. All 13 [security tests](../tests/test_security.py) passed. The default suite skips the eight external checks.
- **Controlled doubles** verified English, Hindi and Hinglish conversation state, malformed structured output, catalogue responses in both languages, unsupported warranties, fabricated prices and failure paths. Telephony tests used locally generated requests and mocked dialing. The browser simulation exercised actual browser controls with synthetic microphone frames and mocked network calls.
- **Live in Phase 7.5** included Groq extraction, selected FAQ and pricing answers, post-reminder extraction, signed simulated Twilio turns with live extraction and the LangSmith submission test. Both required original traces were independently read from LangSmith.
- **Earlier live speech evidence** used Azure-generated audio and Groq Whisper, including an English and Hindi HTTP 200 round trip and mixed-language booking. No new physical or live speech test was conducted in the final run.
- **Physical evidence** is limited to operator-reported English 09:00–11:00 confirmation. Updated Hindi and Hinglish microphone tests are pending. A greeting was previously audible over Twilio. Interactive carrier calling remains unverified and disabled.

## Eight mandatory outcomes

Each case passed once through the graph fixture and once through FastAPI in the final suite. See the [input, route, reason and database matrix](end-to-end-testing.md) for details. Use fresh fictional visits in the guided simulator.

|#|Input|Observed behaviour|Result|
|---|---|---|---|
|1|7|Invalid key logged, menu repeated|Pass|
|2|No response|No spoken reply, reservation held and review recorded|Pass|
|3|1 then actually unavailable|Confirmation paused, offered 2 or 3|Pass|
|4|Come sometime after lunch, maybe|Requested an exact slot|Pass|
|5|C4 requests full 09:00–11:00|Kept old slot, offered 16:00–18:00|Pass|
|6|Burning smell|Urgent JSON and human escalation|Pass|
|7|Unknown repair cost|No invented quote, human review|Pass|
|8|Do not call me again|Persisted suppression, later turn blocked|Pass|

## JSONL verification

[Ten independent records](../data/examples.jsonl) contain five English and five Hindi fictional inputs, a prior menu choice and seven output fields. Cases include confirmation, missing time, hazard, opt-out, rescheduling, changed availability and cancellation. [Schema and grounding tests](../tests/test_details.py) check source spans and times. These labels describe extraction after a prior choice, so a later correction can change intent. No training or fine-tuning occurred.

## Genuine LangSmith evidence

Both original runs were fetched from LangSmith on 28 December. These workspace links require access. [Redacted run metadata](trace-summary.json) provides a local record of timestamps, outcomes and child counts. It contains no customer prompts or API credentials.

- [Successful visit confirmation](https://aws.smith.langchain.com/o/f22cfef1-21b8-4a0a-835d-6a99c71b3f02/projects/p/cccc9adf-d582-4d13-b3ef-154de296bed6/r/ee1f9ca5-0ad2-4314-a673-ec62cb6eba60) on 26 December. Retrieved inspection fee P1, accepted 1 and confirmed Hindi details. The completed root has 26 descendants including two model runs.
- [Failed booking lookup](https://aws.smith.langchain.com/o/f22cfef1-21b8-4a0a-835d-6a99c71b3f02/projects/p/cccc9adf-d582-4d13-b3ef-154de296bed6/r/56f32854-4b14-4ec0-b7e6-ed6c05b85bf6) on 26 December. A deliberately nonexistent fictional visit raised `ValueError: Unknown visit` before the graph ran. The trace genuinely failed. The test passes because rejection was expected.


The successful run followed Calling → Knowledge → Decision, Calling → Decision, then Calling → Detail Collection → Decision. The failure occurred at visit lookup before any agent ran. Both were read back in Phase 7.5. Sign in to the authorized workspace and open the links above or search by run ID. If access is denied, the owner must arrange reviewer access or an approved private walkthrough. The local summary cannot grant access. No public links were created.

## Reproduction

From the [configured project root](../README.md), run the deterministic scenarios with both phone flags false.

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q -s tests/test_cases.py::test_mandatory
~~~

The complete run below sends fictional examples to Groq and creates two remote trace roots. It requires valid credentials and consumes provider quota. The two Twilio extraction tests use signed simulations and live model calls. No telephone provider is dialled.

~~~powershell
$env:RUN_LIVE_GROQ = "1"
$env:RUN_SUBMISSION_TRACES = "1"
try {
    .\.venv\Scripts\python.exe -m pytest -q --tb=no
} finally {
    Remove-Item Env:RUN_LIVE_GROQ, Env:RUN_SUBMISSION_TRACES
}
~~~

## Live boundaries

The earlier Twilio trial played a greeting. The DTMF diagnostic reached the gateway without a signature value and returned 403. Locally generated signed probes passed authentication and reached the locked state. The upstream reason for the missing signature remains unresolved. Exotel read-only account checks succeeded. A standard outbound IVR session and AgentStream remain unverified. See [telephony notes](phone-setup.md).
