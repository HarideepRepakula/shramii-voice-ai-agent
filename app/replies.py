import re

from app.agents.calling import ASK, MENU

# Fixed Hindi renderings retain the decision and slot chosen by the graph.
HINDI = {
    MENU: "कल की विज़िट की पुष्टि के लिए एक, रद्द करने के लिए दो या समय बदलने के लिए तीन दबाएँ।",
    ASK: "क्या खराबी है? पास की कोई निशानी और आने का सही समय बताइए।",
    "Thanks for confirming. " + ASK: "धन्यवाद। क्या खराबी है? पास की कोई निशानी और आने का सही समय बताइए।",
    "Let's find another slot. " + ASK: "ठीक है। क्या खराबी है? पास की कोई निशानी और नया समय बताइए।",
    "Your visit has been cancelled.": "आपकी विज़िट रद्द कर दी गई है।",
    "We won't call you again.": "हम आपको दोबारा कॉल नहीं करेंगे।",
    "Please give an exact time window.": "कृपया आने का सही समय बताएं।",
    "Please give an exact time window, including morning or afternoon.": "कृपया बताइए, सुबह या शाम, कितने बजे से कितने बजे तक?",
    "I'm escalating this urgently. A human will review your case.": "मामला ज़रूरी है। हमारी टीम तुरंत इसकी समीक्षा करेगी।",
    "I can't verify the repair cost. A human will review your case.": "मरम्मत की लागत की पुष्टि नहीं हो सकी। हमारी टीम इसकी समीक्षा करेगी।",
}

HOURS = {
    "09:00-11:00": ("9 to 11 in the morning", "सुबह नौ से ग्यारह बजे तक"),
    "11:00-13:00": ("11 AM to 1 PM", "सुबह ग्यारह से दोपहर एक बजे तक"),
    "14:00-16:00": ("2 to 4 in the afternoon", "दोपहर दो से चार बजे तक"),
    "16:00-18:00": ("4 to 6 in the evening", "शाम चार से छह बजे तक"),
}


def hindi_reply(reply):
    if reply in HINDI:
        return HINDI[reply]
    match = re.fullmatch(r"Your visit is confirmed for (\d\d:00-\d\d:00)\.", reply)
    if match and match[1] in HOURS:
        return f"कल {HOURS[match[1]][1]} आपकी विज़िट तय है। धन्यवाद।"
    match = re.match(r"Did you mean (\d\d:00-\d\d:00)\?", reply)
    if match and match[1] in HOURS:
        return f"क्या आपका मतलब {HOURS[match[1]][1]} है? हाँ कहें या सही समय बताइए।"
    if re.search("[ऀ-ॿ]", reply):
        return reply.replace(MENU, HINDI[MENU]).replace(ASK, HINDI[ASK])
    return None


