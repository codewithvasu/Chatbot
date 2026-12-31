# Focused replies and role-based sources

## Apply to the MySQL v3 project
Stop the server and back up the project and data. Extract the update (the archive with only changed files) into the existing project folder containing run.py. Merge any custom edits first. Replace matching code and built frontend files. Keep backend/.env, .venv, MySQL and chroma_data unchanged. Start with python run.py and refresh the browser with Ctrl+F5. No database migration or re-upload is required. For a full fresh installation see README.md.

- Employees see the answer and source filenames. Search and offline fallback show matching filenames only. The server filters passage metadata from chat, streaming and history. The UI omits it from copy and export.
- Admins can expand retrieved passages by clicking their source rows. Even keyword results start collapsed.
- New Markdown, plain text and PDF indexing respects paragraph breaks. The prompt also focuses older mixed-topic blocks at question time. Source labels are shown separately from the text sent to Ollama.
- Test the IT example with “Where is the laptop repair desk in Noida?” Expect B14, second floor. Admins can inspect the source. Employees should see the filename only below the reply.
- Existing answers are not rewritten. Previously saved history and exported files can still contain source material. The model uses authorized source text internally and may quote facts in generated answers. Review permissions separately.

# Company AI • MySQL edition

Run a department-aware chatbot locally with MySQL, FastAPI, ChromaDB, Ollama and React. The built frontend is included. See CHANGES.md for the differences from the SQLite edition.

## Quick start on Windows

1. Extract this entire ZIP into a new folder. Start MySQL Server 8.0 or later and the Ollama desktop app. The app requires Python 3.10+ and a working MySQL server, even when using keyword-only search. Workbench is optional.
2. Open PowerShell in the folder containing run.py. Check which models are present.

```powershell
ollama list
```

If missing, download the two models.

```powershell
ollama pull nomic-embed-text
ollama pull qwen2.5:3b
```

3. For a demo with nine fictional files, run the following.

```powershell
python run.py --seed
```

For an empty installation, use `python run.py`. To import an existing enhanced v2 installation, follow the migration section **before the first launch**.

4. The launcher creates backend/.venv and installs packages on first use. The install requires access to a package repository. Enter the local MySQL port (default 3306), the MySQL administrator name (default root) and the MySQL password in the local terminal. Password input is hidden. You never need to send either password to anyone.
5. The setup script provisions a fresh company_ai database and a randomly named, schema-scoped local MySQL account. It stores only the generated application connection in backend/.env. Choose a separate password for your chatbot administrator when prompted. Use at least 10 characters and at most 72 UTF-8 bytes. Setup creates a random signing key.
6. Wait for the server to start, open [Company AI](http://127.0.0.1:8000) and sign in as **admin** with the chatbot password. Set the department to Finance. Ask “What is the Noida hotel cap per night?” The demo says INR 5,200. Admins can expand the source row.
7. Stop with Ctrl+C. Use `python run.py` for subsequent starts. The demo loader is optional and skips duplicate content. Running it again also restores any sample file you previously removed.

## What to test

- See examples/TESTING.md for the walkthrough and examples/checks.csv for nine questions, keywords and expected values. These files are the answer key. Do not index them.
- In the assistant, try **Ask AI**, then **Search**. Use the selector to restrict results to one document. In Search mode, the sample buttons insert keywords instead of questions. Selecting a prompt fills the composer for review.
- New uploads and initial sample indexing require the embedding model. Search works after indexing even if the models are offline. AI answers need both models.
- In **People & access** create tier 1, 2 and 3 Finance users to test the permissions. No demo logins or default passwords are distributed. The demo documents are accessible to authorized employees, so use a separate demo environment.

## Bringing your existing enhanced v2 data over

This is optional. The download includes no private records. The importer supports the enhanced v2 schema, with company.db and chroma_data in the old backend folder. It checks that all destination application tables are empty. For v1, use a fresh installation and re-upload source files instead.

1. Stop the old server and back up its complete backend folder. Use the same embedding model as before. Work with a backup, never a running database.
2. In a fresh copy of this project, before any regular startup, run the following, replacing the sample path with your backup folder.

```powershell
python run.py --migrate-from "C:\backup\company-rag-chatbot\backend"
```

3. The script reads SQLite in read-only mode, imports users, password hashes, documents, fingerprints, chat and searchable passages into MySQL, and copies the Chroma folder to a fresh destination. It skips old session versions. Sign in again with the existing account. Check the document counts and known questions before relying on the new copy.
4. Keep your backup. The filesystem copy and MySQL commit cannot form one atomic transaction. If migration fails, inspect the destination before retrying. Use a fresh empty target and a new Chroma directory. No source cleanup is performed.

## Use an existing MySQL application login

If your MySQL administrator creates the schema and user for you, copy backend/.env.example to backend/.env and set DATABASE_URL before first launch. Use a dedicated empty schema and a database-scoped application account. Permissions used are SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX and REFERENCES. Do not put the root account in this file.

```dotenv
DATABASE_URL=mysql+pymysql://company_user:URL_ENCODED_PASSWORD@127.0.0.1:3306/company_ai
```

URL-encode special password characters. Keep .env private. The default setup refuses to replace an existing company_ai database. If provisioning was interrupted, MySQL may have retained the database or account because DDL auto-commits. Configure an appropriate login for that empty database or use a different empty schema. No setup command drops a database.

## Configuration and development

| Setting | Default | What it controls |
| --- | --- | --- |
| DB_POOL_SIZE / DB_MAX_OVERFLOW | 5 / 5 | Steady and additional pooled connections per process |
| OLLAMA_URL | http://127.0.0.1:11434 | Local model server |
| CHAT_MODEL | qwen2.5:3b | Generation model. llama3.1:8b is also configurable. |
| EMBED_MODEL | nomic-embed-text | Do not change for an existing vector index. |
| CHROMA_PATH | ./chroma_data | Persistent vector files relative to backend |
| TOP_K | 5 | Maximum retrieved passages, capped at 10 |
| MAX_UPLOAD_MB / MAX_CHUNKS | 12 / 1500 | Size and passage limits per upload |
| ACCESS_TOKEN_EXPIRE_HOURS | 12 | Session lifetime |

The launcher serves the React build and API on loopback. Set PORT before running to change the default 8000. API documentation is available at [Swagger](http://127.0.0.1:8000/docs). Use one API process per local Chroma folder. For development, run `npm ci`, `npm test` and `npm run dev` in frontend. After edits run `npm run build` and restart the backend. The development frontend defaults to port 5173 and uses VITE_API_URL when set.

Use a fresh disposable MySQL database for each backend test run. Its name must start with company_ai_test_ and it must contain no tables. The suite leaves that test schema populated for inspection. Define TEST_DATABASE_URL in the terminal with the same connection format as DATABASE_URL, targeting the test schema. From backend run the following.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For a live model test, point TEST_DATABASE_URL to a **second** empty test schema, start Ollama and run `.\.venv\Scripts\python.exe smoke_test.py`. No real company data is required.

## Limitations

- MySQL manages application data and keyword search. ChromaDB remains the separate vector store and can maintain its own internal SQLite files. Do not remove them.
- Pooling and indexes address database work. Model generation, embedding and disk speed can dominate total latency. Benchmark with your workload before drawing performance conclusions.
- MySQL tokenization, stop words and ranking differ from SQLite FTS5. For a single short word missed by full-text search, the app uses a department-scoped whole-word fallback.
- Keep the service local until deployment controls, backups and access policies have been reviewed. Scanned PDFs need OCR. Treat exported chats and vector files as sensitive.
