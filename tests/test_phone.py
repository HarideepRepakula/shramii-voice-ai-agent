"""Wire-level simulations only. No dial or provider traffic is allowed in these tests."""
import base64
from contextlib import contextmanager
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import demo, gateway, phone, speech
from app.exotel import sign, ws_auth
from app.main import app
from app.agents import details
from db.seed import tomorrow


@pytest.fixture
def rig(session,monkeypatch):
    for k,v in dict(PHONE_PROVIDER="exotel",EXOTEL_API_KEY="fake",EXOTEL_API_TOKEN="fake",EXOTEL_ACCOUNT_SID="acct",
                    EXOTEL_SUBDOMAIN="api.in.exotel.com",EXOTEL_CALLER_ID="mock",
                    AZURE_SPEECH_KEY="fake",AZURE_SPEECH_REGION="centralindia",
                    GROQ_MODEL="mock",GROQ_API_KEY="fake",PHONE_SIGNING_SECRET="x"*48,
                    PHONE_ENABLED="true",PHONE_VERIFIED_CONSENT="true",
                    PHONE_AGENTSTREAM_CONFIRMED="true",PHONE_TEST_NUMBER="+12025550123",
                    PHONE_PUBLIC_URL="https://test.invalid").items():
        monkeypatch.setenv(k,v)
    data = session.db,{k:session.mongo[k] for k in demo.COLLECTIONS},uuid4()
    app.dependency_overrides[demo.dataset] = lambda:data

    @contextmanager
    def stores():
        yield data

    monkeypatch.setattr(gateway,"dataset",stores)
    send = Mock(return_value=httpx.Response(200,request=httpx.Request("POST","https://test.invalid"),
                                             json={"Call":{"Sid":"fakeSid"}}))
    monkeypatch.setattr(httpx,"post",send)
    monkeypatch.setattr(httpx,"get",Mock(side_effect=AssertionError("No network")))
    monkeypatch.setattr(speech,"azure_audio",Mock(return_value=bytes(640)))
    monkeypatch.setattr(speech,"transcribe",Mock(side_effect=AssertionError("Unexpected audio")))
    body = dict(request_id=str(uuid4()),visit_id=f"{tomorrow()}-C1",confirmation="CALL VERIFIED TEST NUMBER")
    try:
        with TestClient(app) as local, TestClient(gateway.app) as remote:
            yield local,remote,body,send
    finally:
        app.dependency_overrides.clear()


def test_local_only(rig,monkeypatch):
    local,remote,body,send = rig
    monkeypatch.setenv("PHONE_ENABLED","false")
    assert local.post("/phone/calls",json=body).status_code==403
    assert local.get("/stats",headers={"host":"public.test"}).status_code==403
    for url in ("/docs","/stats","/phone/calls","/customers","/openapi.json"):
        assert remote.get(url).status_code==404
    send.assert_not_called()


@pytest.mark.parametrize("flag",["PHONE_VERIFIED_CONSENT","PHONE_AGENTSTREAM_CONFIRMED","PHONE_TEST_NUMBER"])
def test_gates(rig,monkeypatch,flag):
    local,_,body,send=rig
    monkeypatch.delenv(flag)
    assert local.post("/phone/calls",json=body).status_code==403
    send.assert_not_called()


def test_preflight(rig):
    local,_,body,send=rig
    speech.azure_audio.side_effect=TimeoutError()
    assert local.post("/phone/calls",json=body).status_code==503
    send.assert_not_called()


def test_duplicate_dial(rig):
    local,_,body,send=rig
    for _ in range(2):
        result=local.post("/phone/calls",json=body)
        assert result.json()["status"]=="submitted"
        assert "fakeSid" not in result.text
    send.assert_called_once()
    fields=dict(send.call_args.kwargs["files"])
    assert fields["StreamType"][1]=="bidirectional"
    assert fields["StreamUrl"][1].startswith("wss://")
    assert fields["Record"][1]=="false"
    assert local.post("/phone/calls",json=dict(body,request_id=str(uuid4()))).status_code==409


def test_timeout_not_redialed(rig):
    local,_,body,send=rig
    send.side_effect=httpx.ReadTimeout("example")
    for _ in range(2):
        assert "Unknown dial" in local.post("/phone/calls",json=body).json()["error"]
    send.assert_called_once()


def test_callback_auth_replay_and_no_answer(rig,monkeypatch):
    local,remote,body,_=rig
    local.post("/phone/calls",json=body)
    key=body["request_id"]
    url="/status/"+key
    assert remote.post(url,json={}).status_code==403
    url+="?token="+sign("status",key)
    assert remote.post(url,json={"CallSid":"wrong"}).status_code==403
    verify=Mock(return_value="no-answer")
    monkeypatch.setattr(gateway.Exotel,"status",verify)
    for _ in range(2):
        # Even an authenticated payload cannot override the REST result.
        assert remote.post(url,data={"CallSid":"fakeSid","Status":"completed"}).status_code==200
    verify.assert_called_once()
    assert local.get("/phone/calls").json()["calls"][0]["status"]=="no-answer"
    assert [e["action"] for e in local.get("/logs").json()]==["no_answer"]


