import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  Briefcase,
  Building2,
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  FileText,
  Filter,
  Globe,
  Inbox,
  Info,
  LayoutDashboard,
  Menu,
  Play,
  Plus,
  Radio,
  RefreshCw,
  Search,
  Send,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Square,
  Trash2,
  Upload,
  User,
  XCircle,
} from "lucide-react";
import OnboardingWizard from "./OnboardingWizard";
import {
  ActionPackageData,
  AnalyticsSummary,
  CompanyData,
  ContactData,
  DashboardSummary,
  FactItem,
  MatchItem,
  MatchDiagnosticsData,
  OutreachDraftData,
  PlatformData,
  PreferencesData,
  ProfileData,
  SourceItem,
  TrackerItemData,
  approvePackage,
  bulkDecideMatches,
  cancelDiscoveryTask,
  createCompany,
  createContact,
  createFact,
  createOutreachDraft,
  createPackage,
  decideMatch,
  deleteFact,
  deleteSource,
  executeApplication,
  fetchActiveDiscoveryTask,
  fetchAiStatus,
  fetchAnalytics,
  fetchCompanies,
  fetchContacts,
  fetchDashboardSummary,
  fetchDiscoveryTaskStatus,
  fetchFacts,
  fetchJobDetails,
  fetchMatches,
  fetchMatchDiagnostics,
  fetchOnboardingStatus,
  fetchOutreachDrafts,
  fetchPackages,
  fetchPlatforms,
  fetchPreferences,
  fetchProfile,
  fetchQueueMatches,
  fetchSearchBudget,
  fetchSources,
  fetchTrackerItems,
  fetchReminders,
  updateReminderStatus,
  togglePlatform,
  startPlatformSearch,
  revokeGmail,
  fetchSchedulerSettings,
  updateSchedulerSettings,
  FollowUpReminderData,
  SchedulerSettingsData,
  importManualJob,
  initSession,
  parseResumeFile,
  researchCompany,
  scanAllSources,
  scanAtsBoard,
  testGroqConnection,
  toggleControl,
  updateOutreachDraft,
  updatePackage,
  updatePreferences,
  updateProfile,
  updateTrackerStatus,
  upsertSource,
  fetchResumeVersions,
  uploadResumeVersion,
  activateResumeVersion,
  deleteResumeVersion,
  fetchAnswerBank,
  createAnswerBankEntry,
  updateAnswerBankEntry,
  deleteAnswerBankEntry,
  fetchAiSettings,
  updateAiSettings,
  fetchGmailStatus,
  revokeGmailOauth,
  startGmailOauth,
  reconfigureCandidateProfile,
  ResumeVersionData,
  AnswerBankItem,
  AiSettingsData,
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
  card: "#1f1f23",
  border: "#27272a",
  text: "#f4f4f5",
  muted: "#a1a1aa",
  indigo: "#6366f1",
  indigoHover: "#4f46e5",
  green: "#22c55e",
  amber: "#f59e0b",
  red: "#ef4444",
  blue: "#38bdf8",
};

