import { useEffect, useRef, useState } from "react";
import api, { problem, streamChat } from "../api";
import Answer from "./Answer";
import { Action, Icon, title } from "./Icons";

function exportChat(rows, dept, admin) {
  const contents = rows.map(m => [
    (m.sender === "user" ? "You" : "Company AI") + "\n" + m.text,
    ...(admin ? [] : m.sources || []),
    ...(admin ? m.evidence || [] : []).map(r => "[" + r.number + "] " + r.filename + " · " + r.location + "\n" + r.excerpt)
  ].join("\n")).join("\n\n");
  const url = URL.createObjectURL(new Blob([contents], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = dept + "-chat.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ChatView({ dept, admin, status, manage }) {
  const [rows, setRows] = useState([]);
  const [docs, setDocs] = useState([]);
  const [doc, setDoc] = useState("");
  const [before, setBefore] = useState(null);
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState("answer");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("loading");
  const [retry, setRetry] = useState(null);
  const [version, setVersion] = useState(0);
  const stream = useRef(null);
  const pane = useRef(null);
  const follow = useRef(true);
  const input = useRef(null);
  const params = { target_department: dept };
  const writing = busy === "writing";
  const offline = status.status && !status.ready;
  const selected = docs.find(d => d.doc_id === doc);

  useEffect(() => {
    const ctrl = new AbortController();
    const opts = { params: { target_department: dept }, signal: ctrl.signal };
    setBusy("loading");
    setError("");
    Promise.all([api.get("/documents", opts), api.get("/chat/history", opts)]).then(([files, history]) => {
      if (ctrl.signal.aborted) return;
      setDocs(files.data.documents);
      setRows(history.data.messages);
      setBefore(history.data.next_before);
      setDoc("");
      setBusy("");
    }).catch(err => {
      if (!ctrl.signal.aborted) { setError(problem(err)); setBusy("failed"); }
    });
    return () => { ctrl.abort(); stream.current?.abort(); };
  }, [dept, version]);
  useEffect(() => {
    if (offline && status.keyword_search) setMode("search");
  }, [offline, status.keyword_search]);
  useEffect(() => {
    if (pane.current && follow.current) pane.current.scrollTop = pane.current.scrollHeight;
  }, [rows, busy]);
  useEffect(() => {
    if (input.current) {
      input.current.style.height = "auto";
      input.current.style.height = Math.min(input.current.scrollHeight, 150) + "px";
    }
  }, [question]);

  async function older() {
    setBusy("older");
    setError("");
    try {
      const { data } = await api.get("/chat/history", { params: { ...params, before } });
      const oldHeight = pane.current.scrollHeight;
      follow.current = false;
      setRows(old => [...data.messages, ...old]);
      setBefore(data.next_before);
      requestAnimationFrame(() => {
        if (pane.current) pane.current.scrollTop += pane.current.scrollHeight - oldHeight;
      });
    } catch (e) { setError(problem(e)); }
    finally { setBusy(""); }
  }

  async function clear() {
    if (!window.confirm("Permanently clear all your " + title(dept) + " chat history?")) return;
    setBusy("clearing");
    try {
      await api.delete("/chat/history", { params });
      setRows([]); setBefore(null); setError(""); setRetry(null);
    } catch (e) { setError(problem(e)); }
    finally { setBusy(""); }
  }

  async function send(text = question) {
    const q = text.trim();
    if (busy || !q || stream.current) return;
    const ctrl = new AbortController();
    stream.current = ctrl;
    setQuestion("");
    setError("");
    setRetry(null);
    setBusy("writing");
    follow.current = true;
    setRows(old => [...old, {sender: "user", text: q}, {sender: "assistant", text: "", mode}]);
    try {
      await streamChat({ question: q, mode, target_department: dept, document_id: doc || null },
        ctrl.signal, event => {
          if (ctrl.signal.aborted) return;
          setRows(old => {
            const last = old.at(-1);
            const update = event.type === "token" ? {text: last.text + event.content} : event;
            return [...old.slice(0, -1), { ...last, ...update }];
          });
        });
    } catch (err) {
      setRows(old => old.slice(0, -2));
      setQuestion(q);
      setRetry(q);
      setError(ctrl.signal.aborted ? "Stopped. Your question is ready to edit." : problem(err));
    } finally {
      stream.current = null;
      setBusy("");
      requestAnimationFrame(() => input.current?.focus());
    }
  }

  function suggest(q) {
    setQuestion(q);
    input.current?.focus();
  }
  const samplePrompts = (selected ? [selected] : docs)
    .map(d => mode === "search" ? d.keyword : d.question).filter(Boolean);
  const generic = mode === "search" ? ["Travel allowance", "Approval deadline", "Reimbursement"] :
    ["Summarize the main points.", "Which dates and deadlines are mentioned?", "What needs approval?"];

  const examples = [...new Set([...samplePrompts, ...generic])].slice(0, 3);
  return <section className="chat">
    <div className="tools">
      <div className="scope"><Icon name="files" size={17}/>
        <select aria-label="Search a document" disabled={!!busy} value={doc} onChange={e => setDoc(e.target.value)}>
          <option value="">All documents ({docs.length})</option>
          {docs.map(d => <option key={d.doc_id} value={d.doc_id}>{d.filename}</option>)}
        </select>
      </div>
      <div className="flexfill"/>
      <Action icon="download" label={admin ? "Export loaded messages and excerpts" : "Export messages and filenames"} disabled={!!busy || !rows.length} onClick={() => exportChat(rows, dept, admin)}/>
      <Action icon="trash" label="Clear department chat" disabled={!!busy || (!rows.length && !before)} onClick={clear}/>
    </div>
    <div className="conversation" aria-label="Chat history" role="log" aria-busy={!!busy} ref={pane} onScroll={e => {
      const p = e.currentTarget;
      follow.current = p.scrollHeight - p.clientHeight - p.scrollTop < 70;
    }}>
      <div className="thread">
        {before && <button className="link earlier" disabled={!!busy} onClick={older}>Load earlier messages</button>}
        {busy === "loading" ? <div className="loading">Loading your documents…</div> :
          !rows.length && busy !== "failed" && <div className="empty">
            <div className="hero-icon"><Icon name={mode === "answer" ? "spark" : "search"} size={32}/></div>
            <div className="overline">{title(dept)} assistant</div>
            <h2>{!docs.length ? "No documents yet" : mode === "answer" ? "What would you like to know?" : admin ? "Find the right passage" : "Find a document"}</h2>
            <p>{!docs.length ? (admin ? "Add a document to start asking questions." : "Ask your administrator to share documents with your department and tier.") :
              selected ? "Searching " + selected.filename : mode === "search" ?
              (admin ? "Search indexed text by keyword." : "Search for files by keyword.") :
              (admin ? "Ask in English, Hindi or Hinglish. Open a passage to check the answer." : "Ask in English, Hindi or Hinglish.")}</p>
            {!docs.length && admin && <button className="primary" onClick={manage}><Icon name="plus"/>Add a document</button>}
            {!!docs.length && <div className="suggestions">{examples.map(q =>
              <button key={q} onClick={() => suggest(q)}>{q}<Icon name="arrow" size={16}/></button>)}</div>}
          </div>}
        {rows.map((m, i) => m.sender === "user" ?
          <div className="question" key={m.id || "q" + i}>{m.text}</div> :
          <Answer admin={admin} key={m.id || "a" + i} message={m} writing={writing && i === rows.length - 1}/>)}
      </div>
    </div>
    <div className="composer-area">
      {rows.length > 0 && samplePrompts.length > 0 && !busy &&
        <div className="quick-prompts" aria-label="Sample questions">
          {samplePrompts.map(q => <button key={q} title={q} onClick={() => suggest(q)}>{q}</button>)}
        </div>}
      {error && <div className="alert" role="alert">{error}
        {busy === "failed" ? <button className="link" onClick={() => setVersion(v => v + 1)}>Reload</button> :
          retry && <button className="link" onClick={() => send(retry)}><Icon name="retry"/>Retry</button>}</div>}
      <form className="composer" onSubmit={e => { e.preventDefault(); send(); }}>
        <textarea rows="1" ref={input} aria-label="Question" maxLength={2000} disabled={!!busy || !docs.length}
          placeholder={mode === "search" ? "Search for a phrase or reference…" : "Ask about " + title(dept) + " documents…"}
          value={question} onChange={e => {setQuestion(e.target.value); setRetry(null); setError("");}}
          onKeyDown={e => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); }
          }}/>
        <div className="compose-actions">
          <div className="switch">{[["answer", "spark", "Ask AI"], ["search", "search", "Search"]].map(([key, icon, label]) =>
            <button key={key} type="button" aria-pressed={mode === key}
              disabled={!!busy || (key === "search" && status.keyword_search === false)}
              onClick={() => setMode(key)}><Icon name={icon} size={16}/>{label}</button>)}</div>
          <div className="flexfill"/>
          {question.length > 1750 && <small>{question.length}/2000</small>}
          {writing ? <button type="button" className="send" aria-label="Stop" onClick={() => stream.current?.abort()}><Icon name="stop"/></button> :
            <button className="send" aria-label="Send question" disabled={!!busy || !question.trim() || !docs.length}><Icon name="send" size={21}/></button>}
        </div>
      </form>
      <small className="hint">{offline ? "AI unavailable. Check Ollama and the selected models." :
        mode === "search" ? "Keyword search uses the MySQL full-text index." : "Check important details against the original document."}</small>
    </div>
  </section>;
}
