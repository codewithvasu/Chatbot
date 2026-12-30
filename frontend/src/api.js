import axios from "axios";
import { consumeEvents } from "./stream";

const baseURL = (import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://127.0.0.1:8000" : "")).replace(/\/$/, "");
const api = axios.create({ baseURL, timeout: 15000 });
const expire = () => window.dispatchEvent(new Event("session-expired"));

api.interceptors.request.use(config => {
  const token = sessionStorage.getItem("token");
  if (token) config.headers.Authorization = "Bearer " + token;
  return config;
});
api.interceptors.response.use(r => r, err => {
  if (err.response?.status === 401 && err.config?.url !== "/auth/login") expire();
  return Promise.reject(err);
});

function detail(value) {
  if (Array.isArray(value)) return value.map(x => x.msg).join(" ");
  return typeof value === "string" ? value : "";
}

export function problem(err) {
  return detail(err.response?.data?.detail) ||
    (err.code === "ERR_NETWORK" || err.name === "TypeError" ? "Cannot reach the server. Check the backend connection." :
      err.message || "Request failed. Please retry.");
}

export async function streamChat(payload, signal, receive) {
  const response = await fetch(baseURL + "/chat/stream", {
    method: "POST", signal,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + sessionStorage.getItem("token") },
    body: JSON.stringify(payload)
  });
  if (response.status === 401) expire();
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(detail(body.detail) || "Chat request failed. Please retry.");
  }
  return consumeEvents(response.body, receive);
}

export default api;
