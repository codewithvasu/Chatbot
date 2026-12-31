"""Opt-in end-to-end check against a running Ollama. Requires a dedicated empty test schema."""
import os
from test_database import empty_test_database
import secrets
import tempfile
from pathlib import Path


def main():
    root = Path(tempfile.mkdtemp(prefix="company-ai-smoke-"))
    password = secrets.token_urlsafe(16)
    os.environ.update(SECRET_KEY=secrets.token_urlsafe(48), DEFAULT_ADMIN_USERNAME="smoke",
                      DEFAULT_ADMIN_PASSWORD=password, CHROMA_PATH=str(root / "vectors"),
                      DATABASE_URL=empty_test_database())

    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as c:
        health = c.get("/health").json()
        print(health)
        if not health["ready"]:
            raise SystemExit("Start Ollama with both configured models before running this test.")
        auth = c.post("/auth/login", json={"username": "smoke", "password": password})
        c.headers["Authorization"] = "Bearer " + auth.json()["access_token"]
        upload = c.post("/admin/upload", data={"department": "finance", "min_tier": 1},
                        files={"file": ("travel.csv", b"City,Hotel cap INR\nNoida,5200\nDelhi,5700")})
        print(upload.text)
        upload.raise_for_status()
        result = c.post("/chat", json={"question": "What is the hotel cap in Noida?",
                                      "target_department": "finance"})
        print(result.text)
        result.raise_for_status()
        answer = result.json()
        assert answer["mode"] == "answer" and answer["evidence"][0]["location"] == "Rows 2–3"
        assert "5200" in answer["answer"].replace(",", "")
        assert len(c.get("/chat/history").json()["messages"]) == 2
        print("Live retrieval and generation passed.")


if __name__ == "__main__":
    main()
