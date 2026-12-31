# Focused replies and role-based sources

## Apply to the MySQL v3 project
Stop the server and back up the project and data. Extract the update (the archive with only changed files) into the existing project folder containing run.py. Merge any custom edits first. Replace matching code and built frontend files. Keep backend/.env, .venv, MySQL and chroma_data unchanged. Start with python run.py and refresh the browser with Ctrl+F5. No database migration or re-upload is required. For a full fresh installation see README.md.

- Employees see the answer and source filenames. Search and offline fallback show matching filenames only. The server filters passage metadata from chat, streaming and history. The UI omits it from copy and export.
- Admins can expand retrieved passages by clicking their source rows. Even keyword results start collapsed.
- New Markdown, plain text and PDF indexing respects paragraph breaks. The prompt also focuses older mixed-topic blocks at question time. Source labels are shown separately from the text sent to Ollama.
- Test the IT example with “Where is the laptop repair desk in Noida?” Expect B14, second floor. Admins can inspect the source. Employees should see the filename only below the reply.
- Existing answers are not rewritten. Previously saved history and exported files can still contain source material. The model uses authorized source text internally and may quote facts in generated answers. Review permissions separately.

# Company AI 3.0 — MySQL edition

## Database and search

- Replaced the app's SQLite storage with SQLAlchemy, PyMySQL and MySQL InnoDB. The application now stores users, session versions, chat history, document records, file fingerprints and keyword-search passages in MySQL. MySQL is required. SQLite is used by the optional v2 importer to read old data. The separate Chroma vector store can still use SQLite internally.
- Replaced the SQLite FTS5 query with a MySQL FULLTEXT index and MATCH / AGAINST ranking. A scoped whole-word fallback handles short queries such as HR. Document permission filters apply before results reach the model.
- Added composite indexes for department, tier and document lookups and for a user's department-specific message history. A foreign key cascades document deletes to searchable passages. Larger reference payloads use MEDIUMTEXT.
- Configured UTF-8 (utf8mb4) throughout. Usernames remain case-sensitive. Passage search is case-insensitive. Database times use UTC.
- Added a bounded pool, connection health checks and recycling. The upload flow releases its initial read connection while the embedding model works. This can help concurrent database requests. It does not change Ollama inference speed. No comparative latency benchmark is claimed.
- Added interactive setup of a separate local database account and an optional read-only v2 import path. Existing company data is never included in the package. The importer requires an empty destination and skips old sessions.

## Interface

- The header now switches between light and dark appearance. The browser remembers your selection.
- The sidebar shows MySQL connectivity alongside model readiness.
- Document administration shows file, department and passage counts. People administration shows total, active and administrator counts. Sample records are labelled.
- The assistant suggests relevant demo questions or keywords based on files that the signed-in user can access. The suggestions remain available during the conversation. They fill the composer without sending automatically.

## Test data and checks

- Nine fictional files span Finance, HR, IT, PM, Sales and Operations. Use python run.py --seed to index them. Repeated loads skip identical content. No preconfigured user passwords are shipped.
- examples/checks.csv maps every file to its department, tier, question, keyword and expected answer. examples/TESTING.md covers permissions, negative cases, duplicate uploads and offline search.
- The backend suite uses a dedicated empty MySQL schema and real Chroma with controlled model responses. Additional tests cover short terms, Hindi content and access-filtered sample prompts. The live smoke check uses a second schema and a real Ollama model.
- The frontend tests cover stream decoding and component rendering, including the new administrative counts. These checks do not replace interactive browser testing.

## Code map

| Files | What changed |
| --- | --- |
| run.py, backend/setup_mysql.py, backend/.env.example, backend/config.py and backend/requirements.txt | Launcher, MySQL provisioning, driver and connection settings |
| backend/database.py and backend/rag_engine.py | SQL schema, pool, indexes, cleanup and keyword retrieval |
| backend/main.py and backend/chat.py | Database health and scoped question prompts |
| backend/migrate_v2.py and backend/seed_demo.py | Optional migration and fictional dataset loader |
| backend/test_database.py, backend/tests and backend/smoke_test.py | Isolated MySQL tests and live model check |
| frontend/src/App.jsx, frontend/src/components and frontend/src/index.css | Theme switch, model and database status, metrics, sample tags and suggestions |
| frontend/package files, tests and dist | Version update, markup checks and rebuilt browser assets |
| README.md and examples | Setup, migration, demo files and expected answers |

The rest of the v2 application keeps its existing local model choices, department permissions, supported document formats, answer citations, chat streaming, history and export controls.
