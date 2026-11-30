import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.encryption import EncryptionService
from app.models.foundation import AuditEvent, Preference, Profile, ProfileBackup, ProfileFact, SystemSetting
from app.schemas.foundation import (
    ContactInfo,
    ControlStateOut,
    FactCreate,
    FactOut,
    FactSource,
    FactStatus,
    LocationOption,
    PreferenceOut,
    PreferenceUpdate,
    ProfileOut,
    ProfileReconfigureRequest,
    ProfileUpdate,
    StipendPeriod,
    TargetRole,
)


def record_audit(db: Session, event_type: str, summary: str, actor: str = "local_user") -> None:
    """Record a redacted audit event (never include PII or secrets)."""
    db.add(AuditEvent(event_type=event_type, actor=actor, summary=summary[:255]))


def get_or_seed_profile(db: Session, enc: EncryptionService) -> Profile:
    profile = db.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    if profile is not None:
        return profile

    synthetic_contact = ContactInfo(
        email="synthetic.student@example.invalid",
        phone=None,
        city="Mumbai",
    )
    profile = Profile(
        owner_id="local_user",
        display_name="Synthetic Student",
        encrypted_contact_json=enc.encrypt(synthetic_contact.model_dump_json()),
        is_synthetic=True,
        revision=1,
    )
    db.add(profile)
    db.flush()

    pref = Preference(
        profile_id=profile.id,
        target_roles_csv=",".join(
            [TargetRole.SDE.value, TargetRole.PYTHON_BACKEND.value, TargetRole.GENAI_LLM.value]
        ),
        min_stipend_amount=7000,
        stipend_currency="INR",
        stipend_period=StipendPeriod.MONTHLY.value,
        flag_unknown_stipend=True,
        allowed_locations_csv=",".join(
            [LocationOption.MUMBAI_HYBRID.value, LocationOption.REMOTE_INDIA.value]
        ),
        daily_application_limit=3,
    )
    db.add(pref)

    seed_fact = ProfileFact(
        profile_id=profile.id,
        category="education",
        fact_key="degree",
        encrypted_value=enc.encrypt("B.Tech Computer Science (Synthetic)"),
        source=FactSource.SYNTHETIC_SEED.value,
        status=FactStatus.VERIFIED.value,
    )
    db.add(seed_fact)
    record_audit(db, "PROFILE_SEEDED", "Seeded synthetic local profile and preferences")
    db.flush()
    return profile


def read_profile(db: Session, enc: EncryptionService) -> ProfileOut:
    profile = get_or_seed_profile(db, enc)
    contact = ContactInfo.model_validate_json(enc.decrypt(profile.encrypted_contact_json))
    return ProfileOut(
        owner_id=profile.owner_id,
        display_name=profile.display_name,
        contact=contact,
        is_synthetic=profile.is_synthetic,
        revision=profile.revision,
        updated_at=profile.updated_at,
    )


def update_profile(db: Session, enc: EncryptionService, payload: ProfileUpdate) -> ProfileOut:
    profile = get_or_seed_profile(db, enc)
    profile.display_name = payload.display_name
    profile.encrypted_contact_json = enc.encrypt(payload.contact.model_dump_json())
    profile.is_synthetic = payload.is_synthetic
    profile.revision += 1
    record_audit(db, "PROFILE_UPDATED", f"Updated profile to revision {profile.revision}")
    db.flush()
    return read_profile(db, enc)


