import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { Bot, Check, CreditCard, LayoutDashboard, LogOut, ReceiptText, Search, Send, Upload } from "lucide-react";
import "./styles.css";

const API = `${window.location.protocol}//${window.location.hostname}:8000`;
const CATEGORIES = ["Food and Dining", "Shopping", "Subscriptions", "Utilities", "Travel", "Healthcare", "Uncategorized"];

function api(path, options = {}) {
  return fetch(`${API}${path}`, { credentials: "include", ...options });
}

function json(path, body, method = "POST") {
  return api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

function currency(value) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value || 0);
}

function AuthScreen({ onSignedIn }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ email: "", password: "", display_name: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const registering = mode === "register";

  function field(name) {
    return { value: form[name], onChange: (event) => setForm({ ...form, [name]: event.target.value }) };
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const body = registering ? form : { email: form.email, password: form.password };
    const response = await json(registering ? "/auth/register" : "/auth/login", body).catch(() => null);
    setBusy(false);
    if (!response) return setError("Cannot reach the backend on port 8000.");
    const payload = await response.json();
    if (!response.ok) return setError(detailText(payload.detail));
    onSignedIn(payload);
  }

  async function googleSignIn() {
    setBusy(true);
    setError("");
    const response = await api("/auth/google/start").catch(() => null);
    setBusy(false);
    if (!response) return setError("Cannot reach the backend on port 8000.");
    const payload = await response.json();
    if (!response.ok) return setError(detailText(payload.detail));
    window.location.href = payload.authorization_url;
  }

  return (
    <div className="authShell">
      <form className="panel authCard" onSubmit={submit}>
        <div className="brand dark"><CreditCard size={24} /> Expense AI</div>
        <p className="eyebrow">Private expense intelligence</p>
        <h2>{registering ? "Create your account" : "Sign in"}</h2>
        {registering && (
          <label className="field"><span>Name</span><input required {...field("display_name")} /></label>
        )}
        <label className="field"><span>Email</span><input required type="email" autoComplete="email" {...field("email")} /></label>
        <label className="field">
          <span>Password</span>
          <input required type="password" minLength={8} autoComplete={registering ? "new-password" : "current-password"} {...field("password")} />
        </label>
        {error && <p className="error">{error}</p>}
        <button className="wide" type="submit" disabled={busy}>
          {busy ? "Please wait..." : registering ? "Create account" : "Sign in"}
        </button>
        <button className="wide secondary" type="button" disabled={busy} onClick={googleSignIn}>
          Continue with Google
        </button>
        <p className="muted switch" onClick={() => { setMode(registering ? "login" : "register"); setError(""); }}>
          {registering ? "Already have an account? Sign in" : "New here? Create an account"}
        </p>
      </form>
    </div>
  );
}

function detailText(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join(", ");
  return "Something went wrong";
}

