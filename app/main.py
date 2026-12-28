"""Local HTTP interface for the Shramii text simulation."""
import os
from collections import Counter
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from langsmith import tracing_context
from pymongo.errors import PyMongoError

from app import api_models as m, demo, queries, rag
from app.agents.calling import MENU, ASK
from app.agents.details import groq
from app.simulate import offline
from app.storage.events import Calls, StaleStage
from app.speech import router as speech_router
from app.phone import router as phone_router
from app import browser_voice
from db.seed import tomorrow

app = FastAPI(title="Shramii — Voice AI Agent", description="Text simulation with fictional customers")
app.include_router(speech_router)
app.include_router(phone_router)
browser_voice.install(app)


class SmallRequests:
    """Bound control messages before FastAPI parses them, including chunked bodies."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http" or scope["method"] != "POST"
                or scope["path"] == "/speech/transcribe"):
            return await self.app(scope, receive, send)
        body = bytearray()
        async for chunk in Request(scope, receive).stream():
            if len(body) + len(chunk) > 32768:
                return await JSONResponse({"detail": "Request too large"}, 413)(scope, receive, send)
            body.extend(chunk)

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            payload, body = bytes(body), None
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(SmallRequests)


@app.middleware("http")
async def local_only(request, call_next):
    # A tunnel or reverse proxy must never front this control plane.
    if (not request.client or request.client.host not in ("127.0.0.1", "::1", "testclient")
            or request.url.hostname not in ("127.0.0.1", "localhost", "::1", "testserver")
            or any(h == "forwarded" or h.startswith("x-forwarded-") for h in request.headers)
            or request.headers.get("sec-fetch-site") == "cross-site"
            or (request.method == "POST" and (
                request.headers.get("sec-fetch-site") == "same-site"
                or request.headers.getlist("origin") not in ([], [str(request.base_url).rstrip("/")])))):
        return JSONResponse({"detail":"Local access only"},403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response
Data = Annotated[tuple, Depends(demo.dataset)]


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid input. Check the request schema in /docs."}, 422)


@app.exception_handler(psycopg.Error)
@app.exception_handler(PyMongoError)
async def unavailable(request, exc):
    return JSONResponse({"detail": "Mock data store unavailable. Retry shortly."}, 503)


@app.get("/health")
def health() -> m.Health:
    pg = mongo = False
    try:
        with demo.connect() as db:
            pg = db.execute("SELECT 1").fetchone() == (1,)
    except (psycopg.Error, KeyError, ValueError, HTTPException):
        pass
    try:
        with demo.mongo_client() as client:
            mongo = bool(client.admin.command("ping")["ok"])
    except (PyMongoError, KeyError, ValueError, HTTPException):
        pass
    return m.Health(postgres=pg, mongodb=mongo,
                    groq_configured=bool(os.getenv("GROQ_API_KEY") and os.getenv("GROQ_MODEL")),
                    tracing_enabled=bool(os.getenv("LANGSMITH_API_KEY") and
                                         os.getenv("LANGSMITH_TRACING", "").lower() == "true"))


@app.get("/stats")
def stats(data: Data) -> m.Stats:
    db = data[0]
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        visits, slots, queue = queries.visits(db), queries.windows(db), queries.waiting(db)
    counts = Counter(v["status"] for v in visits)
    return m.Stats(service_date=tomorrow(), total=len(visits), confirmed=counts["confirmed"],
                   cancelled=counts["cancelled"], reserved=counts["reserved"],
                   rescheduled=sum(v["rescheduled"] for v in visits),
                   technicians=len({s["technician_id"] for s in slots}),
                   waiting=sum(w["status"] == "waiting" for w in queue),
                   available=sum(s["status"] == "available" for s in slots),
                   handoffs=sum(v["review_required"] for v in visits))


@app.get("/customers")
def customers(data: Data) -> list[m.Customer]:
    return queries.rows(data[0], "SELECT * FROM customers ORDER BY length(id),id")


@app.get("/customers/{customer_id}")
def customer(customer_id: str, data: Data) -> m.Customer:
    found = queries.rows(data[0], "SELECT * FROM customers WHERE id=%s", (customer_id,))
    if not found:
        raise HTTPException(404, "Unknown customer")
    return found[0]


@app.get("/visits")
def visits(data: Data) -> list[m.Visit]:
    return queries.visits(data[0])


@app.get("/visits/{visit_id}")
def appointment(visit_id: str, data: Data) -> m.Visit:
    for visit in visits(data):
        if visit["id"] == visit_id:
            return visit
    raise HTTPException(404, "Unknown appointment")


@app.post("/calls/{visit_id}/start")
def start(visit_id: str, data: Data, voice_language: browser_voice.Language = None) -> m.Start:
    v = appointment(visit_id, data)
    if v["do_not_call"] or v["stage"] in ("handoff", "cancelled"):
        raise HTTPException(409, "Automatic contact stopped for this visit")
    reply = {"calling": MENU, "confirm": ASK, "reschedule": ASK,
             "unavailable": "Press 2 to cancel or 3 to reschedule."}.get(v["stage"], "Visit confirmed.")
    if voice_language:
        reply = browser_voice.greeting(v["stage"], reply, voice_language)
    return m.Start(visit_id=visit_id, stage=v["stage"], reply=reply,
                   demo_version=data[2] if voice_language else None)


@app.post("/calls/{visit_id}/turns")
def respond(visit_id: str, body: m.ResponseInput, data: Data,
            voice_language: browser_voice.Language = None) -> m.Result:
    db, mongo, _ = data
    if body.demo_version is not None and body.demo_version != data[2]:
        raise HTTPException(409, "Demo changed. Reload the appointment.")
    appointment(visit_id, data)
    local = body.mode == "offline"
    service = Calls(db, mongo, offline if local else groq, offline=local)
    try:
        with tracing_context(enabled=False if local else None):
            state = service.turn(visit_id, str(body.event_id), body.text,
                                 expected_stage=body.expected_stage)
    except StaleStage:
        raise HTTPException(409, "Conversation changed. Reload the appointment.") from None
    except ValueError:
        raise HTTPException(409, "Event ID already used for a different request") from None
    if state["action"] == "db_error":
        raise HTTPException(503, state["reply"])
    if state["action"] == "blocked":
        raise HTTPException(409, "Automatic contact stopped for this visit")
    if voice_language:
        return {**state, "reply": browser_voice.reply(state, voice_language), "demo_version":data[2]}
    return state


@app.get("/schedule")
def schedule(data: Data, available_only: bool = False) -> list[m.Window]:
    return [s for s in queries.windows(data[0]) if not available_only or s["status"] == "available"]


@app.get("/waiting-list")
def waiting(data: Data) -> list[m.Waiting]:
    return queries.waiting(data[0])


@app.get("/handoffs")
def handoffs(data: Data) -> list[m.Visit]:
    return [v for v in visits(data) if v["review_required"]]


@app.get("/logs")
def logs(data: Data, visit_id: str | None = None) -> list[m.Log]:
    if visit_id:
        appointment(visit_id, data)
    return queries.logs(data[0], data[1], visit_id)


@app.get("/rag")
def evidence(q: str = Query(min_length=1, max_length=1000)) -> list[m.Evidence]:
    with tracing_context(enabled=False):
        return rag.retrieve(q)


@app.post("/demo/reset")
def reset(body: m.Reset) -> dict[str, UUID]:
    with demo.stores() as (db, mongo):
        return {"version": demo.activate(db, mongo, reset=True)}
