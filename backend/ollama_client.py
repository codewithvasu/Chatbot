"""Small client for Ollama's batch embeddings, model list and streaming chat."""
import json
import math

import httpx

from config import OLLAMA_URL, EMBED_MODEL, CHAT_MODEL


def health():
    status = {"ollama_online": False, "ready": False, "chat_model": CHAT_MODEL,
              "embed_model": EMBED_MODEL, "missing_models": []}
    try:
        response = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=3, trust_env=False)
        response.raise_for_status()
        installed = {m["name"].removesuffix(":latest") for m in response.json()["models"]}
        missing = [m for m in (EMBED_MODEL, CHAT_MODEL) if m.removesuffix(":latest") not in installed]
        status.update(ollama_online=True, ready=not missing, missing_models=missing)
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return status


def embed(texts):
    try:
        response = httpx.post(f"{OLLAMA_URL}/api/embed",
                              json={"model": EMBED_MODEL, "input": texts, "truncate": False},
                              trust_env=False, timeout=httpx.Timeout(120, connect=4))
        response.raise_for_status()
        vectors = response.json()["embeddings"]
        if len(vectors) != len(texts) or not all(
            v and len(v) == len(vectors[0]) and all(math.isfinite(n) for n in v) for v in vectors
        ):
            raise ValueError("Invalid embedding batch")
        return vectors
    except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError) as exc:
        raise RuntimeError(f"Embedding failed. Check Ollama and the {EMBED_MODEL} model.") from exc


def chat_tokens(messages):
    body = {"model": CHAT_MODEL, "stream": True, "messages": messages,
            "options": {"temperature": 0.15, "num_predict": 768, "num_ctx": 4096}}
    try:
        with httpx.stream("POST", f"{OLLAMA_URL}/api/chat", json=body, trust_env=False,
                          timeout=httpx.Timeout(180, connect=5)) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.strip():
                    continue
                event = json.loads(line)
                if event.get("error"):
                    raise ValueError("Model failed")
                token = event.get("message", {}).get("content", "")
                if token:
                    if not isinstance(token, str):
                        raise ValueError("Invalid content")
                    yield token
                if event.get("done") is True:
                    if event.get("done_reason") == "length":
                        raise RuntimeError("The answer reached its length limit. Try a narrower question.")
                    return
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        raise RuntimeError(f"Generation failed. Check Ollama and the {CHAT_MODEL} model.") from exc
    raise RuntimeError("Ollama disconnected before completing the answer. Please retry.")
