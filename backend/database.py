from datetime import datetime, timezone
from sqlalchemy import create_engine, Column, Integer, String, Boolean, Text, DateTime, UniqueConstraint, Index, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from config import DATABASE_URL, DB_POOL_SIZE, DB_MAX_OVERFLOW

engine = create_engine(
    DATABASE_URL, pool_pre_ping=True, pool_recycle=1800, pool_timeout=10,
    pool_size=DB_POOL_SIZE, max_overflow=DB_MAX_OVERFLOW,
    isolation_level="READ COMMITTED", hide_parameters=True,
    connect_args={"charset": "utf8mb4", "connect_timeout": 5},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)       # "admin" or "user"
    department = Column(String(100), nullable=False)                # e.g., "finance", "pm", "all"
    tier = Column(Integer, default=1, nullable=False)               # 1, 2, 3 (Admin = 99)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(), default=utc_now)


class DocumentRecord(Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_scope", "department", "min_tier", "doc_id"),)

    id = Column(Integer, primary_key=True, index=True)
    doc_id = Column(String(64), unique=True, index=True, nullable=False)
    filename = Column(String(255), nullable=False)
    department = Column(String(100), index=True, nullable=False)
    min_tier = Column(Integer, default=1, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)
    uploaded_by = Column(String(100), nullable=False)
    created_at = Column(DateTime(), default=utc_now)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_scope", "username", "department", "id"),)

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), index=True, nullable=False)
    department = Column(String(100), index=True, nullable=False)
    sender = Column(String(20), nullable=False)                     # "user" or "assistant"
    content = Column(Text, nullable=False)
    sources_json = Column(MEDIUMTEXT, default="[]", nullable=False)
    created_at = Column(DateTime(), default=utc_now)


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


class PassageRecord(Base):
    __tablename__ = "passage_search"
    __table_args__ = (Index("ft_passage_body", "body", mysql_prefix="FULLTEXT"),)
    chunk_id = Column(String(96), primary_key=True)
    doc_id = Column(String(64), ForeignKey("documents.doc_id", ondelete="CASCADE"),
                    index=True, nullable=False)
    location = Column(String(255), nullable=False)
    body = Column(Text(collation="utf8mb4_0900_ai_ci"), nullable=False)


# Keep usernames and account identifiers case-sensitive, even on servers
# whose default collation ignores case. Only passage text folds accents.
for table in Base.metadata.tables.values():
    table.dialect_options["mysql"].update(engine="InnoDB", charset="utf8mb4", collate="utf8mb4_bin")


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
