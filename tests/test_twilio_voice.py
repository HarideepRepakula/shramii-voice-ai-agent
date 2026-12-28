"""Signed Twilio simulations using isolated real PostgreSQL and MongoDB."""
from contextlib import contextmanager
import os
from unittest.mock import Mock
from xml.etree import ElementTree as ET
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from app import demo, gateway, twilio_voice as voice
from app.agents import details
from app.main import app
from app.twilio_prompts import MAX_TURNS

ORIGIN = "https://trial.invalid"
ACCOUNT = "AC"+"a"*32
TOKEN = "fixture-auth"
BASE = "/twilio/voice"


@pytest.fixture
def channels(session,monkeypatch):
    monkeypatch.delenv("TWILIO_TEST_GRANT",raising=False)
    cfg = dict(TWILIO_ACCOUNT_SID=ACCOUNT,TWILIO_AUTH_TOKEN=TOKEN,
        TWILIO_PHONE_NUMBER="+12025550123",PHONE_TEST_NUMBER="+12025550124",
        PHONE_ENABLED="true",PHONE_PROVIDER="twilio",PHONE_VERIFIED_CONSENT="true",
        PHONE_SIGNING_SECRET="x"*48,PHONE_PUBLIC_URL=ORIGIN,TWILIO_DEMO_CUSTOMER_ID="C1",
        GROQ_MODEL="mock",GROQ_API_KEY="mock")
    for k,v in cfg.items():
        monkeypatch.setenv(k,v)
    data = session.db,{k:session.mongo[k] for k in demo.COLLECTIONS},uuid4()
    app.dependency_overrides[demo.dataset] = lambda:data

    @contextmanager
    def store():
        yield data

    monkeypatch.setattr(voice,"dataset",store)
    monkeypatch.setattr(details,"chain",Mock(side_effect=AssertionError("unexpected model")))
    monkeypatch.setattr(httpx,"post",Mock(side_effect=AssertionError("no network")))
    sid = "CA"+uuid4().hex
    try:
        with TestClient(app) as local,TestClient(gateway.app) as public:
            def send(step,lang="en",**extra):
                path = f"{BASE}/{lang}/turn/{step}" if step else BASE+"/status"
                data = {"AccountSid":ACCOUNT,"CallSid":sid,"To":cfg["PHONE_TEST_NUMBER"],
                        "From":cfg["TWILIO_PHONE_NUMBER"],**extra}
                sig = RequestValidator(TOKEN).compute_signature(ORIGIN+path,data)
                return public.post(path,data=data,headers={"X-Twilio-Signature":sig})
            yield send,local,public
    finally:
        app.dependency_overrides.clear()


def test_single_call_approval(channels,session,monkeypatch):
    send,_,_=channels
    monkeypatch.setenv("TWILIO_TEST_GRANT",uuid4().hex)
    first=send(1,Digits="7")
    assert first.status_code==200
    assert send(1,Digits="7").content==first.content
    session.mongo.shramii_live_calls.update_many({},{"$set":{"dialog_closed":True}})
    retry=send(1,CallSid="CA"+uuid4().hex,Digits="7")
    assert retry.status_code==409 and "already used" in retry.text


def mock_details(monkeypatch,lang,slot="09:00-11:00",intent="confirm"):
    model = Mock()
    model.invoke.return_value=dict(intent=intent,issue="फ्रिज बंद है" if lang=="hi" else "fridge warm",
        landmark="मंदिर" if lang=="hi" else "Park",preferred_slot=slot,urgent=False,unclear=False,language=lang)
    monkeypatch.setattr(details,"chain",lambda timeout:model)
    return model


