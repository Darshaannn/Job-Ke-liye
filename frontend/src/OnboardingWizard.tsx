import { useState } from "react";
import { completeOnboarding } from "./api/client";

const STEPS = [
  "1. Welcome & Privacy",
  "2. Resume Upload (Optional)",
  "3. Candidate Profile",
  "4. Target Job Domains",
  "5. Job Preferences",
  "6. Job Sources",
  "7. Local AI (Ollama)",
  "8. Email Integration (Optional)",
  "9. Security Configuration",
  "10. First Discovery Scan",
];

export default function OnboardingWizard({ onComplete }: { onComplete: () => void }) {
  const [step, setStep] = useState(0);
  const [displayName, setDisplayName] = useState("Synthetic Student");
  const [domains, setDomains] = useState<string[]>(["Software Engineering", "Python / Backend", "GenAI / LLM"]);
  const [minStipend, setMinStipend] = useState(7000);
  const [error, setError] = useState<string | null>(null);

  function toggleDomain(d: string) {
    setDomains((prev) => (prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d]));
  }

  async function handleFinish() {
    setError(null);
    if (!displayName.trim() || domains.length === 0) {
      setError("Display name and at least one target domain are required.");
      return;
    }
    try {
      await completeOnboarding();
      onComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to complete onboarding");
    }
  }

  return (
    <div style={{ maxWidth: 680, margin: "40px auto", background: "#fff", padding: 32, border: "1px solid #e2e8f0", borderRadius: 8 }}>
      <h1 style={{ marginTop: 0 }}>CareerPilot Setup ({STEPS[step]})</h1>
      <p style={{ color: "#64748b", fontSize: 14 }}>Step {step + 1} of {STEPS.length}</p>

      {error && <div style={{ background: "#fee2e2", color: "#991b1b", padding: 10, marginBottom: 12 }}>{error}</div>}

      {step === 0 && (
        <div>
          <p>CareerPilot is a <strong>local-first</strong> career assistant. Your profile is encrypted locally and never sent to external AI services.</p>
          <p>All external actions (submissions, emails) require explicit per-package approval and default to <code>DRY_RUN=true</code>.</p>
        </div>
      )}

      {step === 1 && (
        <div>
          <p>Optional: Upload a local PDF/DOCX resume for fact extraction, or continue with manual entry.</p>
          <input type="file" accept=".pdf,.docx" />
        </div>
      )}

      {step === 2 && (
        <div>
          <label style={{ display: "block", marginBottom: 8 }}>
            Full Name (Required):{" "}
            <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          </label>
        </div>
      )}

      {step === 3 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {["Software Engineering", "Full Stack", "Python / Backend", "GenAI / LLM", "Machine Learning", "Data Science"].map((d) => (
            <label key={d} style={{ border: "1px solid #cbd5e1", padding: "6px 10px", borderRadius: 4 }}>
              <input type="checkbox" checked={domains.includes(d)} onChange={() => toggleDomain(d)} /> {d}
            </label>
          ))}
        </div>
      )}

      {step === 4 && (
        <div>
          <label>
            Minimum Monthly Stipend (INR):{" "}
            <input type="number" value={minStipend} onChange={(e) => setMinStipend(Number(e.target.value))} />
          </label>
        </div>
      )}

      {step === 5 && <p>Sources: LinkedIn, Wellfound, and Indeed are manual-only. Greenhouse/Lever/Ashby support read-only GET on approved boards.</p>}
      {step === 6 && <p>Local AI: Deterministic offline template fallback is active. Optional local Ollama can be configured later.</p>}
      {step === 7 && <p>Email Integration (Optional): Gmail OAuth is skipped by default; no emails will be sent during setup.</p>}
      {step === 8 && <p>Security: <code>DRY_RUN=true</code> and <code>OUTBOUND_KILL_SWITCH=true</code> are enabled by default.</p>}
      {step === 9 && <p>Ready to launch! Click Finish Setup to open your Command Centre.</p>}

      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 24 }}>
        <button disabled={step === 0} onClick={() => setStep((s) => s - 1)}>Back</button>
        {step < STEPS.length - 1 ? (
          <button onClick={() => setStep((s) => s + 1)}>Next</button>
        ) : (
          <button onClick={() => void handleFinish()} style={{ background: "#0f172a", color: "#fff", padding: "8px 16px" }}>
            Finish Setup
          </button>
        )}
      </div>
    </div>
  );
}
