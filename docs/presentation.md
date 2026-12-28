# Shramii Voice AI · Presentation guide

Use the [dashboard](http://127.0.0.1:8501) and [Voice Studio](http://127.0.0.1:8000/voice) locally. Keep both phone switches false. Refresh open tabs after updating assets.

1. Start on Overview. Available technicians counts distinct technicians with an open window. Confirmation progress counts confirmed visits divided by all visits, including cancelled visits. Rescheduled is a history flag that can overlap another status.
2. Expand System architecture below tomorrow’s visits. Explain how menu actions skip detail collection and how questions can reach RAG from either the calling or detail collection agent.
3. Use Call Simulator with Offline mock for a quota-independent presentation. Use an open fictional appointment. Submitting a simulation changes demonstration records. Voice Studio uses live providers for real speech. Its microphone bars show recent audio energy, not a stored recording.
4. Show the schedule and promotion history. Review urgent cases in Human Handoffs. In Agent Logs, inspect the original turn, normalized input, extracted JSON and reason. The language filter uses extracted metadata. New events capture graph nodes. Older events may lack route metadata. An enabled tracer can supply a run reference even when remote delivery later fails.
5. Show Live Calls only to explain the dialing lock. The sidebar distinguishes configured providers from checked database connections.

## Chrome captures

|Width|Overview|Voice Studio|
|---|---|---|
|1440|[Desktop](screenshots/overview1440.png)|[Desktop](screenshots/voice1440.png)|
|1120|[Laptop](screenshots/overview1120.png)|[Laptop](screenshots/voice1120.png)|
|390|[Mobile viewport](screenshots/overview390.png)|[Mobile viewport](screenshots/voice390.png)|

[Technician schedule](screenshots/page3.png) · [Agent logs](screenshots/page6.png)

## Phase 7.3 checks

The 222-test Python suite produced 214 passes, zero failures and eight opt-in external skips in 72.13 seconds. All eight mandatory cases passed at both graph and API levels. Three detector tests and the synthetic Chrome call passed. AppTest and Chrome rendered all eight sections. Chrome keyboard checks reached the Voice Studio controls and expanded the keypad with Enter. The mobile drawer was inspected open. Screenshots use a fictional dataset, not live phone activity. No physical microphone, external integration, screen reader or physical mobile device test was performed in this phase.
