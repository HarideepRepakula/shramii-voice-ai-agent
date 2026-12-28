"""Speech normalization and clarification contracts, using isolated demo stores."""
from unittest.mock import Mock

import pytest

from app import browser_voice, speech
from app.agents import details
from app.graph import build
from app.windows import window


FAILED = "कि मेरा फ्रिच काम नहीं कर रहा है मैं मंदर के पास रहता हूं कृपिया चार चे बज़े में बच आईए"
FOLLOW_UP = "इन बजी"
EVENING = "16:00-18:00"


def fields(**parts):
    return dict(dict(issue=None, landmark=None, preferred_slot=None, language="hi",
                     intent="confirm", urgent=False, unclear=False), **parts)


def extractor(session, monkeypatch, *outputs):
    model = Mock()
    model.invoke.side_effect = list(outputs)
    monkeypatch.setattr(details, "chain", lambda:model)
    session.graph = build(session.db)
    return model


@pytest.mark.parametrize("phrase", [
    "शाम चार से छह बजे","शाम 4 से 6 बजे","Shaam chaar se chhe baje",
    "शाम चार बजे से छह बजे तक","शाम ४ से ६","शाम, चार से, छे बजे",
    "4 to 6 in the evening","between four and six pm","16:00-18:00",
])
def test_explicit_evening(phrase):
    parsed = window(phrase)
    assert parsed.slot == EVENING and not parsed.ask_period


@pytest.mark.parametrize("phrase", [
    FAILED, FOLLOW_UP, "चार चे बजे", "सुबह चार से छह बजे", "शाम चार से सात बजे",
    "शाम चार से छह या दो से चार बजे", "4 pm to 6 am", "9 to 11 or 4 to 6",
    "शाम साढ़े चार से छह बजे", "4 to 6:30", "चार बजे", "रात नौ से ग्यारह",
    "not 4 to 6", "शाम चार से छह बजे नहीं",
])
def test_do_not_infer(phrase):
    assert window(phrase).slot is None


def test_across_noon():
    assert window("सुबह 11 से दो पहर एक बजे").slot == "11:00-13:00"
    assert window("सुबह, ग्यारा से, दोपहर, एक बजे।").slot == "11:00-13:00"


def test_exact_failed_conversation(session,send,monkeypatch):
    extractor(session,monkeypatch,fields(issue="मेरा फ्रिच काम नहीं कर रहा है",
              landmark="मंदर के पास",unclear=True))
    send("1","C2")
    first = send(FAILED,"C2")
    second = send(FOLLOW_UP,"C2")
    for turn in (first,second):
        assert turn["stage"] == "confirm"
        assert turn["details"]["issue"] == "मेरा फ्रिच काम नहीं कर रहा है"
        assert turn["details"]["landmark"] == "मंदर के पास"
        assert turn["details"]["preferred_slot"] is None
        assert "कितने बजे से" in browser_voice.reply(turn,"hi")
    assert first["retries"] == 0 and second["retries"] == 1
    final = send("सुबह नौ से ग्यारह बजे","C2")
    assert final["action"] == "confirmed"
    assert final["details"]["preferred_slot"] == "09:00-11:00"
    assert final["details"]["landmark"] == "मंदर के पास"


def test_persistent_ambiguity_still_reaches_review(session,send,monkeypatch):
    extractor(session,monkeypatch,fields(issue="मेरा फ्रिच काम नहीं कर रहा है",
              landmark="मंदर के पास",unclear=True))
    send("1")
    send(FAILED)
    send(FOLLOW_UP)
    assert send(FOLLOW_UP)["stage"] == "handoff"
    assert session.mongo.human_handoffs.count_documents({}) == 1


@pytest.mark.parametrize("answer",["हाँ","haan","yes"])
def test_readback_before_ambiguous_period(session,send,monkeypatch,answer):
    extractor(session,monkeypatch,fields(issue="फ्रिज बंद",landmark="पार्क"))
    send("1","C10")
    send("फ्रिज बंद है पार्क के पास","C10")
    request=send("चार बजे से छह बजे तक","C10")
    assert request["candidate_slot"] == EVENING
    assert request["details"]["preferred_slot"] is None
    assert "शाम चार से छह" in browser_voice.reply(request,"hi")
    assert "4 to 6" in browser_voice.reply(request,"en")
    assert send(answer,"C10")["action"]=="confirmed"


