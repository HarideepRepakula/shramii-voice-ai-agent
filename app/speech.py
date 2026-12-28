"""Speech I/O only. Booking changes still go through the existing turn endpoint."""
import os
import re
from typing import Literal
from xml.sax.saxutils import escape

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from groq import Groq, APIError, APIStatusError
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/speech", tags=["Speech"])
MODEL = "whisper-large-v3-turbo"
LIMIT = 10 * 1024 * 1024
Language = Literal["auto", "en", "hi", "mixed"]
VOICES = {"hi": ("hi-IN", "hi-IN-SwaraNeural"), "en": ("en-IN", "en-IN-NeerjaNeural")}
MIME = {"wav":"audio/wav", "mp3":"audio/mpeg", "webm":"audio/webm", "m4a":"audio/mp4",
        "ogg":"audio/ogg", "flac":"audio/flac"}
DIGITS = {"one":"1", "एक":"1", "१":"1", "two":"2", "दो":"2", "२":"2",
          "three":"3", "तीन":"3", "३":"3"}
HINTS = {
    "hi": "घर के उपकरण की मरम्मत। फ्रिज, वॉशिंग मशीन, एसी, माइक्रोवेव। नज़दीकी पहचान, मंदिर, स्कूल, पार्क। सुबह, दोपहर, शाम, बजे से, बजे तक।",
    "en": "Home appliance repair. Refrigerator, washing machine, AC, microwave. Nearby landmark, temple, school, park. Appointment hours, morning, afternoon, evening.",
    "mixed": "Hindi and English. घरेलू उपकरण, fridge cooling, AC, washing machine, landmark, मंदिर, पार्क, सुबह, दोपहर, शाम, बजे से, बजे तक।",
}


class Transcript(BaseModel):
    text: str
    suggested_input: str


class SpeechInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000, pattern=r"^[^\x00-\x08\x0b\x0c\x0e-\x1f]*$")
    language: Literal["hi", "en"]


def azure_ready():
    return bool(os.getenv("AZURE_SPEECH_KEY") and
                re.fullmatch("[a-z0-9]+", os.getenv("AZURE_SPEECH_REGION", "")))


@router.get("/config")
def config() -> dict[str, bool]:
    return {"groq": bool(os.getenv("GROQ_API_KEY")), "azure": azure_ready(),
            "prefer_browser": os.getenv("TTS_PROVIDER", "azure").lower() == "browser"
                              or os.getenv("AZURE_SPEECH_REGION") in ("southindia","spaincentral")}


def audio_format(data):
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE" and len(data) > 44:
        return "wav"
    if data[4:8] == b"ftyp":
        return "m4a"
    if data.startswith(b"ID3") or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "mp3"
    for signature, fmt in [(b"OggS","ogg"), (b"fLaC","flac"), (b"\x1aE\xdf\xa3","webm")]:
        if data.startswith(signature):
            return fmt
    raise HTTPException(415, "Use WAV, MP3, M4A, WebM, OGG or FLAC audio.")


def transcribe(data, language):
    fmt = audio_format(data)
    if not os.getenv("GROQ_API_KEY"):
        raise HTTPException(503, "Groq speech is not configured.")
    options = {"language": language} if language in ("hi","en") else {}
    if language in HINTS:
        options["prompt"] = HINTS[language]
    try:
        with Groq(timeout=25, max_retries=0) as client:
            result = client.audio.transcriptions.create(
                model=MODEL, file=(f"clip.{fmt}", data, MIME[fmt]), temperature=0,
                response_format="json", **options)
    except APIStatusError as exc:
        if exc.status_code in (400, 413, 415, 422):
            raise HTTPException(422, "Unable to decode audio. Try a shorter recording.") from None
        raise HTTPException(503, "Groq transcription unavailable. Retry or type a reply.") from None
    except APIError:
        raise HTTPException(503, "Groq transcription unavailable. Retry or type a reply.") from None
    text = result.text.strip()
    if not text or len(text) > 1000 or text in HINTS.values():
        raise HTTPException(422, "Record a short, clear customer reply and try again.")
    word = text.casefold().strip(" .!?,।")
    suggestion = DIGITS.get(word, word if word in ("1","2","3") else text)
    return Transcript(text=text, suggested_input=suggestion)


@router.post("/transcribe", openapi_extra={"requestBody": {"required": True, "content": {
    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
async def upload(request: Request, language: Language = "auto") -> Transcript:
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > LIMIT:
            raise HTTPException(413, "Audio must be 10 MiB or smaller.")
        data.extend(chunk)
    if not data:
        raise HTTPException(422, "Audio is empty.")
    return await run_in_threadpool(transcribe, bytes(data), language)


@router.post("/synthesize", response_class=Response,
             responses={200: {"content": {"audio/mpeg": {}}}})
def synthesize(body: SpeechInput):
    audio = azure_audio(body)
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control":"no-store"})


def azure_audio(body: SpeechInput, rate: int | None = None):
    if not azure_ready():
        raise HTTPException(503, "Azure Speech is not configured. Use browser playback.")
    locale, voice = VOICES[body.language]
    region = os.environ["AZURE_SPEECH_REGION"]
    ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{locale}">'
            f'<voice name="{voice}">{escape(body.text)}</voice></speak>')
    headers = {"Ocp-Apim-Subscription-Key": os.environ["AZURE_SPEECH_KEY"],
               "Content-Type": "application/ssml+xml", "User-Agent": "Shramii",
               "X-Microsoft-OutputFormat": (f"raw-{rate//1000}khz-16bit-mono-pcm" if rate
                                             else "audio-24khz-48kbitrate-mono-mp3")}
    try:
        r = httpx.post(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                       content=ssml.encode(), headers=headers, timeout=18)
        r.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Azure synthesis unavailable. Use browser playback.") from None
    if not r.content or not r.headers.get("content-type","").startswith("audio/"):
        raise HTTPException(502, "Invalid audio response. Use browser playback.")
    return r.content
