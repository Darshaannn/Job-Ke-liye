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

export interface ProfileData {
  owner_id: string;
  display_name: string;
  contact: { email: string; phone: string | null; city: string };
  is_synthetic: boolean;
  revision: number;
}

export interface AnalyticsSummary {
  total_matches: number;
  eligible_or_review: number;
  confirmed_applications: number;
  unconfirmed_attempts: number;
  dry_run_attempts: number;
  top_skill_gaps: [string, number][];
}

let csrfToken = "";

async function apiFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.method && init.method !== "GET") {
    headers.set("X-CSRF-Token", csrfToken);
    if (!headers.has("Content-Type") && init.body) {
      headers.set("Content-Type", "application/json");
    }
  }
  const res = await fetch(url, { ...init, credentials: "include", headers });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: { message?: string } | string };
      if (typeof body.detail === "string") detail = body.detail;
      else if (body.detail?.message) detail = body.detail.message;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(`${url} failed (${res.status}): ${detail}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function initSession(): Promise<void> {
  const data = await apiFetch<{ csrf_token: string }>("/api/v1/auth/session", {
    method: "POST",
  });
  csrfToken = data.csrf_token;
}

export function fetchDashboardSummary(): Promise<DashboardSummary> {
  return apiFetch<DashboardSummary>("/api/v1/dashboard/summary");
}

export function fetchMatches(eligibility?: string): Promise<MatchItem[]> {
  const qs = eligibility ? `?eligibility=${encodeURIComponent(eligibility)}` : "";
  return apiFetch<MatchItem[]>(`/api/v1/matches${qs}`);
}

export function fetchProfile(): Promise<ProfileData> {
  return apiFetch<ProfileData>("/api/v1/profile");
}

export function fetchAnalytics(): Promise<AnalyticsSummary> {
  return apiFetch<AnalyticsSummary>("/api/v1/analytics/summary");
}

export function importManualJob(payload: {
  source_name: string;
  external_job_id: string;
  company_name: string;
  title: string;
  location_text: string;
  remote_scope: string;
  stipend_min: number | null;
  stipend_currency: string | null;
  stipend_period: string;
  description_text: string;
}): Promise<{ id: number; company_name: string; title: string }> {
  return apiFetch("/api/v1/jobs/import", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function matchJob(jobId: number): Promise<MatchItem> {
  return apiFetch<MatchItem>(`/api/v1/jobs/${jobId}/match`, { method: "POST" });
}

export function toggleControl(
  endpoint: "discovery" | "kill-switch",
  enabled: boolean
): Promise<ControlsState> {
  return apiFetch<ControlsState>(`/api/v1/controls/${endpoint}`, {
    method: "POST",
    body: JSON.stringify({ enabled }),
  });
}

export function fetchOnboardingStatus(): Promise<{ completed: boolean }> {
  return apiFetch<{ completed: boolean }>("/api/v1/onboarding/status");
}

export function completeOnboarding(): Promise<{ completed: boolean }> {
  return apiFetch<{ completed: boolean }>("/api/v1/onboarding/complete", {
    method: "POST",
  });
}

export function scanAtsBoard(
  source: "greenhouse" | "lever" | "ashby",
  board_token: string
): Promise<{
  source: string;
  board: string;
  total_retrieved: number;
  imported: number;
  duplicates_skipped: number;
  internships_identified: number;
  matched: number;
  eligible: number;
  review: number;
  excluded: number;
}> {
  return apiFetch("/api/v1/discovery/scan", {
    method: "POST",
    body: JSON.stringify({ source, board_token }),
  });
}

export function decideMatch(
  matchId: number,
  decision: "approved" | "rejected"
): Promise<{ match_id: number; decision: string }> {
  return apiFetch(`/api/v1/matches/${matchId}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision }),
  });
}

export async function parseResumeFile(file: File): Promise<{
  filename: string;
  email: string | null;
  phone: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  skills: string[];
  warnings: string[];
}> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch("/api/v1/resume/parse", {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
    body: form,
  });
  if (!res.ok) throw new Error(`Resume parse failed (${res.status})`);
  return res.json();
}