export default function App() {
  const [onboardingDone, setOnboardingDone] = useState<boolean | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [tab, setTab] = useState<NavTab>("overview");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [queueMatches, setQueueMatches] = useState<MatchItem[]>([]);
  const [queueLoading, setQueueLoading] = useState<boolean>(false);
  const [diagnostics, setDiagnostics] = useState<MatchDiagnosticsData | null>(null);
  const [inboxTotal, setInboxTotal] = useState<number>(0);
  const [inboxPage, setInboxPage] = useState<number>(1);
  const [inboxTotalPages, setInboxTotalPages] = useState<number>(1);
  const [inboxCounts, setInboxCounts] = useState<{ eligible: number; review: number; excluded: number; approved?: number; rejected?: number; total: number }>({ eligible: 0, review: 0, excluded: 0, approved: 0, rejected: 0, total: 0 });
  const [inboxSearch, setInboxSearch] = useState<string>("");
  const [inboxLoading, setInboxLoading] = useState<boolean>(false);
  const [activeTaskId, setActiveTaskId] = useState<number | null>(null);
  const [activeTaskStatus, setActiveTaskStatus] = useState<string>("idle");
  const [selectedJobDetails, setSelectedJobDetails] = useState<any>(null);
  const [detailsLoading, setDetailsLoading] = useState<boolean>(false);
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [prefs, setPrefs] = useState<PreferencesData | null>(null);
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [platforms, setPlatforms] = useState<PlatformData[]>([]);
  const [searchBudget, setSearchBudget] = useState<{ monthly_limit: number; credits_used: number; credits_remaining: number } | null>(null);
  const [platformsLoading, setPlatformsLoading] = useState<boolean>(true);
  const [platformsLoaded, setPlatformsLoaded] = useState<boolean>(false);
  const [platformsError, setPlatformsError] = useState<string | null>(null);
  const [platformToggleError, setPlatformToggleError] = useState<string | null>(null);
  const [togglingPlatformIds, setTogglingPlatformIds] = useState<Record<string, boolean>>({});
  const platformReqIdRef = useRef<number>(0);
  const [aiStatus, setAiStatus] = useState<{ default_provider: string; groq_configured: boolean; groq_models: string[] } | null>(null);
  const [groqTestMsg, setGroqTestMsg] = useState<string | null>(null);
  const [facts, setFacts] = useState<FactItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsSummary | null>(null);
  const [packages, setPackages] = useState<ActionPackageData[]>([]);
  const [companies, setCompanies] = useState<CompanyData[]>([]);
  const [contacts, setContacts] = useState<ContactData[]>([]);
  const [outreachDrafts, setOutreachDrafts] = useState<OutreachDraftData[]>([]);
  const [trackerItems, setTrackerItems] = useState<TrackerItemData[]>([]);

  // Inbox & Filter state
  const [inboxFilter, setInboxFilter] = useState<string>("recommended");
  const [inboxSourceFilter, setInboxSourceFilter] = useState<string>("");
  const [inboxSortBy, setInboxSortBy] = useState<string>("fit_score");
  const [selectedMatchIds, setSelectedMatchIds] = useState<number[]>([]);
  const [selectedJob, setSelectedJob] = useState<MatchItem | null>(null);

  // Discovery state
  const [scanning, setScanning] = useState(false);
  const [scanStats, setScanStats] = useState<any>(null);
  const [scanMessage, setScanMessage] = useState<string | null>(null);
  const [atsSource, setAtsSource] = useState<"greenhouse" | "lever" | "ashby">("greenhouse");
  const [atsBoard, setAtsBoard] = useState("vercel");
  const [showAddSourceModal, setShowAddSourceModal] = useState(false);
  const [newSourceName, setNewSourceName] = useState("");
  const [newSourceBoard, setNewSourceBoard] = useState("");
  const [newSourceCompany, setNewSourceCompany] = useState("");
  const [newSourceCareers, setNewSourceCareers] = useState("");

  // Manual import state
  const [manualComp, setManualComp] = useState("");
  const [manualTitle, setManualTitle] = useState("");
  const [manualDesc, setManualDesc] = useState("");
  const [manualLoc, setManualLoc] = useState("");
  const [manualStipend, setManualStipend] = useState<string>("");
  const [manualMsg, setManualMsg] = useState<string | null>(null);

  // Candidate Profile state
  const [profName, setProfName] = useState("");
  const [profEmail, setProfEmail] = useState("");
  const [profPhone, setProfPhone] = useState("");
  const [profCity, setProfCity] = useState("Mumbai");
  const [profLinkedIn, setProfLinkedIn] = useState("");
  const [profGitHub, setProfGitHub] = useState("");
  const [profPortfolio, setProfPortfolio] = useState("");
  const [profMsg, setProfMsg] = useState<string | null>(null);
  const [factCat, setFactCat] = useState("technical_skills");
  const [factKey, setFactKey] = useState("");
  const [factVal, setFactVal] = useState("");
  const [isEditingProfile, setIsEditingProfile] = useState(false);
  const [reconfigureOpen, setReconfigureOpen] = useState(false);
  const [reconfigStep, setReconfigStep] = useState<number>(1);
  const [reconfigName, setReconfigName] = useState("");
  const [reconfigEmail, setReconfigEmail] = useState("");
  const [reconfigPhone, setReconfigPhone] = useState("");
  const [reconfigCity, setReconfigCity] = useState("Mumbai");
  const [reconfigLinkedIn, setReconfigLinkedIn] = useState("");
  const [reconfigGitHub, setReconfigGitHub] = useState("");
  const [reconfigPortfolio, setReconfigPortfolio] = useState("");
  const [reconfigAvailability, setReconfigAvailability] = useState("Immediate");
  const [reconfigFacts, setReconfigFacts] = useState<Array<{ id: string; category: string; fact_key: string; value: string; selected: boolean }>>([]);
  const [reconfigParsedFile, setReconfigParsedFile] = useState<string | null>(null);
  const [reconfigSubmitting, setReconfigSubmitting] = useState(false);
  const [resumeVersions, setResumeVersions] = useState<ResumeVersionData[]>([]);
  const [answerBankEntries, setAnswerBankEntries] = useState<AnswerBankItem[]>([]);
  const [newAnswerCategory, setNewAnswerCategory] = useState("general");
  const [newAnswerQuestion, setNewAnswerQuestion] = useState("");
  const [newAnswerText, setNewAnswerText] = useState("");
  const [gmailStatus, setGmailStatus] = useState<{ connected: boolean; status: string; account_email: string | null; scopes: string[]; setup_instructions: string | null } | null>(null);
  const [gmailMsg, setGmailMsg] = useState<string | null>(null);
  const [gmailLookbackDays, setGmailLookbackDays] = useState<number>(7);

  // Application Queue AI package state
  const [cloudConsent, setCloudConsent] = useState(false);
  const [selectedModel, setSelectedModel] = useState("openai/gpt-oss-120b");
  const [generatingPkgId, setGeneratingPkgId] = useState<number | null>(null);
  const [editingLetter, setEditingLetter] = useState<{ id: number; text: string } | null>(null);
  const [queueActionMsg, setQueueActionMsg] = useState<string | null>(null);

  // Companies state
  const [newCompName, setNewCompName] = useState("");
  const [newCompDomain, setNewCompDomain] = useState("");
  const [researchingCompId, setResearchingCompId] = useState<number | null>(null);

  // Outreach state
  const [selectedCompId, setSelectedCompId] = useState<number | null>(null);
  const [selectedContactId, setSelectedContactId] = useState<number | null>(null);
  const [outreachSelectedJob, setOutreachSelectedJob] = useState<{ jobId: number; title: string; company: string; location: string; applyUrl: string } | null>(null);
  const [outreachPurpose, setOutreachPurpose] = useState<string>("general_inquiry");
  const [showAddContactModal, setShowAddContactModal] = useState<boolean>(false);
  const [newContactName, setNewContactName] = useState<string>("");
  const [newContactRole, setNewContactRole] = useState<string>("");
  const [newContactEmail, setNewContactEmail] = useState<string>("");
  const [newContactLinkedin, setNewContactLinkedin] = useState<string>("");
  const [newContactVerified, setNewContactVerified] = useState<boolean>(true);
  const [outreachChannel, setOutreachChannel] = useState<"linkedin_manual" | "email_draft">("linkedin_manual");
  const [outreachType, setOutreachType] = useState<"speculative" | "post_application">("speculative");
  const [outreachGenMsg, setOutreachGenMsg] = useState<string | null>(null);
  const [editingDraft, setEditingDraft] = useState<{ id: number; text: string; subject: string } | null>(null);

  // Tracker state
  const [trackerFilter, setTrackerFilter] = useState<string>("all");
  const [reminders, setReminders] = useState<FollowUpReminderData[]>([]);
  const [schedulerSettings, setSchedulerSettings] = useState<SchedulerSettingsData | null>(null);
  const [schedulerMsg, setSchedulerMsg] = useState<string | null>(null);

  // Global state
  const [events, setEvents] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  async function loadInbox(page = 1, filter = inboxFilter, search = inboxSearch, source = inboxSourceFilter, sort = inboxSortBy) {
    setInboxLoading(true);
    try {
      let eligibility: string | undefined = undefined;
      let decision: string | undefined = undefined;
      if (filter === "recommended") {
        eligibility = "eligible";
        decision = "none";
      } else if (filter === "review") {
        eligibility = "review";
        decision = "none";
      } else if (filter === "excluded") {
        eligibility = "excluded";
      } else if (filter === "approved") {
        decision = "approved";
      } else if (filter === "rejected") {
        decision = "rejected";
      }

      const res = await fetchMatches({
        eligibility,
        decision,
        search: search || undefined,
        company: source || undefined,
        sort_by: sort,
        page,
        page_size: 25,
      });
      setMatches(res.items);
      setInboxTotal(res.total);
      setInboxPage(res.page);
      setInboxTotalPages(res.total_pages);
      setInboxCounts(res.counts);
      setSelectedMatchIds([]);

      // If recommended filter returns 0, fetch diagnostics
      if (filter === "recommended" && res.total === 0) {
        fetchMatchDiagnostics().then(setDiagnostics).catch(() => {});
      }
    } catch (err) {
      console.error("Failed to load inbox page", err);
    } finally {
      setInboxLoading(false);
    }
  }

  async function loadQueue() {
    setQueueLoading(true);
    try {
      const [qItems, pkgs] = await Promise.all([
        fetchQueueMatches(),
        fetchPackages(),
      ]);
      setQueueMatches(qItems);
      setPackages(pkgs);
    } catch (err) {
      console.error("Failed to load queue", err);
    } finally {
      setQueueLoading(false);
    }
  }

  async function handleBulkDecision(decision: "approved" | "rejected") {
    if (selectedMatchIds.length === 0) return;
    try {
      await bulkDecideMatches(selectedMatchIds, decision);
      await loadInbox(inboxPage);
      fetchDashboardSummary().then(setSummary).catch(() => {});
      if (tab === "queue") loadQueue();
    } catch (e) {
      alert("Bulk decision failed: " + (e instanceof Error ? e.message : String(e)));
    }
  }

  async function loadPlatforms() {
    const reqId = ++platformReqIdRef.current;
    setPlatformsLoading(true);
    setPlatformsError(null);
    try {
      const data = await fetchPlatforms();
      if (reqId !== platformReqIdRef.current) return;
      setPlatforms(data);
      setPlatformsLoaded(true);
    } catch (err) {
      if (reqId !== platformReqIdRef.current) return;
      setPlatformsError(err instanceof Error ? err.message : "Failed to load job platforms.");
    } finally {
      if (reqId === platformReqIdRef.current) {
        setPlatformsLoading(false);
      }
    }
  }

  async function handleTogglePlatform(platformId: string, enabled: boolean) {
    setPlatformToggleError(null);
    setTogglingPlatformIds((prev) => ({ ...prev, [platformId]: true }));
    try {
      const res = await togglePlatform(platformId, enabled);
      setPlatforms((prev) =>
        prev.map((p) => (p.platform_id === platformId ? { ...p, enabled: res.enabled } : p))
      );
    } catch (err) {
      setPlatformToggleError(
        `Failed to update ${platformId}: ${err instanceof Error ? err.message : String(err)}`
      );
    } finally {
      setTogglingPlatformIds((prev) => {
        const next = { ...prev };
        delete next[platformId];
        return next;
      });
    }
  }

  async function handleBulkTogglePlatforms(enabled: boolean) {
    setPlatformToggleError(null);
    const targets = platforms.filter((p) => p.enabled !== enabled);
    if (targets.length === 0) return;

    const failed: string[] = [];
    for (const p of targets) {
      setTogglingPlatformIds((prev) => ({ ...prev, [p.platform_id]: true }));
      try {
        const res = await togglePlatform(p.platform_id, enabled);
        setPlatforms((prev) =>
          prev.map((item) => (item.platform_id === p.platform_id ? { ...item, enabled: res.enabled } : item))
        );
      } catch (err) {
        failed.push(p.name);
      } finally {
        setTogglingPlatformIds((prev) => {
          const next = { ...prev };
          delete next[p.platform_id];
          return next;
        });
      }
    }
    if (failed.length > 0) {
      setPlatformToggleError(`Failed to update: ${failed.join(", ")}.`);
    }
  }

  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const ob = await fetchOnboardingStatus();
      setOnboardingDone(ob.completed);
      void loadPlatforms();
      fetchSearchBudget().then(setSearchBudget).catch(() => {});
      const [s, mRes, qItems, p, f, a, pr, src, ai, pkgs, comps, drafts, trk, rems, sched, activeTaskRes, rVers, aBank, gStat, aiSet] = await Promise.all([
        fetchDashboardSummary(),
        fetchMatches({ eligibility: "eligible", decision: "none", page: 1, page_size: 25 }),
        fetchQueueMatches(),
        fetchProfile(),
        fetchFacts(),
        fetchAnalytics(),
        fetchPreferences(),
        fetchSources(),
        fetchAiStatus(),
        fetchPackages(),
        fetchCompanies(),
        fetchOutreachDrafts(),
        fetchTrackerItems(),
        fetchReminders(),
        fetchSchedulerSettings(),
        fetchActiveDiscoveryTask().catch(() => null),
        fetchResumeVersions().catch(() => []),
        fetchAnswerBank().catch(() => []),
        fetchGmailStatus().catch(() => null),
        fetchAiSettings().catch(() => null),
      ]);
      setSummary(s);
      setMatches(mRes.items);
      setQueueMatches(qItems);
      setInboxTotal(mRes.total);
      setInboxPage(mRes.page);
      setInboxTotalPages(mRes.total_pages);
      setInboxCounts(mRes.counts);
      setProfile(p);
      setFacts(f);
      if (!isEditingProfile && !reconfigureOpen) {
        setProfName(p.display_name);
        setProfEmail(p.contact.email);
        setProfPhone(p.contact.phone || "");
        setProfCity(p.contact.city);
        setProfLinkedIn(p.contact.linkedin_url || "");
        setProfGitHub(p.contact.github_url || "");
        setProfPortfolio(p.contact.portfolio_url || "");
      }
      setAnalytics(a);
      setPrefs(pr);
      setSources(src);
      setAiStatus(ai);
      setPackages(pkgs);
      setCompanies(comps);
      setOutreachDrafts(drafts);
      setTrackerItems(trk);
      setReminders(rems);
      setSchedulerSettings(sched);
      setResumeVersions(rVers);
      setAnswerBankEntries(aBank);
      setGmailStatus(gStat);
      if (aiSet) {
        setCloudConsent(aiSet.cloud_ai_consent);
        setSelectedModel(aiSet.selected_model);
      }
      if (activeTaskRes?.has_active && activeTaskRes.task) {
        setActiveTaskId(activeTaskRes.task.task_id);
        setActiveTaskStatus(activeTaskRes.task.status);
        setScanning(activeTaskRes.task.status === "running" || activeTaskRes.task.status === "pending");
      } else if (activeTaskRes?.task) {
        setActiveTaskStatus(activeTaskRes.task.status);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backend request failed.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    initSession()
      .then(() => loadAll())
      .catch((err) => setError(err.message));
  }, []);

  // SSE setup
  useEffect(() => {
    let es: EventSource | null = null;
    try {
      es = new EventSource("/api/v1/events", { withCredentials: true });
      es.onmessage = (e) => {
        setEvents((prev) => [e.data, ...prev.slice(0, 49)]);
      };
    } catch {
      // SSE fallback
    }
    return () => es?.close();
  }, []);

  // Filtered jobs in Job Inbox - directly use server-paginated matches
  const displayMatches = matches;

  // Handler: Save Preferences
  async function handleSavePreferences(e: React.FormEvent) {
    e.preventDefault();
    if (!prefs) return;
    try {
      const updated = await updatePreferences(prefs);
      setPrefs(updated);
      await loadAll();
      alert("Job preferences saved and existing vacancies recalculated against profile!");
    } catch (err) {
      alert("Failed to save preferences: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Background task polling for discovery scan
  useEffect(() => {
    if (!activeTaskId) return;
    let timer = setInterval(async () => {
      try {
        const t = await fetchDiscoveryTaskStatus(activeTaskId);
        setActiveTaskStatus(t.status);
        const rawProg = t.progress || {};
        const prog = rawProg.progress ? rawProg.progress : rawProg;
        if (t.status === "completed" || t.status === "partial" || t.status === "blocked" || t.status === "failed" || t.status === "cancelled") {
          setActiveTaskId(null);
          setScanning(false);
          const outcome = prog.outcome || t.status;
          if (outcome === "blocked") {
            setScanMessage("Discovery blocked: Gmail authorization required or retrieval method unavailable.");
          } else if (outcome === "cancelled") {
            setScanMessage("Discovery cancelled.");
          } else if (outcome === "failed") {
            setScanMessage(`Discovery failed: ${(prog.errors || []).join("; ") || t.error || "Unknown error"}`);
          } else if (outcome === "partial") {
            setScanMessage(
              `Partial sync completed: ${prog.genuine_listings_retrieved ?? 0} new, ${prog.duplicates ?? 0} duplicates. More pages remain — click Resume Sync to continue.`
            );
          } else if (outcome === "completed_no_results") {
            setScanMessage("Discovery completed: 0 new internships found.");
          } else {
            setScanMessage(
              `Discovery ${outcome}: ${prog.genuine_listings_retrieved ?? 0} new, ${prog.recommended ?? 0} recommended, ${prog.needs_review ?? 0} needs review, ${prog.excluded ?? 0} excluded.`
            );
          }
          if (prog.genuine_listings_retrieved !== undefined) setScanStats(prog);
          loadInbox(1);
          loadQueue();
          fetchDashboardSummary().then(setSummary).catch(() => {});
          void loadPlatforms();
      fetchSearchBudget().then(setSearchBudget).catch(() => {});
        } else if (prog) {
          setScanMessage(
            `Discovery ${t.status}: ${prog.current_platform ? `syncing ${prog.current_platform}` : "queued"} | ${prog.genuine_listings_retrieved ?? 0} new, ${prog.duplicates ?? 0} duplicates.`
          );
        }
      } catch (e) {
        console.error("Task status poll error", e);
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [activeTaskId]);

  async function handleCancelDiscovery() {
    if (!activeTaskId) return;
    try {
      await cancelDiscoveryTask(activeTaskId);
      setActiveTaskStatus("cancelling");
      setScanMessage("Cancelling discovery task...");
    } catch (e) {
      alert("Failed to cancel: " + (e instanceof Error ? e.message : String(e)));
    }
  }

  // Handler: Start Automatic Discovery (Multi-Company)
  async function handleStartAutomaticDiscovery() {
    setScanning(true);
    setActiveTaskStatus("queued");
    setScanMessage("Queueing multi-company ATS discovery background task...");
    setScanStats(null);
    try {
      const res = await scanAllSources();
      setActiveTaskId(res.task_id);
      setActiveTaskStatus(res.status || "running");
      setScanMessage("Discovery scan queued (Task #" + res.task_id + "). Scanning in background...");
    } catch (err) {
      setScanMessage("Discovery scan failed to start: " + (err instanceof Error ? err.message : String(err)));
      setScanning(false);
      setActiveTaskStatus("failed");
    }
  }

  // Handler: Add New Source
  async function handleCreateSource(e: React.FormEvent) {
    e.preventDefault();
    if (!newSourceBoard.trim()) {
      alert("Please provide the Board Identifier.");
      return;
    }
    try {
      await upsertSource({
        name: newSourceName.trim() || newSourceBoard.trim(),
        board_identifier: newSourceBoard.trim(),
        company_name: newSourceCompany.trim() || undefined,
        careers_url: newSourceCareers.trim() || undefined,
        enabled: true,
      });
      alert(`Source '${newSourceBoard}' added to monitored directory!`);
      setShowAddSourceModal(false);
      setNewSourceName("");
      setNewSourceBoard("");
      setNewSourceCompany("");
      setNewSourceCareers("");
      await loadAll();
    } catch (err) {
      alert("Failed to add source: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Single ATS Board Scan
  async function handleSingleAtsScan(e: React.FormEvent) {
    e.preventDefault();
    setScanning(true);
    setScanMessage(`Scanning ${atsSource}/${atsBoard}...`);
    try {
      const res = await scanAtsBoard(atsSource, atsBoard);
      setScanMessage(
        `Scanned ${res.source}/${res.board}: ${res.total_retrieved} retrieved, ${res.imported} new, ${res.duplicates_skipped} duplicates skipped, ${res.internships_identified} internships, ${res.matched} matched (${res.eligible} eligible, ${res.review} review, ${res.excluded} excluded).`
      );
      await loadAll();
    } catch (err) {
      setScanMessage("Scan failed: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setScanning(false);
    }
  }

  // Handler: Manual Job Import
  async function handleManualImport(e: React.FormEvent) {
    e.preventDefault();
    if (!manualComp || !manualTitle || !manualDesc) return;
    try {
      await importManualJob({
        source_name: "manual",
        external_job_id: `manual-${Date.now()}`,
        company_name: manualComp,
        title: manualTitle,
        location_text: manualLoc || "unknown",
        remote_scope: manualLoc.toLowerCase().includes("remote") ? "remote_india" : "unknown",
        stipend_min: manualStipend ? parseInt(manualStipend, 10) : null,
        stipend_currency: manualStipend ? "INR" : null,
        stipend_period: manualStipend ? "monthly" : "unknown",
        description_text: manualDesc,
      });
      setManualMsg("Job successfully imported and scored!");
      setManualComp("");
      setManualTitle("");
      setManualDesc("");
      setManualLoc("");
      setManualStipend("");
      await loadAll();
    } catch (err) {
      setManualMsg("Import failed: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Decision (Approve / Reject)
  async function handleDecision(matchId: number, decision: "approved" | "rejected") {
    try {
      await decideMatch(matchId, decision);
      await loadInbox(inboxPage);
      fetchDashboardSummary().then(setSummary).catch(() => {});
      if (tab === "queue") loadQueue();
    } catch (err) {
      alert("Failed to record decision: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Generate Action Package
  async function handleGeneratePackage(jobId: number) {
    setGeneratingPkgId(jobId);
    setQueueActionMsg(null);
    try {
      await createPackage(jobId, cloudConsent, selectedModel);
      setQueueActionMsg("Application package generated successfully!");
      await loadQueue();
      fetchDashboardSummary().then(setSummary).catch(() => {});
    } catch (err) {
      setQueueActionMsg("Generation error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setGeneratingPkgId(null);
    }
  }

  // Handler: Save Edited Package Draft
  async function handleSavePackageDraft(packageId: number, coverLetter: string) {
    try {
      await updatePackage(packageId, coverLetter);
      setEditingLetter(null);
      await loadQueue();
      alert("Application package updated! A new package revision was created and prior approvals were invalidated.");
    } catch (err) {
      alert("Failed to save package draft: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Approve Package for Hand-off
  async function handleApprovePackage(pkg: ActionPackageData) {
    try {
      const res = await approvePackage(pkg.id, pkg.payload_hash, pkg.attachment_hash);
      alert(`Package approved for manual application! Nonce: ${res.nonce}`);
      await loadQueue();
    } catch (err) {
      alert("Approval error: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Execute Application
  async function handleExecuteApplication(pkg: ActionPackageData, manualConfirmed: boolean) {
    if (!pkg.approval_nonce) {
      alert("Approve the package first to receive a one-time approval nonce.");
      return;
    }
    try {
      const res = await executeApplication({
        package_id: pkg.id,
        approval_nonce: pkg.approval_nonce,
        idempotency_key: `hand-off-${pkg.id}-${Date.now()}`,
        manual_confirmed: manualConfirmed,
      });
      alert(`Application handoff executed: ${res.status} (proof: ${res.proof_kind})`);
      await loadQueue();
      fetchDashboardSummary().then(setSummary).catch(() => {});
    } catch (err) {
      alert("Execution error: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Research Company
  async function handleResearchCompany(companyId: number) {
    setResearchingCompId(companyId);
    try {
      await researchCompany(companyId);
      await loadAll();
    } catch (err) {
      alert("Company research failed: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setResearchingCompId(null);
    }
  }

  // Handler: Generate Outreach Draft
  async function handleGenerateOutreach() {
    if (!selectedCompId) {
      alert("Please select a target company.");
      return;
    }
    setOutreachGenMsg("Generating personalized outreach draft...");
    try {
      await createOutreachDraft({
        company_id: selectedCompId,
        contact_id: selectedContactId,
        job_id: outreachSelectedJob ? outreachSelectedJob.jobId : null,
        channel: outreachChannel,
        outreach_type: outreachType,
      });
      setOutreachGenMsg("Outreach draft created successfully!");
      await loadAll();
    } catch (err) {
      setOutreachGenMsg("Draft generation failed: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Add New Hiring Contact
  async function handleCreateContact(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCompId || !newContactName.trim() || !newContactRole.trim()) {
      alert("Please provide at least the contact name and role title.");
      return;
    }
    try {
      const created = await createContact({
        company_id: selectedCompId,
        full_name: newContactName.trim(),
        role_title: newContactRole.trim(),
        email: newContactEmail.trim() || undefined,
        linkedin_url: newContactLinkedin.trim() || undefined,
        is_verified_hiring_contact: newContactVerified,
      });
      const updatedContacts = await fetchContacts(selectedCompId);
      setContacts(updatedContacts);
      setSelectedContactId(created.id);
      setShowAddContactModal(false);
      setNewContactName("");
      setNewContactRole("");
      setNewContactEmail("");
      setNewContactLinkedin("");
      alert("Hiring contact added successfully!");
    } catch (err) {
      alert("Failed to add contact: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Save Outreach Draft Edit
  async function handleSaveDraftEdit(draftId: number, subject: string, bodyText: string) {
    try {
      await updateOutreachDraft(draftId, { subject, body_text: bodyText });
      setEditingDraft(null);
      await loadAll();
      alert("Outreach draft saved successfully!");
    } catch (err) {
      alert("Failed to save draft: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Update Tracker Status
  async function handleUpdateTrackerStatus(matchId: number, status: string, notes?: string, evidence?: string) {
    if (status === "Independently confirmed application" && !evidence) {
      const enteredEvidence = prompt("Verification Evidence Required: Enter ATS confirmation number, official link, or receipt detail:");
      if (!enteredEvidence || !enteredEvidence.trim()) {
        alert("Anti-fabrication check: Cannot mark 'Independently confirmed application' without verification evidence.");
        return;
      }
      evidence = enteredEvidence.trim();
    }
    try {
      await updateTrackerStatus(matchId, status, notes, evidence);
      await loadAll();
    } catch (err) {
      alert("Failed to update status: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Update Reminder Status
  async function handleUpdateReminderStatus(reminderId: number, status: "pending" | "completed" | "dismissed") {
    try {
      await updateReminderStatus(reminderId, status);
      await loadAll();
    } catch (err) {
      alert("Failed to update reminder: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Handler: Update Scheduler Settings
  async function handleSaveSchedulerSettings(newSettings: Partial<SchedulerSettingsData>) {
    setSchedulerMsg("Saving scheduler settings...");
    try {
      await updateSchedulerSettings(newSettings);
      setSchedulerMsg("Scheduler settings updated successfully!");
      await loadAll();
    } catch (err) {
      setSchedulerMsg("Failed to update settings: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  return (
    <div style={{ display: "flex", height: "100vh", backgroundColor: C.bg, color: C.text, fontFamily: "Inter, sans-serif" }}>
      {/* Sidebar Navigation */}
      <aside
        style={{
          width: collapsed ? "72px" : "260px",
          backgroundColor: C.surface,
          borderRight: `1px solid ${C.border}`,
          display: "flex",
          flexDirection: "column",
          transition: "width 0.2s ease",
          zIndex: 20,
        }}
      >
        <div style={{ padding: "18px 16px", display: "flex", alignItems: "center", justifyContent: "space-between", borderBottom: `1px solid ${C.border}` }}>
          {!collapsed && (
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <div style={{ width: 28, height: 28, borderRadius: 6, backgroundColor: C.indigo, display: "flex", alignItems: "center", justifyContent: "center" }}>
                <Briefcase size={16} color="#fff" />
              </div>
              <span style={{ fontWeight: 700, fontSize: 16, letterSpacing: -0.3 }}>CareerPilot</span>
            </div>
          )}
          <button
            type="button"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCollapsed(!collapsed)}
            style={{ background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 4 }}
          >
            <Menu size={18} />
          </button>
        </div>

        <nav aria-label="Primary navigation" style={{ flex: 1, padding: "12px 8px", display: "flex", flexDirection: "column", gap: 4, overflowY: "auto" }}>
          {[
            { id: "overview", label: "Overview", icon: LayoutDashboard },
            { id: "discovery", label: "Live Discovery", icon: Radio, badge: sources.filter((s) => s.enabled).length },
            { id: "inbox", label: "Job Inbox", icon: Inbox, badge: inboxCounts.eligible },
            { id: "queue", label: "Application Queue", icon: Briefcase, badge: queueMatches.length },
            { id: "companies", label: "Companies", icon: Building2, badge: companies.length },
            { id: "outreach", label: "Outreach", icon: Send, badge: outreachDrafts.length },
            { id: "tracker", label: "Tracker", icon: CheckCircle2, badge: trackerItems.length },
            { id: "analytics", label: "Analytics", icon: BarChart3 },
            { id: "profile", label: "Candidate Profile", icon: User },
            { id: "settings", label: "Settings", icon: Settings },
            { id: "logs", label: "Activity Logs", icon: Activity },
            { id: "security", label: "Security Centre", icon: ShieldCheck },
          ].map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? "page" : undefined}
                title={collapsed ? item.label : undefined}
                onClick={() => {
                  setTab(item.id as NavTab);
                  if (item.id === "inbox") {
                    loadInbox(1);
                  } else if (item.id === "queue") {
                    loadQueue();
                  }
                }}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 12,
                  padding: "10px 12px",
                  borderRadius: 6,
                  backgroundColor: active ? C.indigo : "transparent",
                  color: active ? "#fff" : C.muted,
                  border: "none",
                  cursor: "pointer",
                  textAlign: "left",
                  fontSize: 14,
                  fontWeight: active ? 600 : 500,
                  transition: "all 0.15s ease",
                }}
              >
                <Icon size={18} />
                {!collapsed && (
                  <div style={{ flex: 1, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span>{item.label}</span>
                    {item.badge !== undefined && item.badge > 0 && (
                      <span style={{ fontSize: 11, backgroundColor: active ? "#ffffff33" : "#27272a", padding: "2px 6px", borderRadius: 10, color: active ? "#fff" : C.muted }}>
                        {item.badge}
                      </span>
                    )}
                  </div>
                )}
              </button>
            );
          })}
        </nav>

        {/* Global Operational Status */}
        {!collapsed && summary && (
          <div style={{ padding: 12, borderTop: `1px solid ${C.border}`, fontSize: 12, display: "flex", flexDirection: "column", gap: 6 }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: C.muted }}>Task Status:</span>
              <span style={{
                color: activeTaskStatus === "running" ? C.green : activeTaskStatus === "cancelling" ? C.amber : activeTaskStatus === "failed" ? C.red : C.muted,
                fontWeight: 600,
                textTransform: "uppercase"
              }}>
                {activeTaskStatus}
              </span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: C.muted }}>DRY_RUN:</span>
              <span style={{ color: summary.controls.dry_run ? C.green : C.amber, fontWeight: 600 }}>{summary.controls.dry_run ? "ENABLED" : "LIVE"}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: C.muted }}>Kill Switch:</span>
              <span style={{ color: summary.controls.outbound_kill_switch ? C.red : C.green, fontWeight: 600 }}>
                {summary.controls.outbound_kill_switch ? "ACTIVE" : "OFF"}
              </span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: C.muted }}>Discovery:</span>
              <span style={{ color: summary.controls.discovery_enabled ? C.green : C.amber, fontWeight: 600 }}>
                {summary.controls.discovery_enabled ? "RUNNING" : "PAUSED"}
              </span>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content Pane */}
      <main style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden", backgroundColor: C.bg }}>
        {/* Top Header */}
        <header
          style={{
            height: 56,
            borderBottom: `1px solid ${C.border}`,
            padding: "0 24px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            backgroundColor: C.surface,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <h1 style={{ fontSize: 18, fontWeight: 700, textTransform: "capitalize", margin: 0 }}>
              {tab.replace("_", " ")}
            </h1>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <button
              onClick={() => loadAll()}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 6,
                backgroundColor: "#27272a",
                color: C.text,
                border: "none",
                borderRadius: 6,
                padding: "6px 12px",
                fontSize: 13,
                cursor: "pointer",
              }}
            >
              <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
              <span>Refresh</span>
            </button>
          </div>
        </header>

        {/* Global Error Banner */}
        {error && (
          <div style={{ backgroundColor: "#ef444422", borderBottom: "1px solid #ef4444", padding: "10px 24px", color: "#fca5a5", fontSize: 13, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>{error}</span>
            <button onClick={() => loadAll()} style={{ background: "none", border: "none", color: "#fff", cursor: "pointer", textDecoration: "underline", fontSize: 12 }}>
              Retry
            </button>
          </div>
        )}

        {/* Dynamic View Content */}
        <div style={{ flex: 1, overflowY: "auto", padding: 24 }}>
          {/* TAB 1: OVERVIEW */}
          {tab === "overview" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 16 }}>
                {[
                  { label: "Companies Scanned", val: summary?.counts.companies_scanned ?? sources.filter((s) => s.last_success_at).length, tab: "discovery", color: C.blue },
                  { label: "Internships Discovered", val: summary?.counts.internships ?? 0, tab: "inbox", filter: "all_vacancies", color: C.indigo },
                  { label: "Recommended Matches", val: summary?.counts.eligible ?? 0, tab: "inbox", filter: "recommended", color: C.green },
                  { label: "Needs Review", val: summary?.counts.review ?? 0, tab: "inbox", filter: "review", color: C.amber },
                  { label: "Approved Opportunities", val: summary?.counts.approved ?? queueMatches.length, tab: "queue", color: C.indigo },
                  { label: "Prepared Applications", val: summary?.counts.packages_prepared ?? packages.length, tab: "queue", color: C.blue },
                  { label: "Applications Submitted", val: summary?.counts.submitted ?? 0, tab: "tracker", color: C.green },
                  { label: "Upcoming Follow-ups", val: reminders.filter((r) => r.status === "pending").length, tab: "tracker", color: C.amber },
                ].map((st, i) => (
                  <div
                    key={i}
                    onClick={() => {
                      if (st.tab === "inbox") {
                        const targetFilter = st.filter || "all_vacancies";
                        setInboxFilter(targetFilter);
                        setTab("inbox");
                        loadInbox(1, targetFilter);
                      } else if (st.tab === "queue") {
                        setTab("queue");
                        loadQueue();
                      } else {
                        setTab(st.tab as NavTab);
                      }
                    }}
                    style={{
                      backgroundColor: C.surface,
                      border: `1px solid ${C.border}`,
                      borderRadius: 8,
                      padding: 16,
                      cursor: "pointer",
                      transition: "transform 0.15s ease",
                    }}
                  >
                    <div style={{ color: C.muted, fontSize: 12, marginBottom: 8 }}>{st.label}</div>
                    <div style={{ fontSize: 28, fontWeight: 700, color: st.color }}>{st.val}</div>
                    <div style={{ marginTop: 8, fontSize: 11, color: C.muted, display: "flex", alignItems: "center", gap: 4 }}>
                      <span>View details</span>
                      <ChevronRight size={12} />
                    </div>
                  </div>
                ))}
              </div>

              {/* Quick Actions Panel */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 16, fontWeight: 600, marginBottom: 12 }}>Operational Quick Actions</h3>
                <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                  <button
                    onClick={() => setTab("discovery")}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      backgroundColor: C.indigo,
                      color: "#fff",
                      border: "none",
                      borderRadius: 6,
                      padding: "10px 16px",
                      cursor: "pointer",
                      fontWeight: 600,
                    }}
                  >
                    <Play size={16} />
                    <span>Find Internships</span>
                  </button>
                  <button
                    onClick={() => {
                      setTab("inbox");
                      loadInbox(1, "all_vacancies");
                    }}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      backgroundColor: "#27272a",
                      color: C.text,
                      border: "none",
                      borderRadius: 6,
                      padding: "10px 16px",
                      cursor: "pointer",
                      fontWeight: 600,
                    }}
                  >
                    <Inbox size={16} />
                    <span>Review Discovered Internships</span>
                  </button>
                  <button
                    onClick={() => setTab("settings")}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      backgroundColor: "#27272a",
                      color: C.text,
                      border: "none",
                      borderRadius: 6,
                      padding: "10px 16px",
                      cursor: "pointer",
                      fontWeight: 600,
                    }}
                  >
                    <Settings size={16} />
                    <span>Edit Job Preferences</span>
                  </button>
                </div>
              </div>

              {/* Live Activity (SSE) */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
                  <Activity size={16} color={C.green} />
                  <span>Live System Activity Events</span>
                </h3>
                {events.length === 0 ? (
                  <div style={{ color: C.muted, fontSize: 13 }}>No live events recorded yet in this session.</div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 200, overflowY: "auto", fontFamily: "monospace", fontSize: 12 }}>
                    {events.map((ev, i) => (
                      <div key={i} style={{ padding: "6px 8px", backgroundColor: "#09090b", borderRadius: 4, color: C.muted }}>
                        {ev}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 2: LIVE DISCOVERY */}
          {tab === "discovery" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
              {/* Automatic Multi-Company Search Header */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 24 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16 }}>
                  <div>
                    <h2 style={{ fontSize: 20, fontWeight: 700, margin: "0 0 6px 0" }}>Internship Discovery</h2>
                    <p style={{ color: C.muted, fontSize: 14, margin: 0 }}>
                      Select job platforms to search via Tavily web search, authorized email alerts, or assisted manual search.
                      {searchBudget && (
                        <span style={{ marginLeft: 10, color: "#38bdf8", fontWeight: 600 }}>
                          Monthly Search Budget: {searchBudget.credits_remaining} / {searchBudget.monthly_limit} credits remaining
                        </span>
                      )}
                    </p>
                  </div>
                  <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                    <button
                      onClick={async () => {
                        const selectedIds = platforms.filter((p) => p.enabled).map((p) => p.platform_id);
                        if (selectedIds.length === 0) {
                          alert("Select at least one platform to start discovery.");
                          return;
                        }
                        setScanning(true);
                        setScanMessage(`Starting Tavily web discovery for: ${selectedIds.join(", ")}...`);
                        try {
                          const res = await startPlatformSearch({
                            platform_ids: selectedIds,
                            use_saved_preferences: true,
                            retrieval_methods: ["web_search"],
                          });
                          setActiveTaskId(res.task_id);
                          setActiveTaskStatus(res.status);
                        } catch (err) {
                          setScanMessage("Discovery failed: " + (err instanceof Error ? err.message : String(err)));
                          setScanning(false);
                        }
                      }}
                      disabled={scanning}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 8,
                        backgroundColor: scanning ? "#3f3f46" : C.indigo,
                        color: "#fff",
                        border: "none",
                        borderRadius: 6,
                        padding: "10px 18px",
                        fontWeight: 600,
                        fontSize: 13,
                        cursor: scanning ? "not-allowed" : "pointer",
                      }}
                    >
                      <Play size={15} />
                      <span>{scanning ? "Discovering..." : "Start Discovery"}</span>
                    </button>
                    {scanning && (
                      <button
                        onClick={handleCancelDiscovery}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 8,
                          backgroundColor: C.red,
                          color: "#fff",
                          border: "none",
                          borderRadius: 6,
                          padding: "10px 16px",
                          fontWeight: 600,
                          fontSize: 13,
                          cursor: "pointer",
                        }}
                      >
                        <Square size={15} />
                        <span>Stop Discovery</span>
                      </button>
                    )}
                    <button
                      onClick={async () => {
                        const selectedIds = platforms.filter((p) => p.enabled).map((p) => p.platform_id);
                        if (selectedIds.length === 0) {
                          alert("Select at least one platform.");
                          return;
                        }
                        setScanning(true);
                        setScanMessage(`Syncing job alerts for: ${selectedIds.join(", ")}...`);
                        try {
                          const res = await startPlatformSearch({
                            platform_ids: selectedIds,
                            use_saved_preferences: true,
                            retrieval_methods: ["email_alerts"],
                            lookback_days: gmailLookbackDays,
                          });
                          setActiveTaskId(res.task_id);
                          setActiveTaskStatus(res.status);
                        } catch (err) {
                          setScanMessage("Alert sync failed: " + (err instanceof Error ? err.message : String(err)));
                          setScanning(false);
                        }
                      }}
                      disabled={scanning}
                      style={{
                        backgroundColor: "#27272a",
                        color: C.text,
                        border: `1px solid ${C.border}`,
                        borderRadius: 6,
                        padding: "10px 14px",
                        fontWeight: 600,
                        fontSize: 13,
                        cursor: scanning ? "not-allowed" : "pointer",
                      }}
                    >
                      Sync Job Alerts
                    </button>
                  </div>
                </div>

                {/* Scan Status & Live Progress */}
                {scanMessage && (
                  <div style={{ marginTop: 16, padding: 12, backgroundColor: "#27272a", borderRadius: 6, fontSize: 13, color: C.text }}>
                    {scanMessage}
                  </div>
                )}

                {scanStats && (
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))", gap: 10, marginTop: 16 }}>
                    <div style={{ backgroundColor: "#09090b", padding: 10, borderRadius: 6 }}>
                      <div style={{ fontSize: 11, color: C.muted }}>Companies</div>
                      <div style={{ fontSize: 18, fontWeight: 700 }}>{scanStats.scanned}</div>
                    </div>
                    <div style={{ backgroundColor: "#09090b", padding: 10, borderRadius: 6 }}>
                      <div style={{ fontSize: 11, color: C.muted }}>Retrieved</div>
                      <div style={{ fontSize: 18, fontWeight: 700 }}>{scanStats.total_retrieved}</div>
                    </div>
                    <div style={{ backgroundColor: "#09090b", padding: 10, borderRadius: 6 }}>
                      <div style={{ fontSize: 11, color: C.muted }}>Internships</div>
                      <div style={{ fontSize: 18, fontWeight: 700, color: C.indigo }}>{scanStats.total_internships}</div>
                    </div>
                    <div style={{ backgroundColor: "#09090b", padding: 10, borderRadius: 6 }}>
                      <div style={{ fontSize: 11, color: C.muted }}>Eligible</div>
                      <div style={{ fontSize: 18, fontWeight: 700, color: C.green }}>{scanStats.total_eligible}</div>
                    </div>
                    <div style={{ backgroundColor: "#09090b", padding: 10, borderRadius: 6 }}>
                      <div style={{ fontSize: 11, color: C.muted }}>Needs Review</div>
                      <div style={{ fontSize: 18, fontWeight: 700, color: C.amber }}>{scanStats.total_review}</div>
                    </div>
                    <div style={{ backgroundColor: "#09090b", padding: 10, borderRadius: 6 }}>
                      <div style={{ fontSize: 11, color: C.muted }}>Excluded FT</div>
                      <div style={{ fontSize: 18, fontWeight: 700, color: C.red }}>{scanStats.total_excluded}</div>
                    </div>
                  </div>
                )}
              </div>

              {/* Platform Directory */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16, flexWrap: "wrap", gap: 12 }}>
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 600, margin: 0 }}>
                      Job Platforms {platformsLoaded || platforms.length > 0 ? `(${platforms.length})` : ""}
                    </h3>
                    <p style={{ fontSize: 12, color: C.muted, margin: "4px 0 0 0" }}>
                      Select platforms to search via authorized email alerts or assisted manual search.
                    </p>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button
                      onClick={() => void handleBulkTogglePlatforms(true)}
                      disabled={platformsLoading && !platformsLoaded}
                      style={{ padding: "6px 12px", backgroundColor: "#27272a", color: C.text, border: `1px solid ${C.border}`, borderRadius: 6, fontSize: 12, cursor: "pointer" }}
                    >
                      Select All
                    </button>
                    <button
                      onClick={() => void handleBulkTogglePlatforms(false)}
                      disabled={platformsLoading && !platformsLoaded}
                      style={{ padding: "6px 12px", backgroundColor: "#27272a", color: C.muted, border: `1px solid ${C.border}`, borderRadius: 6, fontSize: 12, cursor: "pointer" }}
                    >
                      Deselect All
                    </button>
                  </div>
                </div>

                {platformsError && (
                  <div
                    role="alert"
                    style={{
                      marginBottom: 14,
                      padding: "10px 14px",
                      backgroundColor: "#ef444418",
                      border: `1px solid ${C.red}`,
                      borderRadius: 6,
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 12,
                      fontSize: 13,
                      color: "#fca5a5",
                    }}
                  >
                    <span>Failed to load job platforms: {platformsError}</span>
                    <button
                      onClick={() => void loadPlatforms()}
                      disabled={platformsLoading}
                      style={{
                        padding: "5px 12px",
                        backgroundColor: C.red,
                        color: "#fff",
                        border: "none",
                        borderRadius: 4,
                        fontSize: 12,
                        fontWeight: 600,
                        cursor: platformsLoading ? "not-allowed" : "pointer",
                      }}
                    >
                      {platformsLoading ? "Retrying..." : "Retry"}
                    </button>
                  </div>
                )}

                {platformToggleError && (
                  <div
                    role="alert"
                    style={{
                      marginBottom: 14,
                      padding: "8px 12px",
                      backgroundColor: "#f59e0b18",
                      border: `1px solid ${C.amber}`,
                      borderRadius: 6,
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      fontSize: 12,
                      color: "#fcd34d",
                    }}
                  >
                    <span>{platformToggleError}</span>
                    <button
                      onClick={() => setPlatformToggleError(null)}
                      style={{ background: "none", border: "none", color: "#fcd34d", cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                    >
                      Dismiss
                    </button>
                  </div>
                )}

                {platformsLoading && !platformsLoaded ? (
                  <div style={{ padding: 24, textAlign: "center", color: C.muted, fontSize: 13 }}>
                    Loading job platforms...
                  </div>
                ) : platformsLoaded && !platformsLoading && !platformsError && platforms.length === 0 ? (
                  <div style={{ padding: 24, textAlign: "center", color: C.muted, fontSize: 13 }}>
                    No job platforms configured.
                  </div>
                ) : (
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 14 }}>
                    {platforms.map((p) => (
                      <div
                        key={p.platform_id}
                        style={{
                          backgroundColor: "#09090b",
                          border: `1px solid ${p.enabled ? C.indigo : C.border}`,
                          borderRadius: 6,
                          padding: 14,
                          display: "flex",
                          flexDirection: "column",
                          gap: 10,
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                          <div>
                            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                              <span style={{ fontWeight: 700, fontSize: 15, color: C.text }}>{p.name}</span>
                              <span style={{ fontSize: 10, padding: "2px 6px", borderRadius: 4, backgroundColor: p.priority === "primary" ? "#6366f122" : "#27272a", color: p.priority === "primary" ? C.indigo : C.muted, textTransform: "uppercase", fontWeight: 600 }}>
                                {p.priority}
                              </span>
                            </div>
                            <div style={{ fontSize: 11, color: C.muted, marginTop: 2 }}>{p.website}</div>
                          </div>
                          <input
                            type="checkbox"
                            aria-label={`Select ${p.name}`}
                            checked={p.enabled}
                            disabled={Boolean(togglingPlatformIds[p.platform_id])}
                            onChange={(e) => void handleTogglePlatform(p.platform_id, e.target.checked)}
                            style={{ cursor: togglingPlatformIds[p.platform_id] ? "wait" : "pointer", width: 18, height: 18 }}
                          />
                        </div>

                        <div style={{ fontSize: 11, backgroundColor: "#18181b", padding: 8, borderRadius: 4, display: "flex", flexDirection: "column", gap: 4 }}>
                          <div>
                            <span style={{ color: C.muted }}>Mode: </span>
                            <span style={{ color: p.connection_status === "connected" ? C.green : C.amber, fontWeight: 600 }}>
                              {p.available_mode}
                            </span>
                          </div>
                          <div style={{ color: C.muted }}>
                            Retrieved: <strong style={{ color: C.text }}>{p.genuine_internships_retrieved}</strong> | Relevant: <strong style={{ color: C.green }}>{p.relevant_matches_count}</strong>
                          </div>
                          {p.last_failure_reason && (
                            <div style={{ color: C.amber, fontSize: 10 }}>{p.last_failure_reason}</div>
                          )}
                        </div>

                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "auto" }}>
                          <a
                            href={p.assisted_search_url}
                            target="_blank"
                            rel="noreferrer"
                            style={{
                              padding: "5px 10px",
                              backgroundColor: "#27272a",
                              color: "#38bdf8",
                              borderRadius: 4,
                              fontSize: 11,
                              fontWeight: 600,
                              textDecoration: "none",
                              display: "flex",
                              alignItems: "center",
                              gap: 4,
                            }}
                          >
                            <span>Open Platform Search</span>
                            <ExternalLink size={11} />
                          </a>
                          <span style={{ fontSize: 10, color: C.muted }}>
                            {p.last_successful_search ? `Synced ${new Date(p.last_successful_search).toLocaleDateString()}` : "Not synced yet"}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Add Source Modal */}
              {showAddSourceModal && (
                <div style={{ position: "fixed", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.75)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 20 }}>
                  <div style={{ backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 8, maxWidth: 460, width: "100%", padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>Add New Company ATS Source</h3>
                      <button onClick={() => setShowAddSourceModal(false)} style={{ background: "none", border: "none", color: C.muted, cursor: "pointer", fontSize: 18 }}>✕</button>
                    </div>
                    <p style={{ fontSize: 12, color: C.muted, margin: 0 }}>
                      Add a new company board to the automated scan directory. Supports Greenhouse, Lever, and Ashby.
                    </p>
                    <form onSubmit={handleCreateSource} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>ATS Platform *</label>
                        <select
                          value={newSourceName}
                          onChange={(e) => setNewSourceName(e.target.value)}
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        >
                          <option value="greenhouse">Greenhouse</option>
                          <option value="lever">Lever</option>
                          <option value="ashby">Ashby</option>
                        </select>
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Board Identifier * (e.g. stripe, replit, scaleai)</label>
                        <input
                          type="text"
                          required
                          value={newSourceBoard}
                          onChange={(e) => setNewSourceBoard(e.target.value)}
                          placeholder="e.g. replit"
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        />
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Company Display Name (Optional)</label>
                        <input
                          type="text"
                          value={newSourceCompany}
                          onChange={(e) => setNewSourceCompany(e.target.value)}
                          placeholder="e.g. Replit"
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        />
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Careers Page URL (Optional)</label>
                        <input
                          type="url"
                          value={newSourceCareers}
                          onChange={(e) => setNewSourceCareers(e.target.value)}
                          placeholder="https://company.com/careers"
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        />
                      </div>
                      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 12 }}>
                        <button
                          type="button"
                          onClick={() => setShowAddSourceModal(false)}
                          style={{ padding: "6px 14px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 6, cursor: "pointer", fontSize: 12 }}
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          style={{ padding: "6px 14px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                        >
                          Add & Monitor
                        </button>
                      </div>
                    </form>
                  </div>
                </div>
              )}

              {/* Manual Job Import */}
              <div>
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Manual Job Import & Scoring</h3>
                  <form onSubmit={handleManualImport} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    <div style={{ display: "flex", gap: 10 }}>
                      <input
                        type="text"
                        placeholder="Company Name"
                        value={manualComp}
                        onChange={(e) => setManualComp(e.target.value)}
                        style={{ flex: 1, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                        required
                      />
                      <input
                        type="text"
                        placeholder="Internship Title"
                        value={manualTitle}
                        onChange={(e) => setManualTitle(e.target.value)}
                        style={{ flex: 1, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                        required
                      />
                    </div>
                    <div style={{ display: "flex", gap: 10 }}>
                      <input
                        type="text"
                        placeholder="Location (e.g. Mumbai, Remote India)"
                        value={manualLoc}
                        onChange={(e) => setManualLoc(e.target.value)}
                        style={{ flex: 1, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      />
                      <input
                        type="number"
                        placeholder="Monthly Stipend (INR, leave blank if unknown)"
                        value={manualStipend}
                        onChange={(e) => setManualStipend(e.target.value)}
                        style={{ flex: 1, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      />
                    </div>
                    <textarea
                      placeholder="Paste Job Description / Requirements..."
                      value={manualDesc}
                      onChange={(e) => setManualDesc(e.target.value)}
                      rows={3}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      required
                    />
                    <button
                      type="submit"
                      style={{ padding: 10, backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                    >
                      Import & Score Job
                    </button>
                    {manualMsg && <div style={{ fontSize: 12, color: C.green }}>{manualMsg}</div>}
                  </form>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: JOB INBOX */}
          {tab === "inbox" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              {/* Search & Refresh Controls */}
              <div style={{ display: "flex", gap: 12, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flex: 1, minWidth: 280, flexWrap: "wrap" }}>
                  <input
                    type="text"
                    placeholder="Search by job title, company, or skills..."
                    value={inboxSearch}
                    onChange={(e) => setInboxSearch(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        loadInbox(1, inboxFilter, inboxSearch, inboxSourceFilter, inboxSortBy);
                      }
                    }}
                    style={{
                      flex: 1,
                      minWidth: 200,
                      padding: "8px 12px",
                      borderRadius: 6,
                      backgroundColor: C.surface,
                      border: `1px solid ${C.border}`,
                      color: "#fff",
                      fontSize: 13,
                    }}
                  />
                  {/* Source / Company Filter */}
                  <select
                    value={inboxSourceFilter}
                    onChange={(e) => {
                      setInboxSourceFilter(e.target.value);
                      loadInbox(1, inboxFilter, inboxSearch, e.target.value, inboxSortBy);
                    }}
                    style={{
                      padding: "8px 12px",
                      borderRadius: 6,
                      backgroundColor: C.surface,
                      border: `1px solid ${C.border}`,
                      color: "#fff",
                      fontSize: 13,
                    }}
                  >
                    <option value="">All Companies ({sources.length})</option>
                    {Array.from(new Set(sources.map((s) => s.company_name).filter((c): c is string => Boolean(c)))).sort().map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>

                  {/* Sort Filter */}
                  <select
                    value={inboxSortBy}
                    onChange={(e) => {
                      setInboxSortBy(e.target.value);
                      loadInbox(1, inboxFilter, inboxSearch, inboxSourceFilter, e.target.value);
                    }}
                    style={{
                      padding: "8px 12px",
                      borderRadius: 6,
                      backgroundColor: C.surface,
                      border: `1px solid ${C.border}`,
                      color: "#fff",
                      fontSize: 13,
                    }}
                  >
                    <option value="fit_score">Highest Fit Score</option>
                    <option value="posted_at">Most Recent Posting</option>
                    <option value="updated_at">Recently Scored</option>
                  </select>

                  <button
                    onClick={() => loadInbox(1, inboxFilter, inboxSearch, inboxSourceFilter, inboxSortBy)}
                    style={{
                      padding: "8px 14px",
                      borderRadius: 6,
                      backgroundColor: C.indigo,
                      color: "#fff",
                      border: "none",
                      fontSize: 13,
                      fontWeight: 600,
                      cursor: "pointer",
                    }}
                  >
                    Apply
                  </button>
                  {(inboxSearch || inboxSourceFilter) && (
                    <button
                      onClick={() => {
                        setInboxSearch("");
                        setInboxSourceFilter("");
                        loadInbox(1, inboxFilter, "", "", inboxSortBy);
                      }}
                      style={{
                        padding: "8px 10px",
                        borderRadius: 6,
                        backgroundColor: "#27272a",
                        color: C.muted,
                        border: "none",
                        fontSize: 13,
                        cursor: "pointer",
                      }}
                    >
                      Clear
                    </button>
                  )}
                </div>
                <div style={{ fontSize: 13, color: C.muted }}>
                  Total results: <strong style={{ color: "#fff" }}>{inboxTotal}</strong>
                </div>
              </div>

              {/* Bulk Selection Bar */}
              {selectedMatchIds.length > 0 && (
                <div style={{
                  padding: "10px 16px",
                  borderRadius: 6,
                  backgroundColor: "#312e81",
                  border: "1px solid #4338ca",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: 12,
                }}>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>
                    Selected {selectedMatchIds.length} vacancies
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button
                      onClick={() => handleBulkDecision("approved")}
                      style={{
                        padding: "6px 12px",
                        borderRadius: 4,
                        backgroundColor: C.green,
                        color: "#fff",
                        border: "none",
                        fontSize: 12,
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      Approve Selected ({selectedMatchIds.length})
                    </button>
                    <button
                      onClick={() => handleBulkDecision("rejected")}
                      style={{
                        padding: "6px 12px",
                        borderRadius: 4,
                        backgroundColor: C.red,
                        color: "#fff",
                        border: "none",
                        fontSize: 12,
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      Reject Selected ({selectedMatchIds.length})
                    </button>
                    <button
                      onClick={() => setSelectedMatchIds([])}
                      style={{
                        padding: "6px 10px",
                        borderRadius: 4,
                        backgroundColor: "#1e1b4b",
                        color: C.muted,
                        border: "none",
                        fontSize: 12,
                        cursor: "pointer",
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              {/* Diagnostics Banner when Recommended is empty */}
              {inboxFilter === "recommended" && matches.length === 0 && diagnostics && (
                <div style={{
                  backgroundColor: "#1e1b4b",
                  border: "1px solid #4338ca",
                  borderRadius: 8,
                  padding: 16,
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700, color: "#a5b4fc" }}>
                    <Info size={18} />
                    <span>Internship Recommendation Diagnostics ({diagnostics.total_internships} internships discovered)</span>
                  </div>
                  <p style={{ margin: 0, fontSize: 13, color: "#c7d2fe" }}>
                    {diagnostics.overlapping_note || diagnostics.note}
                  </p>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 8, marginTop: 4 }}>
                    {diagnostics.breakdown?.map((b, idx) => (
                      <div key={idx} style={{ backgroundColor: "#09090b88", padding: 8, borderRadius: 4, fontSize: 12 }}>
                        <span style={{ color: C.muted }}>{b.reason}:</span> <strong>{b.count}</strong>
                      </div>
                    ))}
                  </div>
                  <div style={{ display: "flex", gap: 10, marginTop: 6 }}>
                    <button
                      onClick={() => {
                        setInboxFilter("review");
                        loadInbox(1, "review");
                      }}
                      style={{
                        padding: "6px 12px",
                        borderRadius: 4,
                        backgroundColor: C.amber,
                        color: "#000",
                        fontWeight: 600,
                        border: "none",
                        fontSize: 12,
                        cursor: "pointer",
                      }}
                    >
                      View {inboxCounts.review} Under Review Roles
                    </button>
                    <button
                      onClick={() => {
                        setInboxFilter("all_vacancies");
                        loadInbox(1, "all_vacancies");
                      }}
                      style={{
                        padding: "6px 12px",
                        borderRadius: 4,
                        backgroundColor: "#312e81",
                        color: "#fff",
                        fontWeight: 600,
                        border: "none",
                        fontSize: 12,
                        cursor: "pointer",
                      }}
                    >
                      View All Vacancies ({inboxCounts.total})
                    </button>
                  </div>
                </div>
              )}

              {/* Filter Tabs */}
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", borderBottom: `1px solid ${C.border}`, paddingBottom: 12 }}>
                {[
                  { id: "all_vacancies", label: "All Vacancies", count: inboxCounts.total },
                  { id: "recommended", label: "Recommended Matches", count: inboxCounts.eligible },
                  { id: "review", label: "Needs Review", count: inboxCounts.review },
                  { id: "approved", label: "Approved for Prep", count: inboxCounts.approved },
                  { id: "rejected", label: "Rejected", count: inboxCounts.rejected },
                  { id: "excluded", label: "Excluded Roles", count: inboxCounts.excluded },
                ].map((f) => (
                  <button
                    key={f.id}
                    onClick={() => {
                      setInboxFilter(f.id);
                      loadInbox(1, f.id, inboxSearch, inboxSourceFilter, inboxSortBy);
                    }}
                    style={{
                      padding: "8px 14px",
                      borderRadius: 6,
                      backgroundColor: inboxFilter === f.id ? C.indigo : "#27272a",
                      color: inboxFilter === f.id ? "#fff" : C.muted,
                      border: "none",
                      fontSize: 13,
                      fontWeight: 600,
                      cursor: "pointer",
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                    }}
                  >
                    <span>{f.label}</span>
                    <span style={{ fontSize: 11, padding: "2px 6px", borderRadius: 10, backgroundColor: "#09090b" }}>{f.count}</span>
                  </button>
                ))}
              </div>

              {/* Loading indicator */}
              {inboxLoading && (
                <div style={{ textAlign: "center", padding: 20, color: C.muted }}>
                  Loading vacancies...
                </div>
              )}

              {/* Modal: Job Details on demand */}
              {selectedJobDetails && (
                <div style={{
                  position: "fixed",
                  top: 0,
                  left: 0,
                  right: 0,
                  bottom: 0,
                  backgroundColor: "rgba(0,0,0,0.75)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  zIndex: 9999,
                  padding: 24,
                }}>
                  <div style={{
                    backgroundColor: C.surface,
                    border: `1px solid ${C.border}`,
                    borderRadius: 10,
                    maxWidth: 720,
                    width: "100%",
                    maxHeight: "85vh",
                    display: "flex",
                    flexDirection: "column",
                    boxShadow: "0 20px 40px rgba(0,0,0,0.5)",
                  }}>
                    <div style={{ padding: 18, borderBottom: `1px solid ${C.border}`, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <h3 style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>{selectedJobDetails.title}</h3>
                        <div style={{ fontSize: 13, color: C.muted, marginTop: 4 }}>
                          {selectedJobDetails.company_name} &bull; {selectedJobDetails.location_text || "Location unspecified"}
                        </div>
                      </div>
                      <button
                        onClick={() => setSelectedJobDetails(null)}
                        style={{ background: "none", border: "none", color: C.muted, cursor: "pointer", fontSize: 18, fontWeight: 700 }}
                      >
                        ✕
                      </button>
                    </div>
                    <div style={{ padding: 20, overflowY: "auto", flex: 1, fontSize: 14, lineHeight: 1.6, color: "#d1d5db", whiteSpace: "pre-wrap" }}>
                      {selectedJobDetails.description_text || "No description text provided."}
                    </div>
                    <div style={{ padding: 14, borderTop: `1px solid ${C.border}`, display: "flex", justifyContent: "flex-end" }}>
                      <button
                        onClick={() => setSelectedJobDetails(null)}
                        style={{ padding: "8px 16px", backgroundColor: "#27272a", color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                      >
                        Close
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {/* Vacancies List */}
              {!inboxLoading && matches.length === 0 ? (
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 32, textAlign: "center" }}>
                  <Inbox size={40} color={C.muted} style={{ margin: "0 auto 12px auto" }} />
                  <h3 style={{ fontSize: 16, fontWeight: 600, margin: "0 0 6px 0" }}>No internships found under this filter</h3>
                  <p style={{ color: C.muted, fontSize: 13, marginBottom: 16 }}>
                    Try switching filters or scanning more companies using Live Discovery.
                  </p>
                  <button
                    onClick={() => setTab("discovery")}
                    style={{ padding: "8px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                  >
                    Find Internships
                  </button>
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  {matches.map((m) => (
                    <div
                      key={m.id}
                      style={{
                        backgroundColor: C.surface,
                        border: `1px solid ${C.border}`,
                        borderRadius: 8,
                        padding: 18,
                        display: "flex",
                        flexDirection: "column",
                        gap: 12,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
                        <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
                          <input
                            type="checkbox"
                            checked={selectedMatchIds.includes(m.id)}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedMatchIds((prev) => [...prev, m.id]);
                              } else {
                                setSelectedMatchIds((prev) => prev.filter((id) => id !== m.id));
                              }
                            }}
                            style={{ marginTop: 4, width: 16, height: 16, cursor: "pointer" }}
                          />
                          <div>
                            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                              <span style={{ fontWeight: 700, fontSize: 16 }}>{m.job_title}</span>
                            <span
                              style={{
                                fontSize: 11,
                                padding: "2px 8px",
                                borderRadius: 4,
                                backgroundColor:
                                  m.eligibility_status === "eligible"
                                    ? "#22c55e22"
                                    : m.eligibility_status === "review"
                                    ? "#f59e0b22"
                                    : "#ef444422",
                                color:
                                  m.eligibility_status === "eligible"
                                    ? C.green
                                    : m.eligibility_status === "review"
                                    ? C.amber
                                    : C.red,
                                fontWeight: 600,
                              }}
                            >
                              {m.eligibility_status.toUpperCase()}
                            </span>
                            {m.candidate_decision && (
                              <span style={{ fontSize: 11, padding: "2px 8px", borderRadius: 4, backgroundColor: "#6366f122", color: C.indigo, fontWeight: 600 }}>
                                DECISION: {m.candidate_decision.toUpperCase()}
                              </span>
                            )}
                          </div>
                          <div style={{ fontSize: 13, color: C.muted, display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap", marginTop: 4 }}>
                            <span>Company: <strong>{m.company_name}</strong></span>
                            <span>Location: {m.location_text || "unknown"}</span>
                            <span>Stipend: {m.stipend_min ? `₹${m.stipend_min}/mo` : "Unknown / Unspecified"}</span>
                            {m.source_provider && (
                              <span style={{ fontSize: 11, padding: "2px 6px", borderRadius: 4, backgroundColor: "#18181b", color: C.muted }}>
                                Source: {m.source_provider} {m.source_board ? `(${m.source_board})` : ""}
                              </span>
                            )}
                          </div>
                        </div>
                        </div>

                        {/* Match Score & Action Buttons */}
                        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                          <div style={{ textAlign: "right" }}>
                            <div style={{ fontSize: 11, color: C.muted }}>Fit Score</div>
                            <div style={{ fontSize: 20, fontWeight: 800, color: m.fit_score >= 50 ? C.green : C.amber }}>
                              {m.fit_score.toFixed(1)}%
                            </div>
                          </div>
                          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end", maxWidth: 440 }}>
                            {/* View Original Posting */}
                            {m.original_posting_url ? (
                              <a
                                href={m.original_posting_url}
                                target="_blank"
                                rel="noreferrer"
                                style={{
                                  padding: "6px 10px",
                                  backgroundColor: "#18181b",
                                  color: C.indigo,
                                  border: `1px solid ${C.border}`,
                                  borderRadius: 6,
                                  display: "inline-flex",
                                  alignItems: "center",
                                  gap: 4,
                                  textDecoration: "none",
                                  fontSize: 12,
                                  fontWeight: 600,
                                }}
                              >
                                <span>View Original Posting</span>
                                <ExternalLink size={12} />
                              </a>
                            ) : (
                              <span style={{ fontSize: 11, color: C.muted, alignSelf: "center" }}>Original posting URL unavailable</span>
                            )}

                            {/* Apply Now */}
                            {m.apply_url ? (
                              <a
                                href={m.apply_url}
                                target="_blank"
                                rel="noreferrer"
                                style={{
                                  padding: "6px 12px",
                                  backgroundColor: C.indigo,
                                  color: "#fff",
                                  borderRadius: 6,
                                  display: "inline-flex",
                                  alignItems: "center",
                                  gap: 4,
                                  textDecoration: "none",
                                  fontSize: 12,
                                  fontWeight: 600,
                                }}
                              >
                                <span>Apply Now</span>
                                <ExternalLink size={12} />
                              </a>
                            ) : (
                              <span
                                style={{
                                  padding: "6px 12px",
                                  backgroundColor: "#f59e0b20",
                                  color: "#f59e0b",
                                  borderRadius: 6,
                                  fontSize: 12,
                                  fontWeight: 600,
                                }}
                              >
                                Review required
                              </span>
                            )}

                            {/* Full Job Details */}
                            <button
                              onClick={async () => {
                                setDetailsLoading(true);
                                try {
                                  const details = await fetchJobDetails(m.job_id);
                                  setSelectedJobDetails(details);
                                } catch (e) {
                                  alert("Failed to load details: " + (e instanceof Error ? e.message : String(e)));
                                } finally {
                                  setDetailsLoading(false);
                                }
                              }}
                              style={{
                                padding: "6px 10px",
                                backgroundColor: "#27272a",
                                color: "#fff",
                                border: "none",
                                borderRadius: 6,
                                cursor: "pointer",
                                fontSize: 12,
                                fontWeight: 600,
                              }}
                            >
                              Full Details
                            </button>

                            {/* Prepare Outreach */}
                            <button
                              onClick={() => {
                                setSelectedCompId(null);
                                setTab("outreach");
                                setOutreachSelectedJob({
                                  jobId: m.job_id,
                                  title: m.job_title,
                                  company: m.company_name,
                                  location: m.location_text || "",
                                  applyUrl: m.apply_url || "",
                                });
                              }}
                              style={{
                                padding: "6px 10px",
                                backgroundColor: "#1e1b4b",
                                color: "#a5b4fc",
                                border: "1px solid #4338ca",
                                borderRadius: 6,
                                cursor: "pointer",
                                fontSize: 12,
                                fontWeight: 600,
                              }}
                            >
                              Prepare Outreach
                            </button>

                            {/* Decision Buttons */}
                            <button
                              onClick={() => handleDecision(m.id, "approved")}
                              style={{
                                padding: "6px 10px",
                                backgroundColor: m.candidate_decision === "approved" ? C.green : "#27272a",
                                color: m.candidate_decision === "approved" ? "#000" : "#fff",
                                border: "none",
                                borderRadius: 6,
                                cursor: "pointer",
                                fontSize: 12,
                                fontWeight: 700,
                              }}
                            >
                              Approve for Prep
                            </button>
                            <button
                              onClick={() => handleDecision(m.id, "rejected")}
                              style={{
                                padding: "6px 10px",
                                backgroundColor: m.candidate_decision === "rejected" ? C.red : "#27272a",
                                color: "#fff",
                                border: "none",
                                borderRadius: 6,
                                cursor: "pointer",
                                fontSize: 12,
                                fontWeight: 600,
                              }}
                            >
                              Reject
                            </button>
                          </div>
                        </div>
                      </div>


                      {/* Explanation Snippets */}
                      <div style={{ fontSize: 12, color: C.muted, display: "flex", flexDirection: "column", gap: 4, borderTop: `1px solid ${C.border}`, paddingTop: 10 }}>
                        <div>
                          <strong>Matching Skills:</strong>{" "}
                          {m.explanation.matched_skills.length > 0 ? (
                            <span style={{ color: C.green }}>{m.explanation.matched_skills.join(", ")}</span>
                          ) : (
                            <span>None extracted from profile</span>
                          )}
                        </div>
                        {m.explanation.gaps.length > 0 && (
                          <div>
                            <strong>Skill Gaps:</strong> <span style={{ color: C.amber }}>{m.explanation.gaps.join(", ")}</span>
                          </div>
                        )}
                        {m.explanation.exclusion_reasons.length > 0 && (
                          <div>
                            <strong>Exclusion Reasons:</strong> <span style={{ color: C.red }}>{m.explanation.exclusion_reasons.join("; ")}</span>
                          </div>
                        )}
                        {m.explanation.unknowns.length > 0 && (
                          <div>
                            <strong>Manual Review Flags:</strong> <span style={{ color: C.muted }}>{m.explanation.unknowns.join("; ")}</span>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}

                  {/* Pagination Controls */}
                  {inboxTotalPages > 1 && (
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "16px 0", borderTop: `1px solid ${C.border}`, marginTop: 8 }}>
                      <button
                        onClick={() => loadInbox(inboxPage - 1, inboxFilter, inboxSearch)}
                        disabled={inboxPage <= 1}
                        style={{
                          padding: "8px 16px",
                          borderRadius: 6,
                          backgroundColor: inboxPage <= 1 ? "#27272a55" : "#27272a",
                          color: inboxPage <= 1 ? C.muted : "#fff",
                          border: "none",
                          fontSize: 13,
                          fontWeight: 600,
                          cursor: inboxPage <= 1 ? "not-allowed" : "pointer",
                        }}
                      >
                        &larr; Previous Page
                      </button>

                      <div style={{ fontSize: 13, color: C.muted }}>
                        Page <strong style={{ color: "#fff" }}>{inboxPage}</strong> of <strong style={{ color: "#fff" }}>{inboxTotalPages}</strong>
                      </div>

                      <button
                        onClick={() => loadInbox(inboxPage + 1, inboxFilter, inboxSearch)}
                        disabled={inboxPage >= inboxTotalPages}
                        style={{
                          padding: "8px 16px",
                          borderRadius: 6,
                          backgroundColor: inboxPage >= inboxTotalPages ? "#27272a55" : "#27272a",
                          color: inboxPage >= inboxTotalPages ? C.muted : "#fff",
                          border: "none",
                          fontSize: 13,
                          fontWeight: 600,
                          cursor: inboxPage >= inboxTotalPages ? "not-allowed" : "pointer",
                        }}
                      >
                        Next Page &rarr;
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 4: APPLICATION QUEUE */}
          {tab === "queue" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Application Preparation Queue</h2>
                <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                  Approved internships ready for AI application package drafting, cover letter preparation, and review.
                </p>
                {queueActionMsg && <div style={{ marginTop: 10, fontSize: 13, color: C.green }}>{queueActionMsg}</div>}
              </div>

              {queueLoading ? (
                <div style={{ textAlign: "center", padding: 24, color: C.muted }}>
                  Loading application queue...
                </div>
              ) : queueMatches.length === 0 ? (
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 32, textAlign: "center" }}>
                  <Briefcase size={40} color={C.muted} style={{ margin: "0 auto 12px auto" }} />
                  <h3 style={{ fontSize: 16, fontWeight: 600, margin: "0 0 6px 0" }}>Application Queue is empty</h3>
                  <p style={{ color: C.muted, fontSize: 13, marginBottom: 16 }}>
                    Approve internships from Job Inbox to automatically send them here for AI package preparation.
                  </p>
                  <button
                    onClick={() => {
                      setTab("inbox");
                      loadInbox(1, "all_vacancies");
                    }}
                    style={{ padding: "8px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
                  >
                    Go to Job Inbox
                  </button>
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                  {queueMatches.map((m) => {
                    const existingPkg = packages.find((p) => p.job_id === m.job_id);
                    return (
                      <div key={m.id} style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 10 }}>
                          <div>
                            <div style={{ fontSize: 16, fontWeight: 700 }}>{m.job_title}</div>
                            <div style={{ fontSize: 13, color: C.muted }}>Company: {m.company_name} | Location: {m.location_text}</div>
                          </div>
                          <div style={{ display: "flex", gap: 8 }}>
                            <button
                              onClick={() => handleGeneratePackage(m.job_id)}
                              disabled={generatingPkgId === m.job_id}
                              style={{
                                padding: "8px 14px",
                                backgroundColor: C.indigo,
                                color: "#fff",
                                border: "none",
                                borderRadius: 6,
                                cursor: "pointer",
                                fontSize: 13,
                                fontWeight: 600,
                              }}
                            >
                              {generatingPkgId === m.job_id ? "Generating..." : existingPkg ? "Regenerate Package" : "Generate Application Package"}
                            </button>
                            {m.apply_url && (
                              <a
                                href={m.apply_url}
                                target="_blank"
                                rel="noreferrer"
                                style={{ padding: "8px 12px", backgroundColor: "#27272a", color: C.indigo, borderRadius: 6, display: "flex", alignItems: "center", gap: 4, textDecoration: "none", fontSize: 13 }}
                              >
                                <span>Official Apply Link</span>
                                <ExternalLink size={12} />
                              </a>
                            )}
                          </div>
                        </div>

                        {/* Existing Package Details */}
                        {existingPkg && (
                          <div style={{ backgroundColor: "#09090b", border: `1px solid ${C.border}`, borderRadius: 6, padding: 14, display: "flex", flexDirection: "column", gap: 14 }}>
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12 }}>
                              <span style={{ color: C.muted }}>
                                Model Used: <strong>{existingPkg.draft.model_id || "deterministic_template_v2"}</strong> | Revision: #{existingPkg.package_revision}
                              </span>
                              <span style={{ color: existingPkg.status === "ready_for_manual" ? C.green : C.amber, fontWeight: 600 }}>
                                STATUS: {existingPkg.status.toUpperCase()}
                              </span>
                            </div>

                            {/* Section 1: Job Analysis & Suitability */}
                            {(existingPkg.draft.job_analysis || existingPkg.draft.candidate_suitability) && (
                              <div style={{ backgroundColor: "#18181b", padding: 12, borderRadius: 6, fontSize: 13, display: "flex", flexDirection: "column", gap: 6 }}>
                                <div style={{ fontWeight: 600, color: C.indigo }}>Job Analysis & Candidate Suitability</div>
                                {existingPkg.draft.job_analysis && <div style={{ color: C.muted }}>{existingPkg.draft.job_analysis}</div>}
                                {existingPkg.draft.candidate_suitability && <div>{existingPkg.draft.candidate_suitability}</div>}
                              </div>
                            )}

                            {/* Section 2: Skills Breakdown */}
                            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 10, fontSize: 12 }}>
                              {existingPkg.draft.required_skills && existingPkg.draft.required_skills.length > 0 && (
                                <div style={{ backgroundColor: "#18181b", padding: 10, borderRadius: 6 }}>
                                  <div style={{ fontWeight: 600, color: C.green, marginBottom: 4 }}>Required Skills</div>
                                  <div>{existingPkg.draft.required_skills.join(", ")}</div>
                                </div>
                              )}
                              {existingPkg.draft.preferred_skills && existingPkg.draft.preferred_skills.length > 0 && (
                                <div style={{ backgroundColor: "#18181b", padding: 10, borderRadius: 6 }}>
                                  <div style={{ fontWeight: 600, color: C.indigo, marginBottom: 4 }}>Preferred Skills</div>
                                  <div>{existingPkg.draft.preferred_skills.join(", ")}</div>
                                </div>
                              )}
                              {existingPkg.draft.relevant_projects && existingPkg.draft.relevant_projects.length > 0 && (
                                <div style={{ backgroundColor: "#18181b", padding: 10, borderRadius: 6 }}>
                                  <div style={{ fontWeight: 600, color: "#a855f7", marginBottom: 4 }}>Relevant Projects</div>
                                  <div>{existingPkg.draft.relevant_projects.join("; ")}</div>
                                </div>
                              )}
                            </div>

                            {/* Section 3: Editable Cover Letter Draft */}
                            {editingLetter && editingLetter.id === existingPkg.id ? (
                              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                                <div style={{ fontWeight: 600, fontSize: 13 }}>Edit Cover Letter:</div>
                                <textarea
                                  value={editingLetter.text}
                                  onChange={(e) => setEditingLetter({ id: existingPkg.id, text: e.target.value })}
                                  rows={8}
                                  style={{ width: "100%", padding: 10, backgroundColor: "#18181b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                                />
                                <div style={{ display: "flex", gap: 8 }}>
                                  <button
                                    onClick={() => handleSavePackageDraft(existingPkg.id, editingLetter.text)}
                                    style={{ padding: "6px 12px", backgroundColor: C.green, color: "#fff", border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                                  >
                                    Save Edits & Revalidate
                                  </button>
                                  <button
                                    onClick={() => setEditingLetter(null)}
                                    style={{ padding: "6px 12px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                                  >
                                    Cancel
                                  </button>
                                </div>
                              </div>
                            ) : (
                              <div>
                                <div style={{ fontSize: 13, fontWeight: 600, color: C.text, marginBottom: 4 }}>Tailored Cover Letter:</div>
                                <div style={{ whiteSpace: "pre-wrap", fontSize: 13, backgroundColor: "#18181b", padding: 12, borderRadius: 6, maxHeight: 180, overflowY: "auto", border: `1px solid ${C.border}` }}>
                                  {existingPkg.draft.cover_letter}
                                </div>
                                <div style={{ marginTop: 8, display: "flex", gap: 8, flexWrap: "wrap" }}>
                                  <button
                                    onClick={() => setEditingLetter({ id: existingPkg.id, text: existingPkg.draft.cover_letter })}
                                    style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                                  >
                                    Edit Cover Letter
                                  </button>
                                  <button
                                    onClick={() => {
                                      navigator.clipboard.writeText(existingPkg.draft.cover_letter);
                                      alert("Cover letter copied to clipboard!");
                                    }}
                                    style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                                  >
                                    Copy Letter
                                  </button>
                                  <button
                                    onClick={() => handleApprovePackage(existingPkg)}
                                    style={{ padding: "4px 10px", backgroundColor: C.green, color: "#fff", border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                                  >
                                    Approve Package
                                  </button>
                                  <button
                                    onClick={() => handleExecuteApplication(existingPkg, false)}
                                    style={{ padding: "4px 10px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                                  >
                                    Manual Apply Handoff
                                  </button>
                                  <button
                                    onClick={() => handleExecuteApplication(existingPkg, true)}
                                    style={{ padding: "4px 10px", backgroundColor: "#16a34a", color: "#fff", border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                                  >
                                    Confirm I Have Applied
                                  </button>
                                </div>
                              </div>
                            )}

                            {/* Section 4: Application Answers & Resume Suggestions */}
                            {((existingPkg.draft.application_answers && Object.keys(existingPkg.draft.application_answers).length > 0) || (existingPkg.draft.resume_suggestions && existingPkg.draft.resume_suggestions.length > 0)) && (
                              <div style={{ backgroundColor: "#18181b", padding: 12, borderRadius: 6, fontSize: 12, display: "flex", flexDirection: "column", gap: 8 }}>
                                {existingPkg.draft.application_answers && Object.keys(existingPkg.draft.application_answers).length > 0 && (
                                  <div>
                                    <div style={{ fontWeight: 600, color: C.amber, marginBottom: 4 }}>Prepared Application Answers:</div>
                                    {Object.entries(existingPkg.draft.application_answers).map(([q, a]) => (
                                      <div key={q} style={{ marginBottom: 4 }}>
                                        <strong>{q}:</strong> {a}
                                      </div>
                                    ))}
                                  </div>
                                )}
                                {existingPkg.draft.resume_suggestions && existingPkg.draft.resume_suggestions.length > 0 && (
                                  <div>
                                    <div style={{ fontWeight: 600, color: C.indigo, marginBottom: 4 }}>Resume Tailoring Suggestions:</div>
                                    <ul style={{ margin: 0, paddingLeft: 18 }}>
                                      {existingPkg.draft.resume_suggestions.map((s, idx) => (
                                        <li key={idx}>{s}</li>
                                      ))}
                                    </ul>
                                  </div>
                                )}
                              </div>
                            )}

                            {/* Section 5: Interview Preparation */}
                            {existingPkg.draft.interview_preparation && existingPkg.draft.interview_preparation.length > 0 && (
                              <div style={{ backgroundColor: "#18181b", padding: 12, borderRadius: 6, fontSize: 12 }}>
                                <div style={{ fontWeight: 600, color: C.green, marginBottom: 4 }}>Interview Preparation Highlights:</div>
                                <ul style={{ margin: 0, paddingLeft: 18 }}>
                                  {existingPkg.draft.interview_preparation.map((item, idx) => (
                                    <li key={idx}>{item}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* TAB 5: COMPANIES */}
          {tab === "companies" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20, display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
                <div>
                  <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Discovered & Verified Companies ({companies.length})</h2>
                  <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                    Automatically tracked companies from genuine discovery scans.
                  </p>
                </div>
                {/* Manual Company Add */}
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (!newCompName) return;
                    await createCompany({
                      name: newCompName,
                      official_domain: newCompDomain || undefined,
                      verification_status: "verified",
                      evidence_summary: "Manually registered verified company",
                    });
                    setNewCompName("");
                    setNewCompDomain("");
                    await loadAll();
                  }}
                  style={{ display: "flex", gap: 8 }}
                >
                  <input
                    type="text"
                    placeholder="Company Name"
                    value={newCompName}
                    onChange={(e) => setNewCompName(e.target.value)}
                    style={{ padding: "6px 10px", backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                    required
                  />
                  <input
                    type="text"
                    placeholder="Domain (e.g. vercel.com)"
                    value={newCompDomain}
                    onChange={(e) => setNewCompDomain(e.target.value)}
                    style={{ padding: "6px 10px", backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                  />
                  <button type="submit" style={{ padding: "6px 12px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontSize: 13, fontWeight: 600 }}>
                    Add
                  </button>
                </form>
              </div>

              {companies.length === 0 ? (
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 32, textAlign: "center" }}>
                  <Building2 size={40} color={C.muted} style={{ margin: "0 auto 12px auto" }} />
                  <h3 style={{ fontSize: 16, fontWeight: 600, margin: "0 0 6px 0" }}>No companies recorded yet</h3>
                  <p style={{ color: C.muted, fontSize: 13 }}>Run Live Discovery to automatically populate verified employers.</p>
                </div>
              ) : (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))", gap: 14 }}>
                  {companies.map((c) => (
                    <div key={c.id} style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 16, display: "flex", flexDirection: "column", gap: 10 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                        <div>
                          <div style={{ fontWeight: 700, fontSize: 15 }}>{c.name}</div>
                          <div style={{ fontSize: 12, color: C.muted }}>Domain: {c.official_domain || "unknown"}</div>
                        </div>
                        <span style={{ fontSize: 11, padding: "2px 6px", borderRadius: 4, backgroundColor: c.verification_status === "verified" ? "#22c55e22" : "#eab30822", color: c.verification_status === "verified" ? C.green : "#eab308", fontWeight: 600 }}>
                          {c.verification_status.toUpperCase()}
                        </span>
                      </div>
                      
                      {c.description && (
                        <div style={{ fontSize: 12, color: "#d4d4d8", lineHeight: 1.4 }}>
                          {c.description}
                        </div>
                      )}

                      <div style={{ fontSize: 11, color: C.muted, backgroundColor: "#09090b", padding: 8, borderRadius: 4, display: "flex", flexDirection: "column", gap: 4 }}>
                        <div><strong>Evidence:</strong> {c.evidence_summary || "Automated discovery verified record."}</div>
                        {c.last_researched_at && (
                          <div style={{ fontSize: 10, color: "#71717a" }}>
                            Researched on: {new Date(c.last_researched_at).toLocaleString()}
                          </div>
                        )}
                      </div>

                      {(() => {
                        const techList = Array.isArray(c.technologies)
                          ? c.technologies
                          : typeof c.technologies === "string"
                            ? (c.technologies as string).split(",").map((s) => s.trim()).filter(Boolean)
                            : [];
                        return techList.length > 0 ? (
                          <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                            {techList.slice(0, 6).map((tech, idx) => (
                              <span key={idx} style={{ fontSize: 10, padding: "2px 6px", borderRadius: 4, backgroundColor: "#27272a", color: "#a1a1aa" }}>
                                {tech}
                              </span>
                            ))}
                          </div>
                        ) : null;
                      })()}

                      {(() => {
                        const oppList = Array.isArray(c.internship_opportunities)
                          ? c.internship_opportunities
                          : typeof c.internship_opportunities === "string"
                            ? (c.internship_opportunities as string).split(",").map((s) => s.trim()).filter(Boolean)
                            : [];
                        return oppList.length > 0 ? (
                          <div style={{ fontSize: 11, color: "#38bdf8", backgroundColor: "#0284c715", padding: "4px 8px", borderRadius: 4 }}>
                            <strong>Active Internships:</strong> {oppList.slice(0, 2).join(", ")}
                          </div>
                        ) : null;
                      })()}

                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "auto", paddingTop: 8 }}>
                        {c.careers_url ? (
                          <a href={c.careers_url} target="_blank" rel="noreferrer" style={{ color: C.indigo, fontSize: 12, display: "flex", alignItems: "center", gap: 4, textDecoration: "none" }}>
                            <span>Careers Page</span>
                            <ExternalLink size={11} />
                          </a>
                        ) : <div />}
                        <button
                          onClick={() => handleResearchCompany(c.id)}
                          disabled={researchingCompId === c.id}
                          style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                        >
                          {researchingCompId === c.id ? "Researching..." : "Research Company"}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 6: OUTREACH */}
          {tab === "outreach" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Personalized Outreach & Message Generation</h2>
                <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                  Generate customized LinkedIn or email messages to verified recruiting contacts and founders.
                </p>
                {outreachGenMsg && <div style={{ marginTop: 10, fontSize: 13, color: C.green }}>{outreachGenMsg}</div>}
              </div>

              {/* Outreach Form */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
                {outreachSelectedJob && (
                  <div style={{ padding: "10px 14px", backgroundColor: "#0284c715", border: "1px solid #0284c740", borderRadius: 6, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <span style={{ fontSize: 11, color: "#38bdf8", fontWeight: 700, textTransform: "uppercase" }}>Target Internship Selected</span>
                      <div style={{ fontSize: 13, fontWeight: 600, color: C.text }}>
                        {outreachSelectedJob.title} <span style={{ color: C.muted }}>at</span> {outreachSelectedJob.company}
                      </div>
                      <div style={{ fontSize: 11, color: C.muted }}>{outreachSelectedJob.location}</div>
                    </div>
                    <button
                      onClick={() => setOutreachSelectedJob(null)}
                      style={{ padding: "4px 8px", backgroundColor: "#27272a", color: "#a1a1aa", border: "none", borderRadius: 4, cursor: "pointer", fontSize: 11 }}
                    >
                      Clear Job Context
                    </button>
                  </div>
                )}

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Target Company</label>
                    <select
                      value={selectedCompId || ""}
                      onChange={async (e) => {
                        const cid = parseInt(e.target.value, 10);
                        setSelectedCompId(cid || null);
                        if (cid) {
                          const cts = await fetchContacts(cid);
                          setContacts(cts);
                          if (cts.length > 0) setSelectedContactId(cts[0].id);
                          else setSelectedContactId(null);
                        } else {
                          setContacts([]);
                          setSelectedContactId(null);
                        }
                      }}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    >
                      <option value="">Select Company...</option>
                      {companies.map((c) => (
                        <option key={c.id} value={c.id}>{c.name}</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                      <label style={{ fontSize: 12, color: C.muted }}>Hiring Contact (Optional for General Inquiries)</label>
                      {selectedCompId && (
                        <button
                          type="button"
                          onClick={() => setShowAddContactModal(true)}
                          style={{ background: "none", border: "none", color: "#38bdf8", cursor: "pointer", fontSize: 11, fontWeight: 600, padding: 0 }}
                        >
                          + Add Contact
                        </button>
                      )}
                    </div>
                    {contacts.length === 0 ? (
                      <div style={{ padding: "8px 12px", backgroundColor: "#18181b", border: `1px dashed ${C.border}`, borderRadius: 6, fontSize: 12, color: "#a1a1aa", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span>No specific contact on file. (General Inquiry will be addressed to hiring team)</span>
                      </div>
                    ) : (
                      <select
                        value={selectedContactId || ""}
                        onChange={(e) => setSelectedContactId(parseInt(e.target.value, 10) || null)}
                        style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      >
                        <option value="">General Hiring Team (No specific person)</option>
                        {contacts.map((ct) => (
                          <option key={ct.id} value={ct.id}>
                            {ct.full_name} ({ct.role_title}){ct.opted_out ? " [OPTED OUT]" : ""}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                </div>

                {/* Selected Contact details & Safe LinkedIn Handoff */}
                {selectedContactId && (() => {
                  const ct = contacts.find((c) => c.id === selectedContactId);
                  if (!ct) return null;
                  return (
                    <div style={{ padding: 10, backgroundColor: "#09090b", borderRadius: 6, fontSize: 12, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <span style={{ color: C.muted }}>Role: </span><span style={{ fontWeight: 600 }}>{ct.role_title}</span>
                        {ct.email && <span style={{ marginLeft: 12, color: C.muted }}>Email: <span style={{ color: C.text }}>{ct.email}</span></span>}
                      </div>
                      {ct.linkedin_url && (
                        <a
                          href={ct.linkedin_url}
                          target="_blank"
                          rel="noreferrer"
                          style={{ color: "#38bdf8", display: "flex", alignItems: "center", gap: 4, textDecoration: "none", fontWeight: 600 }}
                        >
                          <span>Open LinkedIn Profile</span>
                          <ExternalLink size={12} />
                        </a>
                      )}
                    </div>
                  );
                })()}

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Channel</label>
                    <select
                      value={outreachChannel}
                      onChange={(e) => setOutreachChannel(e.target.value as any)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    >
                      <option value="linkedin_manual">LinkedIn Message (&lt;280 chars, Manual)</option>
                      <option value="email_draft">Email Draft</option>
                    </select>
                  </div>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Outreach Type</label>
                    <select
                      value={outreachType}
                      onChange={(e) => setOutreachType(e.target.value as any)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    >
                      <option value="speculative">General Internship Inquiry</option>
                      <option value="post_application">Follow-up After Application (Requires Tracker item)</option>
                    </select>
                  </div>
                </div>

                <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
                  <button
                    onClick={handleGenerateOutreach}
                    disabled={!selectedCompId}
                    style={{ padding: "10px 18px", backgroundColor: selectedCompId ? C.indigo : "#3f3f46", color: "#fff", border: "none", borderRadius: 6, cursor: selectedCompId ? "pointer" : "not-allowed", fontWeight: 600 }}
                  >
                    {selectedContactId ? "Generate Personalized Draft" : "Generate General Internship Inquiry"}
                  </button>
                  {selectedCompId && !selectedContactId && (
                    <span style={{ fontSize: 12, color: "#a1a1aa" }}>
                      No contact chosen — draft will be professionally addressed to {companies.find(c => c.id === selectedCompId)?.name || "the company"} team.
                    </span>
                  )}
                </div>
              </div>

              {/* Add Contact Modal */}
              {showAddContactModal && (
                <div style={{ position: "fixed", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.75)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 20 }}>
                  <div style={{ backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 8, maxWidth: 480, width: "100%", padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>Add Verified Hiring Contact</h3>
                      <button onClick={() => setShowAddContactModal(false)} style={{ background: "none", border: "none", color: C.muted, cursor: "pointer", fontSize: 18 }}>✕</button>
                    </div>
                    <form onSubmit={handleCreateContact} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Full Name *</label>
                        <input
                          type="text"
                          required
                          value={newContactName}
                          onChange={(e) => setNewContactName(e.target.value)}
                          placeholder="e.g. Sarah Connor"
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        />
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Role Title *</label>
                        <input
                          type="text"
                          required
                          value={newContactRole}
                          onChange={(e) => setNewContactRole(e.target.value)}
                          placeholder="e.g. University Recruiter or Engineering Manager"
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        />
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Email (Optional)</label>
                        <input
                          type="email"
                          value={newContactEmail}
                          onChange={(e) => setNewContactEmail(e.target.value)}
                          placeholder="sarah@company.com"
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        />
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>LinkedIn URL (Optional)</label>
                        <input
                          type="url"
                          value={newContactLinkedin}
                          onChange={(e) => setNewContactLinkedin(e.target.value)}
                          placeholder="https://linkedin.com/in/username"
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                        />
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
                        <input
                          type="checkbox"
                          id="verify-check"
                          checked={newContactVerified}
                          onChange={(e) => setNewContactVerified(e.target.checked)}
                        />
                        <label htmlFor="verify-check" style={{ fontSize: 12, color: C.text, cursor: "pointer" }}>
                          Mark as verified hiring contact (publicly listed for recruitment)
                        </label>
                      </div>
                      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 12 }}>
                        <button
                          type="button"
                          onClick={() => setShowAddContactModal(false)}
                          style={{ padding: "6px 14px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 6, cursor: "pointer", fontSize: 12 }}
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          style={{ padding: "6px 14px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                        >
                          Save Contact
                        </button>
                      </div>
                    </form>
                  </div>
                </div>
              )}

              {/* Saved Outreach Drafts */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 16, fontWeight: 600, marginBottom: 12 }}>Saved Outreach Drafts ({outreachDrafts.length})</h3>
                {outreachDrafts.length === 0 ? (
                  <div style={{ color: C.muted, fontSize: 13 }}>No drafts created yet.</div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                    {outreachDrafts.map((d) => (
                      <div key={d.id} style={{ backgroundColor: "#09090b", border: `1px solid ${C.border}`, borderRadius: 6, padding: 14, display: "flex", flexDirection: "column", gap: 8 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                          <span style={{ color: C.muted }}>
                            Channel: <strong>{d.channel}</strong> | Type: {d.outreach_type}
                          </span>
                          <span style={{ color: C.green, fontWeight: 600 }}>STATUS: {d.status.toUpperCase()}</span>
                        </div>
                        {editingDraft?.id === d.id ? (
                          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                            {d.channel === "email_draft" && (
                              <input
                                type="text"
                                value={editingDraft.subject}
                                onChange={(e) => setEditingDraft({ ...editingDraft, subject: e.target.value })}
                                style={{ width: "100%", padding: 8, backgroundColor: "#18181b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 4, fontSize: 13 }}
                                placeholder="Subject"
                              />
                            )}
                            <textarea
                              rows={5}
                              value={editingDraft.text}
                              onChange={(e) => setEditingDraft({ ...editingDraft, text: e.target.value })}
                              style={{ width: "100%", padding: 8, backgroundColor: "#18181b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 4, fontSize: 13, fontFamily: "monospace" }}
                            />
                            <div style={{ display: "flex", gap: 8 }}>
                              <button
                                onClick={() => handleSaveDraftEdit(d.id, editingDraft.subject, editingDraft.text)}
                                style={{ padding: "4px 12px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                              >
                                Save Changes
                              </button>
                              <button
                                onClick={() => setEditingDraft(null)}
                                style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <>
                            {d.subject && <div style={{ fontWeight: 600, fontSize: 14 }}>Subject: {d.subject}</div>}
                            <div style={{ whiteSpace: "pre-wrap", fontSize: 13, backgroundColor: "#18181b", padding: 10, borderRadius: 4 }}>
                              {d.body_text}
                            </div>
                            <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                              <button
                                onClick={() => {
                                  navigator.clipboard.writeText(d.body_text);
                                  alert("Draft message copied to clipboard!");
                                }}
                                style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                              >
                                Copy Draft
                              </button>
                              <button
                                onClick={() => setEditingDraft({ id: d.id, text: d.body_text, subject: d.subject || "" })}
                                style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                              >
                                Edit Draft
                              </button>
                            </div>
                          </>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 7: TRACKER */}
          {tab === "tracker" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Internship Application Tracker</h2>
                <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                  Track your approved applications from preparation through assessment, interviews, and offers.
                </p>
              </div>

              {trackerItems.length === 0 ? (
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 32, textAlign: "center" }}>
                  <CheckCircle2 size={40} color={C.muted} style={{ margin: "0 auto 12px auto" }} />
                  <h3 style={{ fontSize: 16, fontWeight: 600, margin: "0 0 6px 0" }}>No applications tracked yet</h3>
                  <p style={{ color: C.muted, fontSize: 13 }}>Approve vacancies in Job Inbox to start tracking applications here.</p>
                </div>
              ) : (
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, overflow: "hidden" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13, textAlign: "left" }}>
                    <thead>
                      <tr style={{ backgroundColor: "#27272a", color: C.muted, borderBottom: `1px solid ${C.border}` }}>
                        <th style={{ padding: "12px 16px" }}>Company</th>
                        <th style={{ padding: "12px 16px" }}>Internship</th>
                        <th style={{ padding: "12px 16px" }}>Current Status</th>
                        <th style={{ padding: "12px 16px" }}>Outreach</th>
                        <th style={{ padding: "12px 16px" }}>Actions / Update</th>
                      </tr>
                    </thead>
                    <tbody>
                      {trackerItems.map((item) => (
                        <tr key={item.match_id} style={{ borderBottom: `1px solid ${C.border}` }}>
                          <td style={{ padding: "14px 16px", fontWeight: 600 }}>{item.company_name}</td>
                          <td style={{ padding: "14px 16px" }}>{item.job_title}</td>
                          <td style={{ padding: "14px 16px" }}>
                            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                              <span style={{ padding: "4px 8px", borderRadius: 4, backgroundColor: "#6366f122", color: C.indigo, fontWeight: 600, fontSize: 12, width: "fit-content" }}>
                                {item.status}
                              </span>
                              {item.confirmation_evidence && (
                                <span style={{ fontSize: 11, color: C.green }}>
                                  Evidence: {item.confirmation_evidence}
                                </span>
                              )}
                              {item.history && item.history.length > 0 && (
                                <span style={{ fontSize: 10, color: C.muted }}>
                                  Updated {new Date(item.history[item.history.length - 1].created_at).toLocaleDateString()} by {item.history[item.history.length - 1].actor}
                                </span>
                              )}
                            </div>
                          </td>
                          <td style={{ padding: "14px 16px", color: C.muted }}>{item.outreach_status}</td>
                          <td style={{ padding: "14px 16px" }}>
                            <select
                              value={item.status}
                              onChange={(e) => handleUpdateTrackerStatus(item.match_id, e.target.value)}
                              style={{ padding: "6px 10px", backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 4, fontSize: 12 }}
                            >
                              <option value="Shortlisted">Shortlisted</option>
                              <option value="Preparing">Preparing</option>
                              <option value="Ready for application">Ready for application</option>
                              <option value="Manual handoff">Manual handoff</option>
                              <option value="Applied - user reported">Applied - user reported</option>
                              <option value="Independently confirmed application">Independently confirmed application (Evidence required)</option>
                              <option value="Contacted">Contacted</option>
                              <option value="Response received">Response received</option>
                              <option value="Assessment">Assessment</option>
                              <option value="Interview">Interview</option>
                              <option value="Employer rejection">Employer rejection</option>
                              <option value="Offer">Offer</option>
                              <option value="Closed">Closed</option>
                            </select>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Follow-up Reminders Section */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20, marginTop: 10 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 700, margin: "0 0 4px 0" }}>Follow-up Reminders ({reminders.length})</h3>
                    <p style={{ fontSize: 12, color: C.muted, margin: 0 }}>Proactive communication tasks scheduled after user-reported applications.</p>
                  </div>
                </div>

                {reminders.length === 0 ? (
                  <div style={{ fontSize: 13, color: C.muted, padding: 12, backgroundColor: "#09090b", borderRadius: 6 }}>
                    No follow-up reminders pending. Marking an application as applied automatically schedules a 5-day follow-up.
                  </div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {reminders.map((r) => (
                      <div key={r.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "10px 14px", backgroundColor: "#09090b", borderRadius: 6, border: `1px solid ${C.border}` }}>
                        <div>
                          <div style={{ fontWeight: 600, fontSize: 13 }}>{r.reason}</div>
                          <div style={{ fontSize: 11, color: C.muted, marginTop: 2 }}>
                            Target: <strong>{r.company_name || "Assigned Company"}</strong> | Due: {new Date(r.due_at).toLocaleDateString()}
                          </div>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <span style={{ fontSize: 11, padding: "2px 6px", borderRadius: 4, fontWeight: 600, backgroundColor: r.status === "pending" ? "#f59e0b22" : "#22c55e22", color: r.status === "pending" ? C.amber : C.green }}>
                            {r.status.toUpperCase()}
                          </span>
                          {r.status === "pending" && (
                            <button
                              onClick={() => handleUpdateReminderStatus(r.id, "completed")}
                              style={{ padding: "4px 8px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 11 }}
                            >
                              Mark Done
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 8: ANALYTICS */}
          {tab === "analytics" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Matching & Pipeline Analytics</h2>
                <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                  Deterministic heuristic scoring insights, skill gap trends, and execution telemetry.
                </p>
              </div>

              {analytics && (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 16 }}>
                  <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 16 }}>
                    <div style={{ color: C.muted, fontSize: 12 }}>Total Match Records</div>
                    <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4 }}>{analytics.total_matches}</div>
                  </div>
                  <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 16 }}>
                    <div style={{ color: C.muted, fontSize: 12 }}>Eligible or Review Vacancies</div>
                    <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4, color: C.green }}>{analytics.eligible_or_review}</div>
                  </div>
                  <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 16 }}>
                    <div style={{ color: C.muted, fontSize: 12 }}>Confirmed Applications</div>
                    <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4, color: C.blue }}>{analytics.confirmed_applications}</div>
                  </div>
                  <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 16 }}>
                    <div style={{ color: C.muted, fontSize: 12 }}>Dry Run Simulated Submissions</div>
                    <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4, color: C.amber }}>{analytics.dry_run_attempts}</div>
                  </div>
                </div>
              )}

              {/* Skill Gaps Breakdown */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 16, fontWeight: 600, marginBottom: 12 }}>Top Missing Skills Across Discovered Internships</h3>
                {analytics?.top_skill_gaps && analytics.top_skill_gaps.length > 0 ? (
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {analytics.top_skill_gaps.map(([skill, count]) => (
                      <div key={skill} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 12px", backgroundColor: "#09090b", borderRadius: 4 }}>
                        <span style={{ fontWeight: 600 }}>{skill}</span>
                        <span style={{ color: C.amber, fontSize: 12 }}>{count} roles requiring this</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div style={{ color: C.muted, fontSize: 13 }}>No skill gaps identified yet.</div>
                )}
              </div>
            </div>
          )}

          {/* TAB 9: CANDIDATE PROFILE */}
          {tab === "profile" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20, display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
                <div>
                  <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Candidate Profile & Knowledge Base</h2>
                  <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                    Manage verified personal details, education, technical skills, resume versions, and answer bank.
                  </p>
                </div>
                <div style={{ display: "flex", gap: 10 }}>
                  <button
                    onClick={() => {
                      setReconfigStep(1);
                      setReconfigName(profName && profName !== "Unconfigured Candidate" ? profName : "");
                      setReconfigEmail(profEmail && !profEmail.includes("example") ? profEmail : "");
                      setReconfigPhone(profPhone);
                      setReconfigCity(profCity || "Mumbai");
                      setReconfigLinkedIn(profLinkedIn);
                      setReconfigGitHub(profGitHub);
                      setReconfigPortfolio(profPortfolio);
                      setReconfigAvailability("Immediate");
                      setReconfigFacts(
                        facts.map((f, i) => ({
                          id: `existing-${f.id || i}`,
                          category: f.category,
                          fact_key: f.fact_key,
                          value: f.value,
                          selected: true,
                        }))
                      );
                      setReconfigureOpen(true);
                      setIsEditingProfile(true);
                    }}
                    style={{
                      padding: "8px 16px",
                      backgroundColor: C.amber,
                      color: "#000",
                      fontWeight: 700,
                      borderRadius: 6,
                      border: "none",
                      cursor: "pointer",
                      fontSize: 13,
                    }}
                  >
                    Reconfigure My Profile
                  </button>
                </div>
                {profMsg && <div style={{ width: "100%", marginTop: 10, fontSize: 13, color: C.green }}>{profMsg}</div>}
              </div>

              {/* Multi-Step Reconfiguration Modal */}
              {reconfigureOpen && (
                <div style={{ backgroundColor: "#0e0e11", border: `2px solid ${C.amber}`, borderRadius: 8, padding: 24, display: "flex", flexDirection: "column", gap: 18 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: `1px solid ${C.border}`, paddingBottom: 12 }}>
                    <div>
                      <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: C.amber }}>
                        Candidate Profile Reconfiguration — Step {reconfigStep} of 4
                      </h3>
                      <p style={{ margin: "4px 0 0 0", fontSize: 12, color: C.muted }}>
                        {reconfigStep === 1 && "Step 1: Review current profile and identify unverified/synthetic data."}
                        {reconfigStep === 2 && "Step 2: Upload fresh PDF / DOCX resume for local text and fact extraction."}
                        {reconfigStep === 3 && "Step 3: Review, edit, select, or reject extracted candidate facts."}
                        {reconfigStep === 4 && "Step 4: Preview diff, verify details, and commit transactional replacement."}
                      </p>
                    </div>
                    <button
                      onClick={() => {
                        setReconfigureOpen(false);
                        setIsEditingProfile(false);
                      }}
                      style={{ background: "none", border: "none", color: C.muted, cursor: "pointer", fontSize: 18 }}
                    >
                      &times;
                    </button>
                  </div>

                  {/* Step 1: Review Current Data */}
                  {reconfigStep === 1 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      <div style={{ padding: 12, backgroundColor: "#18181b", borderRadius: 6, fontSize: 13 }}>
                        <div style={{ fontWeight: 600, marginBottom: 6 }}>Current Database Record Status:</div>
                        <div style={{ color: profile?.is_synthetic ? C.amber : C.green, marginBottom: 4 }}>
                          &bull; Synthetic / Placeholder Flag: {profile?.is_synthetic ? "TRUE (Requires Configuration)" : "FALSE (Verified)"}
                        </div>
                        <div style={{ color: C.muted }}>&bull; Current Name: {profile?.display_name}</div>
                        <div style={{ color: C.muted }}>&bull; Current Email: {profile?.contact.email}</div>
                        <div style={{ color: C.muted }}>&bull; Stored Facts Count: {facts.length}</div>
                      </div>
                      <p style={{ fontSize: 13, color: C.text, margin: 0 }}>
                        Reconfiguring your profile creates a protected snapshot backup and safely updates your personal details, verified technical skills, education, projects, and social links.
                      </p>
                      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                        <button
                          onClick={() => setReconfigStep(2)}
                          style={{ padding: "8px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600, fontSize: 13 }}
                        >
                          Next: Upload Real Resume &rarr;
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Step 2: Upload Resume */}
                  {reconfigStep === 2 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      <p style={{ fontSize: 13, color: C.muted, margin: 0 }}>
                        Select your PDF or DOCX resume. CareerPilot will parse your information completely locally on your computer. Extracted facts are placed into a temporary review form before anything is saved.
                      </p>
                      <div style={{ padding: 16, border: `2px dashed ${C.border}`, borderRadius: 6, textAlign: "center" }}>
                        <input
                          type="file"
                          accept=".pdf,.docx"
                          onChange={async (e) => {
                            const file = e.target.files?.[0];
                            if (!file) return;
                            setReconfigSubmitting(true);
                            try {
                              const uploaded = await uploadResumeVersion(file, file.name);
                              const parsed = await parseResumeFile(file);
                              setReconfigParsedFile(uploaded.filename);
                              if (parsed.candidate_name) setReconfigName(parsed.candidate_name);
                              if (parsed.email) setReconfigEmail(parsed.email);
                              if (parsed.phone) setReconfigPhone(parsed.phone);
                              if (parsed.city) setReconfigCity(parsed.city);
                              if (parsed.linkedin_url) setReconfigLinkedIn(parsed.linkedin_url);
                              if (parsed.github_url) setReconfigGitHub(parsed.github_url);
                              if (parsed.portfolio_url) setReconfigPortfolio(parsed.portfolio_url);
                              
                              const newFacts = parsed.facts.map((f, i) => ({
                                id: `extracted-${Date.now()}-${i}`,
                                category: f.category,
                                fact_key: f.fact_key,
                                value: f.value,
                                selected: true,
                              }));
                              setReconfigFacts(newFacts);
                              setReconfigStep(3);
                            } catch (err) {
                              alert("Resume parsing failed: " + (err instanceof Error ? err.message : String(err)));
                            } finally {
                              setReconfigSubmitting(false);
                            }
                          }}
                          style={{ fontSize: 13, color: C.text }}
                        />
                        {reconfigSubmitting && <div style={{ marginTop: 8, fontSize: 12, color: C.amber }}>Extracting resume facts locally...</div>}
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <button
                          onClick={() => setReconfigStep(1)}
                          style={{ padding: "6px 14px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 6, cursor: "pointer", fontSize: 13 }}
                        >
                          &larr; Back
                        </button>
                        <button
                          onClick={() => setReconfigStep(3)}
                          style={{ padding: "8px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600, fontSize: 13 }}
                        >
                          Skip to Manual Entry &rarr;
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Step 3: Review and Edit Extracted Information */}
                  {reconfigStep === 3 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                      <div style={{ fontSize: 13, fontWeight: 600, color: C.amber }}>Personal & Contact Details:</div>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                        <div>
                          <label style={{ fontSize: 11, color: C.muted, display: "block", marginBottom: 4 }}>Full Name</label>
                          <input
                            type="text"
                            value={reconfigName}
                            onChange={(e) => setReconfigName(e.target.value)}
                            placeholder="e.g. John Doe"
                            style={{ width: "100%", padding: "8px 12px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 6, color: C.text, fontSize: 13 }}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: 11, color: C.muted, display: "block", marginBottom: 4 }}>Email</label>
                          <input
                            type="email"
                            value={reconfigEmail}
                            onChange={(e) => setReconfigEmail(e.target.value)}
                            placeholder="e.g. candidate@domain.com"
                            style={{ width: "100%", padding: "8px 12px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 6, color: C.text, fontSize: 13 }}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: 11, color: C.muted, display: "block", marginBottom: 4 }}>Phone</label>
                          <input
                            type="text"
                            value={reconfigPhone}
                            onChange={(e) => setReconfigPhone(e.target.value)}
                            placeholder="e.g. +91 9876543210"
                            style={{ width: "100%", padding: "8px 12px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 6, color: C.text, fontSize: 13 }}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: 11, color: C.muted, display: "block", marginBottom: 4 }}>City / Location</label>
                          <input
                            type="text"
                            value={reconfigCity}
                            onChange={(e) => setReconfigCity(e.target.value)}
                            placeholder="e.g. Mumbai"
                            style={{ width: "100%", padding: "8px 12px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 6, color: C.text, fontSize: 13 }}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: 11, color: C.muted, display: "block", marginBottom: 4 }}>LinkedIn URL</label>
                          <input
                            type="text"
                            value={reconfigLinkedIn}
                            onChange={(e) => setReconfigLinkedIn(e.target.value)}
                            placeholder="https://linkedin.com/in/..."
                            style={{ width: "100%", padding: "8px 12px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 6, color: C.text, fontSize: 13 }}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: 11, color: C.muted, display: "block", marginBottom: 4 }}>GitHub URL</label>
                          <input
                            type="text"
                            value={reconfigGitHub}
                            onChange={(e) => setReconfigGitHub(e.target.value)}
                            placeholder="https://github.com/..."
                            style={{ width: "100%", padding: "8px 12px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 6, color: C.text, fontSize: 13 }}
                          />
                        </div>
                      </div>

                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 10 }}>
                        <div style={{ fontSize: 13, fontWeight: 600, color: C.amber }}>
                          Extracted Candidate Facts ({reconfigFacts.filter((f) => f.selected).length} selected):
                        </div>
                        <button
                          onClick={() => {
                            setReconfigFacts([
                              ...reconfigFacts,
                              {
                                id: `custom-${Date.now()}`,
                                category: "technical_skills",
                                fact_key: "skill",
                                value: "",
                                selected: true,
                              },
                            ]);
                          }}
                          style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 11 }}
                        >
                          + Add Fact Manually
                        </button>
                      </div>

                      <div style={{ maxHeight: 260, overflowY: "auto", display: "flex", flexDirection: "column", gap: 8, padding: 6, backgroundColor: "#18181b", borderRadius: 6 }}>
                        {reconfigFacts.length === 0 ? (
                          <div style={{ padding: 12, color: C.muted, fontSize: 12, textAlign: "center" }}>No facts extracted. Click "+ Add Fact Manually" to enter your skills and qualifications.</div>
                        ) : (
                          reconfigFacts.map((f, idx) => (
                            <div key={f.id} style={{ display: "flex", gap: 8, alignItems: "center", backgroundColor: "#09090b", padding: "8px 10px", borderRadius: 4, border: `1px solid ${f.selected ? C.indigo : C.border}` }}>
                              <input
                                type="checkbox"
                                checked={f.selected}
                                onChange={(e) => {
                                  const updated = [...reconfigFacts];
                                  updated[idx].selected = e.target.checked;
                                  setReconfigFacts(updated);
                                }}
                              />
                              <select
                                value={f.category}
                                onChange={(e) => {
                                  const updated = [...reconfigFacts];
                                  updated[idx].category = e.target.value;
                                  setReconfigFacts(updated);
                                }}
                                style={{ padding: "4px 8px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 4, color: C.text, fontSize: 12 }}
                              >
                                <option value="education">Education</option>
                                <option value="technical_skills">Technical Skills</option>
                                <option value="experience">Experience</option>
                                <option value="projects">Projects</option>
                                <option value="achievements">Achievements</option>
                              </select>
                              <input
                                type="text"
                                value={f.fact_key}
                                onChange={(e) => {
                                  const updated = [...reconfigFacts];
                                  updated[idx].fact_key = e.target.value;
                                  setReconfigFacts(updated);
                                }}
                                placeholder="Key / Title"
                                style={{ width: 120, padding: "4px 8px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 4, color: C.text, fontSize: 12 }}
                              >
                              </input>
                              <input
                                type="text"
                                value={f.value}
                                onChange={(e) => {
                                  const updated = [...reconfigFacts];
                                  updated[idx].value = e.target.value;
                                  setReconfigFacts(updated);
                                }}
                                placeholder="Value / Description"
                                style={{ flex: 1, padding: "4px 8px", backgroundColor: "#18181b", border: `1px solid ${C.border}`, borderRadius: 4, color: C.text, fontSize: 12 }}
                              />
                              <button
                                onClick={() => {
                                  setReconfigFacts(reconfigFacts.filter((_, i) => i !== idx));
                                }}
                                style={{ background: "none", border: "none", color: C.red, cursor: "pointer", fontSize: 14 }}
                              >
                                &times;
                              </button>
                            </div>
                          ))
                        )}
                      </div>

                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <button
                          onClick={() => setReconfigStep(2)}
                          style={{ padding: "6px 14px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 6, cursor: "pointer", fontSize: 13 }}
                        >
                          &larr; Back
                        </button>
                        <button
                          onClick={() => {
                            if (!reconfigName.trim()) return alert("Please enter candidate name.");
                            if (!reconfigEmail.trim()) return alert("Please enter candidate email.");
                            setReconfigStep(4);
                          }}
                          style={{ padding: "8px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600, fontSize: 13 }}
                        >
                          Next: Review & Confirm &rarr;
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Step 4: Preview Diff & Confirm Transactional Replacement */}
                  {reconfigStep === 4 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      <div style={{ padding: 12, backgroundColor: "#18181b", borderRadius: 6, fontSize: 13 }}>
                        <div style={{ fontWeight: 600, color: C.amber, marginBottom: 8 }}>Profile Reconfiguration Summary:</div>
                        <div>&bull; <strong>Name:</strong> {reconfigName}</div>
                        <div>&bull; <strong>Email:</strong> {reconfigEmail}</div>
                        <div>&bull; <strong>Location:</strong> {reconfigCity}</div>
                        <div>&bull; <strong>LinkedIn:</strong> {reconfigLinkedIn || "(none)"}</div>
                        <div>&bull; <strong>GitHub:</strong> {reconfigGitHub || "(none)"}</div>
                        <div>&bull; <strong>Facts to save:</strong> {reconfigFacts.filter((f) => f.selected && f.value.trim()).length} verified facts</div>
                        <div>&bull; <strong>Safety:</strong> A snapshot backup will be created in PostgreSQL before changes are applied.</div>
                      </div>

                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <button
                          onClick={() => setReconfigStep(3)}
                          style={{ padding: "6px 14px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 6, cursor: "pointer", fontSize: 13 }}
                        >
                          &larr; Back
                        </button>
                        <button
                          disabled={reconfigSubmitting}
                          onClick={async () => {
                            setReconfigSubmitting(true);
                            try {
                              const selectedFacts = reconfigFacts
                                .filter((f) => f.selected && f.value.trim())
                                .map((f) => ({
                                  category: f.category,
                                  fact_key: f.fact_key || f.category,
                                  value: f.value.trim(),
                                  source: "user",
                                  status: "verified",
                                }));

                              await reconfigureCandidateProfile({
                                display_name: reconfigName.trim(),
                                contact: {
                                  email: reconfigEmail.trim(),
                                  phone: reconfigPhone.trim(),
                                  city: reconfigCity.trim(),
                                  linkedin_url: reconfigLinkedIn.trim() || undefined,
                                  github_url: reconfigGitHub.trim() || undefined,
                                  portfolio_url: reconfigPortfolio.trim() || undefined,
                                },
                                facts: selectedFacts,
                                replace_all_facts: true,
                              });

                              setProfName(reconfigName.trim());
                              setProfEmail(reconfigEmail.trim());
                              setProfPhone(reconfigPhone.trim());
                              setProfCity(reconfigCity.trim());
                              setProfLinkedIn(reconfigLinkedIn.trim());
                              setProfGitHub(reconfigGitHub.trim());
                              setProfPortfolio(reconfigPortfolio.trim());
                              setReconfigureOpen(false);
                              setIsEditingProfile(false);
                              setProfMsg("Profile reconfigured successfully! Candidate revision updated and match rescoring queued.");
                              await loadAll();
                            } catch (err) {
                              alert("Failed to reconfigure profile: " + (err instanceof Error ? err.message : String(err)));
                            } finally {
                              setReconfigSubmitting(false);
                            }
                          }}
                          style={{
                            padding: "10px 20px",
                            backgroundColor: C.green,
                            color: "#000",
                            fontWeight: 700,
                            borderRadius: 6,
                            border: "none",
                            cursor: "pointer",
                            fontSize: 13,
                          }}
                        >
                          {reconfigSubmitting ? "Committing Changes..." : "Confirm & Replace Profile"}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}


              {/* Resume Version Management & Upload */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
                  <Upload size={16} />
                  <span>Resume Version Management & Parsing (PDF / DOCX)</span>
                </h3>
                <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap", marginBottom: 16 }}>
                  <input
                    type="file"
                    accept=".pdf,.docx"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (!file) return;
                      setProfMsg("Uploading resume version and extracting facts...");
                      try {
                        const uploaded = await uploadResumeVersion(file, file.name);
                        const res = await parseResumeFile(file);
                        if (res.candidate_name) setProfName(res.candidate_name);
                        if (res.email) setProfEmail(res.email);
                        if (res.phone) setProfPhone(res.phone);
                        if (res.city) setProfCity(res.city);
                        if (res.linkedin_url) setProfLinkedIn(res.linkedin_url);
                        if (res.github_url) setProfGitHub(res.github_url);
                        if (res.portfolio_url) setProfPortfolio(res.portfolio_url);
                        for (const f of res.facts) {
                          await createFact(f);
                        }
                        setProfMsg(`Resume '${uploaded.filename}' saved and parsed successfully! Extracted ${res.facts.length} facts.`);
                        await loadAll();
                      } catch (err) {
                        setProfMsg("Resume upload/parse failed: " + (err instanceof Error ? err.message : String(err)));
                      }
                    }}
                    style={{ color: C.muted, fontSize: 13 }}
                  />
                  <span style={{ fontSize: 12, color: C.muted }}>Upload a fresh resume to automatically extract verified qualifications.</span>
                </div>

                {/* Resume Versions List */}
                {resumeVersions.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <div style={{ fontSize: 13, fontWeight: 600, color: C.muted }}>Saved Resume Versions:</div>
                    {resumeVersions.map((rv) => (
                      <div key={rv.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "10px 14px", backgroundColor: "#09090b", borderRadius: 6, border: `1px solid ${rv.is_active ? C.indigo : C.border}` }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <FileText size={16} color={rv.is_active ? C.indigo : C.muted} />
                          <div>
                            <span style={{ fontWeight: 600, fontSize: 14 }}>{rv.filename}</span>
                            <span style={{ fontSize: 11, color: C.muted, marginLeft: 8 }}>v{rv.version} &bull; {rv.created_at ? new Date(rv.created_at).toLocaleDateString() : ""}</span>
                            {rv.is_active && (
                              <span style={{ fontSize: 10, padding: "2px 6px", borderRadius: 10, backgroundColor: "#6366f122", color: C.indigo, fontWeight: 700, marginLeft: 8 }}>ACTIVE</span>
                            )}
                          </div>
                        </div>
                        <div style={{ display: "flex", gap: 8 }}>
                          {!rv.is_active && (
                            <button
                              onClick={async () => {
                                await activateResumeVersion(rv.id);
                                await loadAll();
                              }}
                              style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 4, cursor: "pointer", fontSize: 12 }}
                            >
                              Set Active
                            </button>
                          )}
                          <a
                            href={`/api/v1/resume/versions/${rv.id}/download`}
                            download
                            style={{ padding: "4px 10px", backgroundColor: "#27272a", color: C.indigo, borderRadius: 4, textDecoration: "none", fontSize: 12 }}
                          >
                            Download
                          </a>
                          <button
                            onClick={async () => {
                              if (confirm(`Delete resume version '${rv.filename}'?`)) {
                                await deleteResumeVersion(rv.id);
                                await loadAll();
                              }
                            }}
                            style={{ background: "none", border: "none", color: C.red, cursor: "pointer", padding: 4 }}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Editable Personal Information */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Personal & Professional Information</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await updateProfile({
                        display_name: profName,
                        contact: {
                          email: profEmail,
                          phone: profPhone || null,
                          city: profCity,
                          linkedin_url: profLinkedIn || null,
                          github_url: profGitHub || null,
                          portfolio_url: profPortfolio || null,
                        },
                        is_synthetic: false,
                      });
                      setProfMsg("Personal profile saved and verified!");
                      await loadAll();
                    } catch (err) {
                      setProfMsg("Update failed: " + (err instanceof Error ? err.message : String(err)));
                    }
                  }}
                  style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}
                >
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Full Name</label>
                    <input
                      type="text"
                      value={profName}
                      onChange={(e) => setProfName(e.target.value)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      required
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Email</label>
                    <input
                      type="email"
                      value={profEmail}
                      onChange={(e) => setProfEmail(e.target.value)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      required
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Phone</label>
                    <input
                      type="text"
                      value={profPhone}
                      onChange={(e) => setProfPhone(e.target.value)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Current City</label>
                    <input
                      type="text"
                      value={profCity}
                      onChange={(e) => setProfCity(e.target.value)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      required
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>LinkedIn URL</label>
                    <input
                      type="text"
                      placeholder="https://linkedin.com/in/username"
                      value={profLinkedIn}
                      onChange={(e) => setProfLinkedIn(e.target.value)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>GitHub / Portfolio URL</label>
                    <input
                      type="text"
                      placeholder="https://github.com/username"
                      value={profGitHub}
                      onChange={(e) => setProfGitHub(e.target.value)}
                      style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    />
                  </div>
                  <button type="submit" style={{ gridColumn: "span 2", padding: "10px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}>
                    Save & Verify Candidate Profile
                  </button>
                </form>
              </div>

              {/* Organized Candidate Digital Resume Presentation */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
                {/* 1. Professional Summary & Contact Card */}
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, display: "flex", alignItems: "center", gap: 8, color: C.indigo }}>
                    <User size={16} /> Professional Profile
                  </h3>
                  <div style={{ fontSize: 13, lineHeight: 1.6 }}>
                    <div><strong>Name:</strong> {profile?.display_name || "Unconfigured Candidate"}</div>
                    <div><strong>Email:</strong> {profile?.contact.email || "None"}</div>
                    <div><strong>Phone:</strong> {profile?.contact.phone || "None"}</div>
                    <div><strong>Location:</strong> {profile?.contact.city || "Mumbai"}</div>
                    <div style={{ marginTop: 8, display: "flex", gap: 10, flexWrap: "wrap" }}>
                      {profile?.contact.linkedin_url && (
                        <a href={profile.contact.linkedin_url} target="_blank" rel="noreferrer" style={{ fontSize: 12, color: C.indigo, textDecoration: "underline" }}>
                          LinkedIn Profile &rarr;
                        </a>
                      )}
                      {profile?.contact.github_url && (
                        <a href={profile.contact.github_url} target="_blank" rel="noreferrer" style={{ fontSize: 12, color: C.indigo, textDecoration: "underline" }}>
                          GitHub Repository &rarr;
                        </a>
                      )}
                      {profile?.contact.portfolio_url && (
                        <a href={profile.contact.portfolio_url} target="_blank" rel="noreferrer" style={{ fontSize: 12, color: C.indigo, textDecoration: "underline" }}>
                          Portfolio Site &rarr;
                        </a>
                      )}
                    </div>
                  </div>
                  {facts.find((f) => f.category === "summary") && (
                    <div style={{ marginTop: 12, padding: 10, backgroundColor: "#09090b", borderRadius: 6, fontSize: 12, color: C.muted }}>
                      <strong style={{ color: C.text }}>Summary:</strong> {facts.find((f) => f.category === "summary")?.value}
                    </div>
                  )}
                </div>

                {/* 2. Education Card */}
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, display: "flex", alignItems: "center", gap: 8, color: C.indigo }}>
                    <Briefcase size={16} /> Education & Academic Qualifications
                  </h3>
                  {facts.filter((f) => f.category === "education").length > 0 ? (
                    <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13 }}>
                      {facts.filter((f) => f.category === "education").map((f) => (
                        <div key={f.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 12px", backgroundColor: "#09090b", borderRadius: 6 }}>
                          <div>
                            <span style={{ fontSize: 11, textTransform: "capitalize", color: C.amber, marginRight: 8, fontWeight: 600 }}>{f.fact_key.replace("_", " ")}:</span>
                            <span>{f.value}</span>
                          </div>
                          <button onClick={async () => { await deleteFact(f.id); await loadAll(); }} style={{ background: "none", border: "none", color: C.red, cursor: "pointer" }}>
                            <Trash2 size={13} />
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: 13, color: C.muted }}>No education details configured yet. Click "Reconfigure My Profile" to add.</div>
                  )}
                </div>
              </div>

              {/* 3. Categorized Technical Skills */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, color: C.indigo }}>
                  Technical Skills & Competencies
                </h3>
                {facts.filter((f) => f.category === "technical_skills").length > 0 ? (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {facts.filter((f) => f.category === "technical_skills").map((f) => (
                      <span
                        key={f.id}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 6,
                          padding: "4px 10px",
                          backgroundColor: "#18181b",
                          border: `1px solid ${C.border}`,
                          borderRadius: 16,
                          fontSize: 12,
                          color: C.text,
                        }}
                      >
                        <strong>{f.value}</strong>
                        <button
                          onClick={async () => {
                            await deleteFact(f.id);
                            await loadAll();
                          }}
                          style={{ background: "none", border: "none", color: C.muted, cursor: "pointer", padding: 0, display: "flex", alignItems: "center" }}
                        >
                          &times;
                        </button>
                      </span>
                    ))}
                  </div>
                ) : (
                  <div style={{ fontSize: 13, color: C.muted }}>No verified technical skills registered yet.</div>
                )}
              </div>

              {/* 4. Projects & Professional Experience Grid */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
                {/* Projects Card */}
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, color: C.indigo }}>
                    Key Projects ({facts.filter((f) => f.category === "projects").length})
                  </h3>
                  {facts.filter((f) => f.category === "projects").length > 0 ? (
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {facts.filter((f) => f.category === "projects").map((f) => (
                        <div key={f.id} style={{ padding: 12, backgroundColor: "#09090b", borderRadius: 6, border: `1px solid ${C.border}` }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                            <strong style={{ fontSize: 13, color: C.amber }}>{f.fact_key.toUpperCase()}</strong>
                            <button onClick={async () => { await deleteFact(f.id); await loadAll(); }} style={{ background: "none", border: "none", color: C.red, cursor: "pointer" }}>
                              <Trash2 size={13} />
                            </button>
                          </div>
                          <div style={{ fontSize: 12, color: C.text, lineHeight: 1.5 }}>{f.value}</div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: 13, color: C.muted }}>No projects recorded.</div>
                  )}
                </div>

                {/* Experience & Achievements Card */}
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <h3 style={{ fontSize: 15, fontWeight: 700, marginBottom: 12, color: C.indigo }}>
                    Experience & Achievements
                  </h3>
                  {facts.filter((f) => f.category === "experience" || f.category === "achievements").length > 0 ? (
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {facts.filter((f) => f.category === "experience" || f.category === "achievements").map((f) => (
                        <div key={f.id} style={{ padding: 12, backgroundColor: "#09090b", borderRadius: 6, border: `1px solid ${C.border}` }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                            <span style={{ fontSize: 11, padding: "2px 6px", borderRadius: 4, backgroundColor: "#27272a", color: C.muted }}>
                              {f.category.toUpperCase()}
                            </span>
                            <button onClick={async () => { await deleteFact(f.id); await loadAll(); }} style={{ background: "none", border: "none", color: C.red, cursor: "pointer" }}>
                              <Trash2 size={13} />
                            </button>
                          </div>
                          <div style={{ fontSize: 12, color: C.text, lineHeight: 1.5 }}>{f.value}</div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: 13, color: C.muted }}>No work experience or achievements recorded.</div>
                  )}
                </div>
              </div>

              {/* Advanced Knowledge Base (Collapsed / Raw Facts) */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 14, fontWeight: 600, marginBottom: 8, color: C.muted }}>Advanced Knowledge Base Records ({facts.length})</h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 200, overflowY: "auto", padding: 8, backgroundColor: "#09090b", borderRadius: 6 }}>
                  {facts.map((f) => (
                    <div key={f.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12 }}>
                      <div>
                        <span style={{ color: C.muted, marginRight: 6 }}>[{f.category}]</span>
                        <strong>{f.fact_key}:</strong> <span>{f.value}</span>
                      </div>
                      <button onClick={async () => { await deleteFact(f.id); await loadAll(); }} style={{ background: "none", border: "none", color: C.red, cursor: "pointer" }}>
                        <Trash2 size={12} />
                      </button>
                    </div>
                  ))}
                </div>
                {/* Add Fact */}
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (!factKey || !factVal) return;
                    await createFact({ category: factCat, fact_key: factKey, value: factVal });
                    setFactKey("");
                    setFactVal("");
                    await loadAll();
                  }}
                  style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 12 }}
                >
                  <select
                    value={factCat}
                    onChange={(e) => setFactCat(e.target.value)}
                    style={{ padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                  >
                    <option value="technical_skills">Technical Skills</option>
                    <option value="education">Education</option>
                    <option value="experience">Experience</option>
                    <option value="projects">Projects</option>
                    <option value="availability">Availability</option>
                    <option value="achievements">Achievements</option>
                    <option value="links">Links</option>
                  </select>
                  <input
                    type="text"
                    placeholder="Fact key / title"
                    value={factKey}
                    onChange={(e) => setFactKey(e.target.value)}
                    style={{ flex: 1, minWidth: 160, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                  />
                  <input
                    type="text"
                    placeholder="Fact value / description"
                    value={factVal}
                    onChange={(e) => setFactVal(e.target.value)}
                    style={{ flex: 2, minWidth: 200, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                  />
                  <button type="submit" style={{ padding: "8px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}>
                    Add Fact
                  </button>
                </form>
              </div>

              {/* Answer Bank Section */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Answer Bank ({answerBankEntries.length} Reusable Answers)</h3>
                <p style={{ color: C.muted, fontSize: 13, marginBottom: 16 }}>
                  Verified reusable answers for internship application questions (e.g. 'Tell me about yourself', 'Why this role?').
                </p>

                {answerBankEntries.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 16 }}>
                    {answerBankEntries.map((ab) => (
                      <div key={ab.id} style={{ backgroundColor: "#09090b", padding: 12, borderRadius: 6, border: `1px solid ${C.border}` }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 6 }}>
                          <div>
                            <span style={{ fontSize: 11, padding: "2px 6px", borderRadius: 4, backgroundColor: "#27272a", color: C.indigo, fontWeight: 600, marginRight: 8 }}>
                              {ab.category.toUpperCase()}
                            </span>
                            <strong style={{ fontSize: 14 }}>{ab.question_pattern}</strong>
                          </div>
                          <button
                            onClick={async () => {
                              if (confirm("Delete this answer bank entry?")) {
                                await deleteAnswerBankEntry(ab.id);
                                await loadAll();
                              }
                            }}
                            style={{ background: "none", border: "none", color: C.red, cursor: "pointer", padding: 2 }}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                        <div style={{ fontSize: 13, color: "#d1d5db", whiteSpace: "pre-wrap" }}>{ab.answer_text}</div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Add Answer Bank Entry */}
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (!newAnswerQuestion || !newAnswerText) return;
                    try {
                      await createAnswerBankEntry({
                        category: newAnswerCategory,
                        question_pattern: newAnswerQuestion,
                        answer_text: newAnswerText,
                      });
                      setNewAnswerQuestion("");
                      setNewAnswerText("");
                      await loadAll();
                    } catch (err) {
                      alert("Failed to save answer: " + (err instanceof Error ? err.message : String(err)));
                    }
                  }}
                  style={{ display: "flex", flexDirection: "column", gap: 10 }}
                >
                  <div style={{ display: "flex", gap: 10 }}>
                    <select
                      value={newAnswerCategory}
                      onChange={(e) => setNewAnswerCategory(e.target.value)}
                      style={{ padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    >
                      <option value="about_me">About Me</option>
                      <option value="motivation">Role Motivation</option>
                      <option value="technical_experience">Technical Experience</option>
                      <option value="projects">Project Explanations</option>
                      <option value="availability">Joining Availability</option>
                      <option value="compensation">Compensation Expectations</option>
                      <option value="general">General</option>
                    </select>
                    <input
                      type="text"
                      placeholder="Question Pattern (e.g. 'Why are you interested in this internship?')"
                      value={newAnswerQuestion}
                      onChange={(e) => setNewAnswerQuestion(e.target.value)}
                      style={{ flex: 1, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                      required
                    />
                  </div>
                  <textarea
                    placeholder="Your verified answer text..."
                    value={newAnswerText}
                    onChange={(e) => setNewAnswerText(e.target.value)}
                    rows={3}
                    style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6, fontSize: 13 }}
                    required
                  />
                  <button type="submit" style={{ alignSelf: "flex-start", padding: "8px 16px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}>
                    Save to Answer Bank
                  </button>
                </form>
              </div>
            </div>
          )}

          {/* TAB 10: SETTINGS */}
          {tab === "settings" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
              {/* Job Preferences Form */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 24 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Job Preferences</h2>
                <p style={{ color: C.muted, fontSize: 13, marginBottom: 20 }}>
                  Configure domain filters, target locations, stipend floor, and freshness preferences.
                </p>

                {prefs && (
                  <form onSubmit={handleSavePreferences} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
                    {/* Target Internship Domains */}
                    <div>
                      <label style={{ fontSize: 13, fontWeight: 600, display: "block", marginBottom: 8 }}>Target Internship Domains</label>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 8 }}>
                        {[
                          { id: "sde", label: "Software Engineering / SDE" },
                          { id: "full_stack", label: "Full Stack Development" },
                          { id: "frontend", label: "Frontend Development" },
                          { id: "python_backend", label: "Python Development" },
                          { id: "backend", label: "Backend Development" },
                          { id: "genai_llm", label: "Generative AI" },
                          { id: "llm_engineering", label: "LLM Engineering" },
                          { id: "ai_engineering", label: "AI Engineering" },
                          { id: "ai_automation", label: "AI Automation" },
                          { id: "ml", label: "Machine Learning" },
                          { id: "ai_research", label: "AI Research" },
                          { id: "data_analytics", label: "Data Analytics" },
                          { id: "data_science", label: "Data Science" },
                          { id: "data_engineering", label: "Data Engineering" },
                        ].map((domain) => {
                          const checked = prefs.target_roles.includes(domain.id);
                          return (
                            <label
                              key={domain.id}
                              style={{
                                display: "flex",
                                alignItems: "center",
                                gap: 8,
                                padding: "8px 10px",
                                backgroundColor: checked ? "#6366f122" : "#09090b",
                                border: `1px solid ${checked ? C.indigo : C.border}`,
                                borderRadius: 6,
                                cursor: "pointer",
                                fontSize: 13,
                              }}
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  const updatedRoles = e.target.checked
                                    ? [...prefs.target_roles, domain.id]
                                    : prefs.target_roles.filter((r) => r !== domain.id);
                                  setPrefs({ ...prefs, target_roles: updatedRoles });
                                }}
                              />
                              <span>{domain.label}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>

                    {/* Target Locations */}
                    <div>
                      <label style={{ fontSize: 13, fontWeight: 600, display: "block", marginBottom: 8 }}>Location Preferences</label>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 8 }}>
                        {[
                          { id: "mumbai_onsite", label: "Mumbai onsite" },
                          { id: "mumbai_hybrid", label: "Mumbai hybrid" },
                          { id: "remote_india", label: "Remote India" },
                          { id: "international_remote_india_eligible", label: "International remote (India-eligible)" },
                        ].map((loc) => {
                          const checked = prefs.allowed_locations.includes(loc.id);
                          return (
                            <label
                              key={loc.id}
                              style={{
                                display: "flex",
                                alignItems: "center",
                                gap: 8,
                                padding: "8px 10px",
                                backgroundColor: checked ? "#6366f122" : "#09090b",
                                border: `1px solid ${checked ? C.indigo : C.border}`,
                                borderRadius: 6,
                                cursor: "pointer",
                                fontSize: 13,
                              }}
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  const updatedLocs = e.target.checked
                                    ? [...prefs.allowed_locations, loc.id]
                                    : prefs.allowed_locations.filter((l) => l !== loc.id);
                                  setPrefs({ ...prefs, allowed_locations: updatedLocs });
                                }}
                              />
                              <span>{loc.label}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>

                    {/* Stipend, Availability & Duration */}
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 14 }}>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Minimum Monthly Stipend (INR)</label>
                        <input
                          type="number"
                          value={prefs.min_stipend_amount ?? 7000}
                          onChange={(e) => setPrefs({ ...prefs, min_stipend_amount: parseInt(e.target.value, 10) || 0 })}
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                        />
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Internship Duration</label>
                        <select
                          value={prefs.internship_duration || "any"}
                          onChange={(e) => setPrefs({ ...prefs, internship_duration: e.target.value })}
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                        >
                          <option value="any">Any duration</option>
                          <option value="2_months">2 months</option>
                          <option value="3_months">3 months</option>
                          <option value="6_months">6 months</option>
                        </select>
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Joining Availability</label>
                        <select
                          value={prefs.joining_availability || "immediate"}
                          onChange={(e) => setPrefs({ ...prefs, joining_availability: e.target.value })}
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                        >
                          <option value="immediate">Immediate</option>
                          <option value="within_15_days">Within 15 days</option>
                          <option value="within_30_days">Within 30 days</option>
                        </select>
                      </div>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Posting Freshness</label>
                        <select
                          value={prefs.posting_freshness_days ?? 30}
                          onChange={(e) => setPrefs({ ...prefs, posting_freshness_days: parseInt(e.target.value, 10) })}
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                        >
                          <option value={7}>Last 7 days</option>
                          <option value={14}>Last 14 days</option>
                          <option value={30}>Last 30 days</option>
                          <option value={60}>Last 60 days</option>
                        </select>
                      </div>
                    </div>

                    <button
                      type="submit"
                      style={{ padding: "10px 20px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontWeight: 600, alignSelf: "flex-start" }}
                    >
                      Save Preferences & Recalculate
                    </button>
                  </form>
                )}
              </div>

              {/* AI & Cloud Model Configuration */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 24 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>AI Provider & Groq Configuration</h2>
                <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer", fontSize: 14 }}>
                    <input
                      type="checkbox"
                      checked={cloudConsent}
                      onChange={async (e) => {
                        const val = e.target.checked;
                        setCloudConsent(val);
                        await updateAiSettings({ cloud_ai_consent: val });
                      }}
                      style={{ width: 16, height: 16 }}
                    />
                    <span>Explicit Cloud AI Consent (Persisted in PostgreSQL; required before sending facts to Groq)</span>
                  </label>

                  <div>
                    <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Groq Model</label>
                    <select
                      value={selectedModel}
                      onChange={async (e) => {
                        const val = e.target.value;
                        setSelectedModel(val);
                        await updateAiSettings({ selected_model: val });
                      }}
                      style={{ width: "100%", maxWidth: 400, padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                    >
                      <option value="openai/gpt-oss-120b">openai/gpt-oss-120b (Complex application packages)</option>
                      <option value="openai/gpt-oss-20b">openai/gpt-oss-20b (Lighter drafting tasks)</option>
                    </select>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                    <button
                      onClick={async () => {
                        setGroqTestMsg("Testing Groq API connection...");
                        try {
                          const res = await testGroqConnection();
                          setGroqTestMsg(res.connected ? "Groq API connected successfully!" : `Connection failed: ${res.detail}`);
                        } catch (err) {
                          setGroqTestMsg("Error: " + (err instanceof Error ? err.message : String(err)));
                        }
                      }}
                      style={{ padding: "8px 14px", backgroundColor: "#27272a", color: C.text, border: "none", borderRadius: 6, cursor: "pointer", fontSize: 13, fontWeight: 600 }}
                    >
                      Test Groq Connectivity
                    </button>
                    {groqTestMsg && <span style={{ fontSize: 13, color: groqTestMsg.includes("successfully") ? C.green : C.amber }}>{groqTestMsg}</span>}
                  </div>
                </div>
              </div>

              {/* Gmail Integration & Email Job Alerts */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 24 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Gmail & Job Alert Integration</h2>
                <p style={{ color: C.muted, fontSize: 13, marginBottom: 16 }}>
                  Connect Gmail for authorized internship alert discovery and recruiter response tracking.
                </p>

                {gmailStatus && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: 12, backgroundColor: "#09090b", borderRadius: 6 }}>
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 14 }}>
                          Status: <span style={{ color: gmailStatus.connected ? C.green : C.amber, textTransform: "uppercase" }}>{gmailStatus.status.replace("_", " ")}</span>
                        </div>
                        {gmailStatus.account_email && (
                          <div style={{ fontSize: 12, color: C.muted, marginTop: 4 }}>
                            Connected Account: <strong>{gmailStatus.account_email}</strong>
                          </div>
                        )}
                        {gmailStatus.setup_instructions && (
                          <div style={{ fontSize: 12, color: C.muted, marginTop: 4, maxWidth: 650 }}>
                            {gmailStatus.setup_instructions}
                          </div>
                        )}
                      </div>
                      <div style={{ display: "flex", gap: 8 }}>
                        {gmailStatus.connected ? (
                          <button
                            onClick={async () => {
                              if (confirm("Revoke Gmail OAuth access?")) {
                                await revokeGmailOauth();
                                setGmailMsg("Gmail access revoked.");
                                await loadAll();
                              }
                            }}
                            style={{ padding: "8px 14px", backgroundColor: C.red, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                          >
                            Revoke Access
                          </button>
                        ) : (
                          <button
                            onClick={async () => {
                              try {
                                const res = await startGmailOauth();
                                if (res.auth_url) {
                                  window.open(res.auth_url, "_blank");
                                  setGmailMsg("Google authorization page opened in a new tab. Please complete sign-in and permissions.");
                                }
                              } catch (err) {
                                alert(
                                  "Actionable Configuration Required: " +
                                    (err instanceof Error ? err.message : String(err)) +
                                    "\n\nPlease ensure GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET are set in your local .env file."
                                );
                              }
                            }}
                            style={{ padding: "8px 14px", backgroundColor: C.indigo, color: "#fff", border: "none", borderRadius: 6, cursor: "pointer", fontSize: 12, fontWeight: 600 }}
                          >
                            Connect Gmail
                          </button>
                        )}

                      </div>
                    </div>
                    {gmailMsg && <div style={{ fontSize: 12, color: C.green }}>{gmailMsg}</div>}
                  </div>
                )}
              </div>

              {/* Periodic Scheduled Discovery Settings */}
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 24 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Automated Periodic ATS Discovery</h2>
                <p style={{ color: C.muted, fontSize: 13, marginBottom: 16 }}>
                  Configure persistent background discovery scanning across verified company ATS boards (Asia/Kolkata timezone).
                </p>

                {schedulerSettings && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                    <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer", fontSize: 14 }}>
                      <input
                        type="checkbox"
                        checked={schedulerSettings.enabled}
                        onChange={(e) => {
                          const updated = { ...schedulerSettings, enabled: e.target.checked };
                          setSchedulerSettings(updated);
                          handleSaveSchedulerSettings(updated);
                        }}
                        style={{ width: 16, height: 16 }}
                      />
                      <span>Enable Scheduled Discovery</span>
                    </label>

                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Scan Frequency</label>
                        <select
                          value={schedulerSettings.frequency}
                          onChange={(e) => {
                            const updated = { ...schedulerSettings, frequency: e.target.value };
                            setSchedulerSettings(updated);
                            handleSaveSchedulerSettings(updated);
                          }}
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.text, borderRadius: 6 }}
                        >
                          <option value="daily">Daily</option>
                          <option value="twice_daily">Twice Daily (Every 12 hours)</option>
                          <option value="hourly">Hourly</option>
                        </select>
                      </div>

                      <div>
                        <label style={{ fontSize: 12, color: C.muted, display: "block", marginBottom: 4 }}>Timezone / Preferred Scan Time</label>
                        <input
                          type="text"
                          value={`${schedulerSettings.preferred_time} (${schedulerSettings.timezone})`}
                          disabled
                          style={{ width: "100%", padding: 8, backgroundColor: "#09090b", border: `1px solid ${C.border}`, color: C.muted, borderRadius: 6 }}
                        />
                      </div>
                    </div>

                    {schedulerSettings.last_run_at && (
                      <div style={{ fontSize: 12, color: C.muted }}>
                        Last scheduled scan: {new Date(schedulerSettings.last_run_at).toLocaleString()}
                      </div>
                    )}
                    {schedulerMsg && <div style={{ fontSize: 12, color: C.green }}>{schedulerMsg}</div>}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 11: ACTIVITY LOGS */}
          {tab === "logs" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>System Audit & Activity Logs</h2>
                <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                  Chronological records of discovery scans, profile changes, and candidate decisions stored in PostgreSQL.
                </p>
              </div>

              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 16 }}>
                {events.length === 0 ? (
                  <div style={{ color: C.muted, fontSize: 13 }}>No log events received.</div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 6, fontFamily: "monospace", fontSize: 12 }}>
                    {events.map((ev, i) => (
                      <div key={i} style={{ padding: 8, backgroundColor: "#09090b", borderRadius: 4, color: C.muted }}>
                        {ev}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 12: SECURITY */}
          {tab === "security" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                <h2 style={{ fontSize: 18, fontWeight: 700, margin: "0 0 6px 0" }}>Security & Privacy Controls</h2>
                <p style={{ color: C.muted, fontSize: 13, margin: 0 }}>
                  Verification status of local encryption, CSRF protection, and outbound execution kill switches.
                </p>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                    <ShieldCheck size={20} color={C.green} />
                    <span style={{ fontWeight: 600 }}>Local AES-256-GCM Encryption</span>
                  </div>
                  <p style={{ fontSize: 12, color: C.muted }}>All candidate contact details, phone, and resume facts are encrypted at rest.</p>
                </div>
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                    <ShieldCheck size={20} color={C.green} />
                    <span style={{ fontWeight: 600 }}>Double-Submit CSRF Cookie</span>
                  </div>
                  <p style={{ fontSize: 12, color: C.muted }}>X-CSRF-Token validation protects all mutating API endpoints.</p>
                </div>
                <div style={{ backgroundColor: C.surface, border: `1px solid ${C.border}`, borderRadius: 8, padding: 20 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                    <ShieldAlert size={20} color={C.amber} />
                    <span style={{ fontWeight: 600 }}>Outbound Kill Switch</span>
                  </div>
                  <p style={{ fontSize: 12, color: C.muted }}>Prevents automated application submission or unauthorized outbound requests.</p>
                </div>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
