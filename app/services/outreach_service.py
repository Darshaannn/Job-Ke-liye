from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.outreach import Company, Contact, OutreachDraft
from app.schemas.outreach import (
    CompanyCreate,
    CompanyOut,
    ContactCreate,
    ContactOut,
    OutreachChannel,
    OutreachDraftCreate,
    OutreachDraftOut,
    OutreachType,
)
from app.services import profile_service


def create_company(db: Session, payload: CompanyCreate) -> CompanyOut:
    company = Company(
        name=payload.name,
        official_domain=payload.official_domain,
        careers_url=payload.careers_url,
        verification_status=payload.verification_status,
        evidence_summary=payload.evidence_summary,
    )
    db.add(company)
    profile_service.record_audit(db, "COMPANY_CREATED", f"Added company {payload.name}")
    db.flush()
    return CompanyOut(
        id=company.id,
        name=company.name,
        official_domain=company.official_domain,
        careers_url=company.careers_url,
        verification_status=company.verification_status,
        evidence_summary=company.evidence_summary,
        created_at=company.created_at,
    )


def create_contact(db: Session, payload: ContactCreate) -> ContactOut:
    company = db.get(Company, payload.company_id)
    if company is None:
        raise ValueError("Company not found")
    contact = Contact(
        company_id=payload.company_id,
        full_name=payload.full_name,
        role_title=payload.role_title,
        email=payload.email,
        linkedin_url=payload.linkedin_url,
        source_url=payload.source_url,
        is_verified_hiring_contact=payload.is_verified_hiring_contact,
    )
    db.add(contact)
    profile_service.record_audit(db, "CONTACT_CREATED", f"Added contact for company_id={payload.company_id}")
    db.flush()
    return ContactOut(
        id=contact.id,
        company_id=contact.company_id,
        full_name=contact.full_name,
        role_title=contact.role_title,
        email=contact.email,
        linkedin_url=contact.linkedin_url,
        source_url=contact.source_url,
        is_verified_hiring_contact=contact.is_verified_hiring_contact,
        opted_out=contact.opted_out,
    )


def opt_out_contact(db: Session, contact_id: int) -> ContactOut:
    contact = db.get(Contact, contact_id)
    if contact is None:
        raise ValueError("Contact not found")
    contact.opted_out = True
    profile_service.record_audit(db, "CONTACT_OPTED_OUT", f"Contact id={contact_id} opted out")
    db.flush()
    return ContactOut(
        id=contact.id,
        company_id=contact.company_id,
        full_name=contact.full_name,
        role_title=contact.role_title,
        email=contact.email,
        linkedin_url=contact.linkedin_url,
        source_url=contact.source_url,
        is_verified_hiring_contact=contact.is_verified_hiring_contact,
        opted_out=contact.opted_out,
    )


def create_outreach_draft(db: Session, payload: OutreachDraftCreate) -> OutreachDraftOut:
    company = db.get(Company, payload.company_id)
    contact = db.get(Contact, payload.contact_id)
    if company is None or contact is None or contact.company_id != company.id:
        raise ValueError("Company or contact not found")

    if contact.opted_out:
        raise PermissionError("Contact has opted out; outreach blocked.")
    if not contact.is_verified_hiring_contact:
        raise PermissionError("Unverified recipient; explicit hiring contact verification required.")

    # Enforce max 1 active contact per company
    existing_other = db.scalar(
        select(OutreachDraft).where(
            OutreachDraft.company_id == company.id,
            OutreachDraft.contact_id != contact.id,
        )
    )
    if existing_other is not None:
        raise PermissionError("Duplicate company outreach blocked (max 1 contact per company).")

    if payload.channel == OutreachChannel.LINKEDIN_MANUAL:
        subject = ""
        body_text = (
            f"Hi {contact.full_name}, I'm a CS student interested in {company.name}'s engineering work. "
            "Would love to connect."
        )[:300]
    else:
        if payload.outreach_type == OutreachType.SPECULATIVE:
            subject = f"Internship Inquiry — {company.name}"
            body_text = (
                f"Hello {contact.full_name},\n\n"
                f"I am reaching out speculatively regarding software/AI internship opportunities at {company.name}. "
                "(Note: No formal application has been submitted yet.)"
            )
        else:
            subject = f"Following up on internship application — {company.name}"
            body_text = (
                f"Hello {contact.full_name},\n\n"
                f"I recently submitted my internship application to {company.name} and wanted to share a brief note."
            )

    draft = OutreachDraft(
        company_id=company.id,
        contact_id=contact.id,
        channel=payload.channel.value,
        outreach_type=payload.outreach_type.value,
        subject=subject,
        body_text=body_text,
        follow_up_count=0,
        status="draft",
    )
    db.add(draft)
    profile_service.record_audit(db, "OUTREACH_DRAFTED", f"Drafted {payload.channel.value} for company_id={company.id}")
    db.flush()

    return OutreachDraftOut(
        id=draft.id,
        company_id=draft.company_id,
        contact_id=draft.contact_id,
        channel=OutreachChannel(draft.channel),
        outreach_type=OutreachType(draft.outreach_type),
        subject=draft.subject,
        body_text=draft.body_text,
        follow_up_count=draft.follow_up_count,
        status=draft.status,
        created_at=draft.created_at,
    )
