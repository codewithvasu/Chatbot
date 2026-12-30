import { useState } from "react";
import api, { problem } from "../api";
import { Action, Brand, Icon } from "./Icons";

export default function LoginPage({ onLoginSuccess, notice }) {
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [show, setShow] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const { data } = await api.post("/auth/login", Object.fromEntries(new FormData(e.currentTarget)));
      sessionStorage.setItem("token", data.access_token);
      onLoginSuccess(data.user);
    } catch (err) {
      setError(problem(err));
    } finally {
      setLoading(false);
    }
  }
  return <main className="login">
    <section className="intro">
      <Brand/>
      <div className="intro-inner">
        <svg className="illustration" viewBox="0 0 400 260" fill="none" aria-hidden="true">
          <g stroke="#609589" strokeWidth="1" strokeDasharray="4 7">
            <ellipse cx="195" cy="141" rx="188" ry="89" transform="rotate(-15 195 141)"/>
            <circle cx="198" cy="131" r="126"/>
          </g>
          <path fill="#669d82" d="M83 77q0-10 10-10h74l23 21h108q10 0 10 10v127H83Z"/>
          <g transform="rotate(-12 183 137)">
            <rect x="115" y="36" width="127" height="160" rx="7" fill="#ccdfc6"/>
            <path d="M135 57h68m-68 14h78" stroke="#75a088" strokeWidth="6" strokeLinecap="round"/>
          </g>
          <g transform="rotate(9 225 128)">
            <rect x="163" y="33" width="127" height="162" rx="7" fill="#f6faeb"/>
            <path d="M181 58h46" stroke="#215746" strokeWidth="8" strokeLinecap="round"/>
            <path d="M181 80h88m-88 15h88m-88 15h65" stroke="#aac6ad" strokeWidth="5" strokeLinecap="round"/>
          </g>
          <path d="M83 224 70 129q-1-10 10-10h97l18 15h128q10 0 8 10l-17 80q-1 9-12 9H96q-12 0-13-9" fill="#cff38a"/>
          <path d="M182 184h36m-27-10h18" stroke="#346447" strokeWidth="5" strokeLinecap="round"/>
          <path d="M326 25q3 32 33 35-30 3-33 35-4-32-33-35 29-3 33-35M57 144q3 18 19 20-16 2-19 21-2-19-19-21 17-2 19-20" fill="#ffe499"/>
        </svg>
        <h1>Answers from your<br/>team’s documents.</h1>
        <p>Ask a question or find the exact passage. Check the source behind each answer.</p>
      </div>
      <small><Icon name="shield" size={16}/> Department and tier access controls</small>
    </section>
    <section className="signin"><form onSubmit={submit}>
      <div className="overline">Employee portal</div>
      <h2>Welcome back</h2><p>Sign in with your company account.</p>
      {(error || notice) && <div role="alert" className="alert">{error || notice}</div>}
      <label>Username<input name="username" autoComplete="username" placeholder="Enter your username" required/></label>
      <label>Password<div className="password"><input name="password" autoComplete="current-password" type={show ? "text" : "password"}
        placeholder="Enter your password" required/>
        <Action icon="eye" label={show ? "Hide password" : "Show password"} aria-pressed={show} onClick={() => setShow(!show)}/>
      </div></label>
      <button className="primary" disabled={loading}>{loading ? "Signing in…" : "Sign in"}<Icon name="arrow"/></button>
      <small>Need access? Contact your administrator.</small>
    </form></section>
  </main>;
}
