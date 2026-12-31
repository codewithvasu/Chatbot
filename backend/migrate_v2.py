"""Copy a stopped v2 backend into empty MySQL and a new Chroma directory."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile

from sqlalchemy import select
from config import CHROMA_PATH, EMBED_MODEL
from database import Base, engine, init_db


def migrate(source):
    source = Path(source).resolve(strict=True)
    path = source / "company.db"
    target = Path(CHROMA_PATH).resolve()
    vectors = source / "chroma_data"
    if not path.is_file():
        raise SystemExit("Expected the old backend directory containing company.db.")
    if target.exists() or target.is_relative_to(vectors.resolve()):
        raise SystemExit("Set CHROMA_PATH to a fresh destination outside the old index.")
    tables = ("users", "documents", "document_indexes", "chat_messages", "passage_search")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as old:
        old.row_factory = sqlite3.Row
        old.execute("PRAGMA query_only = ON")
        old.execute("BEGIN")
        names = {row[0] for row in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not set(tables).issubset(names):
            raise SystemExit("This importer requires the enhanced v2 SQLite schema.")
        count = old.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        if count and not (vectors / "chroma.sqlite3").is_file():
            raise SystemExit("Missing v2 chroma_data. Copy the complete old backend backup.")
        if old.execute("SELECT 1 FROM document_indexes WHERE model != ? LIMIT 1", (EMBED_MODEL,)).fetchone():
            raise SystemExit("Choose the original embedding model before migration.")
        init_db()
        target.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as staging:
            staged = Path(staging) / "chroma_data"
            with engine.begin() as conn:
                for table in Base.metadata.sorted_tables:
                    if conn.execute(select(table).limit(1)).first():
                        raise SystemExit("Destination must be empty. No existing records were changed.")
                if count:
                    shutil.copytree(vectors, staged)
                for name in tables:
                    table = Base.metadata.tables[name]
                    fields = ", ".join(c.name for c in table.columns)
                    cursor = old.execute(f"SELECT {fields} FROM {name}")
                    total = 0
                    while batch := cursor.fetchmany(100):
                        items = []
                        for row in batch:
                            item = dict(row)
                            if item.get("created_at"):
                                item["created_at"] = datetime.fromisoformat(item["created_at"]).replace(tzinfo=None)
                            items.append(item)
                        conn.execute(table.insert(), items)
                        total += len(items)
                    print(name, total)
                if count:
                    staged.rename(target)
    print("Migration completed. Sign in again with your existing account.")


if __name__ == "__main__":
    migrate(sys.argv[1])
