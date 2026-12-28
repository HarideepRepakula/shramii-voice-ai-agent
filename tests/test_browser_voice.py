"""Local browser delivery and real graph, with isolated SQL and MongoDB fixtures."""
from uuid import uuid4
from unittest.mock import Mock
import os

import pytest
from fastapi.testclient import TestClient

from app import demo
from app.agents import details
from app.agents.details import matches_window
from app.main import app
from db.seed import tomorrow


def test_hindi_whisper_variant():
    text = "फ्रिज बंध है, मंदिर के पास, शाम चार से छे बजे"
    assert matches_window(text, "16:00-18:00")
    assert not matches_window(text, "14:00-16:00")


@pytest.fixture
def browser(session):
    version = uuid4()
    app.dependency_overrides[demo.dataset] = lambda: (
        session.db, {name: session.mongo[name] for name in demo.COLLECTIONS}, version)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_private_browser(browser):
    page = browser.get("/voice")
    assert page.status_code == 200 and "Start Call" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert browser.get("/voice", headers={"sec-fetch-site":"cross-site"}).status_code == 403
    for name in ("voice.js", "mic.js", "detector.mjs"):
        r = browser.get("/voice-assets/" + name)
        assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert browser.get("/voice-assets/%2E%2E/.env").status_code == 404


@pytest.mark.parametrize("lang",["en","hi"])
def test_voice_booking(browser,lang):
    base = f"/calls/{tomorrow()}-C1/"
    suffix = "?voice_language=" + lang
    first = browser.post(base + "start" + suffix).json()
    assert ("पुष्टि" if lang=="hi" else "AI assistant") in first["reply"]

    def turn(text):
        body = dict(event_id=str(uuid4()),text=text,mode="offline")
        response = browser.post(base+"turns"+suffix,json=body)
        assert response.status_code == 200
        assert response.json() == browser.post(base+"turns"+suffix,json=body).json()
        return response.json()

    assert turn("1")["stage"] == "confirm"
    result = turn("Fridge warm | Rose Park | 09:00-11:00")
    assert result["stage"] == "confirmed"
    assert ("तय है" if lang=="hi" else "confirmed") in result["reply"]
    assert len(browser.get("/logs").json()) == 2


@pytest.mark.parametrize("language,words", [
    ("en", ("One.", "Two.", "Three.")),
    ("hi", ("एक।", "दो।", "तीन।")),
    ("mixed", ("Ek.", "Cancel.", "Teen.")),
])
@pytest.mark.parametrize("digit", [1, 2, 3])
@pytest.mark.parametrize("keypad", [False, True])
def test_voice_menu_routes(browser, language, words, digit, keypad):
    # Voice Studio uses Hindi playback for mixed-language recognition.
    lang = "en" if language == "en" else "hi"
    base = f"/calls/{tomorrow()}-C1/"
    suffix = "?voice_language=" + lang
    first = browser.post(base + "start" + suffix).json()
    assert first["stage"] == "calling"
    expected = (("fridge", "9 to 11", "Press or say", "1 to confirm", "2 to cancel", "3 to reschedule")
                if lang == "en" else ("फ्रिज", "नौ से ग्यारह", "एक", "दो", "तीन", "दबाएँ या बोलें"))
    assert all(word in first["reply"] for word in expected)
    assert "landmark" not in first["reply"] and "निशानी" not in first["reply"]
    assert not browser.get("/logs").json()

    def submit(text, stage):
        response = browser.post(base + "turns" + suffix, json=dict(
            event_id=str(uuid4()), text=text, mode="offline", expected_stage=stage,
            demo_version=first["demo_version"]))
        assert response.status_code == 200
        return response.json()

    result = submit(str(digit) if keypad else words[digit - 1], "calling")
    assert result["stage"] == ("confirm", "cancelled", "reschedule")[digit - 1]
    if digit == 2:
        assert browser.post(base + "start" + suffix).status_code == 409
        return
    resumed = browser.post(base + "start" + suffix).json()
    assert resumed["stage"] == result["stage"]
    assert ("landmark" if lang == "en" else "निशानी") in resumed["reply"]
    slot = "09:00-11:00" if digit == 1 else "16:00-18:00"
    details = f"Fridge warm | Rose Park | {slot}"
    final = submit(details, resumed["stage"])
    assert final["action"] == ("confirmed" if digit == 1 else "rescheduled")


