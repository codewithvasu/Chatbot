import { useState } from "react";
import { Icon } from "./Icons";

export default function Answer({ message, writing }) {
  const refs = message.evidence || [];
  const [open, setOpen] = useState(null);
  const [copy, setCopy] = useState("Copy");
  const search = ["search", "fallback"].includes(message.mode);
  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText([message.text, ...refs.map(r =>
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
      {!message.text && writing ? <span className="thinking">Looking through your documents…</span> :
        message.text.split(/(\[\d+\]|\*\*[^*\n]+\*\*)/g).map((part, i) => {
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
        const expanded = open === r.number || (open === null && search && r.number === 1);
        return <div className="passage" key={r.number}>
          <button aria-expanded={expanded} onClick={() => setOpen(expanded ? 0 : r.number)}>
            <span className="num">{r.number}</span><strong>{r.filename}</strong>
            <span>{r.location}</span><Icon name="down" size={15}/>
          </button>
          {expanded && <div className="excerpt">{r.excerpt}</div>}
        </div>;
      })}
    </div>}
    {!refs.length && message.sources?.length > 0 && <small>{message.sources.join(", ")}</small>}
    {message.text && !writing && <button className="link" onClick={copyAnswer}>
      <Icon size={14} name={copy === "Copied" ? "check" : "copy"}/>{copy}</button>}
  </article>;
}
