"""Bounded local diagnostics. Never persist URLs, request fields or headers."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import time


log = logging.getLogger(__name__)
if not log.handlers:
    handler = RotatingFileHandler(Path(__file__).resolve().parents[1] / "twilio_gateway.log",
                                  maxBytes=512_000, backupCount=1, delay=True)
    formatter = logging.Formatter("%(asctime)sZ %(message)s")
    formatter.converter = time.gmtime
    handler.setFormatter(formatter)
    log.addHandler(handler)
log.setLevel(logging.INFO)


class TwilioAudit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/twilio/voice/"):
            return await self.app(scope, receive, send)
        started = time.perf_counter_ns()
        path = scope["path"]
        route = ("dtmf_result" if path == "/twilio/voice/diagnostic/dtmf/result"
                 else "dtmf_menu" if path == "/twilio/voice/diagnostic/dtmf/start.xml"
                 else "turn" if "/turn/" in path else "menu" if path.endswith("/start.xml")
                 else "status" if path.endswith("/status") else "other")
        method = scope["method"] if scope["method"] in ("GET","POST","HEAD") else "other"
        state = scope.setdefault("state", {})
        status = 500

        async def observe(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, observe)
        finally:
            log.info("route=%s method=%s query=%s auth=%s status=%d elapsed_ms=%.3f",
                     route, method, bool(scope["query_string"]), state.get("twilio_auth","unchecked"),
                     status, (time.perf_counter_ns()-started)/1_000_000)
