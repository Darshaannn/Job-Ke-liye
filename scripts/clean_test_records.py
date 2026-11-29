"""Perform approved removal of synthetic test records from careerpilot_dev."""
from app.db.session import get_session_factory
from app.models.matching import Job, Match
from app.models.discovery import JobOccurrence
from app.models.preparation import ActionPackage, Approval
from app.models.outreach import Company, Contact, OutreachDraft
from app.models.foundation import ProfileFact
from sqlalchemy import select, delete

def run_cleanup():
    db = get_session_factory()()
    
    # 1. Delete Outreach Drafts for test company
    comp = db.scalar(select(Company).where(Company.name == "Scale AI"))
    if comp:
        db.execute(delete(OutreachDraft).where(OutreachDraft.company_id == comp.id))
        db.execute(delete(Contact).where(Contact.company_id == comp.id))
        db.execute(delete(Company).where(Company.id == comp.id))
        print("Deleted test Company Scale AI, contacts and outreach drafts.")

    # 2. Delete test action packages & approvals
    pkgs = db.scalars(select(ActionPackage).where(ActionPackage.job_id == 86)).all()
    pkg_ids = [p.id for p in pkgs]
    if pkg_ids:
        db.execute(delete(Approval).where(Approval.package_id.in_(pkg_ids)))
        db.execute(delete(ActionPackage).where(ActionPackage.id.in_(pkg_ids)))
        print(f"Deleted {len(pkg_ids)} action packages and their approvals.")

    # 3. Delete match and job occurrence and job 86
    db.execute(delete(Match).where(Match.job_id == 86))
    db.execute(delete(JobOccurrence).where(JobOccurrence.job_id == 86))
    db.execute(delete(Job).where(Job.id == 86))
    print("Deleted test Job 86, occurrence, and match.")

    # 4. Remove duplicate facts 4-9 created by repeated test runs
    db.execute(delete(ProfileFact).where(ProfileFact.id.in_([4, 5, 6, 7, 8, 9])))
    print("Removed duplicate profile facts 4-9.")

    db.commit()
    db.close()
    print("Test data cleanup successfully committed to PostgreSQL!")

if __name__ == "__main__":
    run_cleanup()
