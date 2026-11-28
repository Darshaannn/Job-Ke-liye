import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Briefcase,
  Building2,
  CheckCircle2,
  FileText,
  Inbox,
  LayoutDashboard,
  Menu,
  Radio,
  RefreshCw,
  Send,
  Settings,
  ShieldAlert,
  ShieldCheck,
  User,
} from "lucide-react";
import OnboardingWizard from "./OnboardingWizard";
import {
  AnalyticsSummary,
  DashboardSummary,
  MatchItem,
  ProfileData,
  fetchAnalytics,
  fetchDashboardSummary,
  fetchMatches,
  fetchOnboardingStatus,
  fetchProfile,
  importManualJob,
  initSession,
  matchJob,
  toggleControl,
} from "./api/client";

type NavTab =
  | "overview"
  | "discovery"
  | "inbox"
  | "queue"
  | "companies"
  | "outreach"
  | "tracker"
  | "analytics"
  | "profile"
  | "settings"
  | "logs"
  | "security";

const C = {
  bg: "#09090b",
  surface: "#18181b",
  border: "#27272a",
  text: "#f4f4f5",
  muted: "#a1a1aa",
  indigo: "#6366f1",
  green: "#22c55e",
  amber: "#f59e0b",
  red: "#ef4444",
};

export default function App() {
  const [onboardingDone, setOnboardingDone] = useState<boolean | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [tab, setTab] = useState<NavTab>("overview");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsSummary | null>(null);
  const [filter, setFilter] = useState<string>("");
  const [events, setEvents] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const [company, setCompany] = useState("");
  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [importMsg, setImportMsg] = useState<string | null>(null);

  async function loadAll(currentFilter = filter) {
    setLoading(true);
    setError(null);
    try {
      const ob = await fetchOnboardingStatus();
      setOnboardingDone(ob.completed);
      const [s, m, p, a] = await Promise.all([
        fetchDashboardSummary(),
        fetchMatches(currentFilter || undefined),
        fetchProfile(),
        fetchAnalytics(),
      ]);
      setSummary(s);
      setMatches(m);
      setProfile(p);
      setAnalytics(a);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Backend request failed. Check PostgreSQL (.env) and run alembic upgrade head."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let es: EventSource | null = null;
    initSession()
      .then(() => {
        void loadAll();
        es = new EventSource("/api/v1/events");
        es.onmessage = (ev) => {
          setEvents((prev) => [ev.data, ...prev].slice(0, 25));
        };
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Session initialization failed");
        setLoading(false);
      });
    return () => {
      es?.close();
    };
  }, []);

  async function handleToggle(kind: "discovery" | "kill-switch", nextVal: boolean) {
    try {
      const updated = await toggleControl(kind, nextVal);
      setSummary((prev) => (prev ? { ...prev, controls: updated } : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update control");
    }
  }

  async function handleImport(e: React.FormEvent) {
    e.preventDefault();
    setImportMsg(null);
    try {
      const job = await importManualJob({
        source_name: "manual",
        external_job_id: `manual-${Date.now()}`,
        company_name: company,
        title,
        location_text: "Mumbai",
        remote_scope: "mumbai_hybrid",
        stipend_min: 15000,
        stipend_currency: "INR",
        stipend_period: "monthly",
        description_text: desc,
      });
      await matchJob(job.id);
      setImportMsg(`Imported & scored #${job.id}: ${job.title} at ${job.company_name}`);
      setCompany("");
      setTitle("");
      setDesc("");
      void loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    }
  }

  if (onboardingDone === false) {
    return (
      <div style={{ minHeight: "100vh", background: C.bg, padding: 24 }}>
        <OnboardingWizard onComplete={() => void loadAll()} />
      </div>
    );
  }

  const workspaceNav: { id: NavTab; label: string; icon: React.ReactNode }[] = [
    { id: "overview", label: "Overview", icon: <LayoutDashboard size={16} /> },
    { id: "discovery", label: "Live Discovery", icon: <Radio size={16} /> },
    { id: "inbox", label: "Job Inbox", icon: <Inbox size={16} /> },
    { id: "queue", label: "Application Queue", icon: <FileText size={16} /> },
    { id: "companies", label: "Companies", icon: <Building2 size={16} /> },
    { id: "outreach", label: "Outreach", icon: <Send size={16} /> },
    { id: "tracker", label: "Tracker", icon: <Briefcase size={16} /> },
    { id: "analytics", label: "Analytics", icon: <BarChart3 size={16} /> },
  ];

  const configNav: { id: NavTab; label: string; icon: React.ReactNode }[] = [
    { id: "profile", label: "Candidate Profile", icon: <User size={16} /> },
    { id: "settings", label: "Settings", icon: <Settings size={16} /> },
    { id: "logs", label: "Activity Logs", icon: <Activity size={16} /> },
    { id: "security", label: "Security Centre", icon: <ShieldCheck size={16} /> },
  ];

  const cardStyle: React.CSSProperties = {
    background: C.surface,
    border: `1px solid ${C.border}`,
    borderRadius: 8,
    padding: 16,
  };

  return (
    <div style={{ display: "flex", minHeight: "100vh", background: C.bg, color: C.text }}>
      {/* Collapsible Sidebar */}
      <aside
        style={{
          width: collapsed ? 64 : 240,
          background: C.surface,
          borderRight: `1px solid ${C.border}`,
          padding: 12,
          display: "flex",
          flexDirection: "column",
          gap: 4,
          transition: "width 150ms ease",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "6px 8px", marginBottom: 8 }}>
          {!collapsed && <span style={{ fontWeight: 700, fontSize: 15, letterSpacing: -0.3 }}>CareerPilot</span>}
          <button
            aria-label="Toggle sidebar"
            onClick={() => setCollapsed((c) => !c)}
            style={{ background: "transparent", border: "none", color: C.muted, cursor: "pointer", padding: 4 }}
          >
            <Menu size={18} />
          </button>
        </div>

        {!collapsed && <div style={{ fontSize: 11, fontWeight: 600, color: C.muted, padding: "6px 8px" }}>WORKSPACE</div>}
        {workspaceNav.map((item) => (
          <button
            key={item.id}
            onClick={() => setTab(item.id)}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              padding: "8px 10px",
              background: tab === item.id ? "#27272a" : "transparent",
              color: tab === item.id ? C.text : C.muted,
              border: "none",
              borderRadius: 6,
              cursor: "pointer",
              fontSize: 13,
              fontWeight: tab === item.id ? 600 : 400,
            }}
          >
            {item.icon}
            {!collapsed && <span>{item.label}</span>}
          </button>
        ))}

        {!collapsed && <div style={{ fontSize: 11, fontWeight: 600, color: C.muted, padding: "12px 8px 6px" }}>CONFIGURATION</div>}
        {configNav.map((item) => (
          <button
            key={item.id}
            onClick={() => setTab(item.id)}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              padding: "8px 10px",
              background: tab === item.id ? "#27272a" : "transparent",
              color: tab === item.id ? C.text : C.muted,
              border: "none",
              borderRadius: 6,
              cursor: "pointer",
              fontSize: 13,
              fontWeight: tab === item.id ? 600 : 400,
            }}
          >
            {item.icon}
            {!collapsed && <span>{item.label}</span>}
          </button>
        ))}
      </aside>

      {/* Main Content */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        {/* Top Header */}
        <header
          style={{
            height: 56,
            borderBottom: `1px solid ${C.border}`,
            padding: "0 24px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <span style={{ fontWeight: 600, fontSize: 15, textTransform: "capitalize" }}>{tab}</span>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span
              style={{
                fontSize: 12,
                padding: "4px 8px",
                borderRadius: 4,
                background: "#1e1b4b",
                color: "#a5b4fc",
                border: `1px solid ${C.indigo}`,
              }}
            >
              {summary?.controls.dry_run !== false ? "DRY_RUN: ON" : "DRY_RUN: OFF"}
            </span>
            <button
              onClick={() => void handleToggle("kill-switch", !(summary?.controls.outbound_kill_switch ?? true))}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 6,
                fontSize: 12,
                padding: "6px 10px",
                borderRadius: 6,
                border: `1px solid ${C.red}`,
                background: summary?.controls.outbound_kill_switch !== false ? "#450a0a" : "transparent",
                color: "#fca5a5",
                cursor: "pointer",
              }}
            >
              <ShieldAlert size={14} />
              {summary?.controls.outbound_kill_switch !== false ? "Kill Switch: ACTIVE" : "Emergency Stop"}
            </button>
          </div>
        </header>

        <main style={{ flex: 1, padding: 24, overflowY: "auto" }}>
          {error && (
            <div
              style={{
                background: "#450a0a",
                border: `1px solid ${C.red}`,
                color: "#fecaca",
                padding: 14,
                borderRadius: 8,
                marginBottom: 20,
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <span style={{ fontSize: 13 }}>
                <strong>API / Database Error:</strong> {error}
              </span>
              <button
                onClick={() => void loadAll()}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                  background: C.surface,
                  color: C.text,
                  border: `1px solid ${C.border}`,
                  padding: "6px 12px",
                  borderRadius: 6,
                  cursor: "pointer",
                }}
              >
                <RefreshCw size={14} /> Retry
              </button>
            </div>
          )}

          {loading && <p style={{ color: C.muted }}>Loading local API...</p>}

          {!loading && tab === "overview" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 16 }}>
                <div style={cardStyle}>
                  <div style={{ fontSize: 12, color: C.muted }}>Eligible Matches</div>
                  <div style={{ fontSize: 28, fontWeight: 700, color: C.green }}>{summary?.counts.eligible ?? 0}</div>
                </div>
                <div style={cardStyle}>
                  <div style={{ fontSize: 12, color: C.muted }}>Needs Review</div>
                  <div style={{ fontSize: 28, fontWeight: 700, color: C.amber }}>{summary?.counts.review ?? 0}</div>
                </div>
                <div style={cardStyle}>
                  <div style={{ fontSize: 12, color: C.muted }}>Confirmed Applied</div>
                  <div style={{ fontSize: 28, fontWeight: 700, color: C.indigo }}>{analytics?.confirmed_applications ?? 0}</div>
                </div>
                <div style={cardStyle}>
                  <div style={{ fontSize: 12, color: C.muted }}>Dry-Run Attempts</div>
                  <div style={{ fontSize: 28, fontWeight: 700 }}>{analytics?.dry_run_attempts ?? 0}</div>
                </div>
              </div>

              <div style={cardStyle}>
                <h3 style={{ marginTop: 0, fontSize: 14 }}>Live Activity (SSE)</h3>
                {events.length === 0 ? (
                  <p style={{ color: C.muted, fontSize: 13 }}>No live events recorded yet.</p>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: C.muted }}>
                    {events.map((e, i) => (
                      <li key={i}>{e}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}

          {!loading && tab === "discovery" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Manual Job Import & Scoring</h2>
              <form onSubmit={(e) => void handleImport(e)} style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: 460 }}>
                <input
                  placeholder="Company Name"
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                  required
                  style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}
                />
                <input
                  placeholder="Job Title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                  style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}
                />
                <textarea
                  placeholder="Job Description"
                  value={desc}
                  onChange={(e) => setDesc(e.target.value)}
                  rows={4}
                  required
                  style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}
                />
                <button
                  type="submit"
                  style={{ padding: "8px 14px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                >
                  Import & Score Job
                </button>
              </form>
              {importMsg && (
                <p style={{ color: C.green, fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
                  <CheckCircle2 size={14} /> {importMsg}
                </p>
              )}
            </div>
          )}

          {!loading && tab === "inbox" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>Job Inbox</h2>
                <select
                  value={filter}
                  onChange={(e) => {
                    setFilter(e.target.value);
                    void loadAll(e.target.value);
                  }}
                  style={{ padding: 6, background: C.surface, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}
                >
                  <option value="">All</option>
                  <option value="eligible">Eligible</option>
                  <option value="review">Review</option>
                  <option value="excluded">Excluded</option>
                </select>
              </div>
              {matches.length === 0 ? (
                <div style={cardStyle}>
                  <p style={{ color: C.muted, margin: 0 }}>No matched jobs found. Import a job in Live Discovery to score it.</p>
                </div>
              ) : (
                matches.map((m) => (
                  <div key={m.id} style={cardStyle}>
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong>{m.job_title} — {m.company_name}</strong>
                      <span style={{ fontSize: 12, color: C.indigo }}>Score: {m.fit_score} ({m.eligibility_status})</span>
                    </div>
                    <p style={{ fontSize: 13, color: C.muted, margin: "8px 0 0" }}>
                      Matched: {m.explanation.matched_skills.join(", ") || "None"} | Gaps: {m.explanation.gaps.join(", ") || "None"}
                    </p>
                  </div>
                ))
              )}
            </div>
          )}

          {!loading && tab === "profile" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Candidate Profile</h2>
              {!profile ? (
                <p style={{ color: C.muted }}>Profile unavailable until backend DB is connected.</p>
              ) : (
                <div style={{ fontSize: 14, display: "flex", flexDirection: "column", gap: 6 }}>
                  <div><strong>Name:</strong> {profile.display_name} (Revision {profile.revision})</div>
                  <div><strong>Mode:</strong> {profile.is_synthetic ? "Synthetic" : "Real"}</div>
                  <div><strong>City:</strong> {profile.contact.city}</div>
                </div>
              )}
            </div>
          )}

          {!loading && tab === "analytics" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Analytics</h2>
              {!analytics ? (
                <p style={{ color: C.muted }}>Analytics unavailable.</p>
              ) : (
                <div style={{ fontSize: 14, display: "flex", flexDirection: "column", gap: 6 }}>
                  <div>Total Matches: {analytics.total_matches}</div>
                  <div>Confirmed Applications: {analytics.confirmed_applications}</div>
                  <div>Unconfirmed Attempts: {analytics.unconfirmed_attempts}</div>
                  <div>Dry-Run Attempts: {analytics.dry_run_attempts}</div>
                </div>
              )}
            </div>
          )}

          {!loading && (tab === "queue" || tab === "companies" || tab === "outreach" || tab === "tracker" || tab === "settings" || tab === "logs" || tab === "security") && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16, textTransform: "capitalize" }}>{tab}</h2>
              <p style={{ color: C.muted, fontSize: 13 }}>
                Connected to local API (`/api/v1`). Ensure PostgreSQL 18 is configured in `.env` and `alembic upgrade head` is executed to persist records.
              </p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