def connect(remote,key):
    return remote.websocket_connect("/media/"+key,headers={"authorization":ws_auth(key)})


def begin(ws):
    ws.send_json({"event":"connected"})
    ws.send_json({"event":"start","stream_sid":"stream","start":{
        "account_sid":"acct","call_sid":"fakeSid","stream_sid":"stream",
        "media_format":{"sample_rate":"16000","encoding":"base64"}}})
    ack(ws)


def ack(ws):
    assert ws.receive_json()["event"]=="media"
    mark=ws.receive_json()
    assert mark["event"]=="mark"
    ws.send_json(mark)


def frames(ws):
    for n in range(45):
        payload=base64.b64encode((b"\x00\x06" if n<10 else b"\x00\x00")*320).decode()
        ws.send_json(dict(event="media",stream_sid="stream",sequence_number=str(n+5),
                          media={"payload":payload}))


def test_unauthorized_socket(rig):
    _,remote,body,_=rig
    with pytest.raises(WebSocketDisconnect):
        with remote.websocket_connect("/media/"+body["request_id"]):
            pass


def test_media_dtmf_to_graph(rig,monkeypatch):
    local,remote,body,_=rig
    local.post("/phone/calls",json=body)
    model=Mock()
    model.invoke.return_value=dict(intent="confirm",issue="warm fridge",landmark="Park",
        preferred_slot="09:00-11:00",urgent=False,unclear=False,language="en")
    monkeypatch.setattr(details,"chain",lambda:model)
    speech.transcribe.side_effect=None
    speech.transcribe.return_value=Mock(suggested_input="warm fridge near Park 9 to 11")
    with connect(remote,body["request_id"]) as ws:
        begin(ws)
        for _ in range(2):
            ws.send_json(dict(event="dtmf",stream_sid="stream",sequence_number="3",dtmf={"digit":"1"}))
        ack(ws)
        frames(ws)
        ack(ws)
        assert ws.receive()["type"]=="websocket.close"
    assert speech.transcribe.call_args.args[0][:4]==b"RIFF"
    assert [e["action"] for e in local.get("/logs").json()]==["confirm","confirmed"]
    assert local.get("/stats").json()["confirmed"]==1
    with connect(remote,body["request_id"]) as ws, pytest.raises(WebSocketDisconnect):
        begin(ws)


def test_phone_optout_persists(rig,monkeypatch):
    local,remote,body,_=rig
    local.post("/phone/calls",json=body)
    speech.transcribe.side_effect=None
    speech.transcribe.return_value=Mock(suggested_input="Do not call me again")
    with connect(remote,body["request_id"]) as ws:
        begin(ws)
        frames(ws)
        ack(ws)
        ws.receive()
    assert local.get("/handoffs").json()[0]["do_not_call"]
    monkeypatch.setattr(phone.Exotel,"status",lambda self,sid:"completed")
    local.post("/phone/calls/"+body["request_id"]+"/refresh")
    other=dict(body,visit_id=f"{tomorrow()}-C2",request_id=str(uuid4()))
    assert local.post("/phone/calls",json=other).status_code==409


def test_speech_outage_escalates(rig):
    local,remote,body,_=rig
    local.post("/phone/calls",json=body)
    speech.transcribe.side_effect = TimeoutError("sensitive upstream data")
    with connect(remote,body["request_id"]) as ws:
        begin(ws)
        frames(ws)
        assert ws.receive()["code"] == 1011
    result=local.get("/phone/calls")
    assert "sensitive" not in result.text
    assert result.json()["calls"][0]["technical_handoff"]
    assert len(local.get("/handoffs").json())==1


def test_silent_session_rejected_after_expiry(rig,session):
    local,remote,body,_=rig
    local.post("/phone/calls",json=body)
    session.mongo.shramii_live_calls.update_one({"_id":body["request_id"]},{"$set":{"created":0}})
    with connect(remote,body["request_id"]) as ws, pytest.raises(WebSocketDisconnect):
        begin(ws)
    assert local.get("/phone/calls").json()["calls"][0]["status"]=="expired"


def test_local_optout_blocks_dial(rig,session):
    local,_,body,send=rig
    session.db.execute("UPDATE customers SET do_not_call=true WHERE id='C1'")
    assert local.post("/phone/calls",json=body).status_code==409
    send.assert_not_called()
