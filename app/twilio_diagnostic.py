"""Run on the isolated gateway port in place of app.gateway for Test A only."""
import os
import re

from fastapi import FastAPI, HTTPException, Request
from twilio.twiml.voice_response import VoiceResponse

from app.twilio_audit import TwilioAudit
from app.twilio_voice import identity, xml


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
app.add_middleware(TwilioAudit)
BASE = "/twilio/voice/diagnostic/dtmf"
START = BASE + "/start.xml"
ACTION = BASE + "/result"


@app.api_route(START, methods=["GET", "HEAD", "POST"])
async def prompt():
    # Console URL probes can be unsigned. Serve a constant menu with no call data.
    origin = os.getenv("PHONE_PUBLIC_URL", "").rstrip("/")
    if os.getenv("PHONE_PROVIDER") != "twilio" or not re.fullmatch(r"https://[a-zA-Z0-9.-]+", origin):
        raise HTTPException(404)
    response = VoiceResponse()
    gather = response.gather(input="dtmf", num_digits=1, action=origin + ACTION, method="POST")
    gather.say("Please press one.")
    response.hangup()
    return xml(str(response))


@app.post(ACTION)
async def result(request: Request):
    fields = await identity(request)
    # One worker per manual test. No await between checking and binding the SID.
    # Retries for the same authenticated call are safe and have no side effects.
    if os.getenv("TWILIO_DTMF_SINGLE_CALL") == "true":
        sid = fields["CallSid"]
        if getattr(app.state, "bound_sid", sid) != sid:
            request.state.twilio_auth = "signed_already_used"
            raise HTTPException(403, "Diagnostic already used")
        app.state.bound_sid = sid
    digits = fields.getlist("Digits")
    if len(digits) != 1 or not re.fullmatch("[0-9]", digits[0]) or "SpeechResult" in fields:
        raise HTTPException(400, "Expected one digit")
    response = VoiceResponse()
    response.say("You pressed one" if digits[0] == "1" else "That was not one.")
    response.hangup()
    return xml(str(response))
