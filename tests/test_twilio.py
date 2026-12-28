"""Offline signature tests. No Twilio requests, calls or account credentials."""
from uuid import uuid4
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from app import exotel, gateway
from app.twilio_test import COMPAT_PATH, PATH

URL = "https://example.invalid" + PATH
ACCOUNT = "AC" + "1"*32
TOKEN = "unit-test-only"


@pytest.fixture
def client(monkeypatch):
    for k,v in dict(PHONE_PUBLIC_URL="https://example.invalid",PHONE_PROVIDER="twilio",
                    PHONE_ENABLED="false",TWILIO_ACCOUNT_SID=ACCOUNT,TWILIO_AUTH_TOKEN=TOKEN).items():
        monkeypatch.setenv(k,v)
    with TestClient(gateway.app) as c:
        yield c


def signed(url, data):
    return {"X-Twilio-Signature":RequestValidator(TOKEN).compute_signature(url, data)}


@pytest.mark.parametrize("method",["GET","POST"])
def test_signed_voice(client,method):
    if method=="POST":
        data={"AccountSid":ACCOUNT,"CallSid":"CA"+"2"*32,"From":"+12025550109"}
        r=client.post(PATH,data=data,headers=signed(URL,data))
    else:
        query="?AccountSid="+ACCOUNT
        r=client.get(PATH+query,headers=signed(URL+query,{}))
    assert r.status_code==200 and r.headers["content-type"].startswith("application/xml")
    root=ET.fromstring(r.content)
    assert root.tag=="Response" and [child.tag for child in root]==["Say","Hangup"]
    assert root[0].text=="Hello. Your Shramii custom voice integration is working successfully."


def test_forged_requests(client,monkeypatch):
    data={"AccountSid":ACCOUNT}
    for headers in ({},signed("https://wrong.invalid"+PATH,data),signed(URL,dict(data,extra="tampered"))):
        assert client.post(PATH,data=data,headers=headers).status_code==403
    other={"AccountSid":"AC"+"2"*32}
    assert client.post(PATH,data=other,headers=signed(URL,other)).status_code==403
    monkeypatch.delenv("TWILIO_AUTH_TOKEN")
    assert client.post(PATH,data=data,headers=signed(URL,data)).status_code==403


def test_exotel_inactive(client,monkeypatch):
    monkeypatch.setenv("PHONE_SIGNING_SECRET","a"*48)
    key=str(uuid4())
    assert not exotel.active() and exotel.blockers()
    assert not gateway.authentic(key,exotel.ws_auth(key),True)
    assert not gateway.authentic(key,exotel.sign("status",key))
    assert {r.path for r in gateway.app.routes}=={PATH,COMPAT_PATH,"/media/{call_id}","/status/{call_id}",
        "/twilio/voice/{lang}/start.xml","/twilio/voice/{lang}/turn/{turn}","/twilio/voice/status"}


def test_public_probe(client,monkeypatch):
    monkeypatch.setenv("TWILIO_COMPAT_UNTIL","4102444800")
    get = client.get(COMPAT_PATH)
    assert get.status_code == 200 and get.headers["content-type"] == "application/xml"
    root = ET.fromstring(get.content)
    assert [e.tag for e in root] == ["Say","Hangup"]
    assert root[0].text == "Hello. Your Shramii custom voice integration is working successfully."
    assert client.post(COMPAT_PATH+"?Say=override",json={"text":"override"}).content == get.content
    head = client.head(COMPAT_PATH)
    assert head.status_code == 200 and not head.content
    assert client.get(PATH).status_code == client.post(PATH).status_code == 403
    assert client.put(COMPAT_PATH).status_code == 405
    monkeypatch.setenv("PHONE_ENABLED","true")
    assert client.get(COMPAT_PATH).status_code == 404


@pytest.mark.parametrize("until",["","invalid","1600000000"])
def test_probe_expires(client,monkeypatch,until):
    monkeypatch.setenv("TWILIO_COMPAT_UNTIL",until)
    assert client.get(COMPAT_PATH).status_code == 404
