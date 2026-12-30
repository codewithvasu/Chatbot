# Company AI 2.0 — what changed and why

This version keeps the React/Vite frontend, FastAPI/SQLAlchemy backend, Ollama models, Chroma department collections, SQLite history and three employee access tiers. The enhanced folder is a separate copy. No original account or company record was edited.

## 1. Finding and checking answers

| Change | Reason and behavior |
| --- | --- |
| Hybrid search | The earlier query used vector neighbors alone. SQLite FTS5 now finds exact words and identifiers. Chroma still finds related meanings. Reciprocal-rank fusion combines the two ranked lists, using the sum of 1 / (60 + rank) per passage. Repeated passage text is removed. |
| File selection | A new permission-filtered document list lets a person search one file or the entire allowed department. This helps when several files discuss similar policies. |
| Direct keyword mode | Search returns actual passages without generating an answer. It works for newly indexed SQLite files while Ollama is stopped. If embedding or vector retrieval fails and keywords match, the API labels the result as a fallback. A generation failure instead offers a retry. |
| Inspectable citations | Previously only filenames were displayed. References now carry a number, filename, source location, document ID and the retrieved text. The same evidence appears in saved history. Selecting a recognized citation opens its passage. A model can still cite the wrong passage, so check important answers. |
| More focused follow-ups | The previous question can help resolve a short reference such as “What about its limit?” within the same department and file scope. Prior generated answers are excluded from the factual context to avoid repeating mistakes. |
| Grounding instructions | The prompt separates source data and instructions, asks for citations and exact units, and requests an honest response when information is absent. English, Hindi and Hinglish are supported by the prompt. |
| Local model choice | New installations use qwen2.5:3b, which passed a live check on this machine. The original llama3.1:8b remains selectable. The embedding model stays nomic-embed-text. No speed or accuracy benchmark is claimed. |

## 2. Uploads and indexing

- **PDF, CSV, XLSX and XLS** remain supported. TXT and Markdown were added. PDF citations use page numbers. Spreadsheet citations include the sheet and row range. CSV preserves leading zeros, and text uses numbered sections.
- **Chunk boundaries** prefer paragraphs, sentences and words. Table rows are grouped into small blocks and wide blocks are split. This keeps references meaningful without putting entire files into a prompt.
- **File checks** handle empty, malformed, encrypted and unsupported files, alongside file size, page, worksheet, uncompressed workbook and passage limits. This makes failures easier to diagnose.
- **Dependencies** replace pandas with the standard CSV reader and openpyxl, and explicitly include xlrd for legacy Excel. The old setup advertised XLS without declaring its reader.
- **Batch embeddings** send up to 16 texts per Ollama request. The original sent one request per passage. This reduces calls during indexing. Actual speed depends on the device and file.
- **Duplicate prevention** compares content hashes within each department, even if a file was renamed. The same bytes may still be used by a different department.
- **Failure handling** publishes a document to SQL only after all vector batches succeed. A failure rolls back SQL and attempts vector cleanup. Search also checks the active SQL document list. A failed vector cleanup on deletion is reported separately.

## 3. Access, sessions and privacy

- The server enforces the account's department and tier on both search paths, the document picker and stored evidence. Employees see only their own department in the department list. An unauthorized document ID receives an unavailable response.
- Account changes invalidate previous sessions. The API checks the account and referenced documents before sending a turn and again before saving it. A downgrade hides answers that rely on newly restricted documents. Already delivered text cannot be recalled.
- Reusing a deleted username cannot restore that account's session or history through the normal admin workflow. Account deletion also deletes that account's chat history, with an explicit warning in the UI.
- New accounts require at least ten characters and no more than 72 UTF-8 bytes. Passwords remain bcrypt hashes. Validation errors omit submitted values. Setup creates a random signing key and asks for an admin password locally. The original archive contained matching environment and example configuration files. Treat any previously shared credentials as exposed and rotate them.
- The browser now keeps the sign-in token in session storage. It responds to expired or revoked tokens by returning to sign-in. Use a dedicated browser session on a shared computer.
- The delivered archive excludes the original environment configuration, database, vectors, Git history, virtual environment, installed Node modules, caches and logs. The original ZIP was about 184 MB, largely due to machine-specific files.

