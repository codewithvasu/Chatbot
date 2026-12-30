"""Interactive first-run setup. No password is written to the .env file."""
from getpass import getpass
from pathlib import Path
import os
import secrets

from dotenv import dotenv_values, set_key


def main():
    path = Path(__file__).resolve().with_name(".env")
    os.chdir(path.parent)
    if not path.exists():
        path.write_text(path.with_name(".env.example").read_text(encoding="utf8"), encoding="utf8")
    if not (dotenv_values(path).get("SECRET_KEY") or "").strip():
        set_key(str(path), "SECRET_KEY", secrets.token_urlsafe(48))

    import config
    from database import init_db, SessionLocal, User
    from auth import hash_password

    if len(config.SECRET_KEY.strip()) < 32:
        raise SystemExit("Use a fresh SECRET_KEY of at least 32 characters in backend/.env.")
    init_db()
    with SessionLocal() as db:
        if db.query(User).filter_by(role="admin").first():
            print("Administrator already configured. Existing credentials left unchanged.")
            return
        username = config.DEFAULT_ADMIN_USERNAME
        if not 2 <= len(username) <= 80 or db.query(User).filter_by(username=username).first():
            raise SystemExit("Choose an unused DEFAULT_ADMIN_USERNAME (2 to 80 characters).")
        if config.DEFAULT_ADMIN_PASSWORD:
            print("Using the configured first-run administrator at server startup.")
            return
        while True:
            password = getpass(f"New password for {username} (10+ characters): ")
            try:
                hashed = hash_password(password)
            except ValueError as exc:
                print(exc)
                continue
            if password == getpass("Confirm password: "):
                break
            print("Passwords differ. Try again.")
        db.add(User(username=username, password_hash=hashed, department="all", tier=99, role="admin"))
        db.commit()
        print(f"Created admin '{username}'.")


if __name__ == "__main__":
    main()
