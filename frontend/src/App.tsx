import { useEffect, useState } from "react";
import {
  DashboardSummary,
  MatchItem,
  fetchDashboardSummary,
  fetchMatches,
  initSession,
  toggleControl,
} from "./api/client";

type NavTab = "overview" | "inbox" | "settings";

const DISABLED_TABS = [
  { label: "Live Discovery", reason: "Phase 02 (Pending)" },
  { label: "Application Queue", reason: "Phase 05 (Pending)" },
  { label: "Companies & Outreach", reason: "Phase 06 (Pending)" },
  { label: "Tracker & Analytics", reason: "Phase 08–09 (Pending)" },
];

export default function App() {
  const [tab, setTab] = useState<NavTab>("overview");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [events, setEvents] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  async function loadAll(currentFilter = filter) {
    try {
      setError(null);
      const [s, m] = await Promise.all([
        fetchDashboardSummary(),
        fetchMatches(currentFilter || undefined),
      ]);
      setSummary(s);
      setMatches(m);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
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
          setEvents((prev) => [ev.data, ...prev].slice(0, 20));
        };
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Session error");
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

  return (
    <div style={{ display: "flex", minHeight: "100vh" }}>
      <aside
        style={{
          width: 240,
          background: "#ffffff",
          borderRight: "1px solid #e2e8f0",
          padding: 20,
          display: "flex",
          flexDirection: "column",
          gap: 8,
        }}
      >
        <h1 style={{ fontSize: 18, margin: "0 0 12px 0" }}>CareerPilot</h1>
        <button onClick={() => setTab("overview")} style={{ textAlign: "left", padding: 8 }}>
          Overview
        </button>
        <button onClick={() => setTab("inbox")} style={{ textAlign: "left", padding: 8 }}>
          Job Inbox
        </button>
        <button onClick={() => setTab("settings")} style={{ textAlign: "left", padding: 8 }}>
          Settings & Controls
        </button>
        <hr style={{ width: "100%", borderColor: "#e2e8f0" }} />
        {DISABLED_TABS.map((item) => (
          <button
            key={item.label}
            disabled
            title={item.reason}
            style={{ textAlign: "left", padding: 8, opacity: 0.5, cursor: "not-allowed" }}
          >
            {item.label} ({item.reason})
          </button>
        ))}
      </aside>

      <main style={{ flex: 1, padding: 24 }}>
        {error && (
          <div style={{ background: "#fee2e2", color: "#991b1b", padding: 12, marginBottom: 16 }}>
            {error}
          </div>
        )}
        {loading && <p>Loading local API...</p>}

        {!loading && summary && tab === "overview" && (
          <section>
            <h2>Command Centre Overview</h2>
            <div style={{ display: "flex", gap: 16, marginBottom: 20 }}>
              <div style={{ background: "#fff", padding: 16, border: "1px solid #e2e8f0" }}>
                <strong>Eligible:</strong> {summary.counts.eligible}
              </div>
              <div style={{ background: "#fff", padding: 16, border: "1px solid #e2e8f0" }}>
                <strong>Review:</strong> {summary.counts.review}
              </div>
              <div style={{ background: "#fff", padding: 16, border: "1px solid #e2e8f0" }}>
                <strong>Excluded:</strong> {summary.counts.excluded}
              </div>
            </div>
            <h3>Live Activity (SSE)</h3>
            {events.length === 0 ? (
              <p style={{ color: "#64748b" }}>No events yet.</p>
            ) : (
              <ul>
                {events.map((e, i) => (
                  <li key={i}>{e}</li>
                ))}
              </ul>
            )}
          </section>
        )}

        {!loading && tab === "inbox" && (
          <section>
            <h2>Job Inbox</h2>
            <div style={{ marginBottom: 12 }}>
              <label>
                Filter:{" "}
                <select
                  value={filter}
                  onChange={(e) => {
                    setFilter(e.target.value);
                    void loadAll(e.target.value);
                  }}
                >
                  <option value="">All</option>
                  <option value="eligible">Eligible</option>
                  <option value="review">Review</option>
                  <option value="excluded">Excluded</option>
                </select>
              </label>
            </div>
            {matches.length === 0 ? (
              <p style={{ color: "#64748b" }}>No matched jobs found.</p>
            ) : (
              matches.map((m) => (
                <div
                  key={m.id}
                  style={{
                    background: "#fff",
                    border: "1px solid #e2e8f0",
                    padding: 16,
                    marginBottom: 12,
                  }}
                >
                  <strong>{m.job_title}</strong> — {m.company_name} ({m.eligibility_status} | Score:{" "}
                  {m.fit_score})
                  <p style={{ fontSize: 13, color: "#475569" }}>
                    Matched: {m.explanation.matched_skills.join(", ") || "None"} | Gaps:{" "}
                    {m.explanation.gaps.join(", ") || "None"}
                  </p>
                </div>
              ))
            )}
          </section>
        )}

        {!loading && summary && tab === "settings" && (
          <section>
            <h2>Safety Controls</h2>
            <p>
              <strong>DRY_RUN:</strong> {summary.controls.dry_run ? "ENABLED (Safe)" : "DISABLED"}
            </p>
            <div style={{ display: "flex", gap: 12 }}>
              <button
                onClick={() =>
                  void handleToggle("discovery", !summary.controls.discovery_enabled)
                }
              >
                {summary.controls.discovery_enabled ? "Pause Discovery" : "Resume Discovery"}
              </button>
              <button
                onClick={() =>
                  void handleToggle("kill-switch", !summary.controls.outbound_kill_switch)
                }
                style={{ background: "#fee2e2", color: "#991b1b" }}
              >
                {summary.controls.outbound_kill_switch
                  ? "Outbound Kill Switch: ACTIVE"
                  : "Activate Outbound Kill Switch"}
              </button>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
