import io
import json
import re
import uuid
from typing import AsyncGenerator

import chromadb
import httpx
import pandas as pd
from pypdf import PdfReader

from config import OLLAMA_URL, EMBED_MODEL, CHAT_MODEL, CHROMA_PATH

chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)


def sanitize_department(department: str) -> str:
    """Normalize department name into a safe ChromaDB collection suffix."""
    cleaned = re.sub(r"[^a-z0-9_-]", "_", department.strip().lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        raise ValueError("Invalid department name")
    return cleaned


def get_dept_collection(department: str):
    dept_key = sanitize_department(department)
    return chroma_client.get_or_create_collection(name=f"dept_{dept_key}")


def check_ollama_health() -> dict:
    try:
        res = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=5.0)
        res.raise_for_status()
        models = [m.get("name", "") for m in res.json().get("models", [])]
        return {
            "ollama_online": True,
            "chat_model": CHAT_MODEL,
            "embed_model": EMBED_MODEL,
            "installed_models": models,
        }
    except Exception as exc:
        return {
            "ollama_online": False,
            "chat_model": CHAT_MODEL,
            "embed_model": EMBED_MODEL,
            "error": str(exc),
        }


def get_embedding(text: str) -> list[float]:
    try:
        res = httpx.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": EMBED_MODEL, "prompt": text},
            timeout=60.0,
        )
        res.raise_for_status()
        return res.json()["embedding"]
    except httpx.ConnectError:
        raise RuntimeError(
            f"Ollama server ({OLLAMA_URL}) se connect nahi ho paya. Make sure Ollama chal raha hai."
        )
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Ollama embedding error ({exc.response.status_code}). Kya '{EMBED_MODEL}' pulled hai? Run: ollama pull {EMBED_MODEL}"
        )


def _split_text(text: str, chunk_size: int = 850, overlap: int = 150) -> list[str]:
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return []
    chunks = []
    step = max(chunk_size - overlap, 200)
    for start in range(0, len(text), step):
        part = text[start : start + chunk_size].strip()
        if part:
            chunks.append(part)
        if start + chunk_size >= len(text):
            break
    return chunks


def extract_chunks(filename: str, file_bytes: bytes) -> list[str]:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    chunks: list[str] = []

    if ext == "pdf":
        reader = PdfReader(io.BytesIO(file_bytes))
        for page_idx, page in enumerate(reader.pages, start=1):
            page_text = (page.extract_text() or "").strip()
            if not page_text:
                continue
            for part in _split_text(page_text):
                chunks.append(f"[File: {filename} | Page {page_idx}]\n{part}")

    elif ext in ("xlsx", "xls"):
        sheets = pd.read_excel(io.BytesIO(file_bytes), sheet_name=None)
        for sheet_name, df in sheets.items():
            df = df.dropna(how="all").fillna("")
            if df.empty:
                continue
            # Group 5 rows per chunk for compact yet accurate table retrieval
            row_lines = []
            for idx, row in df.iterrows():
                pairs = [f"{col}: {val}" for col, val in row.items() if str(val).strip() != ""]
                if pairs:
                    row_lines.append(f"Row {idx + 2}: " + " | ".join(pairs))
            for i in range(0, len(row_lines), 5):
                block = "\n".join(row_lines[i : i + 5])
                chunks.append(f"[File: {filename} | Sheet: {sheet_name}]\n{block}")

    elif ext == "csv":
        df = pd.read_csv(io.BytesIO(file_bytes)).dropna(how="all").fillna("")
        row_lines = []
        for idx, row in df.iterrows():
            pairs = [f"{col}: {val}" for col, val in row.items() if str(val).strip() != ""]
            if pairs:
                row_lines.append(f"Row {idx + 2}: " + " | ".join(pairs))
        for i in range(0, len(row_lines), 5):
            block = "\n".join(row_lines[i : i + 5])
            chunks.append(f"[File: {filename}]\n{block}")

    else:
        raise ValueError("Unsupported file format. Only PDF (.pdf), Excel (.xlsx, .xls), and CSV (.csv) are supported.")

    if not chunks:
        raise ValueError("File mein koi readable text ya data nahi mila.")
    return chunks


