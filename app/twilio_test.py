"""A signed, read-only TwiML greeting. No calls, media or database access."""
import os
import re
import time
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.datastructures import FormData
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse

router = APIRouter()
PATH = "/twilio/voice/test"
GREETING = "Hello. Your Shramii custom voice integration is working successfully."
COMPAT_PATH = "/twilio/compat/greeting.xml"
STATIC_XML = (f'<?xml version="1.0" encoding="UTF-8"?><Response>'
              f'<Say language="en-US">{GREETING}</Say><Hangup/></Response>')


@router.api_route(COMPAT_PATH, methods=["GET", "HEAD", "POST"])
async def compatibility_greeting():
    """Temporary public probe. Never parse or reflect request data or dispatch a turn."""
    until = os.getenv("TWILIO_COMPAT_UNTIL", "")
    if (not re.fullmatch(r"[0-9]{10}", until) or time.time() >= int(until)
            or os.getenv("PHONE_ENABLED") != "false"
            or os.getenv("PHONE_PROVIDER") != "twilio"):
        raise HTTPException(404, "Not Found")
    return Response(STATIC_XML, media_type="application/xml",
                    headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


async def validate_twilio(request: Request):
    """Validate the exact externally configured URL and every submitted parameter."""
    forbidden = HTTPException(403, "Unauthorized")
    origin = os.getenv("PHONE_PUBLIC_URL", "").rstrip("/")
    sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    token = os.getenv("TWILIO_AUTH_TOKEN", "")
    signature = request.headers.get("X-Twilio-Signature", "")
    request.state.twilio_auth = "missing_signature" if not signature else "invalid_config_or_header"
    if (os.getenv("PHONE_PROVIDER", "twilio").strip().lower() != "twilio"
            or not re.fullmatch(r"https://[a-zA-Z0-9.-]+", origin)
            or not re.fullmatch(r"AC[0-9a-fA-F]{32}", sid)
            or len(request.headers.getlist("X-Twilio-Signature")) != 1
            or not token or not signature or not signature.isascii()):
        raise forbidden

    # Never trust Host or forwarded headers when reconstructing the signed URL.
    query = request.scope["query_string"].decode("latin1")
    url = origin + request.scope["path"] + ("?" + query if query else "")
    params = FormData()
    if request.method == "POST":
        request.state.twilio_auth = "invalid_form"
        if request.headers.get("content-type","").split(";")[0] != "application/x-www-form-urlencoded":
            raise forbidden
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 32768:
                raise HTTPException(413, "Request too large")
            body.extend(chunk)
        try:
            params = FormData(parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=128))
        except ValueError:
            raise forbidden
    supplied = params if request.method == "POST" else request.query_params
    request.state.twilio_auth = "account_mismatch_or_missing"
    if supplied.getlist("AccountSid") != [sid]:
        raise forbidden
    request.state.twilio_auth = "invalid_signature"
    if not RequestValidator(token).validate(url, params, signature):
        raise forbidden
    request.state.twilio_auth = "signed"
    return supplied


@router.api_route(PATH, methods=["GET", "POST"])
async def greeting(request: Request):
    await validate_twilio(request)

    response = VoiceResponse()
    response.say(GREETING, language="en-US")
    response.hangup()
    return Response(str(response), media_type="application/xml", headers={"Cache-Control":"no-store"})
