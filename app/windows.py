"""Conservative recognition of the four supported visit windows."""
import re
from dataclasses import dataclass

from app.schemas import SLOTS

NUMBERS = {
    "one":"1","two":"2","four":"4","six":"6","nine":"9","eleven":"11",
    "एक":"1","दो":"2","चार":"4","छह":"6","छः":"6","छे":"6","नौ":"9","ग्यारह":"11",
    "ek":"1","do":"2","chaar":"4","char":"4","chhe":"6","chhah":"6","cheh":"6",
    "chhay":"6","nau":"9","gyarah":"11","gyaarah":"11","ग्यारा":"11","ग्यारां":"11",
}
WORDS = re.compile(r"(?<![a-zऀ-ॿ])("+"|".join(NUMBERS)+r")(?![a-zऀ-ॿ])")
BOUND = r"\d{1,2}(?::00)?(?:\s*(?:am|pm)\b)?"
HOUR = r"(\d{1,2})(?::00)?\s*(am|pm)?"
RANGE = re.compile(r"(?<![\d:.])"+HOUR+r"\s*(?:-|–|to|से|se)\s*"+HOUR+
                   r"(?![\d:]|\.\d|\s*(?:am|pm))")
MORNING = r"morning|सुबह|सवेरे|subah|savera"
LATER = r"afternoon|evening|शाम|दोपहर|shaam|sham|dopahar|dopahr|dopehar"
PERIOD = re.compile(r"(?<![a-zऀ-ॿ])("+MORNING+"|"+LATER+r"|night|रात|raat)(?![a-zऀ-ॿ])")


def normalize(text):
    """Keep names, negation and uncertain words intact. Preserve the original separately."""
    text = text.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    text = re.sub("(?<![ऀ-ॿ])फ़?्रिज़?(?![ऀ-ॿ])", "फ्रिज", text)
    return " ".join(text.split())


@dataclass(frozen=True)
class Window:
    slot: str | None = None
    ask_period: bool = False
    only_time: bool = False
    attempted: bool = False


def window(text):
    t = normalize(text).casefold()
    t = re.sub(r"दो\s+पहर", "दोपहर", t)
    t = WORDS.sub(lambda m: NUMBERS[m[0]], t)
    t = re.sub(r"(?<=\d)\s*(?:बजे|बज़े|baje|bajey|bje)(?![a-zऀ-ॿ])", " ", t)
    t = re.sub(r",\s+", " ", t)
    t = re.sub(r"(?<=\d)\s*([ap])\.m\.?", r" \1m", t)
    # The 11 AM to 1 PM window crosses noon. Bind the second period to its hour.
    t = re.sub(r"(?:सुबह|subah|morning)\s+11\s*(?:से|se|to)\s*(?:दोपहर|dopahar|dopehar|afternoon)\s+1(?![\d:])",
               "11 am to 1 pm", t)
    t = re.sub(rf"\bbetween\s+({BOUND})\s+and\s+({BOUND})(?![\d:])", r"\1 to \2", t)
    ranges = list(RANGE.finditer(t))
    attempted = bool(re.search(r"\d\s*(?:to|से|se|[-–:])|between\s+\d", t)
                     or re.search(r"बजे|बज़े|\bbaje\b", text.casefold()))
    invalid = Window(attempted=attempted or bool(ranges))
    if len(ranges) != 1:
        return invalid
    match = ranges[0]
    before, after = t[:match.start()], t[match.end():]
    if (re.search(r"(?:\bnot|instead of|मत|नहीं|nahi)\s*(?:शाम|सुबह|shaam|subah)?\s*$", before)
            or re.match(r"\s*(?:नहीं|मत|nahi\b|नही)", after)):
        return invalid
    if re.search(r"\b(?:or|maybe|around|approximately|ya|except)\b|या फिर|शायद|लगभग|(?:^|\s)या\s", t):
        return invalid
    if re.search(r"(?:half past|quarter|साढ़े|साढे|पौने|सवा|saadhe|sadhe)\s*$", before):
        return invalid
    periods = PERIOD.findall(t)
    if any(p in ("night","रात","raat") for p in periods):
        return invalid
    first, am, last, pm = match.groups()
    def fits(value, period, target):
        hour = int(value)
        if period:
            return 1 <= hour <= 12 and hour % 12 + (12 if period=="pm" else 0) == target
        return hour in (target, target % 12)

    for slot in SLOTS:
        start, end = int(slot[:2]), int(slot[6:8])
        if not fits(first,am,start) or not fits(last,pm,end):
            continue
        if any(bool(re.fullmatch(MORNING,p)) != (start < 12) for p in periods):
            return invalid
        # Read back afternoon windows when both hours are on a 12-hour clock.
        ask = start >= 12 and int(first) < 12 and int(last) < 12 and not (periods or am or pm)
        rest = PERIOD.sub("", before+" "+after)
        only = bool(re.fullmatch(r"(?:[\s.!।,]|in the|from|please|तक|को|में|tak|ka|ko|के बीच|कल|tomorrow)*", rest))
        return Window(slot,ask,only,True)
    return invalid


def matches_window(text, slot):
    return window(text).slot == slot
