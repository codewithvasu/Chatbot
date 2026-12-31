import { useCallback, useEffect, useState } from "react";
import api, { problem } from "./api";
import LoginPage from "./components/LoginPage";
import ChatView from "./components/ChatView";
import AdminPanel from "./components/AdminPanel";
import { Action, Brand, Icon, title } from "./components/Icons";

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [notice, setNotice] = useState("");
  const [page, setPage] = useState("chat");
  const [depts, setDepts] = useState(["finance"]);
  const [dept, setDept] = useState("finance");
  const [status, setStatus] = useState({});
  const [revision, setRevision] = useState(0);
  const [dark, setDark] = useState(() => localStorage.getItem("appearance") === "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("appearance", dark ? "dark" : "light");
  }, [dark]);
  const [menu, setMenu] = useState(false);
  const admin = user?.role === "admin";

  const signIn = useCallback(account => {
    setUser(account);
    setPage("chat");
    setDept(account.role === "admin" ? "finance" : account.department);
    setDepts([account.role === "admin" ? "finance" : account.department]);
    setNotice("");
  }, []);
  function signOut(message = "") {
    sessionStorage.removeItem("token");
    setUser(null);
    setMenu(false);
    setStatus({});
    setNotice(message);
  }
  useEffect(() => {
    const reset = () => signOut("Your session ended. Please sign in again.");
    window.addEventListener("session-expired", reset);
    const ctrl = new AbortController();
    if (sessionStorage.getItem("token")) {
      api.get("/auth/me", { signal: ctrl.signal })
        .then(({ data }) => signIn(data.user))
        .catch(err => { if (!ctrl.signal.aborted) signOut(problem(err)); })
        .finally(() => { if (!ctrl.signal.aborted) setChecking(false); });
    } else setChecking(false);
    return () => {
      ctrl.abort();
      window.removeEventListener("session-expired", reset);
    };
  }, [signIn]);

  const refresh = useCallback(() => {
    api.get("/departments").then(({ data }) => {
      setDepts(data.departments);
      setDept(d => data.departments.includes(d) ? d : data.departments[0]);
    }).catch(err => setNotice(problem(err)));
  }, []);
  useEffect(() => {
    if (!user) return;
    refresh();
    const ctrl = new AbortController();
    const check = () => api.get("/health", { signal: ctrl.signal })
      .then(({ data }) => setStatus(data))
      .catch(() => { if (!ctrl.signal.aborted) setStatus({ unreachable: true }); });
    check();
    const timer = setInterval(check, 45000);
    return () => { clearInterval(timer); ctrl.abort(); };
  }, [user, refresh, revision]);

  if (checking) return <div className="loading">Opening workspace…</div>;
  if (!user) return <LoginPage onLoginSuccess={signIn} notice={notice}/>;
  const navigate = target => { setPage(target); setMenu(false); };
  const nav = [["chat", "chat", "Assistant"], ...(admin ? [
    ["documents", "files", "Documents"], ["users", "users", "People & access"]
  ] : [])];
  const health = status.unreachable ? "Server unavailable" : status.ready ? "Models ready" :
    status.ollama_online ? "Missing model" : status.status ? "Ollama offline" : "Checking models…";

  return <div className="workspace" onKeyDown={e => { if (e.key === "Escape") setMenu(false); }}>
    {menu && <button className="scrim" aria-label="Close navigation" onClick={() => setMenu(false)}/>}
    <aside className={menu ? "sidebar open" : "sidebar"}>
      <Brand/>
      <div className="overline">Workspace</div>
      <nav>{nav.map(([id, icon, label]) =>
        <button key={id} aria-current={page === id ? "page" : undefined} onClick={() => navigate(id)}>
          <Icon name={icon}/>{label}
        </button>)}</nav>
      <div className="flexfill"/>
      <div className="model">
        {status.database && <div className="db-status"><Icon name="database" size={15}/>MySQL connected</div>}
        <strong><i className={status.ready ? "dot ready" : "dot"}/>{health}</strong>
        <span>{status.missing_models?.length ? status.missing_models.join(", ") : status.chat_model}</span>
        {!status.ready && <button onClick={() => setRevision(v => v + 1)}>Check again</button>}
      </div>
      <div className="identity"><span className="avatar">{user.username[0].toUpperCase()}</span>
        <div><strong>{user.username}</strong><small>{admin ? "Administrator" : title(user.department) + " · Tier " + user.tier}</small></div>
        <Action label="Sign out" icon="exit" onClick={() => signOut()}/>
      </div>
    </aside>
    <main className="main">
      <header><div className="mobile"><Action icon="menu" label="Open navigation" onClick={() => setMenu(true)}/></div>
        <h1>{nav.find(n => n[0] === page)?.[2]}</h1>
        <div className="flexfill"/>
        <Action label={dark ? "Use light mode" : "Use dark mode"} icon={dark ? "sun" : "moon"}
          onClick={() => setDark(v => !v)}/>
        {page === "chat" && <div className="department">
          <Icon name="book"/>{admin ? <select aria-label="Department" value={dept} onChange={e => setDept(e.target.value)}>
            {depts.map(d => <option key={d} value={d}>{title(d)}</option>)}</select> : title(dept)}
        </div>}
      </header>
      {notice && <div role="alert" className="alert">{notice}</div>}
      {page === "chat" ? <ChatView key={dept} dept={dept} admin={admin} status={status} manage={() => navigate("documents")}/> :
        admin && <AdminPanel key={page} page={page} user={user} departments={depts} dept={dept}
          refresh={refresh} limit={status.max_upload_mb || 12}/>}
    </main>
  </div>;
}
