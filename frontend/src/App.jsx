import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle, ArrowLeft, ArrowRight, Bot, Check, CheckCircle2, CreditCard, FileUp,
  Landmark, LayoutDashboard, Lightbulb, LogOut, Mail, Menu, Plus, Receipt, ReceiptText,
  RefreshCw, Repeat, Search, Send, Shield, Sparkles, TrendingDown, TrendingUp, Unlink,
  Trash2, Upload, Wallet,
} from "lucide-react";
import {
  Button, Card, EmptyState, FormSection, Input, Modal, PageContainer, PageHeader,
  Segmented, Select, Skeleton, SkeletonRows, SkeletonStats, StatCard, StatusBadge, Stepper,
} from "./ui.jsx";
import "./styles.css";

const API = `${window.location.protocol}//${window.location.hostname}:8000`;
const CATEGORIES = ["Food and Dining", "Shopping", "Subscriptions", "Utilities", "Travel", "Healthcare", "Uncategorized"];
const REVIEW_THRESHOLD = 0.8;

const NAV = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, group: "Overview" },
  { id: "transactions", label: "Transactions", icon: ReceiptText, group: "Money" },
  { id: "upload", label: "Import data", icon: Upload, group: "Money" },
  { id: "assistant", label: "Assistant", icon: Bot, group: "Intelligence" },
];

const SUGGESTIONS = [
  "How much did I spend on food?",
  "Which subscriptions are active?",
  "Where did most of my money go?",
];

function api(path, options = {}) {
  return fetch(`${API}${path}`, { credentials: "include", ...options });
}

function json(path, body, method = "POST") {
  return api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

function currency(value) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value || 0);
}

function detailText(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join(", ");
  return "Something went wrong";
}

function initials(name = "") {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("") || "?";
}

function needsReview(txn) {
  return Number(txn.confidence) < REVIEW_THRESHOLD;
}

/* ---------------------------------------------------------------- auth ---- */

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
      <aside className="authAside">
        <div className="brand">
          <span className="brandMark"><CreditCard size={17} /></span> Expense AI
        </div>
        <div>
          <h2>Every rupee, accounted for.</h2>
          <p className="lede">
            Import statements, let the assistant answer in plain language, and keep every
            total backed by a real calculation.
          </p>
          <div className="authPoints">
            <div className="authPoint">
              <Shield size={17} />
              <div><strong>Backend-verified totals</strong><span>Figures come from your data, never from a guess.</span></div>
            </div>
            <div className="authPoint">
              <Repeat size={17} />
              <div><strong>Recurring payments surfaced</strong><span>Subscriptions detected from your own history.</span></div>
            </div>
            <div className="authPoint">
              <Sparkles size={17} />
              <div><strong>Ask in plain language</strong><span>"How much did I spend on food?" just works.</span></div>
            </div>
          </div>
        </div>
        <p className="small" style={{ color: "rgba(211,235,221,0.55)" }}>Read-only access. No payments, ever.</p>
      </aside>

      <main className="authMain">
        <form className="card authCard" onSubmit={submit}>
          <div className="authHead">
            <h1>{registering ? "Create your account" : "Welcome back"}</h1>
            <p className="muted small">
              {registering ? "Takes less than a minute to set up." : "Sign in to pick up where you left off."}
            </p>
          </div>

          {registering && (
            <Input label="Full name" required autoComplete="name" placeholder="Priya Sharma" {...field("display_name")} />
          )}
          <Input label="Email" type="email" required autoComplete="email" placeholder="you@example.com" {...field("email")} />
          <Input
            label="Password"
            type="password"
            required
            minLength={8}
            autoComplete={registering ? "new-password" : "current-password"}
            hint={registering ? "At least 8 characters." : undefined}
            {...field("password")}
          />

          {error && <p className="alert tone-danger" role="alert"><AlertCircle size={15} />{error}</p>}

          <Button type="submit" size="lg" className="btn-block" loading={busy}>
            {registering ? "Create account" : "Sign in"}
          </Button>

          <p className="divider">or</p>

          <Button type="button" variant="outline" size="lg" className="btn-block" disabled={busy} onClick={googleSignIn}>
            Continue with Google
          </Button>

          <p className="switchLine muted">
            {registering ? "Already have an account? " : "New here? "}
            <button type="button" onClick={() => { setMode(registering ? "login" : "register"); setError(""); }}>
              {registering ? "Sign in" : "Create an account"}
            </button>
          </p>
        </form>
      </main>
    </div>
  );
}