## 4. Chat and administration

| Area | Change and purpose |
| --- | --- |
| Waiting for an answer | The backend sends a completion event after the question and answer commit together. A failed or truncated stream no longer writes partial model output into history. A stop request cancels the browser fetch. A turn already committed by the server can still appear on refresh. |
| Stream decoding | The browser handles UTF-8 split across reads, a final line without a newline, server errors and disconnections. Retry restores the question. |
| Long chats | The original request returned the oldest 100 rows. The new view starts with the latest 100 rows in chronological order and loads older pages on demand. |
| Chat controls | Enter sends, Shift+Enter inserts a line, and the editor grows with the draft. Added stop, retry, copy, suggested questions, confirmation before clearing and export of loaded messages with excerpts. Auto-scroll pauses while reading older content. |
| Navigation | A redesigned sign-in page and responsive sidebar separate the assistant, documents and user administration. Switching departments resets the active view and aborts pending chat requests to avoid mixed replies. |
| Administration | Search users or files by name, filter by department, add custom departments, assign tiers, disable accounts and see upload feedback. Destructive buttons include confirmations. |
| Diagnostics | The status panel distinguishes an offline server, missing models and a ready model service. It refreshes automatically and offers a manual check when unavailable. |
| Launch | A single Python command sets up the backend and serves the included React build. Vite remains available for development. Example files provide a repeatable demo without real company data. |

## 5. Code map

| File or folder | Responsibility |
| --- | --- |
| run.py, backend/setup_admin.py | Private environment, dependencies, first administrator and server startup |
| backend/config.py, .env.example, requirements.txt | Settings, model defaults, package ranges and limits |
| backend/auth.py, database.py | Password checks, session versions, duplicate metadata and SQLite search tables |
| backend/documents.py | Document readers, chunk boundaries, source locations and department validation |
| backend/ollama_client.py | Model status, batch embeddings and streamed generation |
| backend/rag_engine.py | Ingestion, cleanup, permission filtering, ranking, prompt construction and search fallback |
| backend/main.py, chat.py | Authentication, admin routes, validation, chat, history, document list and built frontend hosting |
| frontend/src/api.js, stream.js | Authenticated requests, error messages and streaming parser |
| frontend/src/App.jsx, components, index.css | Navigation, sign-in, chat, citations, controls, administration and responsive styles |
| frontend/package.json, package-lock.json, dist | Test runner, build tooling and the prebuilt browser assets |
| backend/tests, backend/smoke_test.py, frontend/tests | Offline integration checks, opt-in model check, component markup tests and stream tests |
| examples, README.md, .gitignore, THIRD_PARTY_NOTICES.txt | Demonstration data, startup and upgrade instructions, local-data exclusions and bundled dependency notices |

## 6. Verification and limits

- **19 backend tests passed** using isolated SQLite and real ChromaDB with deterministic model responses. They cover permissions, downgrades, revoked tokens, deleted users, document scope, duplicate content, indexing rollback, input validation, history, streaming, keyword fallback, ranking, table references and web asset delivery.
- **8 frontend tests passed** covering UTF-8, incomplete responses, server errors, malformed events, sign-in, chat, administration and citation rendering. The Vite production build completed.
- **Live model check passed** using Ollama, nomic-embed-text, qwen2.5:3b and ChromaDB. A synthetic CSV returned the correct Noida hotel cap of INR 5,200 with the source rows. This validates one example.
- **Additional checks** verified two distinct PDF pages and repeatable admin setup. The browser connection timed out, so visual layout and real browser interactions remain unverified. Legacy XLS parsing, an existing production database migration and a fresh internet-based package installation were not exercised.
- **Source provenance**. The attached download was unavailable. The working source came from the same-named local project archive in Downloads, with the same byte count as the attachment. The source files matched the existing extracted local project. No byte-for-byte comparison with the remote attachment was possible.
