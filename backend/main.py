from contextlib import asynccontextmanager
import json
from typing import Optional

from fastapi import FastAPI, Depends, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from config import (
    CORS_ORIGINS,
    DEFAULT_ADMIN_USERNAME,
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_DEPARTMENTS,
)
from database import init_db, SessionLocal, get_db, User, DocumentRecord, ChatMessage
from auth import hash_password, verify_password, create_access_token, get_current_user, require_admin
from rag_engine import (
    sanitize_department,
    check_ollama_health,
    ingest_document,
    delete_document_vectors,
    generate_answer,
    stream_answer,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.username == DEFAULT_ADMIN_USERNAME).first():
            db.add(
                User(
                    username=DEFAULT_ADMIN_USERNAME,
                    password_hash=hash_password(DEFAULT_ADMIN_PASSWORD),
                    role="admin",
                    department="all",
                    tier=99,
                    is_active=True,
                )
            )
            db.commit()
    finally:
        db.close()
    yield


app = FastAPI(title="Company Multi-Dept RAG Chatbot", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------- Pydantic Schemas --------------------

class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=4, max_length=128)
    department: str = Field(..., min_length=2, max_length=80)
    tier: int = Field(1, ge=1, le=3)
    role: str = Field("user", pattern="^(user|admin)$")


class UpdateUserRequest(BaseModel):
    department: Optional[str] = None
    tier: Optional[int] = Field(None, ge=1, le=99)
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=4, max_length=128)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    target_department: Optional[str] = None  # Only respected for Admin users


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "department": user.department,
        "tier": user.tier,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def resolve_chat_department(user: User, target_department: Optional[str]) -> str:
    # CRITICAL SECURITY CHECK: Normal users can NEVER override their assigned department
    if user.role == "admin":
        dept = target_department or "finance"
        return sanitize_department(dept)
    return sanitize_department(user.department)


# -------------------- Health & Meta --------------------

@app.get("/health")
def health():
    return {"status": "ok", **check_ollama_health()}


@app.get("/departments")
def list_departments(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    doc_depts = [row[0] for row in db.query(DocumentRecord.department).distinct().all()]
    user_depts = [row[0] for row in db.query(User.department).distinct().all() if row[0] != "all"]
    merged = sorted(set(DEFAULT_DEPARTMENTS) | set(doc_depts) | set(user_depts))
    return {"departments": merged}


# -------------------- Authentication --------------------

@app.post("/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username.strip()).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Your account is disabled. Contact Admin.")
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@app.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"user": serialize_user(user)}


# -------------------- Admin: Users --------------------

