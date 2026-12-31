"""Opt-in sample loader. Never create login credentials or remove existing records."""
import csv
from pathlib import Path
from database import SessionLocal, init_db
from rag_engine import DuplicateDocument, ingest_document

ROOT = Path(__file__).resolve().parents[1] / "examples"


def records():
    with (ROOT / "checks.csv").open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def main():
    init_db()
    added = skipped = 0
    with SessionLocal() as db:
        for row in records():
            name = row["filename"]
            path = (ROOT / name).resolve()
            if path.parent != ROOT or path.suffix not in (".csv", ".md") or name == "checks.csv":
                raise SystemExit("Only bundled example documents can be loaded.")
            try:
                ingest_document(db, name, path.read_bytes(), row["department"], int(row["tier"]), "demo_loader")
                added += 1
                print("Indexed", name)
            except DuplicateDocument:
                skipped += 1
                db.rollback()
            except RuntimeError as exc:
                raise SystemExit(f"{name} could not be loaded. {exc} Run with --seed again to resume.")
    print(f"Sample documents added {added}, already present {skipped}.")


if __name__ == "__main__":
    main()
