"""Synthetic signed POSTs only. No call or business database fixture."""
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import FormData
from twilio.request_validator import RequestValidator

from app.twilio_diagnostic import ACTION, START, app

ORIGIN = "https://diagnostic.invalid"
TOKEN = "test-only"
FIELDS = dict(AccountSid="AC"+"a"*32, CallSid="CA"+"b"*32, From="+12025550101",
              To="+12025550102", Digits="1")


@pytest.fixture
def client(monkeypatch):
    cfg = dict(PHONE_PROVIDER="twilio", PHONE_PUBLIC_URL=ORIGIN, PHONE_ENABLED="true",
               PHONE_VERIFIED_CONSENT="true", TWILIO_ACCOUNT_SID=FIELDS["AccountSid"],
               TWILIO_AUTH_TOKEN=TOKEN, TWILIO_PHONE_NUMBER=FIELDS["From"],
               PHONE_TEST_NUMBER=FIELDS["To"], PHONE_SIGNING_SECRET="x"*48,
               TWILIO_DEMO_CUSTOMER_ID="C1", GROQ_API_KEY="unused", GROQ_MODEL="unused")
    for name,value in cfg.items():
        monkeypatch.setenv(name,value)
    with TestClient(app) as http:
        yield http


def signed(client, fields=FIELDS, url=ORIGIN+ACTION):
    params = FormData((key,item) for key,value in fields.items()
                      for item in (value if isinstance(value,list) else [value]))
    sig = RequestValidator(TOKEN).compute_signature(url,params)
    return client.post(ACTION,data=fields,headers={"X-Twilio-Signature":sig})


def test_prompt_and_isolation(client):
    menu = client.get(START)
    assert menu.status_code == 200 and menu.content == client.post(START).content
    root = ET.fromstring(menu.content)
    assert [node.tag for node in root] == ["Gather","Hangup"]
    gather = root.find("Gather")
    assert gather.attrib == dict(input="dtmf",numDigits="1",method="POST",action=ORIGIN+ACTION)
    assert gather.findtext("Say") == "Please press one."
    assert client.get(ACTION).status_code == 405
    for path in ("/docs","/visits","/twilio/voice/en/turn/1","/twilio/voice/status"):
        assert client.post(path).status_code == 404


def test_signed_ack_and_audit(client,caplog):
    r = signed(client)
    assert r.status_code == 200 and signed(client).content == r.content
    root = ET.fromstring(r.content)
    assert root.findtext("Say") == "You pressed one" and root.find("Hangup") is not None
    assert "route=dtmf_result method=POST query=False auth=accepted status=200 elapsed_ms=" in caplog.text
    assert all(secret not in caplog.text for secret in (TOKEN,FIELDS["To"],FIELDS["CallSid"]))
    assert ET.fromstring(signed(client,dict(FIELDS,Digits="2")).content).findtext("Say") == "That was not one."


@pytest.mark.parametrize("key",["PHONE_ENABLED","PHONE_VERIFIED_CONSENT"])
def test_locked(client,monkeypatch,key,caplog):
    monkeypatch.setenv(key,"false")
    assert signed(client).status_code == 403
    assert "auth=signed_locked status=403" in caplog.text


def test_single_call(client,monkeypatch):
    monkeypatch.setenv("TWILIO_DTMF_SINGLE_CALL","true")
    try:
        assert client.post(ACTION,data=FIELDS).status_code == 403
        assert signed(client).status_code == 200
        assert signed(client).status_code == 200
        assert signed(client,dict(FIELDS,CallSid="CA"+"d"*32)).status_code == 403
    finally:
        if hasattr(app.state,"bound_sid"):
            del app.state.bound_sid


def test_signature_and_identity(client):
    assert client.post(ACTION,data=FIELDS).status_code == 403
    assert signed(client,url=ORIGIN+"/rewritten").status_code == 403
    for key,value in (("To","+12025550103"),("From","+12025550104"),
                      ("AccountSid","AC"+"c"*32),("CallSid","unrecognized")):
        assert signed(client,dict(FIELDS,**{key:value})).status_code == 403


@pytest.mark.parametrize("extra",[{"Digits":""},{"Digits":"11"},{"Digits":"*"},
                                  {"Digits":["1","2"]},{"SpeechResult":"hello"}])
def test_dtmf_only(client,extra):
    assert signed(client,{**FIELDS,**extra}).status_code == 400
