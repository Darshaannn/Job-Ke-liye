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
    companies_scanned?: number;
    internships?: number;
    approved?: number;
    packages_prepared?: number;
    submitted?: number;
    user_reported_applications?: number;
    confirmed_applications?: number;
    responses?: number;
    interviews?: number;
    upcoming_followups?: number;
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
    matched_fact_ids: number[];
    matched_skills: string[];
    gaps: string[];
    unknowns: string[];
    exclusion_reasons: string[];
    evidence_snippets?: string[];
    dimension_scores?: Record<string, number>;
    disclaimer: string;
  };
  candidate_decision?: "approved" | "rejected" | null;
  decision_notes?: string | null;
  decided_at?: string | null;
  location_text?: string;
  remote_scope?: string;
  stipend_min?: number | null;
  stipend_currency?: string | null;
  stipend_period?: string;
  apply_url?: string;
  original_posting_url?: string;
  source_provider?: string;
  source_board?: string;
  external_job_id?: string;
  description_text?: string;
  verification_status?: string | null;
  source_evidence?: string | null;
  posted_at?: string | null;
  updated_at: string;
}

export interface ProfileData {
  owner_id: string;
  display_name: string;
  contact: {
    email: string;
    phone: string | null;
    city: string;
    linkedin_url?: string | null;
    github_url?: string | null;
    portfolio_url?: string | null;
  };
  is_synthetic: boolean;
  revision: number;
}

export interface ResumeVersionData {
  id: number;
  label: string;
  filename: string;
  is_active: boolean;
  version: number;
  content_hash: string;
  created_at: string;
}

export interface AnswerBankItem {
  id: number;
  category: string;
  question_pattern: string;
  answer_text: string;
  status: string;
  version?: number;
}

export interface AnalyticsSummary {
  total_matches: number;
  eligible_or_review: number;
  confirmed_applications: number;
  unconfirmed_attempts: number;
  dry_run_attempts: number;
  top_skill_gaps: [string, number][];
}

export interface PreferencesData {
  target_roles: string[];
  min_stipend_amount: number | null;
  stipend_currency: string;
  stipend_period: string;
  flag_unknown_stipend: boolean;
  allowed_locations: string[];
  daily_application_limit: number;
  internship_duration?: string;
  joining_availability?: string;
  posting_freshness_days?: number;
  updated_at?: string;
}

export interface SourceItem {
  id: number;
  name: string;
  company_name?: string | null;
  board_identifier: string;
  careers_url?: string | null;
  enabled: boolean;
  verification_status?: string;
  last_verified_at?: string | null;
  last_vacancy_count?: number | null;
  verification_notes?: string | null;
  last_success_at: string | null;
}

export interface FactItem {
  id: number;
  category: string;
  fact_key: string;
  value: string;
  source: string;
  status: string;
}

export interface ActionPackageData {
  id: number;
  job_id: number;
  company_name: string;
  job_title: string;
  candidate_revision: number;
  package_revision: number;
  status: string;
  payload_hash: string;
  attachment_hash: string;
  draft: {
    job_analysis?: string;
    candidate_suitability?: string;
    required_skills?: string[];
    preferred_skills?: string[];
    skill_gaps?: string[];
    relevant_projects?: string[];
    cover_letter: string;
    application_answers?: Record<string, string>;
    resume_suggestions?: string[];
    interview_preparation?: string[];
    missing_information?: string[];
    cited_fact_ids: number[];
    unknown_questions: string[];
    warnings: string[];
    model_id?: string;
  };
  approval_nonce?: string | null;
  created_at: string | null;
}

export interface CompanyData {
  id: number;
  name: string;
  official_domain: string | null;
  careers_url: string | null;
  verification_status: string;
  evidence_summary: string;
  description?: string | null;
  products_services?: string | null;
  industry?: string | null;
  locations?: string[] | null;
  technologies?: string[] | null;
  internship_opportunities?: string[] | null;
  last_researched_at?: string | null;
  created_at: string;
}

export interface ContactData {
  id: number;
  company_id: number;
  full_name: string;
  role_title: string;
  email: string | null;
  linkedin_url: string | null;
  source_url: string | null;
  is_verified_hiring_contact: boolean;
  opted_out: boolean;
}

export interface OutreachDraftData {
  id: number;
  company_id: number;
  contact_id: number | null;
  job_id?: number | null;
  channel: "linkedin_manual" | "email_draft";
  outreach_type: "speculative" | "post_application";
  subject: string;
  body_text: string;
  follow_up_count: number;
  status: string;
  created_at: string;
}

