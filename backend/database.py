from datetime import datetime, timezone
from sqlalchemy import create_engine, Column, Integer, String, Boolean, Text, DateTime, UniqueConstraint, text
from sqlalchemy.orm import declarative_base, sessionmaker
from config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def utc_now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)       # "admin" or "user"
    department = Column(String(100), nullable=False)                # e.g., "finance", "pm", "all"
    tier = Column(Integer, default=1, nullable=False)               # 1, 2, 3 (Admin = 99)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class DocumentRecord(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    doc_id = Column(String(64), unique=True, index=True, nullable=False)
    filename = Column(String(255), nullable=False)
    department = Column(String(100), index=True, nullable=False)
    min_tier = Column(Integer, default=1, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)
    uploaded_by = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), index=True, nullable=False)
    department = Column(String(100), index=True, nullable=False)
    sender = Column(String(20), nullable=False)                     # "user" or "assistant"
    content = Column(Text, nullable=False)
    sources_json = Column(Text, default="[]", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class AccountVersion(Base):
    __tablename__ = "account_versions"
    username = Column(String(100), primary_key=True)
    stamp = Column(String(32), nullable=False)


class DocumentIndex(Base):
    __tablename__ = "document_indexes"
    __table_args__ = (UniqueConstraint("department", "digest"),)
    doc_id = Column(String(64), primary_key=True)
    department = Column(String(100), nullable=False)
    digest = Column(String(64), nullable=False)
    model = Column(String(255), nullable=False)


def init_db():
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE VIRTUAL TABLE IF NOT EXISTS passage_search USING fts5("
                "chunk_id UNINDEXED, doc_id UNINDEXED, location UNINDEXED, body)"
            ))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
