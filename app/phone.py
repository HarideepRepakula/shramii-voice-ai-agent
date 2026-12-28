"""Local-only call control and durable lifecycle shared with the media gateway."""
import os
import re
import time
from typing import Literal
from uuid import UUID, uuid5

import httpx
from fastapi import APIRouter, Depends, HTTPException
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict

from app import demo, speech
from app.agents.calling import MENU
from app.exotel import Exotel, Provider, active, blockers, sign
from app.storage.events import Calls

router = APIRouter(prefix="/phone", tags=["Consented test calls"])
TERMINAL = {"completed","failed","busy","no-answer","canceled","cancelled","rejected","expired"}
STAGES = ["dialing","submitted","ringing","in-progress","streaming","stream-ended"]
DISCLOSURE = "Hello, this is Shramii's AI assistant for a fictional repair visit. " + MENU


class Dial(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    visit_id: str
    confirmation: Literal["CALL VERIFIED TEST NUMBER"]
    language: Literal["en","hi"] = "en"


def records(data):
    return data[1]["transcripts"].database["shramii_live_calls"]


def twilio_ready():
    env = os.environ
    return all((env.get("PHONE_PROVIDER") == "twilio",
                env.get("PHONE_ENABLED") == "true",
                env.get("PHONE_VERIFIED_CONSENT") == "true",
                re.fullmatch(r"\+[1-9]\d{7,14}",env.get("PHONE_TEST_NUMBER","")),
                re.fullmatch(r"\+[1-9]\d{7,14}",env.get("TWILIO_PHONE_NUMBER","")),
                re.fullmatch(r"C(?:[1-9]|10)",env.get("TWILIO_DEMO_CUSTOMER_ID","")),
                len(env.get("PHONE_SIGNING_SECRET","")) >= 40,
                env.get("TWILIO_ACCOUNT_SID"),env.get("TWILIO_AUTH_TOKEN"),
                env.get("PHONE_PUBLIC_URL"),env.get("GROQ_API_KEY"),env.get("GROQ_MODEL")))


def public(record):
    return {k:record.get(k) for k in ("visit_id","status","created","error","language","events")} | {
        "id":record["_id"],"technical_handoff":record.get("technical_handoff",False),
        "provider":record.get("provider","exotel"),
        "dialog_closed":record.get("dialog_closed",False),
        "turns":[{k:t[k] for k in ("kind","event","reply")} for t in record.get("turns",[])]}


def advance(collection, key, status, error=None):
    if status == "answered":
        status = "in-progress"
    if status not in TERMINAL and status not in STAGES:
        return False
    allowed = STAGES if status in TERMINAL else STAGES[:STAGES.index(status)]
    fields = {"status":status}
    if error:
        fields["error"] = error
    return bool(collection.update_one({"_id":key, "status":{"$in":allowed}}, {"$set":fields}).modified_count)


def run_turn(data, call, seq, text, *, service=None):
    db, mongo, version = data
    if str(version) != call["version"]:
        raise ValueError("Demo changed")
    event = str(uuid5(UUID(call["_id"]), str(seq)))
    with tracing_context(enabled=False):
        result = (service or Calls(db, mongo)).turn(call["visit_id"], event, text)
    if result["action"] in ("blocked","db_error"):
        raise ValueError("Turn stopped")
    update = {"$addToSet":{"events":event}}
    if result.get("opt_out"):
        update["$set"] = {"suppressed":True}
    records(data).update_one({"_id":call["_id"]},update)
    return result


def reconcile(data, call, provider: Provider):
    if call["status"] in TERMINAL or not call.get("sid"):
        return
    status = provider.status(call["sid"])
    if status == "no-answer":
        # The same deterministic event is safe to replay if a database write failed.
        if call["status"] in ("dialing","submitted","ringing"):
            run_turn(data,call,"no-answer","")
        else:
            return
    advance(records(data), call["_id"], status)


@router.get("/calls")
def history(data=Depends(demo.dataset)):
    coll = records(data)
    coll.update_many({"provider":{"$ne":"twilio"},"status":{"$in":STAGES}, "created":{"$lt":time.time()-360}},
                     {"$set":{"status":"expired","error":"No final provider confirmation"}})
    calls = coll.find({"version":str(data[2])}).sort("created",-1).limit(50)
    return {"provider":"exotel" if active() else "twilio","twilio_ready":twilio_ready(),
            "blockers":blockers(), "calls":[public(c) for c in calls]}


@router.post("/calls/{key}/refresh")
def refresh(key: UUID, data=Depends(demo.dataset)):
    coll = records(data)
    call = coll.find_one({"_id":str(key),"version":str(data[2])})
    if not call:
        raise HTTPException(404,"Unknown call")
    is_twilio = call.get("provider") == "twilio"
    if is_twilio == active():
        raise HTTPException(403,"Provider inactive")
    try:
        if is_twilio:
            from app.twilio_voice import refresh_status
            refresh_status(data,call)
        else:
            reconcile(data,call,Exotel())
    except Exception:
        raise HTTPException(503,"Provider status unavailable") from None
    return public(coll.find_one({"_id":str(key)}))


@router.post("/calls")
def initiate(body: Dial, data=Depends(demo.dataset)):
    if blockers():
        raise HTTPException(403, "Live calling is locked")
    db, _, version = data
    coll = records(data)
    key = str(body.request_id)
    destination = sign("recipient",os.environ["PHONE_TEST_NUMBER"])
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(730405)")
        previous = coll.find_one({"_id":key})
        if previous:
            if (previous["visit_id"], previous["version"], previous["language"]) != (
                    body.visit_id,str(version),body.language):
                raise HTTPException(409,"Request ID already used")
            return public(previous)
        visit = db.execute("""SELECT v.stage,c.do_not_call FROM visits v JOIN customers c
            ON c.id=v.customer_id WHERE v.id=%s AND v.service_date=%s FOR UPDATE OF v,c""",
            (body.visit_id, demo.tomorrow())).fetchone()
        if not visit or visit != ("calling", False):
            raise HTTPException(409,"Visit unavailable for contact")
        if coll.find_one({"destination":destination,"$or":[{"suppressed":True},
                {"status":{"$in":STAGES},"created":{"$gt":time.time()-360}}]}):
            raise HTTPException(409,"Contact suppressed or another call is pending")
        try:
            greeting = greeting_text(body.language)
            speech.azure_audio(speech.SpeechInput(text=greeting, language=body.language),16000)
            provider = Exotel()
        except Exception:
            raise HTTPException(503,"Preflight failed. No call attempted.") from None
        call = dict(_id=key, visit_id=body.visit_id, version=str(version), language=body.language,
                    destination=destination, status="dialing", created=time.time(), events=[])
        coll.insert_one(call)
        try:
            sid = provider.dial(key)
        except httpx.HTTPStatusError as exc:
            if 400 <= exc.response.status_code < 500:
                advance(coll,key,"rejected",f"Exotel HTTP {exc.response.status_code}")
            else:
                coll.update_one({"_id":key},{"$set":{"error":"Unknown dial outcome. Check Exotel before retry."}})
        except Exception:
            coll.update_one({"_id":key},{"$set":{"error":"Unknown dial outcome. Check Exotel before retry."}})
        else:
            coll.update_one({"_id":key},{"$set":{"sid":sid,"status":"submitted"}})
    return public(coll.find_one({"_id":key}))


def greeting_text(lang):
    if lang == "hi":
        return ("नमस्ते। मैं श्रमी का ए आई सहायक हूँ। यह एक काल्पनिक मरम्मत का परीक्षण है। "
                "कल की विज़िट की पुष्टि के लिए एक, रद्द करने के लिए दो या समय बदलने के लिए तीन दबाएँ।")
    return DISCLOSURE
