const icons = {
  moon: "M21 13A9 9 0 1 1 11 3a8 8 0 0 0 10 10Z",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
  database: "M4 6a8 3 0 1 0 16 0A8 3 0 1 0 4 6M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0",
  chat: "M20 15a3 3 0 0 1-3 3H9l-6 3V6a3 3 0 0 1 3-3h11a3 3 0 0 1 3 3z M7 9h9M7 13h5",
  files: "M3 19V5h7l2 3h9v11zM3 10h18",
  users: "M14 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M3 21v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2M17 5q5 3 0 6M19 15q3 1 3 5",
  book: "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  doc: "M5 3h9l5 5v13H5z M14 3v6h5M9 13h6M9 17h4",
  exit: "M10 4H4v16h6M9 12h12m-5-5 5 5-5 5",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  send: "M12 20V4M5 11l7-7 7 7",
  stop: "M6 6h12v12H6z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
  spark: "M10 4q1 9 8 9-7 1-8 9-1-8-8-9 7-1 8-9ZM19 2v6m-3-3h6",
  close: "m6 6 12 12M6 18 18 6",
  trash: "M3 6h18m-12 0V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  copy: "M9 9h11v12H9zM5 15H3V3h11v2",
  down: "M5 9l7 7 7-7",
  shield: "M12 2 4 5v6q0 7 8 11 8-4 8-11V5zM8 12l3 3 5-6",
  check: "M4 12l5 5L20 6",
  retry: "M4 11a8 8 0 1 1 2 7M4 5v6h6",
  menu: "M3 6h18M3 12h18M3 18h18",
  eye: "M2 12q10-15 20 0-10 15-20 0ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  download: "M4 16v4h16v-4M12 3v12m-5-5 5 5 5-5",
  plus: "M4 12h16M12 4v16"
};

export function Icon({ name, size = 18 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill={name === "stop" ? "currentColor" : "none"}
    stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={icons[name]}/>
  </svg>;
}

export function Brand() {
  return <div className="brand"><svg width="34" height="34" viewBox="0 0 36 36" aria-hidden="true">
    <rect width="36" height="36" rx="10" fill="#d4f592"/>
    <path fill="#153e35" d="M7 9q7-1 10 4v15q-3-5-10-5zm12 4q3-5 10-4v14q-7 0-10 5z"/>
  </svg>Company AI</div>;
}

export function Action({ icon, label, ...rest }) {
  return <button type="button" className="iconbtn" aria-label={label} title={label} {...rest}>
    <Icon name={icon}/></button>;
}

export function title(name) {
  if (!name) return "";
  return name.length <= 3 ? name.toUpperCase() :
    name.replace(/[_-]/g, " ").replace(/\b[a-z]/g, c => c.toUpperCase());
}
