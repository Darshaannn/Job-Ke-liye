export interface ControlsState {
  dry_run: boolean;
  discovery_enabled: boolean;
  outbound_kill_switch: boolean;
}

export interface DashboardSummary {
  counts: {
    eligible: number;
    review: number;
    excluded: number;
  };
  controls: ControlsState;
  latest_event_id: number;
}

export interface MatchItem {
  id: number;
  job_id: number;
  company_name: string;
  job_title: string;
  profile_revision: number;
  eligibility_status: "eligible" | "review" | "excluded";
  fit_score: number;
  ranker_version: string;
  explanation: {
    matched_skills: string[];
    gaps: string[];
    unknowns: string[];
    exclusion_reasons: string[];
    disclaimer: string;
  };
}

let csrfToken = "";

export async function initSession(): Promise<void> {
  const res = await fetch("/api/v1/auth/session", {
    method: "POST",
    credentials: "include",
  });
  if (!res.ok) {
    throw new Error(`Session init failed (${res.status})`);
  }
  const data = (await res.json()) as { csrf_token: string };
  csrfToken = data.csrf_token;
}

export async function fetchDashboardSummary(): Promise<DashboardSummary> {
  const res = await fetch("/api/v1/dashboard/summary", { credentials: "include" });
  if (!res.ok) throw new Error(`Summary failed (${res.status})`);
  return (await res.json()) as DashboardSummary;
}

export async function fetchMatches(eligibility?: string): Promise<MatchItem[]> {
  const qs = eligibility ? `?eligibility=${encodeURIComponent(eligibility)}` : "";
  const res = await fetch(`/api/v1/matches${qs}`, { credentials: "include" });
  if (!res.ok) throw new Error(`Matches failed (${res.status})`);
  return (await res.json()) as MatchItem[];
}

export async function toggleControl(
  endpoint: "discovery" | "kill-switch",
  enabled: boolean
): Promise<ControlsState> {
  const res = await fetch(`/api/v1/controls/${endpoint}`, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": csrfToken,
    },
    body: JSON.stringify({ enabled }),
  });
  if (!res.ok) throw new Error(`Control update failed (${res.status})`);
  return (await res.json()) as ControlsState;
}
