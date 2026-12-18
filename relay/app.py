"""FastAPI entry point. Browser text and audio converge on one answer pipeline."""
import asyncio
import base64
from contextlib import asynccontextmanager
import os
from pathlib import Path
import secrets
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, Field

from relay.agent import answer_request, make_agent
from relay.retrieval import PolicyIndex
from relay.security import DEMO_EMPLOYEES, normalize, redact
from relay.tools import ToolFailure, call_tool
from relay.voice import MAX_BYTES, synthesize, transcribe

STATIC = Path(__file__).parent / "static"
SIGNING_KEY = os.getenv("RELAY_SESSION_SECRET") or secrets.token_hex(32)
sessions = URLSafeTimedSerializer(SIGNING_KEY, salt="relay-demo-session")
drafts = URLSafeTimedSerializer(SIGNING_KEY, salt="relay-ticket-draft")
COOKIE = "relay_session"
MAX_QUESTION = 1200


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION)


class Employee(BaseModel):
    employee: Literal["E102", "E103"]


class Confirmation(BaseModel):
    token: str = Field(min_length=1, max_length=2300)


@asynccontextmanager
async def lifespan(app: FastAPI):
    index = PolicyIndex()
    app.state.agent = make_agent(index)
    try:
        yield
    finally:
        index.db.close()


app = FastAPI(title="Relay Desk", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def same_origin(request: Request, call_next):
    # Browser writes are same-origin only. CLI clients without Origin remain supported.
    from urllib.parse import urlsplit

    origin = request.headers.get("origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return Response(status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; media-src 'self' blob: data:; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


def current_session(request: Request, response: Response | None = None) -> dict:
    try:
        session = sessions.loads(request.cookies.get(COOKIE, ""), max_age=8 * 3600)
        if session["employee"] in DEMO_EMPLOYEES:
            return session
    except (BadSignature, KeyError, TypeError):
        pass
    if response is None:
        raise HTTPException(401, "Reload Relay Desk to start a demo session.")
    return start_session(request, response, "E102")


def start_session(request: Request, response: Response, employee: str) -> dict:
    session = {"employee": employee, "nonce": secrets.token_urlsafe(18)}
    response.set_cookie(COOKIE, sessions.dumps(session), max_age=8 * 3600, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")
    return session


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/session")
async def get_session(request: Request, response: Response):
    session = current_session(request, response)
    return {"employee": session["employee"], "environment": "synthetic demo"}


@app.post("/api/demo/session")
async def switch_demo(body: Employee, request: Request, response: Response):
    return {"employee": start_session(request, response, body.employee)["employee"]}


@app.get("/health")
async def health():
    return {"status": "ok", "scope": "application process"}


async def respond(question: str, session: dict) -> dict:
    question = normalize(question)
    if not question or len(question) > MAX_QUESTION:
        raise HTTPException(422, "Enter a question between 1 and 1,200 characters.")
    result = await answer_request(app.state.agent, question, session["employee"])
    result["input"] = redact(question)
    if result["draft"]:
        draft = result["draft"]
        draft["token"] = drafts.dumps({
            **draft, "employee": session["employee"], "session": session["nonce"], "id": str(uuid4()),
        })
    return result


@app.post("/api/ask")
async def ask(body: Question, request: Request):
    return await respond(body.question, current_session(request))


@app.post("/api/voice")
async def voice(request: Request):
    session = current_session(request)
    media = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media not in {"audio/webm", "audio/wav", "audio/x-wav", "audio/mp4", "audio/ogg", "audio/mpeg", "video/webm"}:
        raise HTTPException(415, "Upload WebM, WAV, MP4, Ogg or MP3 audio.")
    audio = bytearray()
    async for chunk in request.stream():
        if len(audio) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Record a clip under 5 MB.")
        audio.extend(chunk)
    try:
        text = await asyncio.to_thread(transcribe, bytes(audio))
    except Exception:
        raise HTTPException(503, "Speech processing is unavailable. You can type your question.") from None
    if not text:
        raise HTTPException(422, "No speech was detected. Please try again.")
    answer = await respond(text, session)
    answer["transcript"] = redact(normalize(text))
    try:
        wav = await asyncio.to_thread(synthesize, answer["answer"])
        answer["audio"] = base64.b64encode(wav).decode("ascii")
    except Exception:
        answer["audio"] = None
    return answer


@app.post("/api/tickets/confirm")
async def confirm(body: Confirmation, request: Request):
    session = current_session(request)
    try:
        draft = drafts.loads(body.token, max_age=900)
        if draft["employee"] != session["employee"] or draft["session"] != session["nonce"]:
            raise BadSignature("Different session")
        receipt = await call_tool(session["employee"], "create_ticket", {
            "request_id": draft["id"], "queue": draft["queue"], "summary": draft["summary"],
        })
    except (BadSignature, KeyError, TypeError):
        raise HTTPException(403, "This preview has expired or belongs to another session.") from None
    except ToolFailure:
        raise HTTPException(503, "The ticket service is unavailable. Retry this confirmation.") from None
    return receipt.model_dump()
