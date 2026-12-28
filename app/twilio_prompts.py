"""Render only server-selected actions and trusted replies as TwiML."""
import os
import re

from twilio.twiml.voice_response import VoiceResponse

from app.agents.calling import ASK, MENU
from app.replies import HINDI, hindi_reply

MAX_TURNS = 9
LOCALES = {"en": "en-IN", "hi": "hi-IN"}
VOICES = {"en": "Polly.Aditi", "hi": "Polly.Aditi"}
REVIEW = {"en": "Our team will review this request.",
          "hi": "हमारी टीम इस अनुरोध की समीक्षा करेगी।"}
INTRO = {
    # Spoken spelling only. Avoid joining the brand to a possessive suffix.
    "en": "Hello. This is the AI assistant from Shra-mee. This is a simulated repair visit. "
          "Use fictional details only. " + MENU + " You can also speak or ask about prices.",
    "hi": "नमस्ते। मैं श्रमी का ए आई सहायक हूँ। यह एक परीक्षण है। केवल काल्पनिक जानकारी दें। "
          + HINDI[MENU] + " आप बोल भी सकते हैं या कीमत पूछ सकते हैं।",
}


def render(lang, message, next_turn=None):
    response = VoiceResponse()
    parent = response
    if next_turn:
        origin = os.environ["PHONE_PUBLIC_URL"].rstrip("/")
        parent = response.gather(input="dtmf speech", num_digits=1, timeout=6, speech_timeout="auto",
                                 action_on_empty_result=True, language=LOCALES[lang], method="POST",
                                 action=f"{origin}/twilio/voice/{lang}/turn/{next_turn}")
    if message:
        parent.say(message, language=LOCALES[lang], voice=VOICES[lang])
    response.hangup()
    return str(response)


def spoken(state, lang):
    reply = state["reply"]
    action = state["action"]
    if action == "no_answer":
        return REVIEW[lang]
    if lang == "en":
        return re.sub(r"\s*\[[FP]\d+\]", "", reply)
    if action == "answered":
        quote = reply.split(" [" + state["source_id"] + "]")[0]
        follow = HINDI[ASK] if state["stage"] in ("confirm","reschedule") else HINDI[MENU]
        return quote + "। " + follow
    if action == "urgent":
        return "मामला ज़रूरी है। हमारी टीम तुरंत इसकी समीक्षा करेगी।"
    if state["stage"] == "handoff" and action not in ("opt_out","question"):
        return REVIEW[lang]
    if action in ("partial","missing"):
        fields = {"issue":"उपकरण की समस्या","landmark":"पास की पहचान","preferred_slot":"आने का सही समय"}
        return "कृपया " + " और ".join(v for k,v in fields.items() if not state["details"].get(k)) + " बताएं।"
    if action == "full":
        return "पुराना समय सुरक्षित है। इन समयों में से चुनें। " + reply.split(": ",1)[-1]
    translations = {
        "unavailable":"पुष्टि रोक दी है। रद्द करने के लिए दो या समय बदलने के लिए तीन दबाएँ।",
        "model_error":"जानकारी समझ नहीं आई। कृपया फिर से बोलें।",
        "unclear":"कृपया अपना अनुरोध और सही समय स्पष्ट करें।",
        "question":"यह जानकारी उपलब्ध नहीं है। " + REVIEW["hi"],
    }
    return translations.get(action) or hindi_reply(reply) or REVIEW["hi"]
