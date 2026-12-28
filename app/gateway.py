"""Expose ONLY this app over HTTPS/WSS. No docs, dial, dashboard or database routes."""
import asyncio
import base64
import hmac
import io
import os
import time
import wave
from contextlib import contextmanager
from uuid import UUID

import numpy as np
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app import demo, phone, speech
from app.exotel import Exotel, active, sign, ws_auth
from app.twilio_test import router as twilio_router
from app.twilio_voice import router as conversation_router
from app.twilio_audit import TwilioAudit
from app.replies import hindi_reply

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TwilioAudit)
app.include_router(twilio_router)
app.include_router(conversation_router)
dataset = contextmanager(demo.dataset)


def authentic(key, provided, media=False):
    if (not active() or os.getenv("PHONE_ENABLED") != "true"
            or os.getenv("PHONE_VERIFIED_CONSENT") != "true"
            or os.getenv("PHONE_AGENTSTREAM_CONFIRMED") != "true"):
        return False
    try:
        expected = ws_auth(key) if media else sign("status",key)
        return hmac.compare_digest(expected,provided)
    except (ValueError,TypeError):
        return False


def lookup(data, key, sid):
    return phone.records(data).find_one({"_id":key, "version":str(data[2]),
        "sid":sid, "created":{"$gt":time.time()-600}})


def callback(key, sid):
    with dataset() as data:
        call = lookup(data,key,sid)
        if not call:
            raise HTTPException(403,"Invalid call")
        # The callback is only a notification. Confirm state using authenticated call details.
        phone.reconcile(data,call,Exotel())


@app.post("/status/{call_id}")
async def status(call_id: UUID, request: Request):
    key = str(call_id)
    if not authentic(key,request.query_params.get("token","")):
        raise HTTPException(403,"Unauthorized")
    try:
        size = int(request.headers.get("content-length","0"))
        if not 0 < size <= 32768:
            raise HTTPException(413,"Invalid callback size")
        if request.headers.get("content-type","").startswith("application/json"):
            form = await request.json()
        else:
            form = await request.form(max_files=0,max_fields=80,max_part_size=8192)
        sid = form["CallSid"]
        if not isinstance(sid,str) or not sid:
            raise ValueError
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400,"Invalid callback") from None
    try:
        await run_in_threadpool(callback,key,sid)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503,"Status check unavailable") from None
    return {"received":True}


def wav(pcm, rate):
    out = io.BytesIO()
    with wave.open(out,"wb") as f:
        f.setparams((1,2,rate,0,"NONE",""))
        f.writeframes(pcm)
    return out.getvalue()


class Utterance:
    """Bound each turn to 15 seconds and flush after 700 ms of silence."""
    def __init__(self,rate):
        self.rate = rate
        self.frames = bytearray()
        self.silent = self.voiced = 0

    def feed(self,payload):
        frame = base64.b64decode(payload,validate=True)
        if len(frame) != self.rate//25:
            raise ValueError("Expected one 20 ms frame")
        samples = np.frombuffer(frame,dtype="<i2").astype(float)
        if np.mean(samples**2) > 350**2:
            self.silent = 0
            self.voiced += 1
        elif self.frames:
            self.silent += 1
        else:
            return
        self.frames.extend(frame)
        if self.silent >= 35 or len(self.frames) >= self.rate*30:
            result = wav(bytes(self.frames),self.rate) if self.voiced >= 8 else None
            self.__init__(self.rate)
            return result


async def speak(ws, stream, rate, text, lang, mark):
    if not text:
        return
    body = speech.SpeechInput(text=text, language=lang)
    pcm = await run_in_threadpool(speech.azure_audio,body,rate)
    width = rate//5
    for offset in range(0,len(pcm),width):
        payload = base64.b64encode(pcm[offset:offset+width]).decode()
        await ws.send_json({"event":"media","stream_sid":stream,"media":{"payload":payload}})
        await asyncio.sleep(0.08)
    await ws.send_json({"event":"mark","stream_sid":stream,"mark":{"name":mark}})


def claim(key,sid):
    with dataset() as data:
        call = lookup(data,key,sid)
        if not call or time.time()-call["created"]>180:
            return
        visit = data[0].execute("""SELECT stage,do_not_call FROM visits v JOIN customers c
            ON c.id=v.customer_id WHERE v.id=%s""",(call["visit_id"],)).fetchone()
        if visit == ("calling",False) and phone.advance(phone.records(data),key,"streaming"):
            return call


