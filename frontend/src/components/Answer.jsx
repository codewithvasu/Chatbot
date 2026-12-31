import { useState } from "react";
import { Icon } from "./Icons";

export default function Answer({ message, writing, admin = false }) {
  const refs = admin ? message.evidence || [] : [];
  const sources = message.sources || [];
  const body = admin ? message.text : message.text.replace(/\s*\[\d+\]/g, "").trim();
  const files = !refs.length && sources.length ? "Source" + (sources.length > 1 ? "s" : "") + " · " + sources.join(", ") : "";
  const [open, setOpen] = useState(null);
  const [copy, setCopy] = useState("Copy");
  const search = ["search", "fallback"].includes(message.mode);
  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText([body, ...(files ? [files] : []), ...refs.map(r =>
        "[" + r.number + "] " + r.filename + " · " + r.location + (search ? "\n" + r.excerpt : "")
      )].join("\n"));
      setCopy("Copied");
    } catch { setCopy("Select text to copy"); }
    setTimeout(() => setCopy("Copy"), 2000);
  }

  return <article className="answer">
    <div className="answer-heading"><span className="mini"><Icon name={search ? "search" : "spark"} size={16}/></span>
      {search ? "Document search" : "Company AI"}
    </div>
    <div className="prose">
      {!body && writing ? <span className="thinking">Looking through your documents…</span> :
        body.split(/(\[\d+\]|\*\*[^*\n]+\*\*)/g).map((part, i) => {
          const num = Number(part.slice(1, -1));
          if (/^\[\d+\]$/.test(part) && refs.some(r => r.number === num)) {
            return <button key={i} className="cite" onClick={() => setOpen(open === num ? null : num)}
              aria-label={"Show passage " + num}>{num}</button>;
          }
          return part.startsWith("**") && part.endsWith("**") ?
            <strong key={i}>{part.slice(2, -2)}</strong> : part;
        })}
    </div>
    {refs.length > 0 && <div className="references">
      <small>{search ? "Matching passages" : "Retrieved passages"} · {refs.length}</small>
      {refs.map(r => {
        const expanded = open === r.number;
        return <div className="passage" key={r.number}>
          <button aria-expanded={expanded} onClick={() => setOpen(expanded ? 0 : r.number)}>
            <span className="num">{r.number}</span><strong>{r.filename}</strong>
            <span>{r.location}</span><Icon name="down" size={15}/>
          </button>
          {expanded && <div className="excerpt">{r.excerpt}</div>}
        </div>;
      })}
    </div>}
    {files && <div className="file-attribution"><Icon name="doc" size={15}/><small>{files}</small></div>}
    {message.text && !writing && <button className="link" onClick={copyAnswer}>
      <Icon size={14} name={copy === "Copied" ? "check" : "copy"}/>{copy}</button>}
  </article>;
}
