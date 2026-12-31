from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Depends, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy import text

from config import (
    CORS_ORIGINS, SECRET_KEY, MAX_UPLOAD_MB,
    DEFAULT_ADMIN_USERNAME,
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_DEPARTMENTS,
)
from database import init_db, SessionLocal, get_db, User, DocumentRecord, ChatMessage
from auth import (hash_password, verify_password, create_access_token, get_current_user,
                  require_admin, invalidate_sessions, validate_password)
from documents import sanitize_department
from rag_engine import ingest_document, remove_document, DuplicateDocument
from ollama_client import health as check_ollama_health
from chat import router as chat_router


def dept_key(name):
    try:
        return sanitize_department(name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if len(SECRET_KEY.strip()) < 32:
        raise RuntimeError("Run python setup_admin.py or provide a random SECRET_KEY (32+ characters).")
    init_db()
    db = SessionLocal()
    try:
        if not db.query(User).filter_by(role="admin").first():
            if not DEFAULT_ADMIN_PASSWORD or not 2 <= len(DEFAULT_ADMIN_USERNAME) <= 80:
                raise RuntimeError("Run python setup_admin.py to configure the first administrator.")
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


app = FastAPI(title="Company Multi-Dept RAG Chatbot", version="3.0.0", lifespan=lifespan)

app.include_router(chat_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, exc):
    # Do not echo inputs such as passwords in validation responses.
    errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


# -------------------- Pydantic Schemas --------------------

class LoginRequest(BaseModel):
    username: str
    password: str = Field(min_length=1, max_length=128)


class PasswordInput(BaseModel):
    @field_validator("password", check_fields=False)
    @classmethod
    def valid_password(cls, value):
        return validate_password(value) if value is not None else None


class CreateUserRequest(PasswordInput):
    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=10, max_length=72)
    department: str = Field(..., min_length=1, max_length=80)
    tier: int = Field(1, ge=1, le=3)
    role: str = Field("user", pattern="^(user|admin)$")


class UpdateUserRequest(PasswordInput):
    department: Optional[str] = None
    tier: Optional[int] = Field(None, ge=1, le=3)
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=10, max_length=72)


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


# -------------------- Health & Meta --------------------

@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    db.rollback()
    return {"status": "ok", "database": "MySQL", "keyword_search": True,
            "max_upload_mb": MAX_UPLOAD_MB, **check_ollama_health()}


@app.get("/departments")
def list_departments(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    if _user.role != "admin":
        return {"departments": [_user.department]}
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
        "access_token": create_access_token(db, user),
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
    if len(username) < 2:
        raise HTTPException(422, "A username needs at least two characters.")
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=400, detail="Username already exists")

    dept = "all" if req.role == "admin" else dept_key(req.department)
    tier = 99 if req.role == "admin" else req.tier

    new_user = User(
        username=username,
        password_hash=hash_password(req.password),
        role=req.role,
        department=dept,
        tier=tier,
        is_active=True,
    )
    invalidate_sessions(db, new_user)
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
        target.department = dept_key(req.department)
    if req.tier is not None and target.role != "admin":
        target.tier = min(max(req.tier, 1), 3)
    if req.is_active is not None:
        target.is_active = req.is_active
    if req.password:
        target.password_hash = hash_password(req.password)

    invalidate_sessions(db, target)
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
    invalidate_sessions(db, target)
    db.query(ChatMessage).filter_by(username=username).delete()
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
        query = query.filter(DocumentRecord.department == dept_key(department))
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
def upload_document(
    department: str = Form(...),
    min_tier: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if min_tier not in (1, 2, 3):
        raise HTTPException(400, "Choose tier 1, 2 or 3.")
    name = (file.filename or "").replace(chr(92), "/").split("/")[-1].strip()
    if not name or len(name) > 255 or not name.isprintable() or "." not in name:
        raise HTTPException(400, "Use a valid filename and extension.")
    limit = MAX_UPLOAD_MB * 1024 * 1024
    if file.size and file.size > limit:
        raise HTTPException(413, f"The upload limit is {MAX_UPLOAD_MB} MB.")
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The upload limit is {MAX_UPLOAD_MB} MB.")
    if not data:
        raise HTTPException(400, "The file is empty.")
    dept = dept_key(department)
    try:
        doc_id, count = ingest_document(db, name, data, dept, min_tier, admin.username)
    except DuplicateDocument as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"doc_id": doc_id, "chunk_count": count,
            "message": f"Indexed {name} in {dept.upper()} · {count} passages."}


@app.delete("/admin/documents/{doc_id}")
def delete_document(doc_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    record = db.query(DocumentRecord).filter_by(doc_id=doc_id).first()
    if not record:
        raise HTTPException(404, "Document not found.")
    name = record.filename
    cleaned = remove_document(db, record)
    return {"message": f"Removed {name}." if cleaned else
            f"{name} is hidden. Vector cleanup failed. Check server logs.", "cleaned": cleaned}


# A production build can be served on the API's own loopback port.
dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (dist / "index.html").is_file():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
