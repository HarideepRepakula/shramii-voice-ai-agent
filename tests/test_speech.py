"""All provider calls here are mocks. Real SQL, MongoDB and graph for reviewed turns."""
from io import BytesIO
from unittest.mock import Mock, MagicMock
from uuid import uuid4
import wave

import httpx
import pytest
from fastapi.testclient import TestClient
from groq import APIConnectionError

from app import demo, speech
from app.main import app
from app.graph import build
from app.agents import details
from db.seed import tomorrow
from speech_controls import browser_player, hindi_reply


def wav():
    stream = BytesIO()
    with wave.open(stream, "wb") as file:
        file.setparams((1, 2, 16000, 0, "NONE", ""))
        file.writeframes(bytes(32000))
    return stream.getvalue()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def whisper(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY","mock-secret")
    provider = MagicMock()
    monkeypatch.setattr(speech, "Groq", provider)
    return provider.return_value.__enter__.return_value.audio.transcriptions.create


@pytest.mark.parametrize("lang,spoken,issue,landmark", [
    ("hi", "फ्रिज बंद है, मंदिर के पास, सुबह 9 से 11", "फ्रिज बंद है", "मंदिर"),
    ("en", "Fridge is warm near Rose Park, 9 to 11", "Fridge is warm", "Rose Park"),
    ("mixed", "Fridge बंद है Rose Park 9 से 11", "Fridge बंद है", "Rose Park"),
])
def test_reviewed_voice(client, session, whisper, monkeypatch, lang, spoken, issue, landmark):
    whisper.return_value.text = spoken
    r = client.post("/speech/transcribe?language=" + lang, content=wav())
    assert r.json()["suggested_input"] == spoken
    kwargs = whisper.call_args.kwargs
    assert kwargs["model"] == "whisper-large-v3-turbo"
    if lang == "mixed":
        assert "prompt" in kwargs and "language" not in kwargs
    else:
        assert kwargs["language"] == lang
    assert not session.db.execute("SELECT 1 FROM call_responses").fetchone()
    model = Mock()
    model.invoke.return_value = dict(intent="confirm", issue=issue, landmark=landmark,
        preferred_slot="09:00-11:00", urgent=False, unclear=False, language=lang)
    monkeypatch.setattr(details,"chain",lambda: model)
    mongo = {name:session.mongo[name] for name in demo.COLLECTIONS}
    app.dependency_overrides[demo.dataset] = lambda: (session.db,mongo,uuid4())
    try:
        for text in ["1",r.json()["text"]]:
            result = client.post(f"/calls/{tomorrow()}-C1/turns",
                json={"event_id":str(uuid4()), "mode":"live", "text":text}).json()
        assert result["action"] == "confirmed"
        assert result["details"]["issue"] == issue
        assert session.mongo.transcripts.find_one({"text":spoken})
    finally:
        app.dependency_overrides.clear()


def test_digit_review(client, whisper):
    whisper.return_value.text = "दो।"
    assert client.post("/speech/transcribe",content=wav()).json()["suggested_input"] == "2"
    assert "language" not in whisper.call_args.kwargs


def test_upload_bounds(client, whisper, monkeypatch):
    for body, code in [(b"",422),(b"not audio",415)]:
        assert client.post("/speech/transcribe", content=body).status_code == code
    assert client.post("/speech/transcribe?language=bad",content=wav()).status_code == 422
    monkeypatch.setattr(speech,"LIMIT",32)
    assert client.post("/speech/transcribe",content=wav()).status_code == 413
    whisper.assert_not_called()


def test_provider_failure(client, whisper):
    whisper.side_effect = APIConnectionError(request=httpx.Request("POST","https://example.org"))
    r = client.post("/speech/transcribe",content=wav())
    assert r.status_code == 503 and "mock-secret" not in r.text


@pytest.mark.parametrize("lang,text,voice", [
    ("hi","नमस्ते <test>","hi-IN-SwaraNeural"), ("en","Confirmed <test>","en-IN-NeerjaNeural")])
def test_azure(client, monkeypatch, lang, text, voice):
    monkeypatch.setenv("AZURE_SPEECH_REGION","centralindia")
    monkeypatch.setenv("AZURE_SPEECH_KEY","mock-secret")
    response = httpx.Response(200, content=b"ID3mock",headers={"content-type":"audio/mpeg"},
                              request=httpx.Request("POST","https://example.org"))
    post = Mock(return_value=response)
    monkeypatch.setattr(speech.httpx,"post",post)
    r = client.post("/speech/synthesize", json={"language":lang,"text":text})
    assert r.content == b"ID3mock" and r.headers["content-type"] == "audio/mpeg"
    xml = post.call_args.kwargs["content"].decode()
    assert voice in xml and "&lt;test&gt;" in xml
    assert "mock-secret" not in client.get("/speech/config").text
    post.side_effect = httpx.TimeoutException("mock-secret")
    failed = client.post("/speech/synthesize",json={"text":text,"language":lang})
    assert failed.status_code == 503 and "mock-secret" not in failed.text


def test_browser_fallback(client, monkeypatch):
    monkeypatch.delenv("AZURE_SPEECH_KEY",raising=False)
    assert not client.get("/speech/config").json()["azure"]
    assert client.post("/speech/synthesize",json={"text":"Test","language":"hi"}).status_code == 503
    render = Mock()
    monkeypatch.setattr("speech_controls.components.html",render)
    browser_player("</script><script>alert(1)</script>", "hi")
    html = render.call_args.args[0]
    assert "hi-IN" in html and "</script><script>" not in html
    assert "रद्द" in hindi_reply("Your visit has been cancelled.")