def test_browser_no_answer(browser):
    path = f"/calls/{tomorrow()}-C1/"
    r = browser.post(path+"turns?voice_language=hi",json=dict(event_id=str(uuid4()),text=""))
    assert r.json()["stage"] == "handoff" and "समीक्षा" in r.json()["reply"]
    assert browser.post(path+"start?voice_language=en").status_code == 409


EXACT_REPLY = ("My refrigerator is not cooling I live near Rose Park "
               "Please come between 9 and 11 in the morning.")


@pytest.mark.parametrize("phrase,valid", [
    (EXACT_REPLY, True),
    ("between nine and eleven in the morning", True),
    ("between 9:00 am and 11:00 am", True),
    ("between 9 and 11 in the evening", False),
    ("between 9 and 11 pm", False),
    ("between 9 and 11:30", False),
    ("between 9 and 11 or 2 to 4", False),
    ("between gates 9 and 11", False),
    ("9 and 11", False),
])
def test_between_windows(phrase,valid):
    assert matches_window(phrase,"09:00-11:00") is valid


@pytest.mark.parametrize("live", [False, pytest.param(True, marks=pytest.mark.skipif(
    os.getenv("RUN_LIVE_GROQ") != "1", reason="Opt in to Groq"))])
def test_detail_after_local_reminder(browser,monkeypatch,live):
    if not live:
        model=Mock()
        model.invoke.return_value=dict(intent="confirm",issue="refrigerator is not cooling",
            landmark="Rose Park",preferred_slot="09:00-11:00",urgent=False,unclear=False,language="en")
        monkeypatch.setattr(details,"chain",lambda:model)
    path=f"/calls/{tomorrow()}-C2/"
    first=browser.post(path+"start?voice_language=en").json()
    url=path+"turns?voice_language=en"
    body=dict(event_id=str(uuid4()),text="1",mode="live",expected_stage=first["stage"],
              demo_version=first["demo_version"])
    result=browser.post(url,json=body).json()
    assert result["stage"]=="confirm"
    # The audible reminder is browser-only. A retry of the original turn remains safe.
    assert browser.post(url,json=body).json()==result
    assert browser.get(f"/visits/{tomorrow()}-C2").json()["stage"]=="confirm"
    assert len(browser.get("/logs").json())==1
    body.update(event_id=str(uuid4()),text=EXACT_REPLY,expected_stage=result["stage"])
    answer=browser.post(url,json=body).json()
    assert answer["stage"]=="confirmed" and answer["details"]["preferred_slot"]=="09:00-11:00"
    assert "rose park" in answer["details"]["landmark"].lower()
    assert browser.get("/stats").json()["confirmed"]==1
    assert len(browser.get("/logs").json())==2


def test_stale_browser_cannot_submit_silence(browser):
    path=f"/calls/{tomorrow()}-C1/"
    first=browser.post(path+"start?voice_language=en").json()
    body=dict(event_id=str(uuid4()),text="1",expected_stage="calling",demo_version=first["demo_version"])
    assert browser.post(path+"turns",json=body).status_code==200
    body.update(event_id=str(uuid4()),text="")
    assert browser.post(path+"turns",json=body).status_code==409
    body.update(expected_stage="confirm",demo_version=str(uuid4()))
    assert browser.post(path+"turns",json=body).status_code==409
    assert len(browser.get("/logs").json())==1
    assert not browser.get("/handoffs").json()
