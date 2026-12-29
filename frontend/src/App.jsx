import { useEffect, useState } from "react";
import api from "./api";
import LoginPage from "./components/LoginPage";
import ChatView from "./components/ChatView";
import AdminPanel from "./components/AdminPanel";

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activeTab, setActiveTab] = useState("chat");
  const [departments, setDepartments] = useState(["finance", "pm", "hr", "it"]);
  const [health, setHealth] = useState({ ollama_online: false, chat_model: "" });

  const loadMeta = async () => {
    try {
      const [deptRes, healthRes] = await Promise.all([api.get("/departments"), api.get("/health")]);
      if (deptRes.data?.departments?.length) setDepartments(deptRes.data.departments);
      setHealth(healthRes.data || {});
    } catch {
      // ignore meta errors if server restarting
    }
  };

  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) {
      setCheckingAuth(false);
      return;
    }
    api
      .get("/auth/me")
      .then(({ data }) => {
        setUser(data.user);
        loadMeta();
      })
      .catch(() => {
        localStorage.removeItem("token");
      })
      .finally(() => setCheckingAuth(false));
  }, []);

  const handleLoginSuccess = (loggedInUser) => {
    setUser(loggedInUser);
    setActiveTab("chat");
    loadMeta();
  };

  const handleLogout = () => {
    localStorage.removeItem("token");
    setUser(null);
  };

  if (checkingAuth) {
    return <div className="login-wrapper">Loading...</div>;
  }

  if (!user) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span>Company AI</span>
          <span
            className={`status-dot ${health.ollama_online ? "online" : "offline"}`}
            title={health.ollama_online ? `Ollama Online (${health.chat_model})` : "Ollama Offline"}
          />
        </div>

        <div className="topbar-right">
          <span style={{ fontSize: 13 }}>
            <strong>{user.username}</strong>
          </span>
          <span className="badge">{user.department.toUpperCase()}</span>
          <span className="badge badge-tier">
            {user.role === "admin" ? "ADMIN" : `TIER ${user.tier}`}
          </span>

          {user.role === "admin" && (
            <>
              <button
                className={activeTab === "chat" ? "btn-primary btn-sm" : "btn-secondary btn-sm"}
                onClick={() => setActiveTab("chat")}
              >
                Chat
              </button>
              <button
                className={activeTab === "admin" ? "btn-primary btn-sm" : "btn-secondary btn-sm"}
                onClick={() => setActiveTab("admin")}
              >
                Admin Panel
              </button>
            </>
          )}

          <button className="btn-secondary btn-sm" onClick={handleLogout}>
            Logout
          </button>
        </div>
      </header>

      <main className="main-container">
        {activeTab === "admin" && user.role === "admin" ? (
          <AdminPanel departments={departments} onDepartmentsChanged={loadMeta} />
        ) : (
          <ChatView user={user} departments={departments} />
        )}
      </main>
    </div>
  );
}