def test_correction_and_raw_storage(session,send,monkeypatch):
    extractor(session,monkeypatch,fields(issue="फ्रिज बंद",landmark="मंदिर"),
              fields(landmark="स्कूल"),fields(issue="पानी टपक रहा है"))
    send("1","C10")
    original="फ़्रिज बंद है  मंदिर के पास"
    result=send(original,"C10")
    doc=session.mongo.transcripts.find_one({"event_id":result["event_id"]})
    assert doc["text"] == original and doc["normalized_text"] == "फ्रिज बंद है मंदिर के पास"
    raw,payload=session.db.execute("SELECT raw_response,pending_payload FROM call_responses WHERE event_id=%s",
                                   (result["event_id"],)).fetchone()
    assert raw==original and payload["normalized_text"]==doc["normalized_text"]
    send("सही निशानी स्कूल है","C10")
    send("असल में पानी टपक रहा है","C10")
    result=send("शाम ४ से ६ बजे","C10")
    assert result["action"]=="confirmed"
    assert result["details"]["issue"]=="पानी टपक रहा है"
    assert result["details"]["landmark"]=="स्कूल"


def test_model_omitted_mixed_window_requires_readback(session,send,monkeypatch):
    extractor(session,monkeypatch,fields(issue="washing machine leak कर रही है",
        landmark="पार्क के पास",language="mixed",unclear=True))
    send("1","C4")
    state=send("washing machine leak कर रही है, पार्क के पास सुबह, ग्यारा से, दोपहर, एक बजे।","C4")
    assert state["candidate_slot"]=="11:00-13:00"
    assert state["details"]["preferred_slot"] is None
    assert "ग्यारह से दोपहर एक" in browser_voice.reply(state,"hi")
    assert send("हाँ","C4")["action"]=="confirmed"


def test_readback_may_be_corrected(session,send,monkeypatch):
    extractor(session,monkeypatch,fields(issue="fridge warm",landmark="Temple",language="en"))
    send("1")
    send("fridge warm near Temple")
    assert send("four to six")["candidate_slot"]==EVENING
    result=send("nine to eleven in the morning")
    assert result["action"]=="confirmed" and result["details"]["preferred_slot"]=="09:00-11:00"


def test_pending_slot_does_not_override_opt_out(session,send,monkeypatch):
    extractor(session,monkeypatch,fields(issue="फ्रिज बंद",landmark="पार्क"))
    send("1")
    send("फ्रिज बंद है पार्क के पास")
    assert send("चार बजे से छह बजे तक")["candidate_slot"]==EVENING
    assert send("मुझे कॉल मत करें")["action"]=="opt_out"
    assert send("हाँ")["action"]=="blocked"


@pytest.mark.parametrize("reply,issue,landmark,lang", [
    ("Fridge warm near Park, between four and six pm","Fridge warm","Park","en"),
    ("फ्रिज बंद है, मंदिर के पास, शाम चार से छह बजे","फ्रिज बंद है","मंदिर","hi"),
    ("Fridge kharab hai, school ke paas, shaam chaar se chhe baje","Fridge kharab hai","school","mixed"),
])
def test_confirm_in_each_language(session,send,monkeypatch,reply,issue,landmark,lang):
    extractor(session,monkeypatch,fields(issue=issue,landmark=landmark,preferred_slot=EVENING,language=lang))
    send("1","C10")
    result=send(reply,"C10")
    assert result["action"]=="confirmed" and result["details"]["preferred_slot"]==EVENING
    assert "शाम चार से छह" in browser_voice.reply(result,"hi")


@pytest.mark.parametrize("lang",["hi","mixed","en"])
def test_whisper_context(lang,monkeypatch):
    provider=Mock()
    monkeypatch.setenv("GROQ_API_KEY","fixture")
    monkeypatch.setattr(speech,"Groq",lambda **kw:provider)
    provider.__enter__=Mock(return_value=provider)
    provider.__exit__=Mock(return_value=False)
    create=provider.audio.transcriptions.create
    create.return_value.text=FAILED
    assert speech.transcribe(b"ID3"+bytes(123),lang).text==FAILED
    args=create.call_args.kwargs
    assert args.get("language")== (None if lang=="mixed" else lang)
    assert args["prompt"]==speech.HINTS[lang]
