"""Dashboard-originated Twilio trial calls. No outbound API or media stream."""
import os
import re
import time
from contextlib import contextmanager
from functools import partial
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app import demo, phone
from app.agents.details import groq
from app.exotel import sign
from app.storage.events import Calls
from app.twilio_prompts import INTRO, MAX_TURNS, REVIEW, render, spoken
from app.twilio_test import validate_twilio

router = APIRouter(prefix="/twilio/voice")
dataset = contextmanager(demo.dataset)
Language = Literal["en","hi"]
SID = re.compile(r"CA[0-9a-fA-F]{32}")
STATUSES = {"queued","initiated","ringing","in-progress","completed","failed","busy","no-answer","canceled"}


def xml(content):
    return Response(content, media_type="application/xml",
                    headers={"Cache-Control":"no-store","X-Robots-Tag":"noindex"})


@router.api_route("/{lang}/start.xml", methods=["GET","HEAD","POST"])
async def menu(lang: Language):
    # The console may fetch this constant document without signing its URL probe.
    # No parameters are consumed and no booking is opened until a signed Gather.
    if os.getenv("PHONE_PROVIDER") != "twilio" or not re.fullmatch(
            r"https://[a-zA-Z0-9.-]+", os.getenv("PHONE_PUBLIC_URL", "")):
        raise HTTPException(404)
    return xml(render(lang, INTRO[lang], 1))


async def identity(request):
    fields = await validate_twilio(request)
    if not phone.twilio_ready():
        request.state.twilio_auth = "signed_locked"
        raise HTTPException(403, "Interactive testing is locked")
    request.state.twilio_auth = "signed_identity_mismatch"
    for key in ("To","From","CallSid"):
        if len(fields.getlist(key)) != 1:
            raise HTTPException(403)
    if (fields["To"] != os.environ["PHONE_TEST_NUMBER"] or
            fields["From"] != os.environ["TWILIO_PHONE_NUMBER"] or
            not SID.fullmatch(fields["CallSid"])):
        raise HTTPException(403, "Unapproved test call")
    request.state.twilio_auth = "accepted"
    return fields


def key_for(sid):
    return str(uuid5(NAMESPACE_URL, "shramii/twilio/" + sid))


def handoff(data, call, reason):
    db = data[0]
    with db.transaction():
        changed = db.execute("""UPDATE visits SET stage='handoff',review_required=true,reason=%s
            WHERE id=%s AND status='reserved' AND stage<>'handoff'""",
            (reason,call["visit_id"])).rowcount
    if changed:
        phone.records(data).update_one({"_id":call["_id"]},{"$set":{"technical_handoff":True}})


def open_call(data, sid, lang, destination):
    db, _, version = data
    coll = phone.records(data)
    customer = os.environ["TWILIO_DEMO_CUSTOMER_ID"]
    row = db.execute("""SELECT v.id,v.stage,c.do_not_call FROM visits v
        JOIN customers c ON c.id=v.customer_id WHERE c.id=%s AND v.service_date=%s
        AND v.status='reserved' AND NOT v.review_required""",
        (customer,demo.tomorrow())).fetchone()
    if not row or row[1] != "calling" or row[2]:
        raise HTTPException(409, "Booking unavailable")
    if coll.find_one({"destination":destination, "$or":[{"suppressed":True},
            {"provider":"twilio","created":{"$gt":time.time()-600},
             "status":"in-progress","dialog_closed":False}]}):
        raise HTTPException(409, "Contact unavailable")
    call = dict(_id=key_for(sid),provider="twilio",sid=sid,visit_id=row[0],
                version=str(version),destination=destination,language=lang,created=time.time(),
                status="in-progress",events=[],turns=[],dialog_closed=False)
    # handle() holds the shared PostgreSQL lock across this check and insert.
    if grant := os.getenv("TWILIO_TEST_GRANT"):
        call["test_grant"] = sign("twilio-grant", grant)
        if coll.find_one({"test_grant":call["test_grant"]}):
            raise HTTPException(409, "Test authorization already used")
    coll.insert_one(call)
    return call