@pytest.mark.parametrize("lang",["hi","en"])
def test_menu_and_bilingual_confirmation(channels,monkeypatch,lang):
    send,local,public=channels
    path=f"{BASE}/{lang}/start.xml"
    menu=public.get(path)
    assert menu.content==public.post(path,data={"To":"ignored"}).content
    assert public.head(path).status_code==200
    root=ET.fromstring(menu.content)
    gather=root.find("Gather")
    assert gather.attrib["action"]==f"{ORIGIN}{BASE}/{lang}/turn/1"
    assert gather.attrib["method"]=="POST"
    if lang=="en":
        assert "Shra-mee." in gather.find("Say").text
    assert gather.attrib["input"]=="dtmf speech" and gather.attrib["actionOnEmptyResult"]=="true"
    assert gather.attrib["language"]==lang+"-IN" and gather.find("Say") is not None
    assert not local.get("/phone/calls").json()["calls"]
    first=send(1,lang,SpeechResult="एक।" if lang=="hi" else "Confirm.")
    assert ET.fromstring(first.content).find("Gather").attrib["action"].endswith("/turn/2")
    model=mock_details(monkeypatch,lang)
    text="फ्रिज बंद है मंदिर के पास सुबह नौ से ग्यारह" if lang=="hi" else "fridge warm near Park nine to eleven"
    r=send(2,lang,SpeechResult=text)
    assert r.status_code==200 and ET.fromstring(r.content).find("Gather") is None
    assert send(2,lang,SpeechResult=text).content==r.content
    model.invoke.assert_called_once()
    assert local.get("/stats").json()["confirmed"]==1
    assert local.get("/logs").json()[-1]["details"]["language"]==lang
    assert send(0,CallStatus="completed").status_code==204
    assert send(0,CallStatus="ringing").status_code==204
    call=local.get("/phone/calls").json()["calls"][0]
    assert call["status"]=="completed" and len(call["events"])==2 and call["dialog_closed"]
    assert not {"sid","destination","fingerprint","xml"} & call.keys()


def test_private_callback_audit(channels,caplog):
    send,_,public=channels
    path=BASE+"/en/turn/1"
    assert public.post(path+"?probe=private",data={"SpeechResult":"secret speech"}).status_code==403
    assert public.post(path,data={"AccountSid":ACCOUNT},headers={"X-Twilio-Signature":"bad-token"}).status_code==403
    assert send(1,Digits="1").status_code==200
    audit=" ".join(r.getMessage() for r in caplog.records if r.name=="app.twilio_audit")
    assert "query=True auth=missing_signature status=403" in audit
    assert "auth=invalid_signature status=403" in audit
    assert "auth=accepted status=200 elapsed_ms=" in audit
    assert all(value not in audit for value in ("private","secret speech",ACCOUNT,"bad-token","+12025550124"))


def test_cancel_and_replay(channels):
    send,local,_=channels
    r=send(1,Digits="2")
    assert r.status_code==200 and r.content==send(1,Digits="2").content
    assert send(1,Digits="3").status_code==409
    assert send(2,Digits="1").status_code==409
    assert local.get("/stats").json()["cancelled"]==1
    assert local.get("/waiting-list").json()[0]["status"]=="promoted"
    assert len(local.get("/logs").json())==1


def test_full_then_reschedule(channels,monkeypatch):
    send,local,_=channels
    monkeypatch.setenv("TWILIO_DEMO_CUSTOMER_ID","C4")
    send(1,Digits="3")
    mock_details(monkeypatch,"en",intent="reschedule")
    full=send(2,SpeechResult="fridge warm by Park 9 to 11")
    assert "16:00-18:00" in full.text and local.get("/stats").json()["rescheduled"]==0
    mock_details(monkeypatch,"en","16:00-18:00","reschedule")
    assert send(3,SpeechResult="fridge warm by Park 4 to 6").status_code==200
    assert local.get("/stats").json()["rescheduled"]==1


@pytest.mark.parametrize("inputs,expected",[
    ([{"Digits":"7"},{"Digits":"8"}],"wrong_key"),
    ([{}],"no_answer"),
    ([{"Digits":"1"},{"SpeechResult":"Actually, I will not be home"}],"unavailable"),
    ([{"Digits":"1"},{"SpeechResult":"after lunch maybe"},{"SpeechResult":"maybe"}],"unclear"),
    ([{"SpeechResult":"जलने की गंध है"}],"urgent"),
    ([{"SpeechResult":"How much will the repair cost?"}],"question"),
    ([{"SpeechResult":"Do not call me again"}],"opt_out")])
def test_followup(channels,inputs,expected,monkeypatch):
    send,local,_=channels
    for i,body in enumerate(inputs,1):
        assert send(i,**body).status_code==200
    assert local.get("/logs").json()[-1]["action"]==expected
    assert len(local.get("/handoffs").json())==1
    if expected=="opt_out":
        monkeypatch.setenv("TWILIO_DEMO_CUSTOMER_ID","C2")
        assert send(1,CallSid="CA"+uuid4().hex,Digits="1").status_code==409


