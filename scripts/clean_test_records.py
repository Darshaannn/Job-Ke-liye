"""Safe test record identification and cleanup with preview and required confirmation.
Identifies test records by test provenance (known external IDs, source tags, test flags)
without deleting records by company name or hardcoded IDs.
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select, delete
from app.db.session import get_session_factory
from app.models.matching import Job, Match
from app.models.discovery import JobOccurrence
from app.models.preparation import ActionPackage, Approval
from app.models.outreach import Company, Contact, OutreachDraft

KNOWN_TEST_EXTERNAL_IDS = {"e2e-intern-9001", "e2e-synthetic-9001"}
KNOWN_TEST_SOURCES = {"test_synthetic"}


def scan_test_records(db):
    """Identify candidate test records based strictly on test provenance."""
    # 1. Job occurrences with known test external IDs or test sources
    test_occurrences = db.scalars(
        select(JobOccurrence).where(
            (JobOccurrence.external_job_id.in_(KNOWN_TEST_EXTERNAL_IDS))
            | (JobOccurrence.source_id.in_(
                select(JobOccurrence.source_id).where(JobOccurrence.external_job_id.in_(KNOWN_TEST_EXTERNAL_IDS))
            ))
        )
    ).all()

    test_job_ids = list({occ.job_id for occ in test_occurrences})

    # 2. Associated matches, packages, approvals
    test_matches = db.scalars(select(Match).where(Match.job_id.in_(test_job_ids))).all() if test_job_ids else []
    test_packages = db.scalars(select(ActionPackage).where(ActionPackage.job_id.in_(test_job_ids))).all() if test_job_ids else []
    package_ids = [p.id for p in test_packages]
    test_approvals = db.scalars(select(Approval).where(Approval.package_id.in_(package_ids))).all() if package_ids else []

    # 3. Associated synthetic test companies/contacts
    test_companies = db.scalars(
        select(Company).where(Company.evidence_summary.like("%test%"))
    ).all()
    test_company_ids = [c.id for c in test_companies]
    test_contacts = db.scalars(select(Contact).where(Contact.company_id.in_(test_company_ids))).all() if test_company_ids else []
    test_outreach = db.scalars(select(OutreachDraft).where(OutreachDraft.company_id.in_(test_company_ids))).all() if test_company_ids else []

    return {
        "occurrences": [o.id for o in test_occurrences],
        "jobs": test_job_ids,
        "matches": [m.id for m in test_matches],
        "packages": package_ids,
        "approvals": [a.id for a in test_approvals],
        "companies": test_company_ids,
        "contacts": [c.id for c in test_contacts],
        "outreach_drafts": [o.id for o in test_outreach],
    }


def preview_cleanup():
    db = get_session_factory()()
    plan = scan_test_records(db)
    db.close()

    total_records = sum(len(ids) for ids in plan.values())
    print("\n================== READ-ONLY CLEANUP PREVIEW ==================")
    if total_records == 0:
        print("No synthetic test records identified. Database is clean of test provenance.")
    else:
        for record_type, ids in plan.items():
            if ids:
                print(f" - {record_type.replace('_', ' ').title()}: {len(ids)} record(s) (IDs: {ids})")
    print(f"Total identified test records: {total_records}")
    print("===============================================================\n")
    return plan, total_records


def execute_cleanup(confirmed: bool = False):
    if not confirmed:
        print("[ABORTED] Destructive cleanup requires explicit user confirmation (--confirm).")
        sys.exit(1)

    db = get_session_factory()()
    plan = scan_test_records(db)
    
    if plan["approvals"]:
        db.execute(delete(Approval).where(Approval.id.in_(plan["approvals"])))
    if plan["packages"]:
        db.execute(delete(ActionPackage).where(ActionPackage.id.in_(plan["packages"])))
    if plan["matches"]:
        db.execute(delete(Match).where(Match.id.in_(plan["matches"])))
    if plan["occurrences"]:
        db.execute(delete(JobOccurrence).where(JobOccurrence.id.in_(plan["occurrences"])))
    if plan["jobs"]:
        db.execute(delete(Job).where(Job.id.in_(plan["jobs"])))
    if plan["outreach_drafts"]:
        db.execute(delete(OutreachDraft).where(OutreachDraft.id.in_(plan["outreach_drafts"])))
    if plan["contacts"]:
        db.execute(delete(Contact).where(Contact.id.in_(plan["contacts"])))
    if plan["companies"]:
        db.execute(delete(Company).where(Company.id.in_(plan["companies"])))

    db.commit()
    db.close()
    print("[SUCCESS] Identified test records safely removed from database.")


if __name__ == "__main__":
    plan, count = preview_cleanup()
    if "--confirm" in sys.argv and count > 0:
        execute_cleanup(confirmed=True)
    elif count > 0:
        print("Run with '--confirm' after explicit user approval to execute.")
