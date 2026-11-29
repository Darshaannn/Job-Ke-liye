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
  FactItem,
  MatchItem,
  PreferencesData,
  ProfileData,
  SourceItem,
  approvePackage,
  createCompany,
  createContact,
  createFact,
  createOutreachDraft,
  createPackage,
  decideMatch,
  deleteFact,
  executeApplication,
  fetchAiStatus,
  fetchAnalytics,
  fetchDashboardSummary,
  fetchFacts,
  fetchMatches,
  fetchOnboardingStatus,
  fetchPreferences,
  fetchProfile,
  fetchSources,
  importManualJob,
  initSession,
  matchJob,
  parseResumeFile,
  scanAllSources,
  scanAtsBoard,
  testGroqConnection,
  toggleControl,
  updatePreferences,
  updateProfile,
  upsertSource,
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
  const [prefs, setPrefs] = useState<PreferencesData | null>(null);
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [aiStatus, setAiStatus] = useState<{ default_provider: string; groq_configured: boolean; groq_models: string[] } | null>(null);
  const [groqTestMsg, setGroqTestMsg] = useState<string | null>(null);
  const [facts, setFacts] = useState<FactItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsSummary | null>(null);
  const [filter, setFilter] = useState<string>("eligible");
  const [events, setEvents] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  // Queue & Outreach state
  const [approvedJobIds, setApprovedJobIds] = useState<number[]>([]);
  const [activePkg, setActivePkg] = useState<{ id: number; job_id: number; payload_hash: string; attachment_hash: string; cover_letter: string; model_id: string; nonce?: string } | null>(null);
  const [compName, setCompName] = useState("");
  const [compDomain, setCompDomain] = useState("");
  const [lastCompId, setLastCompId] = useState<number | null>(null);
  const [contactName, setContactName] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [lastContactId, setLastContactId] = useState<number | null>(null);
  const [outreachDraft, setOutreachDraft] = useState<string | null>(null);
  const [newSrcName, setNewSrcName] = useState("greenhouse");
  const [newSrcBoard, setNewSrcBoard] = useState("");

  // Editable profile & fact state
  const [profName, setProfName] = useState("");
  const [profEmail, setProfEmail] = useState("");
  const [profPhone, setProfPhone] = useState("");
  const [profCity, setProfCity] = useState("Mumbai");
  const [profMsg, setProfMsg] = useState<string | null>(null);
  const [factCat, setFactCat] = useState("skill");
  const [factKey, setFactKey] = useState("");
  const [factVal, setFactVal] = useState("");

  const [company, setCompany] = useState("");
  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [importMsg, setImportMsg] = useState<string | null>(null);

  // Automatic ATS Discovery state
  const [atsSource, setAtsSource] = useState<"greenhouse" | "lever" | "ashby">("greenhouse");
  const [atsBoard, setAtsBoard] = useState("vercel");
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<string | null>(null);

  async function loadAll(currentFilter = filter) {
    setLoading(true);
    setError(null);
    try {
      const ob = await fetchOnboardingStatus();
      setOnboardingDone(ob.completed);
      const [s, m, p, f, a, pr, src, ai] = await Promise.all([
        fetchDashboardSummary(),
        fetchMatches(currentFilter || undefined),
        fetchProfile(),
        fetchFacts(),
        fetchAnalytics(),
        fetchPreferences(),
        fetchSources(),
        fetchAiStatus(),
      ]);
      setSummary(s);
      setMatches(m);
      setProfile(p);
      setFacts(f);
      setProfName(p.display_name);
      setProfEmail(p.contact.email);
      setProfPhone(p.contact.phone || "");
      setProfCity(p.contact.city);
      setAnalytics(a);
      setPrefs(pr);
      setSources(src);
      setAiStatus(ai);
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

  async function handleStartDiscovery(e: React.FormEvent) {
    e.preventDefault();
    setScanning(true);
    setScanResult(null);
    setError(null);
    try {
      await toggleControl("discovery", true);
      const res = await scanAtsBoard(atsSource, atsBoard.trim());
      setScanResult(
        `Scanned ${res.source}/${res.board}: ${res.total_retrieved} retrieved, ${res.imported} new, ${res.duplicates_skipped} duplicates skipped, ${res.internships_identified} internships, ${res.matched} matched (${res.eligible} eligible, ${res.review} review, ${res.excluded} excluded).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discovery scan failed");
    } finally {
      setScanning(false);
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
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={cardStyle}>
                <h2 style={{ marginTop: 0, fontSize: 16 }}>Automatic ATS Discovery</h2>
                <form
                  onSubmit={(e) => void handleStartDiscovery(e)}
                  style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}
                >
                  <select
                    value={atsSource}
                    onChange={(e) =>
                      setAtsSource(e.target.value as "greenhouse" | "lever" | "ashby")
                    }
                    style={{
                      padding: 8,
                      background: C.bg,
                      color: C.text,
                      border: `1px solid ${C.border}`,
                      borderRadius: 6,
                    }}
                  >
                    <option value="greenhouse">Greenhouse</option>
                    <option value="lever">Lever</option>
                    <option value="ashby">Ashby</option>
                  </select>
                  <input
                    placeholder="Verified Board Token (e.g. vercel)"
                    value={atsBoard}
                    onChange={(e) => setAtsBoard(e.target.value)}
                    required
                    style={{
                      padding: 8,
                      minWidth: 240,
                      background: C.bg,
                      color: C.text,
                      border: `1px solid ${C.border}`,
                      borderRadius: 6,
                    }}
                  />
                  <button
                    type="submit"
                    disabled={scanning}
                    style={{
                      padding: "8px 16px",
                      background: C.indigo,
                      color: "#fff",
                      border: "none",
                      borderRadius: 6,
                      cursor: "pointer",
                      fontWeight: 600,
                    }}
                  >
                    {scanning ? "Scanning..." : "Start Discovery"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleToggle("discovery", false)}
                    style={{
                      padding: "8px 14px",
                      background: "transparent",
                      color: C.muted,
                      border: `1px solid ${C.border}`,
                      borderRadius: 6,
                      cursor: "pointer",
                    }}
                  >
                    Stop Discovery
                  </button>
                </form>
                {scanResult && (
                  <p style={{ color: C.green, fontSize: 13, marginTop: 10 }}>{scanResult}</p>
                )}
              </div>

              <div style={cardStyle}>
                <h3 style={{ marginTop: 0, fontSize: 14 }}>Manual Job Import & Scoring (Secondary)</h3>
                <form
                  onSubmit={(e) => void handleImport(e)}
                  style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: 460 }}
                >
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
                    rows={3}
                    required
                    style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}
                  />
                  <button
                    type="submit"
                    style={{ padding: "8px 14px", background: C.surface, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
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
                  <option value="eligible">Recommended (Eligible)</option>
                  <option value="review">Needs Review</option>
                  <option value="excluded">Excluded</option>
                  <option value="">All Vacancies</option>
                </select>
              </div>
              {matches.length === 0 ? (
                <div style={cardStyle}>
                  <p style={{ color: C.muted, margin: 0 }}>
                    No matching internships found for your preferences. Try Needs Review or Live Discovery.
                  </p>
                </div>
              ) : (
                matches.map((m) => (
                  <div key={m.id} style={cardStyle}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <strong>{m.job_title} — {m.company_name}</strong>
                      <span style={{ fontSize: 12, color: C.indigo }}>Score: {m.fit_score} ({m.eligibility_status})</span>
                    </div>
                    <p style={{ fontSize: 13, color: C.muted, margin: "8px 0" }}>
                      Matched: {m.explanation.matched_skills.join(", ") || "None"} | Gaps: {m.explanation.gaps.join(", ") || "None"}
                    </p>
                    <div style={{ display: "flex", gap: 8 }}>
                      <button
                        onClick={() => void decideMatch(m.id, "approved").then(() => loadAll())}
                        style={{ padding: "4px 10px", background: C.green, color: "#000", border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                      >
                        Approve for Prep
                      </button>
                      <button
                        onClick={() => void decideMatch(m.id, "rejected").then(() => loadAll())}
                        style={{ padding: "4px 10px", background: "transparent", color: C.red, border: `1px solid ${C.red}`, borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {!loading && tab === "profile" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div style={cardStyle}>
                <h2 style={{ marginTop: 0, fontSize: 16 }}>Resume Upload (PDF / DOCX)</h2>
                <input
                  type="file"
                  accept=".pdf,.docx"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) {
                      void parseResumeFile(f).then((res) => {
                        if (res.email) setProfEmail(res.email);
                        if (res.phone) setProfPhone(res.phone);
                        setProfMsg(`Parsed ${res.filename}: found ${res.skills.length} skills.`);
                      }).catch((err) => setError(err instanceof Error ? err.message : "Parse failed"));
                    }
                  }}
                />
              </div>

              <div style={cardStyle}>
                <h2 style={{ marginTop: 0, fontSize: 16 }}>
                  Candidate Profile ({profile?.is_synthetic ? "Synthetic Mode" : "Real Profile"} — Rev {profile?.revision ?? 1})
                </h2>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 420 }}>
                  <input placeholder="Full Name" value={profName} onChange={(e) => setProfName(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <input placeholder="Email" value={profEmail} onChange={(e) => setProfEmail(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <input placeholder="Phone" value={profPhone} onChange={(e) => setProfPhone(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <input placeholder="City" value={profCity} onChange={(e) => setProfCity(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <button
                    onClick={() =>
                      void updateProfile({
                        display_name: profName,
                        contact: { email: profEmail, phone: profPhone || null, city: profCity },
                        is_synthetic: false,
                      }).then(() => {
                        setProfMsg("Saved real candidate profile.");
                        return loadAll();
                      })
                    }
                    style={{ padding: "8px 14px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                  >
                    Save My Candidate Profile
                  </button>
                  {profMsg && <p style={{ color: C.green, fontSize: 13 }}>{profMsg}</p>}
                </div>
              </div>

              <div style={cardStyle}>
                <h3 style={{ marginTop: 0, fontSize: 14 }}>Verified Facts (Skills, Education, Projects)</h3>
                <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
                  <select value={factCat} onChange={(e) => setFactCat(e.target.value)} style={{ padding: 6, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}>
                    <option value="skill">Skill</option>
                    <option value="education">Education</option>
                    <option value="project">Project</option>
                    <option value="experience">Experience</option>
                  </select>
                  <input placeholder="Key (e.g. python)" value={factKey} onChange={(e) => setFactKey(e.target.value)} style={{ padding: 6, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <input placeholder="Value" value={factVal} onChange={(e) => setFactVal(e.target.value)} style={{ padding: 6, flex: 1, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <button
                    onClick={() =>
                      void createFact({ category: factCat, fact_key: factKey, value: factVal }).then(() => {
                        setFactKey("");
                        setFactVal("");
                        return loadAll();
                      })
                    }
                    style={{ padding: "6px 12px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer" }}
                  >
                    Add Fact
                  </button>
                </div>
                {facts.map((f) => (
                  <div key={f.id} style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", borderBottom: `1px solid ${C.border}`, fontSize: 13 }}>
                    <span><strong>[{f.category}]</strong> {f.fact_key}: {f.value}</span>
                    <button onClick={() => void deleteFact(f.id).then(() => loadAll())} style={{ background: "transparent", color: C.red, border: "none", cursor: "pointer" }}>Delete</button>
                  </div>
                ))}
              </div>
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

          {!loading && tab === "queue" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div style={cardStyle}>
                <h2 style={{ marginTop: 0, fontSize: 16 }}>Application Queue</h2>
                {approvedJobIds.length === 0 && !activePkg ? (
                  <div>
                    <p style={{ color: C.muted, fontSize: 13 }}>No approved opportunities yet.</p>
                    <button onClick={() => setTab("inbox")} style={{ padding: "6px 12px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer" }}>
                      Go to Job Inbox
                    </button>
                  </div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    {approvedJobIds.map((jid) => (
                      <div key={jid} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: 8, border: `1px solid ${C.border}`, borderRadius: 6 }}>
                        <span>Job #{jid} — Approved for Preparation</span>
                        <button
                          onClick={() =>
                            void createPackage(jid).then((pkg) =>
                              setActivePkg({
                                id: pkg.id,
                                job_id: pkg.job_id,
                                payload_hash: pkg.payload_hash,
                                attachment_hash: pkg.attachment_hash,
                                cover_letter: pkg.draft.cover_letter,
                                model_id: pkg.draft.model_id,
                              })
                            )
                          }
                          style={{ padding: "6px 12px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer" }}
                        >
                          Generate Application Package
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              {activePkg && (
                <div style={cardStyle}>
                  <h3 style={{ marginTop: 0, fontSize: 14 }}>Package #{activePkg.id} (Provider: {activePkg.model_id})</h3>
                  <textarea value={activePkg.cover_letter} onChange={(e) => setActivePkg({ ...activePkg, cover_letter: e.target.value })} rows={6} style={{ width: "100%", padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                    <button
                      onClick={() =>
                        void approvePackage(activePkg.id, activePkg.payload_hash, activePkg.attachment_hash).then((a) =>
                          setActivePkg({ ...activePkg, nonce: a.nonce })
                        )
                      }
                      style={{ padding: "6px 12px", background: C.green, color: "#000", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                    >
                      Approve for Manual Handoff
                    </button>
                    {activePkg.nonce && (
                      <button
                        onClick={() =>
                          void executeApplication({
                            package_id: activePkg.id,
                            approval_nonce: activePkg.nonce!,
                            idempotency_key: `manual-${activePkg.id}-${Date.now()}`,
                            source_name: "linkedin",
                            manual_confirmed: true,
                          }).then(() => loadAll())
                        }
                        style={{ padding: "6px 12px", background: C.surface, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6, cursor: "pointer" }}
                      >
                        Record Manual Handoff
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {!loading && tab === "companies" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Company Intelligence</h2>
              <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
                <input placeholder="Company Name" value={compName} onChange={(e) => setCompName(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                <input placeholder="Official Domain" value={compDomain} onChange={(e) => setCompDomain(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                <button
                  onClick={() =>
                    void createCompany({ name: compName, official_domain: compDomain || undefined, verification_status: "verified", evidence_summary: "Verified via official careers page" }).then((c) => {
                      setLastCompId(c.id);
                      setCompName("");
                      setCompDomain("");
                    })
                  }
                  style={{ padding: "8px 14px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer" }}
                >
                  Add Verified Company
                </button>
              </div>
              {lastCompId && <p style={{ color: C.green, fontSize: 13 }}>Saved Company #{lastCompId}</p>}
            </div>
          )}

          {!loading && tab === "outreach" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Outreach Centre (Manual LinkedIn & Drafts)</h2>
              <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
                <input placeholder="Contact Name" value={contactName} onChange={(e) => setContactName(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                <input placeholder="Verified Hiring Email" value={contactEmail} onChange={(e) => setContactEmail(e.target.value)} style={{ padding: 8, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                <button
                  disabled={!lastCompId}
                  onClick={() =>
                    lastCompId &&
                    void createContact({ company_id: lastCompId, full_name: contactName, role_title: "Hiring Lead", email: contactEmail || undefined, is_verified_hiring_contact: true }).then((ct) =>
                      setLastContactId(ct.id)
                    )
                  }
                  style={{ padding: "8px 14px", background: C.surface, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6, cursor: "pointer" }}
                >
                  Add Contact
                </button>
                <button
                  disabled={!lastCompId || !lastContactId}
                  onClick={() =>
                    lastCompId &&
                    lastContactId &&
                    void createOutreachDraft({ company_id: lastCompId, contact_id: lastContactId, channel: "linkedin_manual", outreach_type: "speculative" }).then((d) =>
                      setOutreachDraft(d.body_text)
                    )
                  }
                  style={{ padding: "8px 14px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer" }}
                >
                  Generate LinkedIn Draft
                </button>
              </div>
              {outreachDraft && <pre style={{ background: C.bg, padding: 12, borderRadius: 6, whiteSpace: "pre-wrap", fontSize: 13 }}>{outreachDraft}</pre>}
            </div>
          )}

          {!loading && tab === "tracker" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Application Tracker</h2>
              <p style={{ fontSize: 13, color: C.muted }}>
                Confirmed Applications: {analytics?.confirmed_applications ?? 0} | Unconfirmed: {analytics?.unconfirmed_attempts ?? 0} | Dry-Run: {analytics?.dry_run_attempts ?? 0}
              </p>
            </div>
          )}

          {!loading && tab === "settings" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div style={cardStyle}>
                <h2 style={{ marginTop: 0, fontSize: 16 }}>Job Search Preferences</h2>
                {prefs && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: 460 }}>
                    <label style={{ fontSize: 13 }}>
                      Minimum Monthly Stipend (INR):{" "}
                      <input
                        type="number"
                        value={prefs.min_stipend_amount ?? 7000}
                        onChange={(e) => setPrefs({ ...prefs, min_stipend_amount: Number(e.target.value) })}
                        style={{ padding: 6, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}
                      />
                    </label>
                    <label style={{ fontSize: 13 }}>
                      <input
                        type="checkbox"
                        checked={prefs.flag_unknown_stipend}
                        onChange={(e) => setPrefs({ ...prefs, flag_unknown_stipend: e.target.checked })}
                      />{" "}
                      Include unknown stipends under Needs Review
                    </label>
                    <button
                      onClick={() => void updatePreferences(prefs).then(() => loadAll())}
                      style={{ padding: "8px 14px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                    >
                      Save Preferences
                    </button>
                  </div>
                )}
              </div>

              <div style={cardStyle}>
                <h3 style={{ marginTop: 0, fontSize: 14 }}>Configured ATS Sources ({sources.length})</h3>
                <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
                  <select value={newSrcName} onChange={(e) => setNewSrcName(e.target.value)} style={{ padding: 6, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }}>
                    <option value="greenhouse">greenhouse</option>
                    <option value="lever">lever</option>
                    <option value="ashby">ashby</option>
                  </select>
                  <input placeholder="Board Token" value={newSrcBoard} onChange={(e) => setNewSrcBoard(e.target.value)} style={{ padding: 6, background: C.bg, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6 }} />
                  <button
                    onClick={() => void upsertSource({ name: `${newSrcName}:${newSrcBoard}`, board_identifier: newSrcBoard, enabled: true }).then(() => { setNewSrcBoard(""); return loadAll(); })}
                    style={{ padding: "6px 12px", background: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer" }}
                  >
                    Add Source
                  </button>
                  <button
                    onClick={() => void scanAllSources().then(() => loadAll())}
                    style={{ padding: "6px 12px", background: C.green, color: "#000", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                  >
                    Scan All Enabled
                  </button>
                </div>
              </div>

              <div style={cardStyle}>
                <h3 style={{ marginTop: 0, fontSize: 14 }}>AI Provider (Groq + Template Fallback)</h3>
                <p style={{ fontSize: 13, color: C.muted }}>
                  Default: {aiStatus?.default_provider ?? "deterministic_template_v1"} | Groq Configured: {aiStatus?.groq_configured ? "Yes" : "No"}
                </p>
                <button
                  onClick={() => void testGroqConnection().then((r) => setGroqTestMsg(r.connected ? "Groq Connected (HTTP 200)" : r.detail || "Failed"))}
                  style={{ padding: "6px 12px", background: C.surface, color: C.text, border: `1px solid ${C.border}`, borderRadius: 6, cursor: "pointer" }}
                >
                  Test Groq Connection
                </button>
                {groqTestMsg && <p style={{ fontSize: 13, color: C.green }}>{groqTestMsg}</p>}
              </div>
            </div>
          )}

          {!loading && tab === "logs" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Activity Logs (SSE)</h2>
              {events.length === 0 ? <p style={{ color: C.muted, fontSize: 13 }}>No events yet.</p> : <ul>{events.map((e, i) => <li key={i} style={{ fontSize: 13 }}>{e}</li>)}</ul>}
            </div>
          )}

          {!loading && tab === "security" && (
            <div style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Security Centre</h2>
              <p style={{ fontSize: 13 }}>DRY_RUN: {summary?.controls.dry_run !== false ? "ENABLED" : "DISABLED"}</p>
              <p style={{ fontSize: 13 }}>Outbound Kill Switch: {summary?.controls.outbound_kill_switch !== false ? "ACTIVE" : "INACTIVE"}</p>
              <p style={{ fontSize: 13, color: C.muted }}>Gmail OAuth: Awaiting user-provided Google desktop credentials.</p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
