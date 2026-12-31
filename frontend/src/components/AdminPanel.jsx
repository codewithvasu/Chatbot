import { useEffect, useState } from "react";
import api, { problem } from "../api";
import { Action, Icon, title } from "./Icons";

function Tier({ value, update, label, disabled }) {
  return <select name="tier" aria-label={label} disabled={disabled} value={value}
    onChange={update ? e => update(Number(e.target.value)) : undefined}>
    {[1, 2, 3].map(n => <option key={n} value={n}>Tier {n}</option>)}
  </select>;
}

function Department({ departments, dept }) {
  const [value, setValue] = useState(dept);
  return <>
    <label>Department<select name="department" value={value} onChange={e => setValue(e.target.value)}>
      {departments.map(d => <option value={d} key={d}>{title(d)}</option>)}
      <option value="*">+ New department</option>
    </select></label>
    {value === "*" && <label>New department<input name="custom" required maxLength="57" placeholder="e.g. Support"/></label>}
  </>;
}

export default function AdminPanel({ page, user, departments, dept, refresh, limit }) {
  const docs = page === "documents";
  const [list, setList] = useState([]);
  const [version, setVersion] = useState(0);
  const [filter, setFilter] = useState("");
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [role, setRole] = useState("user");
  const [deptFilter, setDeptFilter] = useState("");
  const [formKey, setFormKey] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    api.get("/admin/" + page, {signal: ctrl.signal})
      .then(({ data }) => setList(data[page]))
      .catch(err => { if (!ctrl.signal.aborted) setNotice({error: true, text: problem(err)}); })
      .finally(() => { if (!ctrl.signal.aborted) setLoading(false); });
    return () => ctrl.abort();
  }, [page, version]);

  async function action(request, reset = false) {
    if (busy) return;
    setBusy(true);
    setNotice(null);
    try {
      const { data } = await request();
      setNotice({ text: data.message, error: data.cleaned === false });
      if (reset) {
        setFormKey(k => k + 1);
        setRole("user");
        setDeptFilter("");
        setFilter("");
      }
      setVersion(v => v + 1);
      refresh();
    } catch (err) {
      setNotice({ error: true, text: problem(err) });
    } finally { setBusy(false); }
  }

  function submit(e) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const department = data.get("department") === "*" ? data.get("custom").trim() : data.get("department");
    if (role === "user" && !department) return setNotice({error: true, text: "Enter a department name."});
    if (docs) {
      if (data.get("file").size > limit * 1024 ** 2) return setNotice({error: true, text: "Maximum file size is " + limit + " MB."});
      data.set("department", department);
      data.set("min_tier", data.get("tier"));
      data.delete("tier");
      data.delete("custom");
      action(() => api.post("/admin/upload", data, { timeout: 0 }), true);
    } else {
      action(() => api.post("/admin/users", {
        username: data.get("username"), password: data.get("password"), role,
        department: role === "admin" ? "all" : department, tier: Number(data.get("tier") || 1)
      }), true);
    }
  }

  function remove(item) {
    const message = docs ? "Remove " + item.filename + " from " + title(item.department) + "?" :
      "Permanently delete " + item.username + " and all their chat history?";
    if (window.confirm(message)) action(() => api.delete("/admin/" + page + "/" + (item.doc_id || item.id)));
  }

  function change(item, values) {
    action(() => api.patch("/admin/users/" + item.id, values));
  }

  const rows = list.filter(item => (!deptFilter || item.department === deptFilter) &&
    (item.filename || item.username).toLowerCase().includes(filter.toLowerCase().trim()));
  const headings = docs ? ["File", "Department", "Min. tier", "Passages", "Added by", "Actions"] :
    ["Username", "Department", "Access", "Status", "Actions"];

  const stats = docs ? [
    ["Documents", list.length, "files"],
    ["Departments", new Set(list.map(d => d.department)).size, "book"],
    ["Indexed passages", list.reduce((n,d) => n + d.chunk_count, 0), "doc"]
  ] : [
    ["Accounts", list.length, "users"],
    ["Active", list.filter(u => u.is_active).length, "check"],
    ["Administrators", list.filter(u => u.role === "admin").length, "shield"]
  ];
  return <section className="admin"><div className="admin-body">
    <div className="metrics">{stats.map(([label, value, icon]) =>
      <div key={label}><span><Icon name={icon} size={20}/></span>
        <div><small>{label}</small><strong>{loading ? "…" : value.toLocaleString()}</strong></div>
      </div>)}</div>
    <div className="card">
      <h2>{docs ? "Add a document" : "Create an account"}</h2>
      <p>{docs ? "PDF, Excel, CSV, TXT or Markdown · Up to " + limit + " MB. Indexing requires the embedding model." :
        "Employees can read documents at their tier and below. Administrators can access all departments."}</p>
      <form onSubmit={submit} key={formKey}>
        <fieldset className="grid" disabled={busy}>
          {docs ? <label className="wide">Choose a file<input type="file" name="file" required accept=".pdf,.xlsx,.xls,.csv,.txt,.md"/></label> : <>
            <label>Username<input name="username" minLength={2} maxLength={80} required autoComplete="off"/></label>
            <label>Password<input name="password" type="password" minLength={10} maxLength={72} required autoComplete="new-password" placeholder="10+ characters"/></label>
            <label>Role<select value={role} onChange={e => setRole(e.target.value)}>
              <option value="user">Employee</option><option value="admin">Administrator</option>
            </select></label>
          </>}
          {role !== "admin" && <>
            <Department departments={departments} dept={dept}/>
            <label>{docs ? "Minimum tier" : "Access tier"}<Tier label="Tier"/></label>
          </>}
          <button className="primary"><Icon name="plus"/>{busy ? "Working…" : docs ? "Upload & index" : "Create user"}</button>
        </fieldset>
      </form>
    </div>
    {notice && <div className={notice.error ? "alert" : "alert success"} role="status">
      {notice.text}<Action icon="close" label="Dismiss" onClick={() => setNotice(null)}/></div>}
    <div className="card">
      <div className="listhead">
        <h2>{docs ? "Indexed documents" : "Accounts"} <small>{rows.length}</small></h2>
        <input type="search" aria-label="Search by name" value={filter} placeholder={docs ? "Find a file" : "Find a person"} onChange={e => setFilter(e.target.value)}/>
        <select aria-label="Filter by department" value={deptFilter} onChange={e => setDeptFilter(e.target.value)}>
          <option value="">All departments</option>
          {departments.map(d => <option value={d} key={d}>{title(d)}</option>)}
        </select>
        <Action icon="retry" label="Refresh" disabled={busy} onClick={() => setVersion(v => v + 1)}/>
      </div>
      <div className="table-wrap"><table>
        <thead><tr>{headings.map(h => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.map(item => <tr key={item.id}>
          <td><strong>{item.filename || item.username}</strong>
            {docs && item.uploaded_by === "demo_loader" && <span className="sample-tag">Sample</span>}</td>
          <td>{title(item.department)}</td>
          {docs ? <><td>Tier {item.min_tier}</td><td>{item.chunk_count}</td><td>{item.uploaded_by}</td></> :
            <><td>{item.role === "admin" ? "Admin" :
              <Tier value={item.tier} label={"Tier for " + item.username} disabled={busy}
                update={tier => change(item, {tier})}/>}</td>
            <td><span className={item.is_active ? "active" : "disabled"}>{item.is_active ? "Active" : "Disabled"}</span></td></>}
          <td><div className="actions">{!docs && item.id !== user.id &&
            <button className="link" disabled={busy} onClick={() => change(item, { is_active: !item.is_active })}>
              {item.is_active ? "Disable" : "Enable"}</button>}
            {docs || item.id !== user.id ? <Action label={"Delete " + (item.filename || item.username)} icon="trash" disabled={busy} onClick={() => remove(item)}/> : "You"}
          </div></td>
        </tr>)}</tbody>
      </table></div>
      {!rows.length && <p className="no-rows">{loading ? "Loading…" : "No matching records."}</p>}
    </div>
  </div></section>;
}