export interface ApplicationStatusHistoryItem {
  id: number;
  from_status: string | null;
  to_status: string;
  actor: string;
  reason: string | null;
  evidence: string | null;
  created_at: string;
}

export interface TrackerItemData {
  id?: number;
  match_id: number;
  job_id: number;
  company_name: string;
  job_title: string;
  status: string;
  standard_status: string;
  candidate_decision?: string;
  preparation_status?: string;
  outreach_status?: string;
  confirmation_evidence?: string;
  notes: string;
  package_id: number | null;
  decided_at: string | null;
  updated_at: string | null;
  history?: ApplicationStatusHistoryItem[];
}

export interface FollowUpReminderData {
  id: number;
  due_at: string;
  reason: string;
  status: "pending" | "completed" | "dismissed";
  notes: string;
  company_id: number | null;
  company_name: string | null;
  application_record_id: number | null;
  created_at: string;
}

export interface SchedulerSettingsData {
  enabled: boolean;
  frequency: string;
  preferred_time: string;
  last_run_at: string | null;
  timezone: string;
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

export interface PaginatedMatchesResponse {
  items: MatchItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  counts: {
    eligible: number;
    review: number;
    excluded: number;
    approved?: number;
    rejected?: number;
    total: number;
  };
}

export function fetchMatches(options?: {
  eligibility?: string;
  decision?: string;
  company?: string;
  search?: string;
  sort_by?: string;
  sort_dir?: string;
  page?: number;
  page_size?: number;
} | string, maybeDecision?: string): Promise<PaginatedMatchesResponse> {
  const params = new URLSearchParams();
  if (typeof options === "string") {
    if (options) params.append("eligibility", options);
    if (maybeDecision) params.append("decision", maybeDecision);
  } else if (options) {
    if (options.eligibility) params.append("eligibility", options.eligibility);
    if (options.decision) params.append("decision", options.decision);
    if (options.company) params.append("company", options.company);
    if (options.search) params.append("search", options.search);
    if (options.sort_by) params.append("sort_by", options.sort_by);
    if (options.sort_dir) params.append("sort_dir", options.sort_dir);
    if (options.page) params.append("page", String(options.page));
    if (options.page_size) params.append("page_size", String(options.page_size));
  }

  const qs = params.toString() ? `?${params.toString()}` : "";
  return apiFetch<PaginatedMatchesResponse>(`/api/v1/matches${qs}`);
}

export function fetchJobDetails(jobId: number): Promise<{
  id: number;
  company_name: string;
  title: string;
  employment_type: string;
  location_text: string;
  remote_scope: string;
  stipend_min: number | null;
  stipend_max: number | null;
  stipend_currency: string | null;
  stipend_period: string;
  description_text: string;
  apply_url: string;
  posted_at: string | null;
}> {
  return apiFetch(`/api/v1/jobs/${jobId}/details`);
}

export function fetchProfile(): Promise<ProfileData> {
  return apiFetch<ProfileData>("/api/v1/profile");
}

export function updateProfile(payload: {
  display_name: string;
  contact: {
    email: string;
    phone: string | null;
    city: string;
    linkedin_url?: string | null;
    github_url?: string | null;
    portfolio_url?: string | null;
  };
  is_synthetic: boolean;
}): Promise<ProfileData> {
  return apiFetch<ProfileData>("/api/v1/profile", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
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

export async function parseResumeFile(file: File): Promise<{
  candidate_name?: string;
  email?: string;
  phone?: string;
  city?: string;
  linkedin_url?: string;
  github_url?: string;
  portfolio_url?: string;
  professional_summary?: string;
  education?: Array<{
    degree: string;
    specialization?: string;
    institution: string;
    graduation_year?: string;
    score?: string;
  }>;
  categorized_skills?: {
    programming_languages?: string[];
    frameworks?: string[];
    databases?: string[];
    ai_ml?: string[];
    tools_and_platforms?: string[];
  };
  projects_structured?: Array<{
    title: string;
    description: string;
    technologies?: string[];
    github_url?: string;
    live_url?: string;
  }>;
  experience_structured?: Array<{
    company: string;
    designation: string;
    duration?: string;
    description?: string;
  }>;
  achievements?: string[];
  facts: { category: string; fact_key: string; value: string }[];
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

export interface PlatformData {
  id: number;
  platform_id: string;
  name: string;
  website: string;
  priority: "primary" | "secondary";
  supported_methods: string[];
  enabled: boolean;
  connection_status: string;
  available_mode: string;
  direct_search_available: boolean;
  last_attempted_search: string | null;
  last_successful_search: string | null;
  genuine_internships_retrieved: number;
  relevant_matches_count: number;
  last_failure_reason: string | null;
  assisted_search_url: string;
  assisted_search_query: string;
}

export function fetchPlatforms(): Promise<PlatformData[]> {
  return apiFetch<PlatformData[]>("/api/v1/platforms");
}

export function togglePlatform(platformId: string, enabled: boolean): Promise<{ platform_id: string; enabled: boolean }> {
  return apiFetch(`/api/v1/platforms/${platformId}/toggle`, {
    method: "POST",
    body: JSON.stringify({ enabled }),
  });
}

export function startPlatformSearch(payload: {
  platform_ids: string[];
  use_saved_preferences?: boolean;
  retrieval_methods?: string[];
  lookback_days?: number;
  label_ids?: string[];
}): Promise<{ task_id: number; status: string; platform_ids: string[] }> {
  return apiFetch("/api/v1/discovery/platform-search", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchSearchBudget(): Promise<{ monthly_limit: number; credits_used: number; credits_remaining: number }> {
  return apiFetch("/api/v1/discovery/search-budget");
}

export function revokeGmail(): Promise<{ status: string }> {
  return apiFetch("/api/v1/oauth/gmail/revoke", { method: "POST" });
}

export function fetchAnalytics(): Promise<AnalyticsSummary> {
  return apiFetch<AnalyticsSummary>("/api/v1/analytics/summary");
}

export function importManualJob(payload: {
  source_name?: string;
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
  decision: "approved" | "rejected",
  notes?: string
): Promise<{ match_id: number; decision: string }> {
  return apiFetch(`/api/v1/matches/${matchId}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision, notes }),
  });
}

export function bulkDecideMatches(
  matchIds: number[],
  decision: "approved" | "rejected",
  notes?: string
): Promise<{ updated: number; decision: string }> {
  return apiFetch("/api/v1/matches/bulk-decision", {
    method: "POST",
    body: JSON.stringify({ match_ids: matchIds, decision, notes }),
  });
}

export function scanAllSources(): Promise<{
  status: string;
  task_id: number;
  message: string;
}> {
  return apiFetch("/api/v1/discovery/scan-all", { method: "POST" });
}

export interface TaskStatusResponse {
  task_id: number;
  task_type: string;
  status: string;
  progress: Record<string, any>;
  result?: any;
  error?: string | null;
  created_at: string | null;
}

export function fetchDiscoveryTaskStatus(taskId: number): Promise<TaskStatusResponse> {
  return apiFetch<TaskStatusResponse>(`/api/v1/discovery/tasks/${taskId}`);
}

export function cancelDiscoveryTask(taskId: number): Promise<{
  task_id: number;
  status: string;
}> {
  return apiFetch(`/api/v1/discovery/tasks/${taskId}/cancel`, { method: "POST" });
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

export function fetchSources(): Promise<SourceItem[]> {
  return apiFetch<SourceItem[]>("/api/v1/sources");
}

export function verifyAllSources(): Promise<Array<{ id: number; name: string; board: string; status: string; count: number; notes: string }>> {
  return apiFetch("/api/v1/sources/verify", { method: "POST" });
}

export function upsertSource(payload: {
  name: string;
  board_identifier: string;
  company_name?: string;
  careers_url?: string;
  enabled: boolean;
}): Promise<SourceItem> {
  return apiFetch<SourceItem>("/api/v1/sources", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteSource(sourceId: number): Promise<{ deleted: boolean }> {
  return apiFetch(`/api/v1/sources/${sourceId}`, { method: "DELETE" });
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

export function fetchPackages(): Promise<ActionPackageData[]> {
  return apiFetch<ActionPackageData[]>("/api/v1/packages");
}

export function fetchQueueMatches(): Promise<MatchItem[]> {
  return apiFetch<MatchItem[]>("/api/v1/queue/matches");
}

export interface MatchDiagnosticsData {
  total_internships: number;
  eligible: number;
  review: number;
  excluded: number;
  breakdown: Array<{ reason: string; count: number }>;
  note: string;
  overlapping_note?: string;
  exclusion_reasons?: Record<string, number>;
  review_unknowns?: Record<string, number>;
}

export function fetchMatchDiagnostics(): Promise<MatchDiagnosticsData> {
  return apiFetch<MatchDiagnosticsData>("/api/v1/matches/diagnostics");
}

export function fetchActiveDiscoveryTask(): Promise<{ has_active: boolean; task: { task_id: number; status: string; progress: any } | null }> {
  return apiFetch<{ has_active: boolean; task: { task_id: number; status: string; progress: any } | null }>("/api/v1/discovery/tasks/active");
}

export function createPackage(
  jobId: number,
  cloudConsent: boolean = false,
  model: string = "openai/gpt-oss-120b"
): Promise<ActionPackageData> {
  return apiFetch<ActionPackageData>("/api/v1/packages", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId, cloud_consent: cloudConsent, model }),
  });
}

export function updatePackage(
  packageId: number,
  coverLetter: string
): Promise<ActionPackageData> {
  return apiFetch<ActionPackageData>(`/api/v1/packages/${packageId}`, {
    method: "PUT",
    body: JSON.stringify({ cover_letter: coverLetter }),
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

export function executeApplication(payload: {
  package_id: number;
  approval_nonce: string;
  idempotency_key: string;
  source_name?: string;
  manual_confirmed: boolean;
}): Promise<{ status: string; proof_kind: string }> {
  return apiFetch("/api/v1/applications/execute", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchCompanies(): Promise<CompanyData[]> {
  return apiFetch<CompanyData[]>("/api/v1/companies");
}

export function createCompany(payload: {
  name: string;
  official_domain?: string;
  careers_url?: string;
  verification_status: "unverified" | "verified";
  evidence_summary: string;
}): Promise<CompanyData> {
  return apiFetch<CompanyData>("/api/v1/companies", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function researchCompany(companyId: number): Promise<CompanyData> {
  return apiFetch<CompanyData>(`/api/v1/companies/${companyId}/research`, {
    method: "POST",
  });
}

export function fetchContacts(companyId?: number): Promise<ContactData[]> {
  const qs = companyId ? `?company_id=${companyId}` : "";
  return apiFetch<ContactData[]>(`/api/v1/contacts${qs}`);
}

export function createContact(payload: {
  company_id: number;
  full_name: string;
  role_title: string;
  email?: string;
  linkedin_url?: string;
  source_url?: string;
  is_verified_hiring_contact: boolean;
}): Promise<ContactData> {
  return apiFetch<ContactData>("/api/v1/contacts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchOutreachDrafts(companyId?: number): Promise<OutreachDraftData[]> {
  const qs = companyId ? `?company_id=${companyId}` : "";
  return apiFetch<OutreachDraftData[]>(`/api/v1/outreach-drafts${qs}`);
}

export function createOutreachDraft(payload: {
  company_id: number;
  contact_id?: number | null;
  job_id?: number | null;
  channel: "linkedin_manual" | "email_draft";
  outreach_type: "speculative" | "post_application";
}): Promise<OutreachDraftData> {
  return apiFetch<OutreachDraftData>("/api/v1/outreach/drafts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateOutreachDraft(
  draftId: number,
  payload: { subject?: string; body_text?: string; status?: string }
): Promise<OutreachDraftData> {
  return apiFetch<OutreachDraftData>(`/api/v1/outreach-drafts/${draftId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function fetchTrackerItems(): Promise<TrackerItemData[]> {
  return apiFetch<TrackerItemData[]>("/api/v1/tracker/items");
}

export function updateTrackerStatus(
  matchId: number,
  status: string,
  notes?: string,
  evidence?: string
): Promise<{ record_id?: number; match_id: number; status: string }> {
  return apiFetch(`/api/v1/tracker/items/${matchId}/status`, {
    method: "PUT",
    body: JSON.stringify({ status, notes, evidence }),
  });
}

export function fetchReminders(status?: string): Promise<FollowUpReminderData[]> {
  const qs = status ? `?status=${status}` : "";
  return apiFetch<FollowUpReminderData[]>(`/api/v1/reminders${qs}`);
}

export function createReminder(payload: {
  due_at: string;
  reason: string;
  application_record_id?: number;
  company_id?: number;
  notes?: string;
}): Promise<{ id: number; status: string; reason: string }> {
  return apiFetch("/api/v1/reminders", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateReminderStatus(
  reminderId: number,
  status: "pending" | "completed" | "dismissed",
  notes?: string
): Promise<{ id: number; status: string }> {
  return apiFetch(`/api/v1/reminders/${reminderId}/status`, {
    method: "PUT",
    body: JSON.stringify({ status, notes }),
  });
}

export function fetchSchedulerSettings(): Promise<SchedulerSettingsData> {
  return apiFetch<SchedulerSettingsData>("/api/v1/scheduler/settings");
}

export function updateSchedulerSettings(payload: Partial<SchedulerSettingsData>): Promise<{ status: string }> {
  return apiFetch("/api/v1/scheduler/settings", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export interface AiSettingsData {
  cloud_ai_consent: boolean;
  selected_model: string;
  task_routing: string;
  token_budget: number;
  offline_fallback: boolean;
  groq_configured: boolean;
  available_models: string[];
}

export function fetchAiSettings(): Promise<AiSettingsData> {
  return apiFetch<AiSettingsData>("/api/v1/ai/settings");
}

export function updateAiSettings(payload: Partial<AiSettingsData>): Promise<{ status: string }> {
  return apiFetch<{ status: string }>("/api/v1/ai/settings", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function fetchResumeVersions(): Promise<ResumeVersionData[]> {
  return apiFetch<ResumeVersionData[]>("/api/v1/resume/versions");
}

export async function uploadResumeVersion(file: File, label = "Main Resume"): Promise<ResumeVersionData> {
  const form = new FormData();
  form.append("file", file);
  form.append("label", label);
  const res = await fetch("/api/v1/resume/versions", {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
    body: form,
  });
  if (!res.ok) throw new Error(`Upload failed (${res.status})`);
  return res.json();
}

export function activateResumeVersion(versionId: number): Promise<{ id: number; is_active: boolean }> {
  return apiFetch<{ id: number; is_active: boolean }>(`/api/v1/resume/versions/${versionId}/activate`, {
    method: "PUT",
  });
}

export function deleteResumeVersion(versionId: number): Promise<void> {
  return apiFetch<void>(`/api/v1/resume/versions/${versionId}`, {
    method: "DELETE",
  });
}

export function fetchAnswerBank(): Promise<AnswerBankItem[]> {
  return apiFetch<AnswerBankItem[]>("/api/v1/answer-bank");
}

export function createAnswerBankEntry(payload: {
  category: string;
  question_pattern: string;
  answer_text: string;
}): Promise<AnswerBankItem> {
  return apiFetch<AnswerBankItem>("/api/v1/answer-bank", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function reconfigureCandidateProfile(payload: {
  display_name: string;
  contact: {
    email: string;
    phone: string;
    city: string;
    linkedin_url?: string;
    github_url?: string;
    portfolio_url?: string;
  };
  facts: Array<{
    category: string;
    fact_key: string;
    value: string;
    source: string;
    status: string;
  }>;
  replace_all_facts: boolean;
}): Promise<ProfileData> {
  return apiFetch<ProfileData>("/api/v1/profile/reconfigure", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateAnswerBankEntry(
  entryId: number,
  payload: Partial<{ category: string; question_pattern: string; answer_text: string }>
): Promise<AnswerBankItem> {
  return apiFetch<AnswerBankItem>(`/api/v1/answer-bank/${entryId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteAnswerBankEntry(entryId: number): Promise<void> {
  return apiFetch<void>(`/api/v1/answer-bank/${entryId}`, {
    method: "DELETE",
  });
}

export function fetchGmailStatus(): Promise<{
  connected: boolean;
  status: string;
  account_email: string | null;
  scopes: string[];
  last_synced_at: string | null;
  has_credentials?: boolean;
  setup_instructions: string | null;
}> {
  return apiFetch("/api/v1/oauth/gmail/status");
}

export function startGmailOauth(): Promise<{ auth_url: string; state: string }> {
  return apiFetch("/api/v1/oauth/gmail/start", {
    method: "POST",
  });
}


export function revokeGmailOauth(): Promise<{ status: string }> {
  return apiFetch("/api/v1/oauth/gmail/revoke", {
    method: "POST",
  });
}

export function ingestEmailJobAlert(payload: {
  subject: string;
  body: string;
  sender?: string;
}): Promise<{ status: string; job_id?: number; title?: string; company?: string; eligibility?: string }> {
  return apiFetch("/api/v1/email/alerts/ingest", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
