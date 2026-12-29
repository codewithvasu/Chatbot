import axios from "axios";

export const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

const api = axios.create({
  baseURL: API_BASE,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/**
 * Streams NDJSON chunks from /chat/stream with Authorization header.
 */
export async function streamChat({ question, targetDepartment, onSources, onToken, onDone, onError }) {
  const token = localStorage.getItem("token");
  const response = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      question,
      target_department: targetDepartment || null,
    }),
  });

  if (!response.ok) {
    let errText = "Chat request failed";
    try {
      const errJson = await response.json();
      errText = errJson.detail || errText;
    } catch {
      // ignore parse error
    }
    throw new Error(errText);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const line of lines) {
      if (!line.trim()) continue;
      const evt = JSON.parse(line);
      if (evt.type === "sources" && onSources) onSources(evt.sources || []);
      else if (evt.type === "token" && onToken) onToken(evt.content || "");
      else if (evt.type === "error" && onError) onError(evt.message || "Unknown stream error");
      else if (evt.type === "done" && onDone) onDone();
    }
  }
}

export default api;