function Workspace({ user, onSignedOut }) {
  const [summary, setSummary] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [subscriptions, setSubscriptions] = useState([]);
  const [chatInput, setChatInput] = useState("How much did I spend on food?");
  const [chat, setChat] = useState([]);
  const [uploadStatus, setUploadStatus] = useState("");
  const [filter, setFilter] = useState("");
  const [edits, setEdits] = useState({});
  const [reviewOnly, setReviewOnly] = useState(false);
  const [conversationId, setConversationId] = useState(null);

  async function load() {
    const [summaryRes, transactionRes, subscriptionRes] = await Promise.all([
      api("/dashboard/summary"),
      api("/transactions"),
      api("/subscriptions"),
    ]);
    if (summaryRes.status === 401) return onSignedOut();
    setSummary(await summaryRes.json());
    setTransactions(await transactionRes.json());
    setSubscriptions(await subscriptionRes.json());
  }

  useEffect(() => {
    load().catch(() => setUploadStatus("Start the backend on port 8000 to load your data."));
  }, []);

  const filteredTransactions = useMemo(() => {
    const rows = reviewOnly ? transactions.filter((txn) => Number(txn.confidence) < 0.8) : transactions;
    if (!filter) return rows;
    return rows.filter((txn) => `${txn.merchant} ${txn.category} ${txn.amount}`.toLowerCase().includes(filter.toLowerCase()));
  }, [transactions, filter, reviewOnly]);

  const reviewCount = useMemo(() => transactions.filter((txn) => Number(txn.confidence) < 0.8).length, [transactions]);

  async function uploadStatement(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    setUploadStatus("Processing statement...");
    const response = await api("/uploads/statements", { method: "POST", body: form });
    const payload = await response.json();
    if (!response.ok) {
      setUploadStatus(detailText(payload.detail));
      return;
    }
    setUploadStatus(`Imported ${payload.records_imported} transaction(s).`);
    await load();
  }

  async function sendChat() {
    if (!chatInput.trim()) return;
    const userMessage = chatInput;
    setChat((items) => [...items, { role: "user", text: userMessage }]);
    setChatInput("");
    const response = await json("/agent/chat", { message: userMessage, conversation_id: conversationId });
    if (response.status === 401) return onSignedOut();
    const payload = await response.json();
    if (!response.ok) {
      setChat((items) => [...items, { role: "assistant", text: detailText(payload.detail) }]);
      return;
    }
    setConversationId(payload.conversation_id);
    const tool = (payload.tools_used || []).join(", ");
    setChat((items) => [...items, { role: "assistant", text: payload.answer, tool }]);
  }

  async function signOut() {
    await api("/auth/logout", { method: "POST" });
    onSignedOut();
  }

  function edit(transaction, key, value) {
    setEdits({ ...edits, [transaction.id]: { merchant: transaction.merchant, category: transaction.category, ...edits[transaction.id], [key]: value } });
  }

  async function save(transaction) {
    const draft = edits[transaction.id];
    if (!draft) return;
    const response = await json(`/transactions/${transaction.id}`, draft, "PATCH");
    if (response.status === 401) return onSignedOut();
    if (!response.ok) return setUploadStatus(detailText((await response.json()).detail));
    setEdits(Object.fromEntries(Object.entries(edits).filter(([id]) => id !== transaction.id)));
    await load();
  }

  return (
    <main>
      <aside>
        <div className="brand"><CreditCard size={24} /> Expense AI</div>
        <nav>
          <a href="#dashboard"><LayoutDashboard size={18} /> Dashboard</a>
          <a href="#upload"><Upload size={18} /> Upload</a>
          <a href="#transactions"><ReceiptText size={18} /> Transactions</a>
          <a href="#assistant"><Bot size={18} /> Assistant</a>
        </nav>
        <div className="account">
          <p>{user.display_name}</p>
          <small>{user.email}</small>
          <a onClick={signOut}><LogOut size={18} /> Sign out</a>
        </div>
      </aside>

      <section className="workspace">
        <header>
          <div>
            <p className="eyebrow">MVP demo</p>
            <h1>Agentic AI Expense Intelligence</h1>
          </div>
          <span className="status">Backend calculated totals</span>
        </header>

        <section id="dashboard" className="metrics">
          <div className="metric">
            <span>This month</span>
            <strong>{currency(summary?.current_month_spending)}</strong>
          </div>
          <div className="metric">
            <span>Previous month</span>
            <strong>{currency(summary?.previous_month_spending)}</strong>
          </div>
          <div className="metric">
            <span>Month change</span>
            <strong>{currency(summary?.month_over_month_difference)}</strong>
          </div>
          <div className="metric">
            <span>All spending</span>
            <strong>{currency(summary?.total_spending)}</strong>
          </div>
          <div className="metric">
            <span>Transactions</span>
            <strong>{summary?.transaction_count || 0}</strong>
          </div>
          <div className="metric">
            <span>Subscriptions</span>
            <strong>{subscriptions.length}</strong>
          </div>
        </section>

        <section className="grid">
          <div className="panel">
            <h2>Category Breakdown</h2>
            {Object.entries(summary?.category_breakdown || {}).map(([name, value]) => (
              <div className="bar" key={name}>
                <span>{name}</span>
                <strong>{currency(value)}</strong>
              </div>
            ))}
          </div>

          <div className="panel">
            <h2>Merchant Breakdown</h2>
            {Object.entries(summary?.merchant_breakdown || {}).slice(0, 6).map(([name, value]) => (
              <div className="bar" key={name}>
                <span>{name}</span>
                <strong>{currency(value)}</strong>
              </div>
            ))}
            <h2>Smart Insights</h2>
            {(summary?.smart_insights || []).map((insight) => <p className="insight" key={insight}>{insight}</p>)}
            <h2>Recurring Payments</h2>
            {subscriptions.map((item) => (
              <p className="insight" key={item.merchant}>{item.merchant}: {currency(item.amount)} monthly</p>
            ))}
          </div>
        </section>

        <section id="upload" className="panel">
          <h2>Upload Credit-Card Statement</h2>
          <label className="upload">
            <Upload size={18} />
            <span>Choose CSV statement</span>
            <input type="file" accept=".csv" onChange={uploadStatement} />
          </label>
          <p className="muted">{uploadStatus || "CSV columns supported: date, merchant or description, amount."}</p>
        </section>

        <section id="transactions" className="panel">
          <div className="panelHead">
            <h2>Transactions</h2>
            <div className="tableTools">
              <button className={reviewOnly ? "toggle active" : "toggle"} onClick={() => setReviewOnly(!reviewOnly)}>
                Review {reviewCount}
              </button>
              <label className="search"><Search size={16} /><input value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="Filter" /></label>
            </div>
          </div>
          <div className="table">
            {filteredTransactions.map((txn) => (
              <div className="row" key={txn.id}>
                <span>{txn.transaction_date}</span>
                <input className="cellInput" value={edits[txn.id]?.merchant ?? txn.merchant} onChange={(event) => edit(txn, "merchant", event.target.value)} />
                <select className="cellInput" value={edits[txn.id]?.category ?? txn.category} onChange={(event) => edit(txn, "category", event.target.value)}>
                  {CATEGORIES.map((category) => <option key={category}>{category}</option>)}
                </select>
                <b>{currency(txn.amount)}</b>
                <span className={Number(txn.confidence) < 0.8 ? "reviewFlag" : "okFlag"}>
                  {Number(txn.confidence) < 0.8 ? "Review" : "OK"}
                </span>
                <button className="iconButton" disabled={!edits[txn.id]} onClick={() => save(txn)} title="Save transaction correction"><Check size={16} /></button>
              </div>
            ))}
          </div>
        </section>

        <section id="assistant" className="panel assistant">
          <h2>Financial Assistant</h2>
          <div className="chat">
            {chat.map((item, index) => (
              <div className={item.role} key={index}>
                {item.text}
                {item.tool && <small>{item.tool}</small>}
              </div>
            ))}
          </div>
          <div className="composer">
            <input value={chatInput} onChange={(event) => setChatInput(event.target.value)} onKeyDown={(event) => event.key === "Enter" && sendChat()} />
            <button onClick={sendChat}><Send size={18} /></button>
          </div>
        </section>
      </section>
    </main>
  );
}

function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    api("/auth/me")
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then(setUser)
      .finally(() => setChecking(false));
  }, []);

  if (checking) return <div className="authShell"><p className="muted">Loading...</p></div>;
  if (!user) return <AuthScreen onSignedIn={setUser} />;
  return <Workspace user={user} onSignedOut={() => setUser(null)} />;
}

createRoot(document.getElementById("root")).render(<App />);
