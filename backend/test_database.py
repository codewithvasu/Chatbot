"""Refuse to run the integration suite on a non-empty or ordinary app schema."""
import os
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url


def empty_test_database():
    value = os.environ.get("TEST_DATABASE_URL", "")
    if not value.startswith("mysql+pymysql://"):
        raise RuntimeError("Set TEST_DATABASE_URL to an empty MySQL database named company_ai_test_... .")
    url = make_url(value)
    if not (url.database or "").startswith("company_ai_test_"):
        raise RuntimeError("Only a dedicated company_ai_test_ schema can be used.")
    engine = create_engine(url)
    try:
        if inspect(engine).get_table_names():
            raise RuntimeError("Please use a fresh empty test schema. Existing data was left alone.")
    finally:
        engine.dispose()
    return value
