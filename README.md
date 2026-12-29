<<<<<<< HEAD
# Chatbot
=======
# Company Multi-Department RAG Chatbot (Ollama + FastAPI + React)

A 100% local, privacy-first internal company AI chatbot with:
- **Strict Department Isolation:** Separate ChromaDB vector collection per department (`dept_finance`, `dept_pm`, `dept_hr`, etc.).
- **Tier-Based Access Control:** Users can only retrieve documents at or below their assigned Tier (`Tier 1`, `Tier 2`, `Tier 3`).
- **Admin Control Panel:** Create/manage users, assign departments & tiers, upload PDF/Excel/CSV documents, and delete indexed files.
- **Local LLM via Ollama:** Supports real-time streaming responses with source citations and persistent chat history.

---

## Prerequisites

1. **Python 3.10+**
2. **Node.js 18+**
3. **Ollama** installed and running locally (`https://ollama.com`)

Pull the required Ollama models:
```bash
ollama pull nomic-embed-text
ollama pull llama3.1:8b
```
*(Optional: You can also use `qwen2.5:7b` by updating `CHAT_MODEL` in `backend/.env`.)*

---

## 1. Backend Setup (FastAPI)

```bash
cd backend
python -m venv venv

# Windows:
venv\Scripts\activate
# Mac / Linux:
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload --port 8000
```

- API Docs (Swagger): `http://localhost:8000/docs`
- Default Admin Credentials:
  - **Username:** `admin`
  - **Password:** `Admin@123`

*(Change `SECRET_KEY` and `DEFAULT_ADMIN_PASSWORD` in `backend/.env` before deploying.)*

---

## 2. Frontend Setup (React + Vite)

Open a new terminal:
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## Security Design

1. **Hard Department Boundary:** Every department has its own ChromaDB collection (`dept_<name>`). Normal users can never query another department's collection—the backend enforces department & tier directly from the database on every request.
2. **Vertical Tier Filter:** Documents tagged `min_tier=3` are strictly filtered out via ChromaDB metadata (`tier <= user.tier`) for Tier 1 and Tier 2 users.
3. **Instant Revocation:** Updating a user's tier or deactivating their account takes effect immediately on the next request.
>>>>>>> a237a57 (update the code)
