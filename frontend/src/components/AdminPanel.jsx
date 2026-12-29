import { useEffect, useState } from "react";
import api from "../api";

export default function AdminPanel({ departments, onDepartmentsChanged }) {
  const [subTab, setSubTab] = useState("documents");
  const [users, setUsers] = useState([]);
  const [docs, setDocs] = useState([]);
  const [filterDept, setFilterDept] = useState("");
  const [notice, setNotice] = useState({ type: "", text: "" });
  const [uploading, setUploading] = useState(false);

  // Create User Form
  const [newUser, setNewUser] = useState({
    username: "",
    password: "",
    department: "finance",
    customDept: "",
    tier: 1,
    role: "user",
  });

  // Upload Document Form
  const [uploadForm, setUploadForm] = useState({
    department: "finance",
    customDept: "",
    min_tier: 1,
    file: null,
  });

  const showNotice = (type, text) => {
    setNotice({ type, text });
    setTimeout(() => setNotice({ type: "", text: "" }), 5000);
  };

  const fetchUsers = async () => {
    const { data } = await api.get("/admin/users");
    setUsers(data.users || []);
  };

  const fetchDocs = async (dept = filterDept) => {
    const params = dept ? { department: dept } : {};
    const { data } = await api.get("/admin/documents", { params });
    setDocs(data.documents || []);
  };

  useEffect(() => {
    fetchUsers();
    fetchDocs();
  }, []);

  const handleCreateUser = async (e) => {
    e.preventDefault();
    const dept = newUser.department === "__custom__" ? newUser.customDept.trim() : newUser.department;
    if (newUser.role !== "admin" && !dept) {
      showNotice("error", "Please enter a department name.");
      return;
    }
    try {
      const { data } = await api.post("/admin/users", {
        username: newUser.username,
        password: newUser.password,
        department: newUser.role === "admin" ? "all" : dept,
        tier: Number(newUser.tier),
        role: newUser.role,
      });
      showNotice("success", data.message);
      setNewUser({ username: "", password: "", department: "finance", customDept: "", tier: 1, role: "user" });
      await fetchUsers();
      onDepartmentsChanged();
    } catch (err) {
      showNotice("error", err.response?.data?.detail || "Failed to create user");
    }
  };

  const handleUpdateTier = async (userId, tier) => {
    try {
      const { data } = await api.patch(`/admin/users/${userId}`, { tier: Number(tier) });
      showNotice("success", data.message);
      fetchUsers();
    } catch (err) {
      showNotice("error", err.response?.data?.detail || "Failed to update tier");
    }
  };

  const handleToggleActive = async (userObj) => {
    try {
      const { data } = await api.patch(`/admin/users/${userObj.id}`, { is_active: !userObj.is_active });
      showNotice("success", data.message);
      fetchUsers();
    } catch (err) {
      showNotice("error", err.response?.data?.detail || "Failed to update status");
    }
  };

  const handleDeleteUser = async (userObj) => {
    if (!window.confirm(`Delete user '${userObj.username}'?`)) return;
    try {
      const { data } = await api.delete(`/admin/users/${userObj.id}`);
      showNotice("success", data.message);
      fetchUsers();
    } catch (err) {
      showNotice("error", err.response?.data?.detail || "Failed to delete user");
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!uploadForm.file) {
      showNotice("error", "Please choose a PDF, Excel, or CSV file.");
      return;
    }
    const dept = uploadForm.department === "__custom__" ? uploadForm.customDept.trim() : uploadForm.department;
    if (!dept) {
      showNotice("error", "Please specify a department name.");
      return;
    }

    const formData = new FormData();
    formData.append("department", dept);
    formData.append("min_tier", String(uploadForm.min_tier));
    formData.append("file", uploadForm.file);

    setUploading(true);
    try {
      const { data } = await api.post("/admin/upload", formData);
      showNotice("success", data.message);
      setUploadForm({ ...uploadForm, file: null });
      e.target.reset();
      await fetchDocs();
      onDepartmentsChanged();
    } catch (err) {
      showNotice("error", err.response?.data?.detail || "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDoc = async (doc) => {
    if (!window.confirm(`Remove '${doc.filename}' from ${doc.department.toUpperCase()}?`)) return;
    try {
      const { data } = await api.delete(`/admin/documents/${doc.doc_id}`);
      showNotice("success", data.message);
      fetchDocs();
    } catch (err) {
      showNotice("error", err.response?.data?.detail || "Delete failed");
    }
  };

  return (
    <div>
      <div className="admin-tabs">
        <button
          className={subTab === "documents" ? "btn-primary" : "btn-secondary"}
          onClick={() => setSubTab("documents")}
        >
          Department Documents ({docs.length})
        </button>
        <button
          className={subTab === "users" ? "btn-primary" : "btn-secondary"}
          onClick={() => setSubTab("users")}
        >
          Users & Tiers ({users.length})
        </button>
      </div>

      {notice.text && (
        <div className={`alert ${notice.type === "error" ? "alert-error" : "alert-success"}`}>
          {notice.text}
        </div>
      )}

      {subTab === "documents" ? (
        <>
          <div className="card">
            <h3>Upload Department Data (PDF / Excel / CSV)</h3>
            <form className="form-grid" onSubmit={handleUpload}>
              <select
                value={uploadForm.department}
                onChange={(e) => setUploadForm({ ...uploadForm, department: e.target.value })}
              >
                {departments.map((d) => (
                  <option key={d} value={d}>
                    {d.toUpperCase()}
                  </option>
                ))}
                <option value="__custom__">+ New Department...</option>
              </select>

              {uploadForm.department === "__custom__" && (
                <input
                  type="text"
                  placeholder="New Dept (e.g. legal)"
                  value={uploadForm.customDept}
                  onChange={(e) => setUploadForm({ ...uploadForm, customDept: e.target.value })}
                  required
                />
              )}

              <select
                value={uploadForm.min_tier}
                onChange={(e) => setUploadForm({ ...uploadForm, min_tier: Number(e.target.value) })}
              >
                <option value={1}>Tier 1 (Staff & above)</option>
                <option value={2}>Tier 2 (Managers & above)</option>
                <option value={3}>Tier 3 (Leadership only)</option>
              </select>

              <input
                type="file"
                accept=".pdf,.xlsx,.xls,.csv"
                onChange={(e) => setUploadForm({ ...uploadForm, file: e.target.files?.[0] || null })}
                required
              />

              <button type="submit" className="btn-primary" disabled={uploading}>
                {uploading ? "Indexing in ChromaDB..." : "Upload & Index"}
              </button>
            </form>
          </div>

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 style={{ margin: 0 }}>Indexed Documents</h3>
              <select
                value={filterDept}
                onChange={(e) => {
                  setFilterDept(e.target.value);
                  fetchDocs(e.target.value);
                }}
              >
                <option value="">All Departments</option>
                {departments.map((d) => (
                  <option key={d} value={d}>
                    {d.toUpperCase()}
                  </option>
                ))}
              </select>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>File</th>
                    <th>Department</th>
                    <th>Min Tier</th>
                    <th>Chunks</th>
                    <th>Uploaded By</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {docs.length === 0 ? (
                    <tr>
                      <td colSpan={6} style={{ textAlign: "center", color: "#64748b" }}>
                        No documents uploaded yet.
                      </td>
                    </tr>
                  ) : (
                    docs.map((d) => (
                      <tr key={d.doc_id}>
                        <td>{d.filename}</td>
                        <td><span className="badge">{d.department.toUpperCase()}</span></td>
                        <td>Tier {d.min_tier}</td>
                        <td>{d.chunk_count}</td>
                        <td>{d.uploaded_by}</td>
                        <td>
                          <button className="btn-danger btn-sm" onClick={() => handleDeleteDoc(d)}>
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        <>
          <div className="card">
            <h3>Create User Account & Assign Tier</h3>
            <form className="form-grid" onSubmit={handleCreateUser}>
              <input
                type="text"
                placeholder="Username"
                value={newUser.username}
                onChange={(e) => setNewUser({ ...newUser, username: e.target.value })}
                required
              />
              <input
                type="password"
                placeholder="Password"
                value={newUser.password}
                onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                required
              />
              <select
                value={newUser.role}
                onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}
              >
                <option value="user">Role: Employee (User)</option>
                <option value="admin">Role: Admin (Full Access)</option>
              </select>

              {newUser.role !== "admin" && (
                <>
                  <select
                    value={newUser.department}
                    onChange={(e) => setNewUser({ ...newUser, department: e.target.value })}
                  >
                    {departments.map((d) => (
                      <option key={d} value={d}>
                        Dept: {d.toUpperCase()}
                      </option>
                    ))}
                    <option value="__custom__">+ New Department...</option>
                  </select>

                  {newUser.department === "__custom__" && (
                    <input
                      type="text"
                      placeholder="New Dept name"
                      value={newUser.customDept}
                      onChange={(e) => setNewUser({ ...newUser, customDept: e.target.value })}
                      required
                    />
                  )}

                  <select
                    value={newUser.tier}
                    onChange={(e) => setNewUser({ ...newUser, tier: Number(e.target.value) })}
                  >
                    <option value={1}>Tier 1 (Staff)</option>
                    <option value={2}>Tier 2 (Manager)</option>
                    <option value={3}>Tier 3 (Leadership)</option>
                  </select>
                </>
              )}

              <button type="submit" className="btn-primary">
                Create User
              </button>
            </form>
          </div>

          <div className="card">
            <h3>Company Users</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Username</th>
                    <th>Role</th>
                    <th>Department</th>
                    <th>Tier</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td><strong>{u.username}</strong></td>
                      <td>{u.role.toUpperCase()}</td>
                      <td>{u.department.toUpperCase()}</td>
                      <td>
                        {u.role === "admin" ? (
                          "ALL (99)"
                        ) : (
                          <select
                            value={u.tier}
                            onChange={(e) => handleUpdateTier(u.id, e.target.value)}
                            style={{ padding: "4px 8px", fontSize: 12 }}
                          >
                            <option value={1}>Tier 1</option>
                            <option value={2}>Tier 2</option>
                            <option value={3}>Tier 3</option>
                          </select>
                        )}
                      </td>
                      <td>{u.is_active ? "Active" : "Disabled"}</td>
                      <td className="actions-cell">
                        {u.role !== "admin" && (
                          <>
                            <button className="btn-secondary btn-sm" onClick={() => handleToggleActive(u)}>
                              {u.is_active ? "Disable" : "Enable"}
                            </button>
                            <button className="btn-danger btn-sm" onClick={() => handleDeleteUser(u)}>
                              Delete
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
