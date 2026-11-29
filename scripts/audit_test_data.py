"""Audit test records created by test_e2e_workflow.py."""
from app.db.session import get_session_factory
from app.core.encryption import EncryptionService, OSKeyringAdapter
from app.models.matching import Job, Match
from app.models.discovery import JobOccurrence, Source
from app.models.preparation import ActionPackage, Approval
from app.models.outreach import Company, Contact, OutreachDraft
from app.models.application import ApplicationAttempt
from app.models.foundation import Profile, ProfileFact, Preference
from sqlalchemy import select

def audit_records():
    db = get_session_factory()()
    enc = EncryptionService(OSKeyringAdapter(), auto_provision=True)

    print("=== TEST DATA AUDIT ===")

    # 1. Fake jobs
    fake_jobs = db.scalars(select(Job).where(
        (Job.title.ilike("%e2e%")) | 
        (Job.canonical_hash.ilike("%e2e%")) | 
        (Job.canonical_hash.ilike("%scale%")) | 
        (Job.title == "AI Engineering Intern (Summer 2026)")
    )).all()
    print(f"Fake Jobs Found ({len(fake_jobs)}):")
    for j in fake_jobs:
        print(f"  - Job ID {j.id}: '{j.title}' at '{j.company_name}' (canonical_hash={j.canonical_hash})")

    # 2. Fake Job Occurrences
    fake_job_ids = [j.id for j in fake_jobs]
    fake_occs = db.scalars(select(JobOccurrence).where(
        (JobOccurrence.external_job_id == "e2e-intern-9001") |
        (JobOccurrence.job_id.in_(fake_job_ids) if fake_job_ids else False)
    )).all()
    print(f"Fake Job Occurrences Found ({len(fake_occs)}):")
    for o in fake_occs:
        print(f"  - Occurrence ID {o.id}: ext_id='{o.external_job_id}', url='{o.apply_url}', job_id={o.job_id}")

    # 3. Matches associated with fake jobs
    fake_matches = db.scalars(select(Match).where(
        Match.job_id.in_(fake_job_ids) if fake_job_ids else False
    )).all()
    print(f"Matches for Fake Jobs ({len(fake_matches)}):")
    for m in fake_matches:
        print(f"  - Match ID {m.id}: job_id={m.job_id}, decision='{m.candidate_decision}', notes='{m.decision_notes}'")

    # 4. Action packages associated with fake jobs
    fake_pkgs = db.scalars(select(ActionPackage).where(
        ActionPackage.job_id.in_(fake_job_ids) if fake_job_ids else False
    )).all()
    fake_pkg_ids = [p.id for p in fake_pkgs]
    print(f"Action Packages for Fake Jobs ({len(fake_pkgs)}):")
    for p in fake_pkgs:
        print(f"  - Package ID {p.id}: job_id={p.job_id}, status='{p.status}', rev={p.package_revision}")

    # 5. Approvals associated with fake packages
    fake_apprvs = db.scalars(select(Approval).where(
        Approval.package_id.in_(fake_pkg_ids) if fake_pkg_ids else False
    )).all()
    print(f"Approvals for Fake Packages ({len(fake_apprvs)}):")
    for a in fake_apprvs:
        print(f"  - Approval ID {a.id}: package_id={a.package_id}, nonce='{a.nonce}'")

    # 6. Companies & Contacts & Outreach Drafts created by test or fabricated by research
    fake_comps = db.scalars(select(Company).where(
        Company.name == "Scale AI"
    )).all()
    fake_comp_ids = [c.id for c in fake_comps]
    print(f"Test Companies ({len(fake_comps)}):")
    for c in fake_comps:
        print(f"  - Company ID {c.id}: name='{c.name}', domain='{c.official_domain}', status='{c.verification_status}'")

    fake_contacts = db.scalars(select(Contact).where(
        (Contact.company_id.in_(fake_comp_ids) if fake_comp_ids else False) |
        (Contact.email.ilike("careers@%")) |
        (Contact.full_name.ilike("%Engineering Recruiting%"))
    )).all()
    fake_contact_ids = [c.id for c in fake_contacts]
    print(f"Fabricated / Test Contacts ({len(fake_contacts)}):")
    for ct in fake_contacts:
        print(f"  - Contact ID {ct.id}: name='{ct.full_name}', email='{ct.email}', company_id={ct.company_id}")

    fake_drafts = db.scalars(select(OutreachDraft).where(
        (OutreachDraft.company_id.in_(fake_comp_ids) if fake_comp_ids else False) |
        (OutreachDraft.contact_id.in_(fake_contact_ids) if fake_contact_ids else False)
    )).all()
    print(f"Outreach Drafts for Test Contacts ({len(fake_drafts)}):")
    for d in fake_drafts:
        print(f"  - Draft ID {d.id}: channel='{d.channel}', subject='{d.subject}', status='{d.status}'")

    # 7. Candidate Profile check
    profile = db.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    if profile:
        contact_raw = enc.decrypt(profile.encrypted_contact_json)
        print(f"\nCurrent Candidate Profile:")
        print(f"  - Name: {profile.display_name}")
        print(f"  - Contact: {contact_raw}")
        print(f"  - Is Synthetic: {profile.is_synthetic}")
        print(f"  - Revision: {profile.revision}")

    facts = db.scalars(select(ProfileFact).where(ProfileFact.profile_id == profile.id if profile else False)).all()
    print(f"Current Profile Facts ({len(facts)}):")
    for f in facts:
        print(f"  - Fact ID {f.id}: [{f.category}] {f.fact_key} = {enc.decrypt(f.encrypted_value)}")

    db.close()

if __name__ == "__main__":
    audit_records()