export function updateProfile(payload: {
  display_name: string;
  contact: { email: string; phone: string | null; city: string };
  is_synthetic: boolean;
}): Promise<ProfileData> {
  return apiFetch<ProfileData>("/api/v1/profile", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export interface FactItem {
  id: number;
  category: string;
  fact_key: string;
  value: string;
  source: string;
  status: string;
}

export function fetchFacts(): Promise<FactItem[]> {
  return apiFetch<FactItem[]>("/api/v1/facts");
}

export function createFact(payload: {
  category: string;
  fact_key: string;
  value: string;
}): Promise<FactItem> {
  return apiFetch<FactItem>("/api/v1/facts", {
    method: "POST",
    body: JSON.stringify({ ...payload, source: "user", status: "verified" }),
  });
}

export function deleteFact(factId: number): Promise<void> {
  return apiFetch<void>(`/api/v1/facts/${factId}`, { method: "DELETE" });
}

export function createPackage(jobId: number): Promise<{
  id: number;
  job_id: number;
  status: string;
  payload_hash: string;
  attachment_hash: string;
  draft: { cover_letter: string; model_id: string };
}> {
  return apiFetch("/api/v1/packages", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId }),
  });
}

export function approvePackage(
  packageId: number,
  payload_hash: string,
  attachment_hash: string
): Promise<{ nonce: string }> {
  return apiFetch(`/api/v1/packages/${packageId}/approve`, {
    method: "POST",
    body: JSON.stringify({ payload_hash, attachment_hash }),
  });
}

export function scanAllSources(): Promise<{ scanned: number; results?: unknown[] }> {
  return apiFetch("/api/v1/discovery/scan-all", { method: "POST" });
}

export interface PreferencesData {
  target_roles: string[];
  min_stipend_amount: number | null;
  stipend_currency: string;
  stipend_period: string;
  flag_unknown_stipend: boolean;
  allowed_locations: string[];
  daily_application_limit: number;
}

export function fetchPreferences(): Promise<PreferencesData> {
  return apiFetch<PreferencesData>("/api/v1/preferences");
}

export function updatePreferences(payload: PreferencesData): Promise<PreferencesData> {
  return apiFetch<PreferencesData>("/api/v1/preferences", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export interface SourceItem {
  id: number;
  name: string;
  board_identifier: string;
  enabled: boolean;
  last_success_at: string | null;
}

export function fetchSources(): Promise<SourceItem[]> {
  return apiFetch<SourceItem[]>("/api/v1/sources");
}

export function upsertSource(payload: {
  name: string;
  board_identifier: string;
  enabled: boolean;
}): Promise<SourceItem> {
  return apiFetch<SourceItem>("/api/v1/sources", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchAiStatus(): Promise<{
  default_provider: string;
  groq_configured: boolean;
  groq_models: string[];
}> {
  return apiFetch("/api/v1/ai/status");
}

export function testGroqConnection(): Promise<{
  connected: boolean;
  status_code?: number;
  detail?: string;
}> {
  return apiFetch("/api/v1/ai/test-groq", { method: "POST" });
}

export function executeApplication(payload: {
  package_id: number;
  approval_nonce: string;
  idempotency_key: string;
  source_name: string;
  manual_confirmed: boolean;
}): Promise<{ status: string; proof_kind: string }> {
  return apiFetch("/api/v1/applications/execute", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createCompany(payload: {
  name: string;
  official_domain?: string;
  careers_url?: string;
  verification_status: "unverified" | "verified";
  evidence_summary: string;
}): Promise<{ id: number; name: string }> {
  return apiFetch("/api/v1/companies", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createContact(payload: {
  company_id: number;
  full_name: string;
  role_title: string;
  email?: string;
  linkedin_url?: string;
  source_url?: string;
  is_verified_hiring_contact: boolean;
}): Promise<{ id: number; full_name: string }> {
  return apiFetch("/api/v1/contacts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createOutreachDraft(payload: {
  company_id: number;
  contact_id: number;
  channel: "linkedin_manual" | "email_draft";
  outreach_type: "speculative" | "post_application";
}): Promise<{ id: number; subject: string; body_text: string; status: string }> {
  return apiFetch("/api/v1/outreach/drafts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
