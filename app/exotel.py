"""Exotel Connect Voice AI adapter. Never retry a dial after an ambiguous response."""
import base64
import hashlib
import hmac
import os
import re
from typing import Protocol

import httpx

from app.speech import azure_ready


class Provider(Protocol):
    def dial(self, call_id: str) -> str: ...
    def status(self, sid: str) -> str: ...


def sign(kind, value):
    secret = os.getenv("PHONE_SIGNING_SECRET", "")
    if len(secret) < 40:
        raise ValueError("Missing phone signing secret")
    return hmac.new(secret.encode(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def ws_auth(call_id):
    return "Basic " + base64.b64encode(("bot:" + sign("media", call_id)).encode()).decode()


def active():
    return os.getenv("PHONE_PROVIDER", "twilio").strip().lower() == "exotel"


def blockers():
    env = os.environ
    if not active():
        return ["Calls must be started in Twilio Console. Application dialing is disabled."]
    checks = {
        "Calling disabled": env.get("PHONE_ENABLED") == "true",
        "Verified consent required": env.get("PHONE_VERIFIED_CONSENT") == "true",
        "AgentStream access unconfirmed": env.get("PHONE_AGENTSTREAM_CONFIRMED") == "true",
        "Missing test destination": re.fullmatch(r"\+[1-9]\d{7,14}", env.get("PHONE_TEST_NUMBER", "")),
        "Missing HTTPS origin": re.fullmatch(r"https://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", env.get("PHONE_PUBLIC_URL", "")),
        "Invalid signing secret": len(env.get("PHONE_SIGNING_SECRET","")) >= 40,
        "Check Exotel configuration": all(env.get("EXOTEL_" + k) for k in
            ("ACCOUNT_SID","API_KEY","API_TOKEN","CALLER_ID","SUBDOMAIN")),
        "Azure Speech region or key missing or unsupported": azure_ready() and
            env.get("AZURE_SPEECH_REGION") not in ("southindia", "spaincentral"),
        "Groq unavailable": env.get("GROQ_API_KEY") and env.get("GROQ_MODEL"),
    }
    return [label for label, ready in checks.items() if not ready]


class Exotel:
    def __init__(self):
        env = os.environ
        host = env["EXOTEL_SUBDOMAIN"].removeprefix("https://").rstrip("/")
        account = env["EXOTEL_ACCOUNT_SID"]
        if host not in ("api.in.exotel.com", "api.exotel.com") or not re.fullmatch(r"[\w-]+", account):
            raise ValueError("Invalid Exotel settings")
        self.url = f"https://{host}/v1/Accounts/{account}/Calls"
        self.auth = (env["EXOTEL_API_KEY"], env["EXOTEL_API_TOKEN"])

    def dial(self, call_id):
        if blockers():
            raise ValueError("Calling disabled")
        origin = os.environ["PHONE_PUBLIC_URL"]
        host = origin.removeprefix("https://")
        stream = f"wss://bot:{sign('media',call_id)}@{host}/media/{call_id}?sample-rate=16000"
        callback = f"{origin}/status/{call_id}?token={sign('status',call_id)}"
        params = {"From": os.environ["PHONE_TEST_NUMBER"], "CallerId": os.environ["EXOTEL_CALLER_ID"],
                  "StreamUrl":stream, "StreamType":"bidirectional", "TimeLimit":"180",
                  "Record":"false", "StatusCallback":callback, "StatusCallbackContentType":"application/json"}
        parts = [(k, (None, v)) for k, v in params.items()]
        parts += [("StatusCallbackEvents[]", (None, v)) for v in ("ringing","answered","terminal")]
        response = httpx.post(self.url + "/connect.json", auth=self.auth, files=parts, timeout=10)
        response.raise_for_status()
        sid = response.json()["Call"]["Sid"]
        if not re.fullmatch(r"[\w-]{5,128}", sid):
            raise ValueError("Invalid call identifier")
        return sid

    def status(self, sid):
        for attempt in range(2):
            try:
                response = httpx.get(f"{self.url}/{sid}.json", auth=self.auth, timeout=4)
                response.raise_for_status()
                call = response.json()["Call"]
                if call["Sid"] != sid:
                    raise ValueError("Unexpected booking")
                return call["Status"]
            except httpx.TransportError:
                if attempt:
                    raise
