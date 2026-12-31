"""Shared retrieval, persistence and permission checks for both chat endpoints."""
import json
import logging
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from typing import Literal

from auth import get_current_user, validate_session
from database import ChatMessage, DocumentRecord, SessionLocal, User, get_db
from seed_demo import records
from documents import sanitize_department
from rag_engine import accessible, answer_events, retrieve

router = APIRouter()
log = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    target_department: str | None = None
    document_id: str | None = Field(default=None, min_length=1, max_length=64)
    mode: Literal["answer", "search"] = "answer"

    @field_validator("question")
    @classmethod
    def trim_question(cls, value):
        if not value.strip():
            raise ValueError("Enter a question.")
        return value.strip()


def department(user, target):
    value = (target or "finance") if user.role == "admin" else user.department
    try:
        return sanitize_department(value)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def messages(db, username, dept):
    return db.query(ChatMessage).filter_by(username=username, department=dept)


def visible(row, allowed, user):
    try:
        info = json.loads(row.sources_json)
    except (ValueError, TypeError):
        return None
    if isinstance(info, list):
        # Version 1 saved filenames only, which cannot prove document identity for employees.
        if info and user.role != "admin":
            return None
        if not all(name in allowed.values() for name in info):
            return None
        info = {"sources": info, "evidence": [], "mode": "answer"}
    if not isinstance(info, dict):
        return None
    refs = info.get("evidence", [])
    if any(e.get("doc_id") not in allowed for e in refs):
        return None
    if info.get("document_id") and info["document_id"] not in allowed:
        return None
    if user.role != "admin":
        info = {**info, "evidence": []}
    return {"id": row.id, "sender": row.sender, "text": row.content, **info,
            "created_at": row.created_at.isoformat() if row.created_at else None}


@router.get("/documents")
def my_documents(target_department: str | None = None, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    dept = department(user, target_department)
    docs = db.query(DocumentRecord).filter(
        DocumentRecord.department == dept, DocumentRecord.min_tier <= user.tier
    ).order_by(DocumentRecord.filename).all()
    examples = {}
    if any(d.uploaded_by == "demo_loader" for d in docs):
        examples = {(r["filename"], r["department"], int(r["tier"])): r for r in records()}
    items = []
    for d in docs:
        item = {"doc_id": d.doc_id, "filename": d.filename}
        sample = examples.get((d.filename, dept, d.min_tier))
        if sample and d.uploaded_by == "demo_loader":
            item.update(question=sample["question"], keyword=sample["keyword"])
        items.append(item)
    return {"department": dept, "documents": items}


@router.get("/chat/history")
def get_history(target_department: str | None = None, before: int | None = Query(None, ge=1),
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dept = department(user, target_department)
    allowed = accessible(db, dept, user.tier)
    query = messages(db, user.username, dept)
    if before is not None:
        query = query.filter(ChatMessage.id < before)
    rows = query.order_by(ChatMessage.id.desc()).limit(101).all()
    page = rows[:100]
    items = [item for r in reversed(page) if (item := visible(r, allowed, user))]
    return {"messages": items, "department": dept,
            "next_before": page[-1].id if len(rows) > 100 else None}


@router.delete("/chat/history")
def clear_history(target_department: str | None = None, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    dept = department(user, target_department)
    messages(db, user.username, dept).delete()
    db.commit()
    return {"message": "Chat history cleared"}


@dataclass(frozen=True)
class Turn:
    username: str
    uid: int
    stamp: str
    dept: str
    question: str
    document_id: str | None
    evidence: list
    mode: str
    previous: str


def prepare(req: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dept = department(user, req.target_department)
    allowed = accessible(db, dept, user.tier)
    previous = ""
    last = messages(db, user.username, dept).filter_by(sender="user").order_by(ChatMessage.id.desc()).first()
    if last:
        item = visible(last, allowed, user)
        if item and item.get("document_id") == req.document_id:
            previous = item["text"]
    try:
        evidence, mode = retrieve(db, req.question, dept, user.tier, req.document_id, req.mode, previous)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    turn = Turn(user.username, user.id, user.session_stamp, dept, req.question,
                req.document_id, evidence, mode, previous)
    db.rollback()  # Release the read transaction before waiting for generation.
    return turn


def recheck(db, turn):
    user = validate_session(db, turn.username, turn.uid, turn.stamp)
    allowed = accessible(db, turn.dept, user.tier, turn.document_id)
    if any(p["doc_id"] not in allowed for p in turn.evidence):
        raise HTTPException(409, "Document access changed. Refresh and ask again.")


    return user.role == "admin"


def complete(turn):
    # StreamingResponse iterates this synchronous generator in its worker pool.
    with SessionLocal() as db:
        admin = recheck(db, turn)
    tokens = []
    info = {}
    for event in answer_events(turn.question, turn.dept, turn.evidence, turn.mode, turn.previous, admin=admin):
        if event["type"] == "sources":
            info = {k: event[k] for k in ("sources", "evidence", "mode")}
            if not admin:
                # Keep only document IDs internally to re-check history after a tier change.
                info["evidence"] = [{"doc_id": ref["doc_id"]} for ref in turn.evidence]
                event = {**event, "evidence": []}
        elif event["type"] == "token":
            tokens.append(event["content"])
        yield event
    answer = "".join(tokens).strip()
    if not answer:
        raise RuntimeError("The model returned an empty answer. Try again.")
    # Incomplete or failed streams never reach this transaction.
    with SessionLocal() as db:
        recheck(db, turn)
        scope = {"document_id": turn.document_id}
        base = {"username": turn.username, "department": turn.dept}
        db.add_all([
            ChatMessage(**base, sender="user", content=turn.question, sources_json=json.dumps(scope)),
            ChatMessage(**base, sender="assistant", content=answer, sources_json=json.dumps({**scope, **info})),
        ])
        db.commit()
    yield {"type": "done"}


@router.post("/chat")
def chat_sync(turn: Turn = Depends(prepare)):
    result = {"department": turn.dept}
    tokens = []
    try:
        for event in complete(turn):
            if event["type"] == "sources":
                result.update({k: event[k] for k in ("sources", "evidence", "mode")})
            elif event["type"] == "token":
                tokens.append(event["content"])
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {**result, "answer": "".join(tokens).strip()}


@router.post("/chat/stream")
def chat_stream(turn: Turn = Depends(prepare)):
    def events():
        try:
            for event in complete(turn):
                yield json.dumps(event) + "\n"
        except (RuntimeError, HTTPException) as exc:
            message = exc.detail if isinstance(exc, HTTPException) else str(exc)
            yield json.dumps({"type": "error", "message": message}) + "\n"
        except Exception:
            log.exception("Could not complete turn")
            yield json.dumps({"type": "error", "message": "Unable to save the answer. Please retry."}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