def ingest_document(filename: str, file_bytes: bytes, department: str, min_tier: int) -> tuple[str, int]:
    dept_key = sanitize_department(department)
    chunks = extract_chunks(filename, file_bytes)
    collection = get_dept_collection(dept_key)
    doc_id = str(uuid.uuid4())

    ids = []
    embeddings = []
    metadatas = []
    for idx, chunk in enumerate(chunks):
        ids.append(f"{doc_id}_{idx}")
        embeddings.append(get_embedding(chunk))
        metadatas.append(
            {
                "doc_id": doc_id,
                "source": filename,
                "tier": int(min_tier),
                "department": dept_key,
            }
        )

    # Batch insert into ChromaDB
    batch_size = 100
    for i in range(0, len(chunks), batch_size):
        collection.add(
            ids=ids[i : i + batch_size],
            documents=chunks[i : i + batch_size],
            embeddings=embeddings[i : i + batch_size],
            metadatas=metadatas[i : i + batch_size],
        )

    return doc_id, len(chunks)


def delete_document_vectors(department: str, doc_id: str) -> None:
    collection = get_dept_collection(department)
    if collection.count() > 0:
        collection.delete(where={"doc_id": doc_id})


def retrieve_context(question: str, department: str, user_tier: int, top_k: int = 6) -> tuple[str, list[str]]:
    collection = get_dept_collection(department)
    total = collection.count()
    if total == 0:
        return "", []

    q_embedding = get_embedding(question)
    results = collection.query(
        query_embeddings=[q_embedding],
        n_results=min(top_k, total),
        where={"tier": {"$lte": int(user_tier)}},
    )

    docs = results["documents"][0] if results and results.get("documents") else []
    metas = results["metadatas"][0] if results and results.get("metadatas") else []

    if not docs:
        return "", []

    context = "\n\n---\n\n".join(docs)
    sources = sorted({m.get("source", "Unknown") for m in metas})
    return context, sources


def build_messages(question: str, department: str, context: str, recent_history: list[dict]) -> list[dict]:
    system_prompt = (
        f"You are an internal AI assistant exclusively for the {department.upper()} department. "
        "Rules:\n"
        "1. Answer ONLY using the provided department context below.\n"
        "2. If the answer is not present in the context, clearly say: "
        "'Yeh information aapke department ke uploaded records mein available nahi hai.'\n"
        "3. Never invent numbers, policies, or cross-department facts.\n"
        "4. Reply in the same language the user used (English or Hinglish/Hindi) in a clear, direct tone."
    )

    messages = [{"role": "system", "content": system_prompt}]
    # Include up to last 4 messages for light conversational continuity
    for msg in recent_history[-4:]:
        messages.append({"role": msg["role"], "content": msg["content"]})

    messages.append(
        {
            "role": "user",
            "content": f"Department Context:\n{context}\n\nUser Question: {question}",
        }
    )
    return messages


def generate_answer(question: str, department: str, user_tier: int, recent_history: list[dict]) -> dict:
    context, sources = retrieve_context(question, department, user_tier)
    if not context:
        return {
            "answer": f"Aapke department ({department.upper()}) aur Tier {user_tier} access level mein is sawaal se related koi data available nahi hai.",
            "sources": [],
        }

    messages = build_messages(question, department, context, recent_history)
    res = httpx.post(
        f"{OLLAMA_URL}/api/chat",
        json={"model": CHAT_MODEL, "stream": False, "messages": messages},
        timeout=180.0,
    )
    res.raise_for_status()
    return {
        "answer": res.json()["message"]["content"],
        "sources": sources,
    }


async def stream_answer(
    question: str,
    department: str,
    user_tier: int,
    recent_history: list[dict],
) -> AsyncGenerator[dict, None]:
    context, sources = retrieve_context(question, department, user_tier)
    if not context:
        fallback = (
            f"Aapke department ({department.upper()}) aur Tier {user_tier} access level mein "
            "is sawaal se related koi data available nahi hai."
        )
        yield {"type": "sources", "sources": []}
        yield {"type": "token", "content": fallback}
        yield {"type": "done"}
        return

    yield {"type": "sources", "sources": sources}
    messages = build_messages(question, department, context, recent_history)

    async with httpx.AsyncClient(timeout=180.0) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_URL}/api/chat",
            json={"model": CHAT_MODEL, "stream": True, "messages": messages},
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                data = json.loads(line)
                token = data.get("message", {}).get("content", "")
                if token:
                    yield {"type": "token", "content": token}
                if data.get("done"):
                    break

    yield {"type": "done"}