def process(call,seq,text):
    with dataset() as data:
        if not phone.records(data).find_one({"_id":call["_id"],"status":"streaming"}):
            raise ValueError("Inactive call")
        return phone.run_turn(data,call,seq,text)


def escalate(call):
    """Route technical failures for review without inventing customer speech."""
    with dataset() as data:
        if str(data[2]) != call["version"]:
            return
        changed = data[0].execute("""UPDATE visits SET stage='handoff', review_required=true,
            reason='Voice service interrupted. Human follow-up required.'
            WHERE id=%s AND status='reserved' AND stage <> 'handoff'""",(call["visit_id"],))
        if changed.rowcount:
            phone.records(data).update_one({"_id":call["_id"]},{"$set":{"technical_handoff":True}})


async def conversation(ws, call, stream, rate):
    lang = call["language"]
    segment = Utterance(rate)
    waiting = "greeting"
    closing = False
    last = -1
    await speak(ws,stream,rate,phone.greeting_text(lang),lang,waiting)
    deadline = time.monotonic()+25
    while True:
        remaining = deadline-time.monotonic()
        try:
            msg = await asyncio.wait_for(ws.receive_json(),max(0,remaining))
        except TimeoutError:
            if waiting:
                raise
            await run_in_threadpool(process,call,"silence","")
            return
        if msg.get("stream_sid") != stream:
            raise ValueError("Wrong stream")
        kind = msg["event"]
        if kind == "stop":
            return
        if kind == "mark":
            if msg["mark"]["name"] != waiting:
                continue
            if closing:
                return
            waiting = None
            deadline = time.monotonic()+25
            continue
        seq = int(msg["sequence_number"])
        if seq <= last:
            continue
        last = seq
        if closing:
            continue
        if kind == "dtmf":
            text = msg["dtmf"]["digit"]
            if text not in list("0123456789*#"):
                raise ValueError("Unsupported DTMF")
            if waiting:
                await ws.send_json({"event":"clear","stream_sid":stream})
        elif kind == "media" and not waiting:
            audio = segment.feed(msg["media"]["payload"])
            if not audio:
                continue
            transcript = await run_in_threadpool(speech.transcribe,audio,"mixed")
            text = transcript.suggested_input
        else:
            continue
        segment = Utterance(rate)
        state = await run_in_threadpool(process,call,seq,text)
        closing = state["stage"] in ("cancelled","handoff","confirmed")
        reply = state["reply"]
        if not reply:
            return
        hi = hindi_reply(reply) if lang == "hi" else None
        waiting = f"reply-{seq}"
        await speak(ws,stream,rate,hi or reply,"hi" if hi else "en",waiting)
        deadline = time.monotonic()+25


def finish(key,error):
    with dataset() as data:
        phone.advance(phone.records(data),key,"stream-ended",error)


@app.websocket("/media/{call_id}")
async def media(ws: WebSocket,call_id: UUID):
    key = str(call_id)
    if not authentic(key,ws.headers.get("authorization",""),True):
        await ws.close(code=1008)
        return
    await ws.accept()
    call = None
    error = None
    try:
        async with asyncio.timeout(5):
            msg = await ws.receive_json()
            if msg["event"] == "connected":
                msg = await ws.receive_json()
            if msg["event"] != "start":
                raise ValueError
            start = msg["start"]
            if start.get("account_sid") != os.environ["EXOTEL_ACCOUNT_SID"]:
                raise ValueError
            rate = int(start["media_format"]["sample_rate"])
            stream = msg["stream_sid"]
            if (rate not in (8000,16000,24000) or not stream or start["stream_sid"] != stream
                    or not isinstance(start["call_sid"],str) or not start["call_sid"]):
                raise ValueError
            call = await run_in_threadpool(claim,key,start["call_sid"])
            if not call:
                raise ValueError
        async with asyncio.timeout(170):
            await conversation(ws,call,stream,rate)
    except WebSocketDisconnect:
        pass
    except TimeoutError:
        error = "Stream timed out"
    except Exception:
        error = "Stream, speech provider or workflow failed"
    finally:
        if call:
            await run_in_threadpool(finish,key,error)
            if error:
                await run_in_threadpool(escalate,call)
        try:
            await ws.close(code=1000 if not error else 1011)
        except (RuntimeError,WebSocketDisconnect):
            pass