def process(data, sid, lang, turn, text, kind):
    db, mongo, version = data
    coll = phone.records(data)
    destination = sign("recipient",os.environ["PHONE_TEST_NUMBER"])
    key = key_for(sid)
    call = coll.find_one({"_id":key})
    if not call:
        if turn != 1:
            raise HTTPException(409, "Missing first turn")
        call = open_call(data,sid,lang,destination)
    grant = os.getenv("TWILIO_TEST_GRANT")
    if grant and call.get("test_grant") != sign("twilio-grant", grant):
        raise HTTPException(409, "Session outside test authorization")
    if (call["version"] != str(version) or call["language"] != lang or
            call["destination"] != destination or time.time()-call["created"] >= 600):
        raise HTTPException(409, "Session expired")
    fingerprint = sign("twilio-turn", f"{key}:{turn}:{kind}:{text}")
    if turn <= len(call["turns"]):
        prior = call["turns"][turn-1]
        if prior["fingerprint"] != fingerprint:
            raise HTTPException(409, "Conflicting callback")
        return prior["xml"]
    if call["dialog_closed"] or call["status"] in phone.TERMINAL or turn != len(call["turns"])+1:
        raise HTTPException(409, "Unexpected turn")
    if coll.find_one({"destination":destination,"suppressed":True}):
        raise HTTPException(403)
    try:
        # Keep Groq extraction, use local verified RAG quotes to save the second model call.
        service = Calls(db,mongo,partial(groq,timeout=2.2),offline=True)
        state = phone.run_turn(data,call,turn,text,service=service)
        closed = state["stage"] in ("handoff","confirmed","cancelled")
        reply = spoken(state,lang)
        if turn == MAX_TURNS and not closed:
            handoff(data,call,"Twilio trial turn limit reached")
            closed, reply = True, REVIEW[lang]
        document = render(lang,reply,None if closed else turn+1)
        entry = dict(fingerprint=fingerprint,xml=document,reply=reply,kind=kind,event=state["event_id"])
        coll.update_one({"_id":key},{"$push":{"turns":entry},"$set":{"dialog_closed":closed}})
        return document
    except Exception:
        handoff(data,call,"Twilio turn failed. Review booking before retrying.")
        coll.update_one({"_id":key},{"$set":{"dialog_closed":True,"error":"Voice workflow interrupted"}})
        return render(lang, REVIEW[lang])


def handle(sid, lang, turn, text, kind):
    with dataset() as data:
        # Session lock spans SQL commits and Mongo publication. No waiting on a duplicate.
        db = data[0]
        if not db.execute("SELECT pg_try_advisory_lock(730406)").fetchone()[0]:
            raise HTTPException(409,"Turn in progress")
        try:
            return process(data,sid,lang,turn,text,kind)
        finally:
            db.execute("SELECT pg_advisory_unlock(730406)")


@router.post("/{lang}/turn/{turn}")
async def gather(lang: Language, turn: int, request: Request):
    fields = await identity(request)
    if not 1 <= turn <= MAX_TURNS:
        raise HTTPException(400)
    digits = fields.get("Digits","").strip()
    speech = fields.get("SpeechResult","").strip()
    if (len(fields.getlist("Digits")) > 1 or len(fields.getlist("SpeechResult")) > 1 or
            (digits and speech) or (digits and not re.fullmatch(r"[0-9*#]",digits)) or
            len(speech)>1000 or re.search(r"[\x00-\x1f]",speech)):
        raise HTTPException(400,"Invalid input")
    kind = "dtmf" if digits else "speech" if speech else "silence"
    try:
        return xml(await run_in_threadpool(handle,fields["CallSid"],lang,turn,digits or speech,kind))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503,"Voice workflow unavailable") from None


def update_status(data, sid, status):
    coll = phone.records(data)
    call = coll.find_one({"_id":key_for(sid),"version":str(data[2]),"provider":"twilio"})
    if not call:
        return  # A dashboard call may end before it ever submits a Gather.
    if status in phone.TERMINAL and phone.advance(coll,call["_id"],status):
        if not call["dialog_closed"]:
            handoff(data,call,"Twilio call ended before a decision")
        coll.update_one({"_id":call["_id"]},{"$set":{"dialog_closed":True}})


def save_status(sid,status):
    with dataset() as data:
        update_status(data,sid,status)


@router.post("/status")
async def callback(request: Request):
    fields = await identity(request)
    if fields.get("CallStatus") not in STATUSES:
        raise HTTPException(400)
    await run_in_threadpool(save_status,fields["CallSid"],fields["CallStatus"])
    return Response(status_code=204)


def refresh_status(data, call):
    """Only GET an already bound call. No dial or modify operation."""
    account = os.environ["TWILIO_ACCOUNT_SID"]
    sid = call["sid"]
    if not SID.fullmatch(sid) or not re.fullmatch("AC[0-9a-fA-F]{32}",account):
        raise ValueError
    r = httpx.get(f"https://api.twilio.com/2010-04-01/Accounts/{account}/Calls/{sid}.json",
                  auth=(account,os.environ["TWILIO_AUTH_TOKEN"]),timeout=4)
    r.raise_for_status()
    value = r.json()
    if value["sid"] != sid or value["account_sid"] != account or value["status"] not in STATUSES:
        raise ValueError
    update_status(data,sid,value["status"])