def read_preferences(db: Session, enc: EncryptionService) -> PreferenceOut:
    profile = get_or_seed_profile(db, enc)
    pref = profile.preferences
    assert pref is not None
    return PreferenceOut(
        target_roles=[TargetRole(r) for r in pref.target_roles_csv.split(",") if r and r in [t.value for t in TargetRole]],
        min_stipend_amount=pref.min_stipend_amount,
        stipend_currency=pref.stipend_currency,
        stipend_period=StipendPeriod(pref.stipend_period),
        flag_unknown_stipend=pref.flag_unknown_stipend,
        allowed_locations=[
            LocationOption(loc) for loc in pref.allowed_locations_csv.split(",") if loc and loc in [l.value for l in LocationOption]
        ],
        daily_application_limit=pref.daily_application_limit,
        internship_duration=pref.internship_duration or "any",
        joining_availability=pref.joining_availability or "immediate",
        posting_freshness_days=pref.posting_freshness_days or 30,
        updated_at=pref.updated_at,
    )


def update_preferences(
    db: Session, enc: EncryptionService, payload: PreferenceUpdate
) -> PreferenceOut:
    profile = get_or_seed_profile(db, enc)
    pref = profile.preferences
    assert pref is not None
    pref.target_roles_csv = ",".join(r.value for r in payload.target_roles)
    pref.min_stipend_amount = payload.min_stipend_amount
    pref.stipend_currency = payload.stipend_currency
    pref.stipend_period = payload.stipend_period.value
    pref.flag_unknown_stipend = payload.flag_unknown_stipend
    pref.allowed_locations_csv = ",".join(loc.value for loc in payload.allowed_locations)
    pref.daily_application_limit = payload.daily_application_limit
    pref.internship_duration = payload.internship_duration or "any"
    pref.joining_availability = payload.joining_availability or "immediate"
    pref.posting_freshness_days = payload.posting_freshness_days or 30
    profile.revision += 1
    record_audit(db, "PREFERENCES_UPDATED", f"Updated preferences (revision {profile.revision})")
    db.flush()
    return read_preferences(db, enc)


def list_facts(db: Session, enc: EncryptionService) -> list[FactOut]:
    profile = get_or_seed_profile(db, enc)
    return [
        FactOut(
            id=f.id,
            category=f.category,
            fact_key=f.fact_key,
            value=enc.decrypt(f.encrypted_value),
            source=FactSource(f.source),
            status=FactStatus(f.status),
            updated_at=f.updated_at,
        )
        for f in profile.facts
    ]


def create_fact(db: Session, enc: EncryptionService, payload: FactCreate) -> FactOut:
    profile = get_or_seed_profile(db, enc)
    fact = ProfileFact(
        profile_id=profile.id,
        category=payload.category,
        fact_key=payload.fact_key,
        encrypted_value=enc.encrypt(payload.value),
        source=payload.source.value,
        status=payload.status.value,
    )
    db.add(fact)
    profile.revision += 1
    record_audit(db, "FACT_CREATED", f"Added fact {payload.category}/{payload.fact_key}")
    db.flush()
    return FactOut(
        id=fact.id,
        category=fact.category,
        fact_key=fact.fact_key,
        value=payload.value,
        source=payload.source,
        status=payload.status,
        updated_at=fact.updated_at,
    )


def delete_fact(db: Session, enc: EncryptionService, fact_id: int) -> bool:
    profile = get_or_seed_profile(db, enc)
    fact = db.scalar(
        select(ProfileFact).where(ProfileFact.id == fact_id, ProfileFact.profile_id == profile.id)
    )
    if fact is None:
        return False
    db.delete(fact)
    profile.revision += 1
    record_audit(db, "FACT_DELETED", f"Deleted fact id={fact_id}")
    db.flush()
    return True


def get_controls(db: Session) -> ControlStateOut:
    defaults = {"dry_run": True, "discovery_enabled": False, "outbound_kill_switch": True}
    rows = {s.key: s.value_bool for s in db.scalars(select(SystemSetting)).all()}
    return ControlStateOut(
        dry_run=rows.get("dry_run", defaults["dry_run"]),
        discovery_enabled=rows.get("discovery_enabled", defaults["discovery_enabled"]),
        outbound_kill_switch=rows.get("outbound_kill_switch", defaults["outbound_kill_switch"]),
    )


