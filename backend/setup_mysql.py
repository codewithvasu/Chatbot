"""Provision a fresh local application database, or validate a supplied connection."""
from getpass import getpass
import os
from pathlib import Path
import secrets

from dotenv import dotenv_values, set_key
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError

ENV = Path(__file__).resolve().with_name(".env")


def check(url):
    parsed = make_url(url)
    if parsed.drivername != "mysql+pymysql" or not parsed.database:
        raise SystemExit("Use a mysql+pymysql URL with a database name in backend/.env.")
    engine = create_engine(parsed, connect_args={"connect_timeout": 5, "charset": "utf8mb4"})
    try:
        with engine.connect() as conn:
            version = conn.scalar(text("SELECT VERSION()"))
            if "mariadb" in version.lower() or int(version.split(".")[0]) < 8:
                raise SystemExit("This edition needs MySQL Server 8.0 or newer.")
            print(f"Connected to MySQL {version} / {parsed.database}")
    finally:
        engine.dispose()


def provision(port, owner, password):
    import pymysql
    app_password = "Ca9!" + secrets.token_urlsafe(32)
    login = "company_ai_" + secrets.token_hex(4)
    connection = pymysql.connect(host="127.0.0.1", port=port, user=owner,
                                 password=password, connect_timeout=6, autocommit=True)
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT VERSION()")
            version = cur.fetchone()[0]
            if "mariadb" in version.lower() or int(version.split(".")[0]) < 8:
                raise SystemExit("This edition needs MySQL Server 8.0 or newer.")
            cur.execute("SELECT 1 FROM information_schema.schemata WHERE schema_name='company_ai'")
            if cur.fetchone():
                raise SystemExit("company_ai already exists. Set DATABASE_URL in backend/.env "
                                 "to its application login or use a different empty database.")
            cur.execute("CREATE DATABASE company_ai CHARACTER SET utf8mb4 COLLATE utf8mb4_bin")
            cur.execute("CREATE USER %s@'localhost' IDENTIFIED BY %s", (login, app_password))
            cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, REFERENCES "
                        "ON company_ai.* TO %s@'localhost'", (login,))
    finally:
        connection.close()
    return URL.create("mysql+pymysql", username=login, password=app_password,
                      host="127.0.0.1", port=port, database="company_ai")


def main():
    if not ENV.exists():
        ENV.write_bytes(ENV.with_name(".env.example").read_bytes())
    value = os.getenv("DATABASE_URL") or dotenv_values(ENV, interpolate=False).get("DATABASE_URL")
    if value:
        check(value)
        return
    print("First launch creates a new local company_ai database and a dedicated app user.")
    print("Only the generated application login is saved in backend/.env.")
    port = int(input("MySQL port [3306]: ").strip() or "3306")
    owner = input("MySQL administrator [root]: ").strip() or "root"
    url = provision(port, owner, getpass("MySQL administrator password: "))
    set_key(str(ENV), "DATABASE_URL", url.render_as_string(hide_password=False))
    check(url)


if __name__ == "__main__":
    import pymysql
    try:
        main()
    except (pymysql.MySQLError, SQLAlchemyError, ValueError, OSError) as exc:
        code = getattr(exc, "orig", exc).args[:1]
        number = code[0] if code and isinstance(code[0], int) else "configuration"
        raise SystemExit(f"MySQL setup failed ({number}). Check the server, port, permissions "
                         "and connection in backend/.env. See README.md for recovery.")
