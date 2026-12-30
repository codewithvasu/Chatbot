# Company AI

A local, department-aware document assistant built with React, FastAPI, SQLite, ChromaDB and Ollama. **Ask AI** generates an answer from retrieved passages. **Search** shows keyword matches directly, even if Ollama is stopped. Both modes enforce the same document permissions.

## Start on Windows

Use Python 3.10+ with SQLite FTS5. The tested environment used Python 3.13.5. Install and open Ollama. In PowerShell, from the extracted folder containing `run.py`, run the following commands.

```powershell
ollama list
ollama pull nomic-embed-text
ollama pull qwen2.5:3b
python run.py
```

Skip either pull if the model is already in the list. If Ollama is installed but stopped, start its desktop app or run `ollama serve` in a separate terminal. The first launch downloads Python dependencies, creates `backend/.venv`, generates a random local signing key and prompts for the initial admin password. Enter it twice. Hidden password input is normal. Use at least 10 characters and at most 72 UTF-8 bytes.

Open [Company AI](http://127.0.0.1:8000) and sign in as **admin** with that password. Stop the server with Ctrl+C. Start it again with `python run.py`. Node.js is optional for this ZIP because the React build is included. The launcher binds to loopback. To use a different port, set `$env:PORT="8010"` before starting.

## A five-minute demo

1. Open **Documents**. Upload `examples/travel-policy.csv` to Finance at tier 1.
2. Open **Assistant**, select Finance and ask “What is the hotel cap for Noida?” The example has INR 5,200 per night. Expand the citation to see the original rows.
3. Switch to **Search**, type “Mumbai” and open the passage. This works without a running model once the file has been indexed.
4. Upload `examples/time-off.md` to HR at tier 2. Create a tier 1 HR employee in **People & access**. Sign in as that employee in a separate session. The HR file should be hidden. Raise their tier to 2 and sign in again to make it visible.
5. Try “Kitne unused leave days carry over ho sakte hain?” in HR. The fictional example says four. Use the file selector to limit retrieval to one document.

All examples are fictional. Tables are retrieved as passages. Verify totals, calculations and policy interpretations against the original records.

## Configuration

Run backend commands from the backend directory. On a new installation the setup script creates `.env` from `.env.example`. Existing environment variables take priority. Keep the signing key and the data files private.

| Setting | Default | Purpose |
| --- | --- | --- |
| CHAT_MODEL | qwen2.5:3b | Change to llama3.1:8b to use the original generation model. Restart after edits. |
| EMBED_MODEL | nomic-embed-text | Keep fixed for an existing index. Changing it requires reindexing. |
| OLLAMA_URL | http://127.0.0.1:11434 | Local model service. Keep this local for internal data. |
| TOP_K | 5 | Maximum passages per answer, capped at 10. |
| MAX_UPLOAD_MB / MAX_CHUNKS | 12 / 1500 | File size and passage limits for each upload. |
| ACCESS_TOKEN_EXPIRE_HOURS | 12 | Sign-in lifetime. Changes to an account invalidate its existing tokens. |
| DEFAULT_ADMIN_USERNAME | admin | Used only when no administrator exists. |
| DATABASE_URL / CHROMA_PATH | SQLite company.db / chroma_data | Local storage relative to the backend directory. |

For unattended initial setup, supply a strong random `SECRET_KEY` of at least 32 characters and a temporary `DEFAULT_ADMIN_PASSWORD` through the process environment. Remove the bootstrap password after initial provisioning. Changing that variable later does not reset an existing password.

## Upgrade safely

The ZIP starts with empty storage. It contains no accounts, existing chat records, credentials, uploaded data or model weights. Keep the old folder intact. Back up the database and Chroma directory together while the old server is stopped.

For the cleanest upgrade, create fresh accounts and re-upload the original documents under the right departments and tiers. The new keyword index, duplicate detection and precise locations are built at upload time. If evaluating existing storage, work on a separate copy of both stores with the same embedding model, a fresh signing key and a compatible Chroma version. Do not run two servers against one Chroma directory. The server creates extra SQL tables but does not backfill old files. Old vectors may be available to semantic search only, with limited location information. Old employee answers with filename-only references are hidden because access cannot be checked by document ID. Existing passwords remain unchanged when an old database is used. Review the administrator password and rotate previously shared secrets before use.

## Development

The backend uses the original root-level API routes. For separate development servers, run the following commands in two terminals.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_admin.py
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm ci
npm run dev
```

Open [Vite](http://127.0.0.1:5173) or [API documentation](http://127.0.0.1:8000/docs). For a customized API endpoint set `VITE_API_URL` before building. After a frontend edit, use `npm run build` inside frontend and restart the backend to update the bundled app. Do not edit minified files.

### Tests

From the backend folder after setup, run the following. The first command uses deterministic model outputs and isolated SQLite and Chroma stores. The second runs a real model check with synthetic data and temporary storage.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe smoke_test.py
```

In the frontend folder, use `npm ci`, `npm test` and `npm run build`. The UI tests render components to static markup and exercise streaming. They do not drive a browser.

### API changes

- `GET /documents?target_department=finance` lists accessible file IDs and names.
- `POST /chat` and `POST /chat/stream` accept `question`, optional `target_department` (admins only), optional `document_id` and `mode` (`answer` or `search`). The original `sources` list remains. Each entry in `evidence` includes a reference number, document ID, filename, location and passage.
- The stream emits newline-delimited JSON. A successful turn has a sources event, text tokens and a final done event after persistence. Handle error events or an incomplete stream as failures.
- `GET /chat/history` returns the latest page in chronological order. Use `before=next_before` to fetch earlier messages until the cursor is null.
- `GET /health` reports model availability, keyword capability and upload size. `GET /auth/me` returns the current user. Authenticated routes use bearer tokens.

### Troubleshooting and limitations

- **Ollama offline**. Check `ollama list` and the configured host. Use **Check again** after starting the service. **Search** works on newly indexed SQLite documents. Uploading still needs the embedding model.
- **Missing reader**. Install the complete requirements in the environment running the API. Old Excel files require xlrd. CSV, text and Markdown must be UTF-8. CSV uses comma delimiters and a header row. Sheet formulas need saved results. Scanned PDFs require separate OCR.
- **Model answers**. Open the passages to verify support. A retrieved passage or a generated citation does not prove the claim is true. Complex calculations across many spreadsheet rows need separate validation. Page, row and section references apply to the indexed copy.
- **Data retention**. Answers and passages are stored locally in chat history. Removing a document hides affected answers and removes its search entries. Existing chat rows and copies already exported can still contain data. Clearing a chat deletes that user's department history. Deleting an account also deletes its history. Treat exported files as sensitive.
- **Deployment**. This project targets a local workstation. Before network deployment, review authentication, rate limits, TLS, role assignments, upload isolation, retention, backups and monitoring. Use a single process with the embedded storage setup.