@app.get("/admin/users")
def list_users(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    users = db.query(User).order_by(User.id.asc()).all()
    return {"users": [serialize_user(u) for u in users]}


@app.post("/admin/users")
def create_user(req: CreateUserRequest, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    username = req.username.strip()
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=400, detail="Username already exists")

    dept = "all" if req.role == "admin" else sanitize_department(req.department)
    tier = 99 if req.role == "admin" else req.tier

    new_user = User(
        username=username,
        password_hash=hash_password(req.password),
        role=req.role,
        department=dept,
        tier=tier,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {
        "message": f"User '{username}' created ({dept.upper()}, Tier {tier})",
        "user": serialize_user(new_user),
    }


@app.patch("/admin/users/{user_id}")
def update_user(
    user_id: int,
    req: UpdateUserRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin.id and req.is_active is False:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own Admin account")

    if req.department is not None and target.role != "admin":
        target.department = sanitize_department(req.department)
    if req.tier is not None and target.role != "admin":
        target.tier = min(max(req.tier, 1), 3)
    if req.is_active is not None:
        target.is_active = req.is_active
    if req.password:
        target.password_hash = hash_password(req.password)

    db.commit()
    db.refresh(target)
    return {"message": f"User '{target.username}' updated", "user": serialize_user(target)}


@app.delete("/admin/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own Admin account")

    username = target.username
    db.delete(target)
    db.commit()
    return {"message": f"User '{username}' deleted"}


# -------------------- Admin: Documents --------------------

@app.get("/admin/documents")
def list_documents(
    department: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    query = db.query(DocumentRecord)
    if department:
        query = query.filter(DocumentRecord.department == sanitize_department(department))
    docs = query.order_by(DocumentRecord.created_at.desc()).all()
    return {
        "documents": [
            {
                "id": d.id,
                "doc_id": d.doc_id,
                "filename": d.filename,
                "department": d.department,
                "min_tier": d.min_tier,
                "chunk_count": d.chunk_count,
                "uploaded_by": d.uploaded_by,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ]
    }


@app.post("/admin/upload")
async def upload_document(
    department: str = Form(...),
    min_tier: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if min_tier not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="min_tier must be 1, 2, or 3")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        dept_key = sanitize_department(department)
        doc_id, chunk_count = ingest_document(file.filename, file_bytes, dept_key, min_tier)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    record = DocumentRecord(
        doc_id=doc_id,
        filename=file.filename,
        department=dept_key,
        min_tier=min_tier,
        chunk_count=chunk_count,
        uploaded_by=admin.username,
    )
    db.add(record)
    db.commit()

    return {
        "message": f"'{file.filename}' indexed ({chunk_count} chunks) in {dept_key.upper()} (Tier {min_tier})",
        "doc_id": doc_id,
        "chunk_count": chunk_count,
    }


@app.delete("/admin/documents/{doc_id}")
def delete_document(doc_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    record = db.query(DocumentRecord).filter(DocumentRecord.doc_id == doc_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Document not found")

    delete_document_vectors(record.department, record.doc_id)
    filename = record.filename
    db.delete(record)
    db.commit()
    return {"message": f"Document '{filename}' removed from {record.department.upper()}"}


# -------------------- Chat & History --------------------

@app.get("/chat/history")
def get_chat_history(
    target_department: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    dept = resolve_chat_department(user, target_department)
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.username == user.username, ChatMessage.department == dept)
        .order_by(ChatMessage.id.asc())
        .limit(100)
        .all()
    )
    return {
        "department": dept,
        "messages": [
            {
                "id": r.id,
                "sender": r.sender,
                "text": r.content,
                "sources": json.loads(r.sources_json or "[]"),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@app.delete("/chat/history")
def clear_chat_history(
    target_department: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    dept = resolve_chat_department(user, target_department)
    db.query(ChatMessage).filter(
        ChatMessage.username == user.username, ChatMessage.department == dept
    ).delete()
    db.commit()
    return {"message": "Chat history cleared"}


@app.post("/chat")
def chat_sync(req: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dept = resolve_chat_department(user, req.target_department)
    recent_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.username == user.username, ChatMessage.department == dept)
        .order_by(ChatMessage.id.desc())
        .limit(4)
        .all()
    )
    history = [
        {"role": "user" if r.sender == "user" else "assistant", "content": r.content}
        for r in reversed(recent_rows)
    ]

    try:
        result = generate_answer(req.question, dept, user.tier, history)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    db.add(ChatMessage(username=user.username, department=dept, sender="user", content=req.question))
    db.add(
        ChatMessage(
            username=user.username,
            department=dept,
            sender="assistant",
            content=result["answer"],
            sources_json=json.dumps(result["sources"]),
        )
    )
    db.commit()
    return {"department": dept, **result}


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dept = resolve_chat_department(user, req.target_department)
    recent_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.username == user.username, ChatMessage.department == dept)
        .order_by(ChatMessage.id.desc())
        .limit(4)
        .all()
    )
    history = [
        {"role": "user" if r.sender == "user" else "assistant", "content": r.content}
        for r in reversed(recent_rows)
    ]

    # Save user question immediately
    db.add(ChatMessage(username=user.username, department=dept, sender="user", content=req.question))
    db.commit()

    username = user.username
    user_tier = user.tier
    question = req.question

    async def event_generator():
        collected_tokens: list[str] = []
        collected_sources: list[str] = []
        try:
            async for chunk in stream_answer(question, dept, user_tier, history):
                if chunk["type"] == "sources":
                    collected_sources = chunk["sources"]
                elif chunk["type"] == "token":
                    collected_tokens.append(chunk["content"])
                yield json.dumps(chunk) + "\n"
        except Exception as exc:
            err_msg = f"Error: {str(exc)}"
            collected_tokens.append(err_msg)
            yield json.dumps({"type": "error", "message": err_msg}) + "\n"
        finally:
            full_answer = "".join(collected_tokens).strip()
            if full_answer:
                save_db = SessionLocal()
                try:
                    save_db.add(
                        ChatMessage(
                            username=username,
                            department=dept,
                            sender="assistant",
                            content=full_answer,
                            sources_json=json.dumps(collected_sources),
                        )
                    )
                    save_db.commit()
                finally:
                    save_db.close()

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")