def set_control(db: Session, key: str, value: bool) -> ControlStateOut:
    row = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
    if row is None:
        row = SystemSetting(key=key, value_bool=value)
        db.add(row)
    else:
        row.value_bool = value
    record_audit(db, "CONTROL_CHANGED", f"Set {key}={value}")
    db.flush()
    return get_controls(db)


def set_text_control(db: Session, key: str, value: str) -> None:
    row = db.scalar(select(SystemSetting).where(SystemSetting.key == key))
    if row is None:
        row = SystemSetting(key=key, value_bool=False, value_text=value)
        db.add(row)
    else:
        row.value_text = value
    record_audit(db, "CONTROL_CHANGED", f"Set {key}={value}")
    db.flush()


def export_local_data(db: Session, enc: EncryptionService) -> str:
    data = {
        "profile": read_profile(db, enc).model_dump(mode="json"),
        "preferences": read_preferences(db, enc).model_dump(mode="json"),
        "facts": [f.model_dump(mode="json") for f in list_facts(db, enc)],
    }
    record_audit(db, "DATA_EXPORTED", "Exported local profile data")
    return json.dumps(data, indent=2)


def delete_local_data(db: Session) -> None:
    profile = db.scalar(select(Profile).where(Profile.owner_id == "local_user"))
    if profile is not None:
        db.delete(profile)
    record_audit(db, "DATA_DELETED", "Deleted local profile, preferences, and facts")
    db.flush()


def reconfigure_candidate_profile(
    db: Session, enc: EncryptionService, payload: ProfileReconfigureRequest
) -> ProfileOut:
    """Transactionally reconfigures real candidate profile:
    1. Creates a protected snapshot backup of current state.
    2. Overwrites display_name and encrypted contact details.
    3. Replaces or appends verified facts, preventing duplicates.
    4. Increments candidate revision (invalidating prior approvals).
    """
    profile = get_or_seed_profile(db, enc)

    # 1. Take a protected backup before destructive replacement
    existing_facts = list_facts(db, enc)
    facts_snapshot = [
        {"category": f.category, "fact_key": f.fact_key, "value": f.value, "status": f.status.value}
        for f in existing_facts
    ]
    backup = ProfileBackup(
        profile_id=profile.id,
        revision=profile.revision,
        display_name=profile.display_name,
        contact_json=profile.encrypted_contact_json,
        facts_json=json.dumps(facts_snapshot),
    )
    db.add(backup)

    # 2. Update profile personal info
    profile.display_name = payload.display_name.strip()
    profile.encrypted_contact_json = enc.encrypt(payload.contact.model_dump_json())
    profile.is_synthetic = False
    profile.revision += 1

    # 3. Handle facts
    if payload.replace_all_facts:
        for f_row in db.scalars(select(ProfileFact).where(ProfileFact.profile_id == profile.id)).all():
            db.delete(f_row)

    # Add verified facts, deduplicating by (category.lower(), fact_key.lower())
    seen_keys: set[tuple[str, str]] = set()
    if not payload.replace_all_facts:
        for f in existing_facts:
            seen_keys.add((f.category.lower().strip(), f.fact_key.lower().strip()))

    for new_f in payload.facts:
        key_tuple = (new_f.category.lower().strip(), new_f.fact_key.lower().strip())
        if key_tuple in seen_keys:
            continue
        seen_keys.add(key_tuple)
        db.add(
            ProfileFact(
                profile_id=profile.id,
                category=new_f.category.strip(),
                fact_key=new_f.fact_key.strip(),
                encrypted_value=enc.encrypt(new_f.value.strip()),
                source=new_f.source.value,
                status=new_f.status.value,
            )
        )

    record_audit(
        db,
        "PROFILE_RECONFIGURED",
        f"Reconfigured profile to revision {profile.revision} (synthetic=False, facts={len(payload.facts)})",
    )
    db.flush()
    return read_profile(db, enc)

