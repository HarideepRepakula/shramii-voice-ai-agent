# Standard Exotel IVR compatibility check

This is a dry run. It does not change the active provider or use the AgentStream
adapter. Run `python -m pytest -q tests/test_exotel_standard_dry_run.py` to check
form serialization with fictional data. The test constructs a request in memory
and contains no send operation. It cannot establish trial entitlement.

## Candidate test after separate authorization

1. Confirm the trial is unexpired, the destination is on the Exotel trial
   whitelist and Exotel permits pre-KYC **Voice v1 Connect Number to Call Flow**
   for this account. Check the applicable rate and consent before any call.
2. Use a separate saved flow in App Bazaar. Leave the existing Voicebot flow
   unchanged. Use a one-key IVR prompt “This is an automated Shramii test.
   Please press one.” Route 1 to “You pressed one” then Hangup. End on timeout
   or other keys. Disable recording, retries, forwarding and external webhooks.
3. Review the flow ID and provider-generated flow URL. Never substitute a public
   application URL or infer an outbound flow from the inbound ExoPhone routing.
4. The proposed single request uses Exotel's regional HTTPS Voice v1
   `POST /v1/Accounts/{sid}/Calls/connect` with HTTP Basic credentials held locally.
   Use the consented verified destination as `From`, assigned ExoPhone as
   `CallerId` and saved flow as `Url`. No second number, streams or recording.
   Limit ringing to 20 seconds and answered duration to 30 seconds. Keep the
   existing application dialer disabled. No live sender is included here.
5. After explicit approval for one attempt, assess acceptance, actual prompt,
   digit acknowledgement and terminal status via the authenticated call record.
   A queued status alone does not show the IVR worked. Stop on denial, timeout
   or an ambiguous response. Never retry automatically.

## Before interactive integration

Verify the supported authentication for each applet with Exotel. Keep callbacks
isolated from internal APIs. An authenticated call lookup can confirm lifecycle
state but does not prove a submitted digit. Do not change bookings from an
unverified event. Test dynamic prompts and recording availability separately.

References include [Voice v1 flow calls](https://developer.exotel.com/docs/voice-v1/api-reference/connect-to-flow),
[trial limits](https://developer.exotel.com/docs/getting-started/trial-account)
and the [pre-KYC support note](https://support.exotel.com/support/solutions/articles/110606-trial-accounts-how-do-i-test-outbound-calling-).
