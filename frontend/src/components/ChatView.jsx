import { useEffect, useRef, useState } from "react";
import api, { streamChat } from "../api";

export default function ChatView({ user, departments }) {
  const isAdmin = user.role === "admin";
  const [selectedDept, setSelectedDept] = useState(isAdmin ? (departments[0] || "finance") : user.department);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef(null);

  const activeDept = isAdmin ? selectedDept : user.department;

  const loadHistory = async () => {
    try {
      const params = isAdmin ? { target_department: activeDept } : {};
      const { data } = await api.get("/chat/history", { params });
      setMessages(data.messages || []);
    } catch {
      setMessages([]);
    }
  };

  useEffect(() => {
    loadHistory();
  }, [activeDept]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const handleClear = async () => {
    const params = isAdmin ? { target_department: activeDept } : {};
    await api.delete("/chat/history", { params });
    setMessages([]);
  };

  const handleSend = async (e) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || streaming) return;

    setError("");
    setQuestion("");
    setStreaming(true);

    // Append user message and placeholder assistant bubble
    setMessages((prev) => [
      ...prev,
      { sender: "user", text: trimmed, sources: [] },
      { sender: "assistant", text: "", sources: [] },
    ]);

    try {
      await streamChat({
        question: trimmed,
        targetDepartment: isAdmin ? activeDept : null,
        onSources: (sources) => {
          setMessages((prev) => {
            const copy = [...prev];
            copy[copy.length - 1] = { ...copy[copy.length - 1], sources };
            return copy;
          });
        },
        onToken: (token) => {
          setMessages((prev) => {
            const copy = [...prev];
            const last = copy[copy.length - 1];
            copy[copy.length - 1] = { ...last, text: last.text + token };
            return copy;
          });
        },
        onError: (msg) => setError(msg),
        onDone: () => setStreaming(false),
      });
    } catch (err) {
      setError(err.message || "Failed to connect to chat server");
      setMessages((prev) => {
        const copy = [...prev];
        const last = copy[copy.length - 1];
        if (last && last.sender === "assistant" && !last.text) {
          copy[copy.length - 1] = { ...last, text: "Connection error. Please check backend & Ollama." };
        }
        return copy;
      });
    } finally {
      setStreaming(false);
    }
  };

  return (
    <div className="chat-card">
      <div className="chat-header">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <strong>Knowledge Base:</strong>
          {isAdmin ? (
            <select value={selectedDept} onChange={(e) => setSelectedDept(e.target.value)}>
              {departments.map((d) => (
                <option key={d} value={d}>
                  {d.toUpperCase()}
                </option>
              ))}
            </select>
          ) : (
            <span className="badge">{user.department.toUpperCase()}</span>
          )}
          <span className="badge badge-tier">
            {isAdmin ? "ALL TIERS (ADMIN)" : `UP TO TIER ${user.tier}`}
          </span>
        </div>

        <button className="btn-secondary btn-sm" onClick={handleClear} disabled={streaming || messages.length === 0}>
          Clear Chat
        </button>
      </div>

      {error && (
        <div className="alert alert-error" style={{ margin: "12px 16px 0" }}>
          {error}
        </div>
      )}

      <div className="chat-messages">
        {messages.length === 0 ? (
          <div className="empty-state">
            <h3>{activeDept.toUpperCase()} Department Assistant</h3>
            <p style={{ marginTop: 6, fontSize: 13 }}>
              Apne department ke uploaded PDFs, Excel sheets aur CSV data se koi bhi sawaal pucho.
            </p>
          </div>
        ) : (
          messages.map((m, idx) => (
            <div key={idx} className={`msg-row ${m.sender}`}>
              <div className="msg-bubble">
                {m.text || (streaming && idx === messages.length - 1 ? "Soch raha hai..." : "")}
              </div>
              {m.sources && m.sources.length > 0 && (
                <div className="sources-row">
                  {m.sources.map((src) => (
                    <span key={src} className="source-chip">
                      Source: {src}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      <form className="chat-input-bar" onSubmit={handleSend}>
        <input
          type="text"
          placeholder={`Ask ${activeDept.toUpperCase()} department data...`}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={streaming}
        />
        <button type="submit" className="btn-primary" disabled={streaming || !question.trim()}>
          {streaming ? "Generating..." : "Send"}
        </button>
      </form>
    </div>
  );
}
