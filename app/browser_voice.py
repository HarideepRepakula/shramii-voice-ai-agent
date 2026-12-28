"""Presentation only. Browser calls share the existing visit and turn services."""
from pathlib import Path
from typing import Literal

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.replies import HOURS, hindi_reply
from app.twilio_prompts import spoken  # Pure bilingual formatter. No provider requests.

Language = Literal["en", "hi"] | None
ROOT = Path(__file__).parent / "browser"


def install(app):
    app.mount("/voice-assets", StaticFiles(directory=ROOT), name="voice-assets")

    @app.get("/voice", include_in_schema=False)
    def page():
        return FileResponse(ROOT / "index.html", headers={
            "Cache-Control": "no-store",
            "Permissions-Policy": "microphone=(self), camera=()",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; "
                                       "object-src 'none'; base-uri 'none'; worker-src 'self'",
        })


def greeting(visit, prompt, lang):
    stage = visit["stage"]
    if stage == "calling":
        appliance = visit["appliance"]
        en, hi = HOURS.get(visit["slot"], ("", ""))
        if lang == "hi":
            device = {"washer": "वॉशिंग मशीन", "fridge": "फ्रिज", "AC": "एसी",
                      "microwave": "माइक्रोवेव"}.get(appliance, "उपकरण")
            return ("नमस्ते। मैं श्रमी की ए आई सहायक हूँ। यह डेमो है। केवल काल्पनिक जानकारी दें। "
                    f"आपके {device} की सर्विस के लिए कल {hi} की बुकिंग है। "
                    "पुष्टि के लिए एक, रद्द करने के लिए दो या समय बदलने के लिए तीन दबाएँ या बोलें।")
        device = {"washer": "washing machine", "AC": "air conditioner"}.get(appliance, appliance)
        prompt = (f"Your {device} service visit is tomorrow{', ' + en if en else ''}. "
                  "Press or say 1 to confirm, 2 to cancel, or 3 to reschedule.")
    if lang == "hi":
        if stage == "confirmed":
            return "आपकी विज़िट की पुष्टि हो चुकी है।"
        return ("नमस्ते। मैं श्रमी की ए आई सहायक हूँ। यह डेमो है। केवल काल्पनिक जानकारी दें। " +
                (hindi_reply(prompt) or "रद्द करने के लिए दो या समय बदलने के लिए तीन दबाएँ।"))
    return "Hello, I'm the AI assistant from Shra-mee. Please use fictional details for this demo. " + prompt


def reply(state, lang):
    hi = lang == "hi"
    if state["stage"] not in ("handoff","cancelled"):
        candidate = state.get("candidate_slot")
        if candidate in HOURS:
            return (hindi_reply(state["reply"]) if hi else
                    f"Did you mean {HOURS[candidate][0]}? Say yes or tell me the correct time.")
        if state["action"] in ("confirmed","rescheduled") and not hi:
            return "Your visit is confirmed for tomorrow, " + HOURS[state["details"]["preferred_slot"]][0] + "."
        if state["action"] in ("partial","missing","unclear"):
            details = state.get("details") or {}
            if (state.get("reason") == "Time window needs clarification"
                    or (details.get("issue") and details.get("landmark") and not details.get("preferred_slot"))):
                return ("बस समय बताइए। सुबह या शाम, कितने बजे से कितने बजे तक?" if hi else
                        "What time should we come? Please say the start and end times, including AM or PM.")
        if state["action"] == "full" and state.get("offered_slots"):
            choices = (", ".join(HOURS[slot][int(hi)] for slot in state["offered_slots"]))
            return ("यह समय खाली नहीं है। आपका पुराना समय सुरक्षित है। उपलब्ध समय है " + choices
                    if hi else "That slot is full. Your booking is held. Available times are " + choices)
    if state["action"] == "no_answer":
        return ("मुझे आवाज़ नहीं सुनाई दी। हमारी टीम आपकी बुकिंग की समीक्षा करेगी।"
                if lang == "hi" else "I couldn't hear you. Our team will review the booking.")
    return spoken(state, lang)