@pytest.mark.parametrize("lang,question,expected",[
    ("hi","जाँच का शुल्क कितना है?","299"),("en","Are parts included?","inspection")])
def test_knowledge(channels,lang,question,expected):
    send,local,_=channels
    send(1,lang,Digits="1")
    r=send(2,lang,SpeechResult=question)
    assert expected in r.text and "Gather" in r.text
    log=local.get("/logs").json()[-1]
    assert log["stage"]=="confirm" and log["source_id"]


def test_signature_and_identity(channels):
    send,local,public=channels
    assert public.post(BASE+"/en/turn/1",data={"Digits":"2"}).status_code==403
    assert public.post(BASE+"/status",data={}).status_code==403
    assert send(1,To="+12025550199").status_code==403
    assert send(1,From="+12025550199").status_code==403
    assert send(2,Digits="1").status_code==409
    assert send(1,Digits="2",SpeechResult="one").status_code==400
    assert not local.get("/logs").json()


@pytest.mark.parametrize("key",["PHONE_ENABLED","PHONE_VERIFIED_CONSENT","PHONE_TEST_NUMBER","PHONE_PROVIDER"])
def test_disabled(channels,monkeypatch,key):
    send,local,_=channels
    monkeypatch.setenv(key,"false")
    assert send(1,Digits="2").status_code==403
    assert not local.get("/phone/calls").json()["calls"]


def test_trial_limit(channels):
    send,local,_=channels
    for step in range(1,MAX_TURNS+1):
        result=send(step,SpeechResult="Inspection fee?")
    assert "Gather" not in result.text and "Hangup" in result.text
    assert len(local.get("/handoffs").json())==1


def test_status_refresh(channels,monkeypatch):
    send,local,_=channels
    send(1,Digits="1")
    call=local.get("/phone/calls").json()["calls"][0]
    def get(url,**kw):
        sid=url.split("/")[-1].split(".")[0]
        return httpx.Response(200,request=httpx.Request("GET",url),
                              json=dict(sid=sid,account_sid=ACCOUNT,status="completed"))
    monkeypatch.setattr(httpx,"get",get)
    assert local.post("/phone/calls/"+call["id"]+"/refresh").json()["status"]=="completed"
    assert len(local.get("/handoffs").json())==1


def test_partial_answers_and_resume(channels,monkeypatch):
    send,local,_=channels
    send(1,Digits="1")
    model=mock_details(monkeypatch,"en")
    value=model.invoke.return_value
    model.invoke.side_effect=[dict(value,landmark=None,preferred_slot=None),
                              dict(value,issue=None,preferred_slot=None),
                              dict(value,issue=None,landmark=None)]
    for step,reply in enumerate(["fridge warm","Park","nine to eleven"],2):
        assert send(step,SpeechResult=reply).status_code==200
    events=local.get("/logs").json()
    assert [e["action"] for e in events]==["confirm","partial","partial","confirmed"]
    assert events[-1]["details"]==value


def test_model_timeout_handoff(channels):
    send,local,_=channels
    send(1,Digits="1")
    # Fixture rejects model calls to simulate an unavailable model.
    for step in [2,3]:
        assert send(step,SpeechResult="fridge warm").status_code==200
    assert local.get("/logs").json()[-1]["action"]=="model_error"
    assert local.get("/handoffs").json()[0]["review_required"]


@pytest.fixture
def original_model():
    return details.chain, os.getenv("GROQ_MODEL"), os.getenv("GROQ_API_KEY")


@pytest.mark.skipif(os.getenv("RUN_LIVE_GROQ")!="1",reason="Requires opt-in to live extraction")
@pytest.mark.parametrize("lang,text",[
    ("en","Fridge is warm near Rose Park, 9 to 11"),
    ("hi","फ्रिज ठंडा नहीं करता, मंदिर के पास, सुबह 9 से 11")])
def test_live_extraction_signed_simulation(original_model,channels,monkeypatch,lang,text):
    chain,model,key=original_model
    monkeypatch.setenv("GROQ_MODEL",model)
    monkeypatch.setenv("GROQ_API_KEY",key)
    monkeypatch.setattr(details,"chain",chain)
    send,local,_=channels
    assert send(1,lang,Digits="1").status_code==200
    response=send(2,lang,SpeechResult=text)
    assert response.status_code==200
    assert local.get("/logs").json()[-1]["action"]=="confirmed"
