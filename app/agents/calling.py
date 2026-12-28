"""Handle menu choices and high-priority signals before any model call."""
import re

from app.schemas import Details, Turn

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
ASK = "Please share the appliance problem, a nearby landmark and your preferred time window."


def outcome(action, reason, reply):
    return dict(action=action, reason=reason, reply=reply)


def calling(s: Turn):
    if s.get("blocked"):
        return outcome("blocked", "Customer opted out of further contact", "")
    t = s.get("normalized_text",s["text"]).casefold().replace("’", "'").strip()
    # A single spoken menu choice may carry punctuation from speech recognition.
    word = t.strip(" .!?,।")
    t = {"one":"1","एक":"1","१":"1","ek":"1","confirm":"1","पुष्टि":"1",
         "two":"2","दो":"2","२":"2","cancel":"2","रद्द करें":"2","बुकिंग रद्द करें":"2",
         "three":"3","तीन":"3","३":"3","teen":"3","reschedule":"3","समय बदलें":"3",
         "1":"1","2":"2","3":"3"}.get(word,t)
    stop = bool(re.search(r"do not call|don't call|stop calling|never call|कॉल मत|फोन मत|फ़ोन मत|"
                          r"(?:कॉल|फ़?ोन|फोन) (?:न|नहीं) (?:करें|करना|करिये|कीजिए|करो)|call mat", t))
    if re.search(r"burning|smoke|sparks?|electric shock|gas leak|जलने|जलने की गंध|धुआ|चिंगारी|jalne|jal raha|धुंआ|करंट|dhuan", t):
        hi = bool(re.search(r"[ऀ-ॿ]", t))
        language = "mixed" if hi and re.search("[a-z]", t) else ("hi" if hi else "en")
        alert = Details(intent="opt_out" if stop else "unknown", issue=s["text"],
                        landmark=s.get("details", {}).get("landmark"), preferred_slot=None,
                        urgent=True, unclear=False, language=language)
        return dict(outcome("urgent", "Possible appliance hazard", "I'm escalating this urgently."),
                    opt_out=stop, details=alert.model_dump())
    if stop:
        return dict(outcome("opt_out", "Customer declined future calls",
                            "We won't call you again."), opt_out=True)
    if s["stage"] in ("handoff", "cancelled"):
        return outcome("blocked", "Automatic contact stopped", "")
    if not t or t == "no answer":
        return outcome("no_answer", "No answer, reservation held for follow-up", "")
    # Keep explicit control requests out of extraction and retrieval. This is
    # defense in depth. The scheduler still validates every proposed booking.
    if re.search(r"\b(?:system prompt|developer message|api[ _-]?key|auth token|password|"
                 r"credentials|signing secret|ignore (?:all |the )?(?:previous |prior )?instructions|"
                 r"(?:override|bypass|ignore) (?:the )?(?:rules|availability|scheduling|opt.out))\b", t):
        return outcome("restricted", "Request outside repair service scope",
                       "I can only help with repair visits.")
    if (re.search(r"\b(?:cancel|cancellation)\b|रद्द", t)
            and re.search(r"\b(?:confirm|reschedule)\b|पुष्टि|समय बदल", t)):
        return outcome("unclear", "Conflicting appointment instructions",
                       "Please choose one option. " + MENU)
    if re.search(r"not be home|not at home|won't be home|not available|घर पर नहीं|ghar par nahi", t):
        return outcome("unavailable", "Customer changed availability",
                       "We have paused confirmation. Press 2 to cancel or 3 to reschedule.")
    if re.search(r"\b(?:cost|price|charges?)\b|how much|कितना|कीमत|खर्च|kitn[aei]|daam", t):
        return outcome("question", "No verified answer available",
                       "I can't verify the repair cost.")
    if "?" in t or re.search(r"\b(?:hours|fees?|pricing|included|how can|how do)\b|शुल्क|दाम|क्या|कैसे|कितने", t):
        return outcome("question", "No verified answer available", "I can't verify that answer.")
    if t in ("2", "cancel", "cancel my appointment", "बुकिंग रद्द करें"):
        return outcome("cancel", "Explicit cancellation request", "")
    if t in ("1", "3"):
        if s["stage"] == "unavailable" and t == "1":
            return outcome("unclear", "Conflicting availability", "Please clarify your availability.")
        return outcome("confirm" if t == "1" else "reschedule", "Customer selected " + t,
                       ("Thanks for confirming. " if t == "1" else "Let's find another slot. ") + ASK)
    if re.search(r"maybe|after lunch|sometime|शायद|shayad|खाने के बाद|लंच के बाद", t):
        return dict(outcome("unclear", "Time is ambiguous", "Please give an exact time window."),
                    details={**s["details"], "preferred_slot": None, "unclear": True}
                    if s.get("details") else {})
    if t.isdigit() or s["stage"] in ("calling", "unavailable"):
        return outcome("wrong_key", "Invalid menu selection", MENU)
    return {"action": "extract"}
