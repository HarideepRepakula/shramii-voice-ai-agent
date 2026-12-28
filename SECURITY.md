# Security and privacy

Shramii Voice AI is a **fictional, single-operator local demo**. It has no production user authentication, appointment ownership controls or production security certification. Local callers can change bookings, reset the active dataset or consume provider quota.

- Keep credentials in ignored local configuration or approved environment variables. Copy only [.env.example](.env.example). Never include secrets, personal speech or contact details in screenshots, issues or traces. Report suspected leaks privately, redact values and revoke affected keys through the provider.
- Bind FastAPI and Streamlit to 127.0.0.1. Do not expose them or either database through a tunnel. Origin, host, request-size and stage checks supplement local isolation.
- Keep `PHONE_ENABLED=false` and `PHONE_VERIFIED_CONSENT=false`. Interactive callbacks require validation on a separate gateway. Reject unsigned Gather callbacks. Static probes cannot schedule appointments. No live interactive carrier workflow is claimed.
- Treat customer and model output as untrusted data. Validate structured facts, enforce schedule constraints in SQL and escalate unsupported quotes. Keyword checks have limited coverage. Do not give the model direct database or command tools.
- PostgreSQL uses transactional updates and unique assignments. MongoDB receives replayable event copies. Restrict PostgreSQL listeners and trust rules, separate setup and runtime roles and enable scoped MongoDB authentication before sharing any machine.
- Live speech, model extraction and tracing can transmit data to external providers. Use synthetic inputs. Review access and retention before sharing evidence.

See the [audit and residual risks](docs/security.md) and [report](docs/results.md). A passing pip check validates installed dependency consistency. No vulnerability advisory scan or independent penetration test is claimed.