/* ----------------------------------------------------------- dashboard ---- */

function Breakdown({ entries, empty }) {
  if (!entries.length) return <p className="muted small">{empty}</p>;
  const max = Math.max(...entries.map(([, value]) => Number(value)));
  return (
    <div className="breakdown">
      {entries.map(([name, value]) => (
        <div className="breakdownRow" key={name}>
          <span>{name}</span>
          <strong>{currency(value)}</strong>
          <div className="meter"><span style={{ width: `${max ? (Number(value) / max) * 100 : 0}%` }} /></div>
        </div>
      ))}
    </div>
  );
}

function DashboardView({ summary, subscriptions, loading, onGoto }) {
  const change = Number(summary?.month_over_month_difference || 0);
  const up = change > 0;
  const excluded = summary?.excluded_transfer_count || 0;

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Overview"
        title="Dashboard"
        description={
          excluded
            ? "Totals are calculated by the backend and exclude transfers between your own accounts."
            : "Everything below is calculated by the backend from your imported transactions."
        }
        actions={<Button icon={Upload} onClick={() => onGoto("upload")}>Import statement</Button>}
      />

      {loading ? <SkeletonStats count={4} /> : (
        <div className="statGrid">
          <StatCard
            icon={Wallet}
            tone="brand"
            label="This month"
            value={currency(summary?.current_month_spending)}
            delta={summary ? `${up ? "+" : ""}${currency(change)} vs last month` : undefined}
          />
          <StatCard
            icon={up ? TrendingUp : TrendingDown}
            tone={up ? "warning" : "success"}
            label="Previous month"
            value={currency(summary?.previous_month_spending)}
          />
          <StatCard
            icon={Receipt}
            tone="info"
            label="Transactions counted"
            value={summary?.transaction_count || 0}
            delta={excluded ? `${excluded} transfer${excluded === 1 ? "" : "s"} excluded` : undefined}
          />
          <StatCard icon={Repeat} tone="neutral" label="Subscriptions" value={subscriptions.length} />
        </div>
      )}

      <div className="cols2">
        <Card title="Spending by category" description="Share of total spend">
          {loading ? <SkeletonRows count={4} /> : (
            <Breakdown
              entries={Object.entries(summary?.category_breakdown || {})}
              empty="Import a statement to see category spending."
            />
          )}
        </Card>

        <Card title="Top merchants" description="Where the money went">
          {loading ? <SkeletonRows count={4} /> : (
            <Breakdown
              entries={Object.entries(summary?.merchant_breakdown || {}).slice(0, 6)}
              empty="No merchant activity yet."
            />
          )}
        </Card>
      </div>

      <div className="cols2">
        <Card title="Smart insights" icon={Lightbulb} description="Derived from your transactions">
          {loading ? <SkeletonRows count={2} /> : (summary?.smart_insights || []).length ? (
            (summary.smart_insights || []).map((insight) => (
              <p className="insightRow" key={insight}><Sparkles size={14} />{insight}</p>
            ))
          ) : (
            <EmptyState icon={Lightbulb} title="No insights yet" description="Insights appear once there are enough transactions." />
          )}
        </Card>

        <Card
          title="Recurring payments"
          description={subscriptions.length ? `${subscriptions.length} detected` : undefined}
        >
          {loading ? <SkeletonRows count={3} /> : subscriptions.length ? (
            <div className="breakdown">
              {subscriptions.map((item) => (
                <div className="breakdownRow" key={item.merchant}>
                  <span>{item.merchant} <StatusBadge tone="info">{item.frequency}</StatusBadge></span>
                  <strong>{currency(item.amount)}</strong>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              icon={Repeat}
              title="No recurring payments found"
              description="Subscriptions surface once a merchant repeats across months."
              action={<Button variant="outline" icon={Upload} onClick={() => onGoto("upload")}>Import statement</Button>}
            />
          )}
        </Card>
      </div>
    </PageContainer>
  );
}

/* -------------------------------------------------------- transactions ---- */

function TransactionsView({
  transactions,
  loading,
  edits,
  onEdit,
  onSave,
  onDelete,
  savingId,
  deletingId,
  onGoto,
}) {
  const [filter, setFilter] = useState("");
  const [scope, setScope] = useState("all");

  const reviewCount = useMemo(() => transactions.filter(needsReview).length, [transactions]);

  const visible = useMemo(() => {
    const rows = scope === "review" ? transactions.filter(needsReview) : transactions;
    if (!filter) return rows;
    const term = filter.toLowerCase();
    return rows.filter((txn) => `${txn.merchant} ${txn.category} ${txn.amount}`.toLowerCase().includes(term));
  }, [transactions, filter, scope]);

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Money"
        title="Transactions"
        description="Correct a merchant or category and it saves straight back to your ledger."
        actions={<Button variant="outline" icon={Upload} onClick={() => onGoto("upload")}>Import statement</Button>}
      />

      <Card
        title={`${visible.length} transaction${visible.length === 1 ? "" : "s"}`}
        description={reviewCount ? `${reviewCount} flagged for review` : "All imports look confident"}
        actions={
          <div className="tableTools">
            <Segmented
              label="Filter transactions"
              value={scope}
              onChange={setScope}
              options={[{ value: "all", label: "All" }, { value: "review", label: `Review ${reviewCount}` }]}
            />
            <div className="searchField">
              <Search size={15} />
              <input
                className="control"
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                placeholder="Search merchant or category"
                aria-label="Search transactions"
              />
            </div>
          </div>
        }
      >
        {loading ? <SkeletonRows count={6} /> : visible.length ? (
          <>
            <div className="txnHead">
              <span>Date</span><span>Merchant</span><span>Category</span>
              <span style={{ textAlign: "right" }}>Amount</span><span>Status</span><span />
            </div>
            {visible.map((txn) => {
              const draft = edits[txn.id];
              return (
                <div className="txnRow" key={txn.id}>
                  <span className="txnDate">{txn.transaction_date}</span>
                  <div className="txnCell">
                    <span className="txnLabel">Merchant</span>
                    <input
                      className="control"
                      value={draft?.merchant ?? txn.merchant}
                      onChange={(event) => onEdit(txn, "merchant", event.target.value)}
                      aria-label={`Merchant for ${txn.merchant}`}
                    />
                  </div>
                  <div className="txnCell">
                    <span className="txnLabel">Category</span>
                    <Select
                      options={CATEGORIES}
                      value={draft?.category ?? txn.category}
                      onChange={(event) => onEdit(txn, "category", event.target.value)}
                      aria-label={`Category for ${txn.merchant}`}
                    />
                  </div>
                  <span className="txnAmount">{currency(txn.amount)}</span>
                  <span className="txnStatus">
                    <StatusBadge tone={needsReview(txn) ? "warning" : "success"}>
                      {needsReview(txn) ? "Review" : "OK"}
                    </StatusBadge>
                  </span>
                  <span className="txnSave">
                    <Button
                      size="sm"
                      icon={Check}
                      iconOnly
                      variant={draft ? "primary" : "ghost"}
                      disabled={!draft}
                      loading={savingId === txn.id}
                      onClick={() => onSave(txn)}
                      title="Save correction"
                      aria-label={`Save correction for ${txn.merchant}`}
                    />
                    <Button
                      size="sm"
                      icon={Trash2}
                      iconOnly
                      variant="ghost"
                      loading={deletingId === txn.id}
                      onClick={() => onDelete(txn)}
                      title="Delete transaction"
                      aria-label={`Delete ${txn.merchant}`}
                    />
                  </span>
                </div>
              );
            })}
          </>
        ) : (
          <EmptyState
            icon={ReceiptText}
            title={transactions.length ? "Nothing matches those filters" : "No transactions yet"}
            description={
              transactions.length
                ? "Try a different search term or switch back to All."
                : "Import a CSV statement and your transactions will appear here."
            }
            action={
              transactions.length
                ? <Button variant="outline" onClick={() => { setFilter(""); setScope("all"); }}>Clear filters</Button>
                : <Button icon={Upload} onClick={() => onGoto("upload")}>Import statement</Button>
            }
          />
        )}
      </Card>
    </PageContainer>
  );
}

/* --------------------------------------------------------- import flow ---- */

const IMPORT_STEPS = ["Statement type", "Choose file", "Review", "Done"];
const ACCEPTED = [".csv", ".pdf"];
const STATEMENT_TYPES = [
  {
    value: "credit_card",
    icon: CreditCard,
    label: "Credit-card statement",
    detail: "Purchases and refunds. Your bill payment is recognised and never counted as spending.",
  },
  {
    value: "bank",
    icon: Landmark,
    label: "Bank statement",
    detail: "Money in and out. Salary, transfers, and card-bill payments are kept out of spending.",
  },
];

async function readCsvOutline(file) {
  /* Header and row count only. Amounts stay the backend's job, so this preview can
     never disagree with the imported figures. */
  const text = await file.text();
  const lines = text.split(/\r?\n/).filter((line) => line.trim());
  const columns = (lines[0] || "").split(",").map((part) => part.trim().replace(/^"|"$/g, "")).filter(Boolean);
  return { columns, rows: Math.max(lines.length - 1, 0) };
}

function readOauthResult() {
  /* The Gmail callback redirects back with ?gmail=connected or ?gmail_error=...
     Consume it once, then strip it so a refresh does not repeat the message. */
  const params = new URLSearchParams(window.location.search);
  const error = params.get("gmail_error");
  const connected = params.get("gmail") === "connected";
  if (error || connected) {
    window.history.replaceState({}, "", `${window.location.pathname}${window.location.hash}`);
  }
  return { error: error || "", connected };
}

function GmailCard({ onSynced }) {
  const [accounts, setAccounts] = useState(null);
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(null);
  const [syncingId, setSyncingId] = useState(null);
  const [syncNote, setSyncNote] = useState("");
  const [error, setError] = useState("");
  const [justConnected, setJustConnected] = useState(false);

  const refresh = useCallback(async () => {
    const response = await api("/gmail/accounts").catch(() => null);
    setAccounts(response?.ok ? await response.json() : []);
  }, []);

  useEffect(() => {
    const result = readOauthResult();
    if (result.error) setError(result.error);
    if (result.connected) setJustConnected(true);
    refresh();
  }, [refresh]);

  async function connect() {
    setBusy(true);
    setError("");
    setJustConnected(false);
    const response = await api("/gmail/connect").catch(() => null);
    setBusy(false);
    if (!response) return setError("Cannot reach the backend on port 8000.");
    const payload = await response.json();
    if (!response.ok) return setError(detailText(payload.detail));
    window.location.href = payload.authorization_url;
  }

  async function disconnect(account) {
    setRemoving(account.id);
    setError("");
    const response = await api(`/gmail/accounts/${account.id}`, { method: "DELETE" }).catch(() => null);
    setRemoving(null);
    if (!response?.ok) return setError(`Could not disconnect ${account.email}. Try again.`);
    await refresh();
  }

  async function syncNow(account) {
    setSyncingId(account.id);
    setError("");
    setSyncNote("");
    const response = await api(`/gmail/accounts/${account.id}/sync`, { method: "POST" }).catch(() => null);
    setSyncingId(null);
    if (!response) return setError("Cannot reach the backend on port 8000.");
    const payload = await response.json();
    if (!response.ok) return setError(detailText(payload.detail));
    const emails = `${payload.messages_new} new email${payload.messages_new === 1 ? "" : "s"}`;
    const txns = `${payload.transactions_imported} transaction${payload.transactions_imported === 1 ? "" : "s"} imported`;
    setSyncNote(`${account.email}: ${emails}, ${txns}.`);
    await refresh();
    if (onSynced) await onSynced();
  }

  const connected = accounts?.length > 0;

  return (
    <Card
      title="Gmail"
      icon={Mail}
      description="Read-only access, used only to find finance-related email. Connect as many mailboxes as you need."
      actions={
        accounts && (
          <>
            <StatusBadge tone={connected ? "success" : "neutral"}>
              {connected ? `${accounts.length} connected` : "Not connected"}
            </StatusBadge>
            {connected && (
              <Button variant="outline" size="sm" icon={Plus} loading={busy} onClick={connect}>
                Add another
              </Button>
            )}
          </>
        )
      }
    >
      {!accounts ? (
        <SkeletonRows count={1} />
      ) : connected ? (
        <div className="breakdown">
          {accounts.map((item) => (
            <div className="accountRow" key={item.id}>
              <span className="avatar small">{(item.email || "?")[0]}</span>
              <div className="accountText">
                <strong>{item.email}</strong>
                <span className="muted small">
                  {item.last_synced_at
                    ? `Last synced ${new Date(item.last_synced_at).toLocaleString()}`
                    : "Never synced"}
                </span>
              </div>
              <Button
                variant="secondary"
                size="sm"
                icon={RefreshCw}
                loading={syncingId === item.id}
                disabled={syncingId !== null && syncingId !== item.id}
                onClick={() => syncNow(item)}
                aria-label={`Sync ${item.email}`}
              >
                Sync now
              </Button>
              <Button
                variant="ghost"
                size="sm"
                icon={Unlink}
                loading={removing === item.id}
                onClick={() => disconnect(item)}
                aria-label={`Disconnect ${item.email}`}
              >
                Disconnect
              </Button>
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={Mail}
          title="No mailbox connected"
          description="Connect to let the platform find bank alerts, invoices, and subscription email. It can never send or delete mail."
          action={<Button icon={Mail} loading={busy} onClick={connect}>Connect Gmail</Button>}
        />
      )}
      {justConnected && !error && (
        <p className="alert tone-success"><CheckCircle2 size={15} />Gmail connected successfully.</p>
      )}
      {syncNote && !error && (
        <p className="alert tone-success"><CheckCircle2 size={15} />{syncNote}</p>
      )}
      {error && <p className="alert tone-danger" role="alert"><AlertCircle size={15} />{error}</p>}
    </Card>
  );
}

function ImportView({ onImported, onGoto }) {
  const [step, setStep] = useState(0);
  const [statementType, setStatementType] = useState("credit_card");
  const [file, setFile] = useState(null);
  const [outline, setOutline] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [dragging, setDragging] = useState(false);
  const isPdf = !!file && file.name.toLowerCase().endsWith(".pdf");
  const imported = result?.records_imported ?? 0;
  const skipped = result?.records_skipped ?? 0;
  const typeLabel = STATEMENT_TYPES.find((item) => item.value === statementType)?.label;

  async function pick(chosen) {
    setError("");
    if (!chosen) return;
    const name = chosen.name.toLowerCase();
    if (!ACCEPTED.some((extension) => name.endsWith(extension))) {
      setFile(null);
      setOutline(null);
      return setError("This import supports CSV and PDF statements. Excel is not accepted yet.");
    }
    setFile(chosen);
    setOutline(name.endsWith(".csv") ? await readCsvOutline(chosen).catch(() => null) : null);
    setStep(2);
  }

  async function confirmImport() {
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", file);
    form.append("statement_type", statementType);
    const response = await api("/uploads/statements", { method: "POST", body: form }).catch(() => null);
    setBusy(false);
    if (!response) return setError("Cannot reach the backend on port 8000.");
    const payload = await response.json();
    if (!response.ok) return setError(detailText(payload.detail));
    setResult(payload);
    setStep(3);
    await onImported();
  }

  function restart() {
    setStep(0);
    setFile(null);
    setOutline(null);
    setResult(null);
    setError("");
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Money"
        title="Import data"
        description="Upload a statement or connect Gmail. Nothing is saved until you confirm."
      />

      <GmailCard onSynced={onImported} />

      <Card title="Upload a statement" icon={FileUp}>
        <Stepper steps={IMPORT_STEPS} current={step} />

        {step === 0 && (
          <FormSection
            title="What are you importing?"
            description="The type decides what each row means, so the same words are read correctly on either document."
          >
            <div className="choiceGrid" role="radiogroup" aria-label="Statement type">
              {STATEMENT_TYPES.map((item) => (
                <button
                  key={item.value}
                  type="button"
                  role="radio"
                  aria-checked={statementType === item.value}
                  className={statementType === item.value ? "choice active" : "choice"}
                  onClick={() => setStatementType(item.value)}
                >
                  <span className="choiceIcon"><item.icon size={18} /></span>
                  <strong>{item.label}</strong>
                  <span className="muted small">{item.detail}</span>
                </button>
              ))}
            </div>
          </FormSection>
        )}

        {step === 1 && (
          <FormSection title="Choose your file" description="CSV with date, merchant or description, and amount columns, or a text-based PDF statement.">
            <label
              className={`dropzone ${dragging ? "dragging" : ""}`}
              onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => { event.preventDefault(); setDragging(false); pick(event.dataTransfer.files?.[0]); }}
            >
              <span className="dropIcon"><Upload size={19} /></span>
              <strong>Drop a CSV or PDF here, or browse</strong>
              <span className="muted small">Maximum one statement at a time</span>
              <input type="file" accept=".csv,.pdf" onChange={(event) => pick(event.target.files?.[0])} />
            </label>
            {error && <p className="alert tone-danger" role="alert"><AlertCircle size={15} />{error}</p>}
          </FormSection>
        )}

        {step === 2 && (
          <FormSection title="Review before importing" description="Check this is the right file. The backend parses and validates every amount on import.">
            <dl className="summaryList">
              <div className="summaryRow"><dt>File</dt><dd>{file?.name}</dd></div>
              <div className="summaryRow"><dt>Statement type</dt><dd>{typeLabel}</dd></div>
              <div className="summaryRow"><dt>Format</dt><dd>{isPdf ? "PDF" : "CSV"}</dd></div>
              <div className="summaryRow"><dt>Size</dt><dd>{((file?.size || 0) / 1024).toFixed(1)} KB</dd></div>
              {isPdf ? (
                <div className="summaryRow">
                  <dt>Extraction</dt>
                  <dd>Text is read from the PDF on the server. Rows that do not look like
                    transactions are skipped.</dd>
                </div>
              ) : (
                <>
                  <div className="summaryRow"><dt>Data rows</dt><dd>{outline ? outline.rows : "Could not read"}</dd></div>
                  <div className="summaryRow">
                    <dt>Columns detected</dt>
                    <dd>
                      {outline?.columns.length
                        ? <span className="chipRow">{outline.columns.map((column) => <span className="chip" key={column}>{column}</span>)}</span>
                        : "Could not read the header row"}
                    </dd>
                  </div>
                </>
              )}
            </dl>
            {error && <p className="alert tone-danger" role="alert"><AlertCircle size={15} />{error}</p>}
            <p className="alert tone-info"><Shield size={15} />Duplicate transactions are detected automatically, so re-importing a period will not double-count.</p>
          </FormSection>
        )}

        {step === 3 && (
          <EmptyState
            icon={imported ? CheckCircle2 : AlertCircle}
            title={imported
              ? `Imported ${imported} transaction${imported === 1 ? "" : "s"}`
              : "No transactions were recognised"}
            description={imported
              ? `From ${file?.name} as a ${typeLabel?.toLowerCase()}. ${skipped
                  ? `${skipped} row${skipped === 1 ? "" : "s"} could not be read and were skipped. `
                  : ""}Transfers and duplicates are kept out of your totals.`
              : `${file?.name} was read, but no rows looked like transactions. ${isPdf
                  ? "This statement layout is not supported by the parser yet."
                  : "Check the file has date, merchant or description, and amount columns."}`}
            action={
              <div className="pageHeaderActions">
                {imported > 0 && (
                  <Button icon={ReceiptText} onClick={() => onGoto("transactions")}>View transactions</Button>
                )}
                <Button variant={imported ? "outline" : "primary"} icon={RefreshCw} onClick={restart}>
                  Import another
                </Button>
              </div>
            }
          />
        )}

        {step < 3 && (
          <div className="wizardFoot">
            <Button variant="ghost" icon={ArrowLeft} disabled={step === 0 || busy} onClick={() => { setStep(step - 1); setError(""); }}>
              Previous
            </Button>
            {step < 2 ? (
              <Button icon={ArrowRight} disabled={step === 1 && !file} onClick={() => setStep(step + 1)}>
                Continue
              </Button>
            ) : (
              <Button icon={Check} disabled={!file} loading={busy} onClick={confirmImport}>
                Import transactions
              </Button>
            )}
          </div>
        )}
      </Card>
    </PageContainer>
  );
}

/* ------------------------------------------------------------ assistant ---- */

function AssistantView({ chat, onSend, thinking }) {
  const [input, setInput] = useState("");

  function submit(event) {
    event?.preventDefault();
    if (!input.trim() || thinking) return;
    onSend(input);
    setInput("");
  }

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Intelligence"
        title="Assistant"
        description="Ask about your spending. Every figure comes from a backend tool, never from the model alone."
      />

      <Card className="chatCard">
        <div className="chatLog">
          {chat.length === 0 && !thinking && (
            <EmptyState
              icon={Bot}
              title="Ask your first question"
              description="The assistant reads your verified transactions and explains the result in plain language."
            />
          )}
          {chat.map((item, index) => (
            <div className={`bubble ${item.role}${item.error ? " error" : ""}`} key={index}>
              {item.text}
              {item.tool && <span className="toolTag"><Sparkles size={11} />{item.tool}</span>}
            </div>
          ))}
          {thinking && (
            <div className="bubble assistant">
              <Skeleton width={190} />
              <span className="toolTag" style={{ marginTop: 10 }}>Running backend tools…</span>
            </div>
          )}
        </div>

        <form onSubmit={submit}>
          {chat.length === 0 && (
            <div className="suggestions">
              {SUGGESTIONS.map((text) => (
                <button type="button" className="suggestion" key={text} onClick={() => setInput(text)}>{text}</button>
              ))}
            </div>
          )}
          <div className="composer">
            <input
              className="control"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="How much did I spend on food?"
              aria-label="Message the assistant"
              disabled={thinking}
            />
            <Button type="submit" icon={Send} iconOnly loading={thinking} disabled={!input.trim()} aria-label="Send message" />
          </div>
        </form>
      </Card>
    </PageContainer>
  );
}

/* ---------------------------------------------------------------- shell ---- */

function Nav({ view, onGoto, reviewCount }) {
  const groups = [...new Set(NAV.map((item) => item.group))];
  return (
    <>
      {groups.map((group) => (
        <div className="navGroup" key={group}>
          <p className="navLabel">{group}</p>
          {NAV.filter((item) => item.group === group).map((item) => (
            <a
              key={item.id}
              href={`#${item.id}`}
              className={view === item.id ? "navItem active" : "navItem"}
              aria-current={view === item.id ? "page" : undefined}
              onClick={() => onGoto(item.id)}
            >
              <item.icon size={17} />
              {item.label}
              {item.id === "transactions" && reviewCount > 0 && (
                <span className="navCount"><StatusBadge tone="warning">{reviewCount}</StatusBadge></span>
              )}
            </a>
          ))}
        </div>
      ))}
    </>
  );
}

function routeFromHash() {
  const id = (window.location.hash || "").slice(1);
  return NAV.some((item) => item.id === id) ? id : "dashboard";
}

function Workspace({ user, onSignedOut }) {
  const [view, setView] = useState(routeFromHash);
  const [summary, setSummary] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [subscriptions, setSubscriptions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [chat, setChat] = useState([]);
  const [thinking, setThinking] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  const [edits, setEdits] = useState({});
  const [savingId, setSavingId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [drawer, setDrawer] = useState(false);

  useEffect(() => {
    function onHash() {
      setView(routeFromHash());
    }
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const load = useCallback(async () => {
    const [summaryRes, transactionRes, subscriptionRes] = await Promise.all([
      api("/dashboard/summary"),
      api("/transactions"),
      api("/subscriptions"),
    ]);
    if (summaryRes.status === 401) return onSignedOut();
    setSummary(await summaryRes.json());
    setTransactions(await transactionRes.json());
    setSubscriptions(await subscriptionRes.json());
  }, [onSignedOut]);

  useEffect(() => {
    load()
      .catch(() => setLoadError("Start the backend on port 8000 to load your data."))
      .finally(() => setLoading(false));
  }, [load]);

  const reviewCount = useMemo(() => transactions.filter(needsReview).length, [transactions]);

  function goto(next) {
    window.location.hash = `#${next}`;
    setView(next);
    setDrawer(false);
  }

  async function sendChat(message) {
    setChat((items) => [...items, { role: "user", text: message }]);
    setThinking(true);
    const response = await json("/agent/chat", { message, conversation_id: conversationId }).catch(() => null);
    setThinking(false);
    if (!response) return setChat((items) => [...items, { role: "assistant", text: "Cannot reach the backend on port 8000.", error: true }]);
    if (response.status === 401) return onSignedOut();
    const payload = await response.json();
    if (!response.ok) {
      return setChat((items) => [...items, { role: "assistant", text: detailText(payload.detail), error: true }]);
    }
    setConversationId(payload.conversation_id);
    const tool = (payload.tools_used || []).join(", ");
    setChat((items) => [...items, { role: "assistant", text: payload.answer, tool }]);
  }

  function edit(transaction, key, value) {
    setEdits({
      ...edits,
      [transaction.id]: {
        merchant: transaction.merchant,
        category: transaction.category,
        ...edits[transaction.id],
        [key]: value,
      },
    });
  }

  async function save(transaction) {
    const draft = edits[transaction.id];
    if (!draft) return;
    setSavingId(transaction.id);
    const response = await json(`/transactions/${transaction.id}`, draft, "PATCH");
    setSavingId(null);
    if (response.status === 401) return onSignedOut();
    if (!response.ok) return setLoadError(detailText((await response.json()).detail));
    setEdits(Object.fromEntries(Object.entries(edits).filter(([id]) => id !== transaction.id)));
    await load();
  }

  async function deleteTxn(transaction) {
    const confirmed = window.confirm(`Delete ${transaction.merchant} for ${currency(transaction.amount)}?`);
    if (!confirmed) return;
    setDeletingId(transaction.id);
    const response = await api(`/transactions/${transaction.id}`, { method: "DELETE" }).catch(() => null);
    setDeletingId(null);
    if (!response) return setLoadError("Cannot reach the backend on port 8000.");
    if (response.status === 401) return onSignedOut();
    if (!response.ok) return setLoadError(detailText((await response.json()).detail));
    setEdits(Object.fromEntries(Object.entries(edits).filter(([id]) => id !== transaction.id)));
    await load();
  }

  async function signOut() {
    await api("/auth/logout", { method: "POST" });
    onSignedOut();
  }

  const sidebar = (
    <>
      <div className="brand">
        <span className="brandMark"><CreditCard size={17} /></span> Expense AI
      </div>
      <Nav view={view} onGoto={goto} reviewCount={reviewCount} />
      <div className="sidebarFoot">
        <div className="userChip">
          <span className="avatar">{initials(user.display_name)}</span>
          <div>
            <p>{user.display_name}</p>
            <small>{user.email}</small>
          </div>
        </div>
        <a className="navItem" onClick={signOut} role="button" tabIndex={0}
           onKeyDown={(event) => event.key === "Enter" && signOut()}>
          <LogOut size={17} /> Sign out
        </a>
      </div>
    </>
  );

  const active = NAV.find((item) => item.id === view) || NAV[0];

  return (
    <div className="shell">
      <aside className="sidebar">{sidebar}</aside>

      <Modal open={drawer} placement="left" onClose={() => setDrawer(false)} title="Menu">
        <div className="drawerNav">
          <Nav view={view} onGoto={goto} reviewCount={reviewCount} />
          <a className="navItem" onClick={signOut} role="button" tabIndex={0}
             onKeyDown={(event) => event.key === "Enter" && signOut()}>
            <LogOut size={17} /> Sign out
          </a>
        </div>
      </Modal>

      <div>
        <div className="topbar">
          <Button className="menuButton" variant="ghost" icon={Menu} iconOnly onClick={() => setDrawer(true)} aria-label="Open menu" />
          <span className="topbarTitle">{active.label}</span>
        </div>

        {loadError && (
          <div style={{ padding: "16px 24px 0" }}>
            <p className="alert tone-danger" role="alert"><AlertCircle size={15} />{loadError}</p>
          </div>
        )}

        {view === "dashboard" && <DashboardView summary={summary} subscriptions={subscriptions} loading={loading} onGoto={goto} />}
        {view === "transactions" && (
          <TransactionsView
            transactions={transactions}
            loading={loading}
            edits={edits}
            onEdit={edit}
            onSave={save}
            onDelete={deleteTxn}
            savingId={savingId}
            deletingId={deletingId}
            onGoto={goto}
          />
        )}
        {view === "upload" && <ImportView onImported={load} onGoto={goto} />}
        {view === "assistant" && <AssistantView chat={chat} onSend={sendChat} thinking={thinking} />}
      </div>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    api("/auth/me")
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then(setUser)
      .finally(() => setChecking(false));
  }, []);

  if (checking) {
    return (
      <div className="centerScreen">
        <span className="brandMark"><CreditCard size={17} color="#fff" /></span>
        <p className="muted small">Loading your workspace…</p>
      </div>
    );
  }
  if (!user) return <AuthScreen onSignedIn={setUser} />;
  return <Workspace user={user} onSignedOut={() => setUser(null)} />;
}
