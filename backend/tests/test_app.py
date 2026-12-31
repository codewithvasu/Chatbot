"""Offline integration tests with real MySQL + Chroma, fake model outputs."""
from io import BytesIO
import json
import os
from test_database import empty_test_database
from pathlib import Path
import secrets
import re
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(tempfile.mkdtemp(prefix="company-ai-test-"))
PASSWORD = secrets.token_urlsafe(16)
os.environ.update(SECRET_KEY=secrets.token_urlsafe(48), DEFAULT_ADMIN_USERNAME="admin",
                  DEFAULT_ADMIN_PASSWORD=PASSWORD, CHROMA_PATH=str(ROOT / "vectors"),
                  DATABASE_URL=empty_test_database(), MAX_UPLOAD_MB="1",
                  MAX_CHUNKS="1500", TOP_K="5", ANONYMIZED_TELEMETRY="False")

from fastapi.testclient import TestClient
from openpyxl import Workbook
from database import ChatMessage, SessionLocal, DocumentRecord
from main import app
from documents import extract_chunks, split_text
from rag_engine import collection, combine
import ollama_client as model


def fake_embed(texts):
    return [[1.0, 0.1 if "travel" in s.lower() else 1.0, 0.5] for s in texts]


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app).__enter__()
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        cls.admin = cls.auth("admin")

    @classmethod
    def auth(cls, name):
        result = cls.client.post("/auth/login", json={"username": name, "password": PASSWORD})
        result.raise_for_status()
        return {"Authorization": "Bearer " + result.json()["access_token"]}

    def setUp(self):
        self.dept = "team_" + secrets.token_hex(4)
        self.embed = patch.object(model, "embed", side_effect=fake_embed)
        self.embed.start()
        self.addCleanup(self.embed.stop)
        self.tokens = patch.object(model, "chat_tokens", side_effect=lambda m: iter(["Correct ", "answer [1]"]))
        self.generate = self.tokens.start()
        self.addCleanup(self.tokens.stop)

    def upload(self, data=b"Travel policy: meal allowance 450 INR.", tier=1, name="policy.md", dept=None):
        return self.client.post("/admin/upload", headers=self.admin, files={"file": (name, data)},
                                data={"department": dept or self.dept, "min_tier": tier})

    def employee(self, name=None, tier=1):
        name = name or secrets.token_hex(6)
        result = self.client.post("/admin/users", headers=self.admin,
                                  json={"username": name, "password": PASSWORD,
                                        "department": self.dept, "tier": tier})
        result.raise_for_status()
        return result.json()["user"], self.auth(name)

    def ask(self, mode="answer", actor=None, path="/chat", **kw):
        return self.client.post(path, headers=actor or self.admin, json={
            "question": "travel", "target_department": self.dept, "mode": mode, **kw})

    def history(self, actor=None, **params):
        return self.client.get("/chat/history", headers=actor or self.admin,
                               params={"target_department": self.dept, **params}).json()

    def test_restricted_routes(self):
        _, employee = self.employee()
        self.assertEqual(self.client.get("/admin/users").status_code, 401)
        self.assertEqual(self.client.get("/admin/users", headers=employee).status_code, 403)
        self.assertEqual(self.client.get("/departments", headers=employee).json()["departments"], [self.dept])

    def test_scope_in_both_modes(self):
        _, employee = self.employee()
        low = self.upload().json()["doc_id"]
        high = self.upload(b"Travel leadership confidential", tier=3).json()["doc_id"]
        other = self.upload(b"Travel foreign", dept="hr").json()["doc_id"]
        files = self.client.get("/documents?target_department=hr", headers=employee).json()
        self.assertEqual([d["doc_id"] for d in files["documents"]], [low])
        for mode in ("answer", "search"):
            result = self.ask(mode, employee, target_department="hr").json()
            self.assertEqual(result["evidence"], [])
            self.assertEqual(result["sources"], ["policy.md"])
            self.assertNotIn("450 INR", str(result))
            for forbidden in (high, other):
                self.assertEqual(self.ask(mode, employee, document_id=forbidden).status_code, 404)

    def test_downgrade_hides_old_evidence_and_expires_token(self):
        user, auth = self.employee(tier=3)
        self.upload(b"Travel leadership confidential", tier=3)
        self.assertNotIn("confidential", self.ask(actor=auth).text)
        self.assertEqual(len(self.history(auth)["messages"]), 2)
        self.client.patch("/admin/users/" + str(user["id"]), headers=self.admin, json={"tier": 1}).raise_for_status()
        self.assertEqual(self.ask(actor=auth).status_code, 401)
        new_auth = self.auth(user["username"])
        self.assertNotIn("confidential", str(self.history(new_auth)))
        self.assertFalse(any(m["sender"] == "assistant" for m in self.history(new_auth)["messages"]))
        self.assertEqual(self.ask(actor=new_auth).json()["evidence"], [])

    def test_delete_recreate_does_not_restore_sessions_or_history(self):
        user, auth = self.employee()
        self.ask(actor=auth)
        self.client.delete("/admin/users/" + str(user["id"]), headers=self.admin).raise_for_status()
        _, fresh = self.employee(name=user["username"])
        self.assertEqual(self.ask(actor=auth).status_code, 401)
        self.assertEqual(self.history(fresh)["messages"], [])

    def test_duplicate_and_deletion(self):
        doc = self.upload().json()["doc_id"]
        self.assertEqual(self.upload(name="renamed.txt").status_code, 409)
        self.assertEqual(self.upload(dept=self.dept + "2").status_code, 200)
        self.assertTrue(self.ask("search").json()["evidence"])
        self.client.delete("/admin/documents/" + doc, headers=self.admin).raise_for_status()
        self.assertEqual(collection(self.dept).count(), 0)
        self.assertEqual(self.ask("search").json()["evidence"], [])
        self.assertNotIn("450 INR", str(self.history()))
        self.assertEqual(self.upload().status_code, 200)

    def test_offline_keyword_and_fallback(self):
        self.upload()
        with patch.object(model, "embed", side_effect=RuntimeError("offline")) as mock:
            result = self.ask("search").json()
            self.assertIn("450 INR", result["evidence"][0]["excerpt"])
            mock.assert_not_called()
            self.assertEqual(self.ask().json()["mode"], "fallback")
            self.assertEqual(self.ask(question="xyzunknown").status_code, 503)
            self.assertEqual(self.ask("search", question='OR "***"').json()["evidence"], [])
        self.generate.assert_not_called()

    def test_missing_documents_no_model_call(self):
        self.assertEqual(self.ask().json()["mode"], "empty")
        self.generate.assert_not_called()

    def test_invalid_inputs(self):
        self.assertEqual(self.ask(question="   ").status_code, 422)
        self.assertEqual(self.ask(question="a" * 2001).status_code, 422)
        self.assertEqual(self.upload(b"").status_code, 400)
        self.assertEqual(self.upload(name="fake.xlsm").status_code, 400)
        self.assertEqual(self.upload(name="invalid.xlsx").status_code, 400)
        self.assertEqual(self.upload(b"a" * (1024**2 + 1)).status_code, 413)
        self.assertEqual(self.upload(dept="%%%").status_code, 422)
        self.assertEqual(self.client.post("/admin/users", headers=self.admin, json={
            "username": "abc", "password": "😃" * 20, "department": "hr"}).status_code, 422)

    def test_atomic_failure(self):
        data = b"first\n" + b"".join(f"row{n}\n".encode() for n in range(100))
        with patch.object(model, "embed", side_effect=[fake_embed(["a"] * 16), RuntimeError("offline")]):
            self.assertEqual(self.upload(data, name="big.csv").status_code, 503)
        self.assertEqual(collection(self.dept).count(), 0)
        with SessionLocal() as db:
            self.assertIsNone(db.query(DocumentRecord).filter_by(department=self.dept).first())

    def test_stream_has_citations_and_commits_complete_pair(self):
        self.upload()
        parts = [json.loads(line) for line in self.ask(path="/chat/stream").text.splitlines()]
        self.assertEqual([p["type"] for p in parts], ["sources", "token", "token", "done"])
        self.assertEqual(parts[0]["sources"], ["policy.md"])
        messages = self.history()["messages"]
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[-1]["text"], "Correct answer [1]")
        self.assertEqual(messages[-1]["evidence"], parts[0]["evidence"])
        self.client.delete("/chat/history", headers=self.admin, params={"target_department": self.dept})
        self.assertEqual(self.history()["messages"], [])

    def test_broken_stream_is_not_saved(self):
        self.upload()
        def broken(_):
            yield "partial"
            raise RuntimeError("connection ended")
        with patch.object(model, "chat_tokens", broken):
            parts = self.ask(path="/chat/stream").text.splitlines()
            self.assertEqual(json.loads(parts[-1])["type"], "error")
            self.assertEqual(self.history()["messages"], [])
            self.assertEqual(self.ask().status_code, 503)
            self.assertEqual(self.history()["messages"], [])

    def test_latest_history_first_page(self):
        with SessionLocal() as db:
            db.add_all([ChatMessage(username="admin", department=self.dept, sender="user",
                                    content=str(i)) for i in range(105)])
            db.commit()
        first = self.history()
        self.assertEqual([r["text"] for r in first["messages"]], [str(i) for i in range(5, 105)])
        prior = self.history(before=first["next_before"])
        self.assertEqual(len(prior["messages"]), 5)
        self.assertIsNone(prior["next_before"])

    def test_file_filter(self):
        self.upload()
        doc = self.upload(b"Travel policy B: hotel cap 1040", name="hotel.txt").json()["doc_id"]
        for mode in ("search", "answer"):
            self.assertEqual(self.ask(mode, document_id=doc).json()["sources"], ["hotel.txt"])

    def test_sheet_and_csv_coordinates(self):
        table = extract_chunks("t.csv", b"ID,Amount\n001,250\n\n002,300\n")
        self.assertEqual(table[0].location, "Rows 2–4")
        self.assertIn("001", table[0].body)
        book = Workbook()
        book.active.title = "Trips"
        book.active.append(["City", "Price"])
        book.active.append(["Delhi", 7000])
        out = BytesIO()
        book.save(out)
        self.assertEqual(extract_chunks("book.xlsx", out.getvalue())[0].location, "Trips · Row 2")

    def test_production_assets(self):
        if not (Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html").exists():
            self.skipTest("Build the frontend first")
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        assets = re.findall(r'"(/assets/[^"]+)"', page.text)
        self.assertEqual(len(assets), 2)
        for url in assets:
            asset = self.client.get(url)
            self.assertEqual(asset.status_code, 200)
            self.assertGreater(len(asset.content), 1000)

    def test_invalid_password_does_not_appear_in_response(self):
        response = self.client.post("/admin/users", headers=self.admin, json={
            "username": "testperson", "password": "short123", "department": "hr"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("short123", response.text)

    def test_deactivation_revokes_a_session(self):
        user, auth = self.employee()
        path = "/admin/users/" + str(user["id"])
        self.client.patch(path, headers=self.admin, json={"is_active": False}).raise_for_status()
        self.assertEqual(self.ask(actor=auth).status_code, 401)
        self.client.patch(path, headers=self.admin, json={"is_active": True}).raise_for_status()
        self.assertEqual(self.ask(actor=auth).status_code, 401)
        self.assertEqual(self.ask(actor=self.auth(user["username"])).status_code, 200)

    def test_question_cannot_change_scope_of_follow_up(self):
        first = self.upload().json()["doc_id"]
        second = self.upload(b"office addresses", name="office.md").json()["doc_id"]
        self.ask(document_id=first, question="What is the allowance?")
        self.ask(document_id=second, question="Where is it?")
        payload = json.loads(self.generate.call_args.args[0][-1]["content"])
        self.assertEqual(payload["previous_question"], "")
        self.assertNotIn("meal allowance", str(payload))

    def test_short_keyword_and_multilingual_history(self):
        self.upload("HR contact for नोएडा is टीम A".encode(), name="bilingual.txt")
        self.upload(b"Travel through Southern Europe", name="guide.txt")
        result = self.ask("search", question="HR").json()
        self.assertEqual(result["sources"], ["bilingual.txt"])
        self.assertIn("नोएडा", self.history()["messages"][-1]["evidence"][0]["excerpt"])

    def test_samples_only_appear_for_accessible_files(self):
        _, employee = self.employee()
        from seed_demo import records
        sample = next(row for row in records() if row["tier"] == "3")
        from rag_engine import ingest_document
        with SessionLocal() as db:
            ingest_document(db, sample["filename"], b"Project,Budget\nMeridian,4800000", sample["department"], 3, "demo_loader")
        employee_view = self.client.get("/documents?target_department=finance", headers=employee).json()
        self.assertEqual(employee_view["documents"], [])
        admin_view = self.client.get("/documents?target_department=finance", headers=self.admin).json()
        self.assertIn(sample["question"], [r.get("question") for r in admin_view["documents"]])

    def test_employee_stream_search_history_and_admin(self):
        _, auth = self.employee()
        self.upload()
        for mode in ("search", "answer"):
            response = self.ask(mode, auth, path="/chat/stream")
            self.assertNotIn("450 INR", response.text)
            self.assertIn("policy.md", response.text)
            self.assertEqual(json.loads(response.text.splitlines()[0])["evidence"], [])
        self.assertNotIn("450 INR", str(self.history(auth)))
        self.assertIn("450 INR", self.ask().text)
        self.assertIn("450 INR", str(self.history()))

    def test_location_prompt_focuses_old_and_new_documents(self):
        from rag_engine import build_messages
        body = (Path(__file__).resolve().parents[2] / "examples" / "service-desk.md").read_text(encoding="utf8")
        chunks = extract_chunks("service-desk.md", body.encode())
        self.assertEqual(len(chunks), 3)
        for texts in ([body], [c.body for c in chunks]):
            refs = [{"number": i, "excerpt": t, "location": "Section 1"} for i, t in enumerate(texts, 1)]
            payload = build_messages("Where is the laptop repair desk in Noida?", "it", refs, "")[-1]["content"]
            self.assertNotIn("Section 1", payload)
            self.assertIn("B14", payload)
            self.assertNotIn("software", payload)
            self.assertNotIn("replacement", payload)

    def test_boundaries_and_fusion(self):
        pieces = list(split_text("hello world. " * 300))
        self.assertTrue(len(pieces) > 1 and max(map(len, pieces)) <= 900)
        a, b = ("1", "doc", "Page 1", "first"), ("2", "doc", "Page 2", "second")
        result = combine([[a, b], [b]], {"doc": "file.pdf"})
        self.assertEqual([r["excerpt"] for r in result], ["second", "first"])


if __name__ == "__main__":
    unittest.main()
