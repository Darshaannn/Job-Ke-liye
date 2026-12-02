"""Phase 5 Tracking and Automation Tests.

Tests ApplicationRecord lifecycle, status transitions, anti-fabrication enforcement,
follow-up reminder management, scheduler settings API, and periodic discovery logic.

All tests run against an in-memory SQLite DB (careerpilot_test isolation).
PostgreSQL-only operations (FOR UPDATE SKIP LOCKED) are mocked where needed.
"""

import pytest
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base
from app.models.tracking import (
    ApplicationRecord,
    ApplicationStatus,
    ApplicationStatusHistory,
    FollowUpReminder,
)
from app.models.matching import Job, Match
from app.models.outreach import Company
from app.models.foundation import Profile
from app.models.events import PersistedEvent
from app.models.discovery import Source
from app.services.tracking_service import (
    get_or_create_application_record,
    update_application_status,
    create_follow_up_reminder,
    list_follow_up_reminders,
    update_reminder_status,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def db_session():
    """In-memory SQLite session that includes ALL models for FK resolution."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


@pytest.fixture()
def sample_job(db_session):
    """A minimal Job record matching the actual Job model columns."""
    import uuid
    job = Job(
        canonical_hash=uuid.uuid4().hex,
        title="Backend Intern",
        company_name="TestCo",
        employment_type="internship",
        location_text="Remote",
        remote_scope="remote",
        work_arrangement="remote",
        country_eligibility="India",
        description_text="Python internship at TestCo.",
    )
    db_session.add(job)
    db_session.flush()
    return job


@pytest.fixture()
def sample_match(db_session, sample_job):
    """A Match linked to the sample job using actual Match model columns."""
    match = Match(
        job_id=sample_job.id,
        owner_id="local_user",
        profile_revision=1,
        eligibility_status="eligible",
        fit_score=0.85,
        explanation_json="{}",
    )
    db_session.add(match)
    db_session.flush()
    return match


# ---------------------------------------------------------------------------
# get_or_create_application_record
# ---------------------------------------------------------------------------

class TestGetOrCreateApplicationRecord:
    def test_creates_new_record(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        assert rec.id is not None
        assert rec.status == ApplicationStatus.SHORTLISTED.value
        assert rec.owner_id == "local_user"
        assert rec.job_id == sample_job.id

    def test_initial_history_entry_created(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        assert len(rec.history) == 1
        h = rec.history[0]
        assert h.from_status is None
        assert h.to_status == ApplicationStatus.SHORTLISTED.value
        assert h.actor == "user"

    def test_idempotent_second_call(self, db_session, sample_job):
        rec1 = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        rec2 = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        assert rec1.id == rec2.id

    def test_idempotent_does_not_duplicate_history(self, db_session, sample_job):
        get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        assert len(rec.history) == 1

    def test_match_id_stored(self, db_session, sample_job, sample_match):
        rec = get_or_create_application_record(
            db_session, job_id=sample_job.id, match_id=sample_match.id
        )
        db_session.commit()
        assert rec.match_id == sample_match.id


# ---------------------------------------------------------------------------
# update_application_status — valid transitions
# ---------------------------------------------------------------------------

class TestUpdateApplicationStatus:
    def test_valid_status_transition(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()

        updated = update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.PREPARING.value,
        )
        db_session.commit()
        assert updated.status == ApplicationStatus.PREPARING.value

    def test_history_appended_on_transition(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.PREPARING.value,
        )
        db_session.commit()
        # Initial creation + this transition
        assert len(rec.history) == 2
        h = rec.history[-1]
        assert h.from_status == ApplicationStatus.SHORTLISTED.value
        assert h.to_status == ApplicationStatus.PREPARING.value

    def test_notes_saved(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.PREPARING.value,
            notes="Working on cover letter",
        )
        db_session.commit()
        assert rec.notes == "Working on cover letter"

    def test_applied_user_reported_no_evidence_required(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        # Should succeed without evidence
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.APPLIED_USER_REPORTED.value,
        )
        db_session.commit()
        assert rec.status == ApplicationStatus.APPLIED_USER_REPORTED.value

    def test_all_valid_statuses_accepted(self, db_session, sample_job):
        import uuid
        for idx, status in enumerate(ApplicationStatus):
            # Fresh record for each status test to avoid conflicts
            job_copy = Job(
                canonical_hash=uuid.uuid4().hex,
                title=f"Job for {status.value}",
                company_name="TestCo",
                employment_type="internship",
                location_text="Remote",
                remote_scope="remote",
                work_arrangement="remote",
                country_eligibility="India",
                description_text="desc",
            )
            db_session.add(job_copy)
            db_session.flush()

            rec = get_or_create_application_record(db_session, job_id=job_copy.id, owner_id=f"user_{idx}")
            db_session.flush()

            if status == ApplicationStatus.CONFIRMED_APPLICATION:
                # Requires evidence; skip the no-evidence check here
                update_application_status(
                    db_session, rec.id, status.value, evidence="Ref#12345"
                )
            else:
                update_application_status(db_session, rec.id, status.value)
            db_session.flush()

    def test_invalid_status_raises(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        with pytest.raises(ValueError, match="Invalid application status"):
            update_application_status(
                db_session,
                record_id=rec.id,
                to_status="made_up_status",
            )

    def test_missing_record_raises(self, db_session):
        with pytest.raises(ValueError, match="Application record not found"):
            update_application_status(
                db_session,
                record_id=99999,
                to_status=ApplicationStatus.PREPARING.value,
            )

    def test_event_logged_on_transition(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.INTERVIEW.value,
        )
        db_session.commit()
        events = db_session.query(PersistedEvent).filter(
            PersistedEvent.event_type == "APPLICATION_STATUS_UPDATED"
        ).all()
        assert len(events) >= 1
        assert "INTERVIEW" in events[-1].summary or "Interview" in events[-1].summary


# ---------------------------------------------------------------------------
# Anti-fabrication enforcement
# ---------------------------------------------------------------------------

class TestAntiFabrication:
    def test_confirmed_application_requires_evidence(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        with pytest.raises(ValueError, match="Independently confirmed application"):
            update_application_status(
                db_session,
                record_id=rec.id,
                to_status=ApplicationStatus.CONFIRMED_APPLICATION.value,
                evidence=None,
            )

    def test_confirmed_application_empty_string_raises(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        with pytest.raises(ValueError, match="Independently confirmed application"):
            update_application_status(
                db_session,
                record_id=rec.id,
                to_status=ApplicationStatus.CONFIRMED_APPLICATION.value,
                evidence="   ",  # whitespace only
            )

    def test_confirmed_application_with_evidence_succeeds(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        updated = update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.CONFIRMED_APPLICATION.value,
            evidence="Greenhouse confirmation email: ref-98765",
        )
        db_session.commit()
        assert updated.status == ApplicationStatus.CONFIRMED_APPLICATION.value
        assert "98765" in updated.confirmation_evidence

    def test_evidence_stored_in_history(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.CONFIRMED_APPLICATION.value,
            evidence="ATS ref#XYZ",
        )
        db_session.commit()
        h = rec.history[-1]
        assert "XYZ" in h.evidence


# ---------------------------------------------------------------------------
# Auto-follow-up reminder on application submission
# ---------------------------------------------------------------------------

class TestAutoFollowUpOnApplication:
    def test_follow_up_created_on_applied_user_reported(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.APPLIED_USER_REPORTED.value,
        )
        db_session.commit()
        reminders = list_follow_up_reminders(db_session, owner_id="local_user")
        assert len(reminders) >= 1
        r = reminders[0]
        assert r.application_record_id == rec.id
        assert r.status == "pending"

    def test_follow_up_due_in_5_days(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        before = datetime.now(UTC)
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.APPLIED_USER_REPORTED.value,
        )
        db_session.commit()
        reminders = list_follow_up_reminders(db_session)
        assert len(reminders) >= 1
        due = reminders[0].due_at
        # SQLite strips timezone info; normalize both to naive UTC for comparison
        if due.tzinfo is not None:
            due_naive = due.replace(tzinfo=None)
        else:
            due_naive = due
        before_naive = before.replace(tzinfo=None)
        assert timedelta(days=4, hours=23) <= (due_naive - before_naive) <= timedelta(days=5, hours=1)

    def test_follow_up_created_on_confirmed_application(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        update_application_status(
            db_session,
            record_id=rec.id,
            to_status=ApplicationStatus.CONFIRMED_APPLICATION.value,
            evidence="Ref#1234",
        )
        db_session.commit()
        reminders = list_follow_up_reminders(db_session)
        assert any(r.application_record_id == rec.id for r in reminders)


# ---------------------------------------------------------------------------
# create_follow_up_reminder
# ---------------------------------------------------------------------------

class TestCreateFollowUpReminder:
    def test_basic_creation(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        due = datetime.now(UTC) + timedelta(days=7)
        reminder = create_follow_up_reminder(
            db=db_session,
            application_record_id=rec.id,
            due_at=due,
            reason="Check application status",
        )
        db_session.commit()
        assert reminder.id is not None
        assert reminder.status == "pending"
        assert reminder.reason == "Check application status"

    def test_standalone_reminder_no_application(self, db_session):
        """Reminder can be created without linking to any application."""
        due = datetime.now(UTC) + timedelta(days=3)
        reminder = create_follow_up_reminder(
            db=db_session,
            due_at=due,
            reason="Research company before applying",
        )
        db_session.commit()
        assert reminder.id is not None
        assert reminder.application_record_id is None

    def test_notes_stored(self, db_session):
        due = datetime.now(UTC) + timedelta(days=2)
        reminder = create_follow_up_reminder(
            db=db_session,
            due_at=due,
            reason="Follow up",
            notes="Send via LinkedIn",
        )
        db_session.commit()
        assert reminder.notes == "Send via LinkedIn"


# ---------------------------------------------------------------------------
# list_follow_up_reminders
# ---------------------------------------------------------------------------

class TestListFollowUpReminders:
    def _make_reminder(self, db, status, days_ahead=7):
        due = datetime.now(UTC) + timedelta(days=days_ahead)
        r = create_follow_up_reminder(db=db, due_at=due, reason=f"Reminder ({status})")
        r.status = status
        db.flush()
        return r

    def test_list_all(self, db_session):
        self._make_reminder(db_session, "pending")
        self._make_reminder(db_session, "completed")
        self._make_reminder(db_session, "dismissed")
        db_session.commit()
        all_reminders = list_follow_up_reminders(db_session)
        assert len(all_reminders) == 3

    def test_filter_by_pending(self, db_session):
        self._make_reminder(db_session, "pending")
        self._make_reminder(db_session, "completed")
        db_session.commit()
        pending = list_follow_up_reminders(db_session, status="pending")
        assert all(r.status == "pending" for r in pending)
        assert len(pending) == 1

    def test_filter_by_completed(self, db_session):
        self._make_reminder(db_session, "pending")
        self._make_reminder(db_session, "completed")
        self._make_reminder(db_session, "completed")
        db_session.commit()
        completed = list_follow_up_reminders(db_session, status="completed")
        assert len(completed) == 2

    def test_ordered_by_due_date_asc(self, db_session):
        self._make_reminder(db_session, "pending", days_ahead=10)
        self._make_reminder(db_session, "pending", days_ahead=2)
        self._make_reminder(db_session, "pending", days_ahead=5)
        db_session.commit()
        reminders = list_follow_up_reminders(db_session, status="pending")
        dues = [r.due_at for r in reminders]
        assert dues == sorted(dues)

    def test_owner_isolation(self, db_session):
        """Reminders belonging to a different owner must not appear."""
        due = datetime.now(UTC) + timedelta(days=1)
        r = FollowUpReminder(owner_id="other_user", due_at=due, reason="Other user reminder", status="pending")
        db_session.add(r)
        db_session.commit()
        mine = list_follow_up_reminders(db_session, owner_id="local_user")
        assert all(x.owner_id == "local_user" for x in mine)


# ---------------------------------------------------------------------------
# update_reminder_status
# ---------------------------------------------------------------------------

class TestUpdateReminderStatus:
    def test_mark_completed(self, db_session):
        due = datetime.now(UTC) + timedelta(days=5)
        r = create_follow_up_reminder(db=db_session, due_at=due, reason="Test")
        db_session.commit()
        updated = update_reminder_status(db_session, reminder_id=r.id, status="completed")
        db_session.commit()
        assert updated.status == "completed"

    def test_mark_dismissed(self, db_session):
        due = datetime.now(UTC) + timedelta(days=5)
        r = create_follow_up_reminder(db=db_session, due_at=due, reason="Test")
        db_session.commit()
        updated = update_reminder_status(db_session, reminder_id=r.id, status="dismissed")
        db_session.commit()
        assert updated.status == "dismissed"

    def test_invalid_status_raises(self, db_session):
        due = datetime.now(UTC) + timedelta(days=5)
        r = create_follow_up_reminder(db=db_session, due_at=due, reason="Test")
        db_session.commit()
        with pytest.raises(ValueError, match="Invalid reminder status"):
            update_reminder_status(db_session, reminder_id=r.id, status="fake_status")

    def test_missing_reminder_raises(self, db_session):
        with pytest.raises(ValueError, match="Reminder not found"):
            update_reminder_status(db_session, reminder_id=99999, status="completed")

    def test_notes_updated(self, db_session):
        due = datetime.now(UTC) + timedelta(days=5)
        r = create_follow_up_reminder(db=db_session, due_at=due, reason="Test")
        db_session.commit()
        update_reminder_status(db_session, reminder_id=r.id, status="completed", notes="Received response")
        db_session.commit()
        assert r.notes == "Received response"


# ---------------------------------------------------------------------------
# ApplicationStatus enum completeness
# ---------------------------------------------------------------------------

class TestApplicationStatusEnum:
    def test_all_13_statuses_defined(self):
        expected = {
            "Shortlisted",
            "Preparing",
            "Ready for application",
            "Manual handoff",
            "Applied - user reported",
            "Independently confirmed application",
            "Contacted",
            "Response received",
            "Assessment",
            "Interview",
            "Employer rejection",
            "Offer",
            "Closed",
        }
        actual = {s.value for s in ApplicationStatus}
        assert actual == expected, f"Missing: {expected - actual}, Extra: {actual - expected}"

    def test_confirmed_application_value(self):
        assert ApplicationStatus.CONFIRMED_APPLICATION == "Independently confirmed application"

    def test_all_statuses_are_strings(self):
        for s in ApplicationStatus:
            assert isinstance(s, str)


# ---------------------------------------------------------------------------
# Scheduler settings — via mocked service layer
# ---------------------------------------------------------------------------

class TestSchedulerSettings:
    """
    Tests check_and_trigger_scheduled_discovery logic using a mocked DB session.
    The scheduler interacts with SystemSetting keys — these tests verify the
    guard conditions without requiring a real PostgreSQL connection.
    enqueue_task is called via discovery_service, so we patch that module.
    """

    def test_check_trigger_no_schedule_when_disabled(self):
        """check_and_trigger_scheduled_discovery should do nothing when disabled."""
        from app.services.scheduler import check_and_trigger_scheduled_discovery

        mock_db = MagicMock()
        # Simulate SystemSetting lookup returning disabled (value_bool=False)
        mock_setting = MagicMock()
        mock_setting.value_bool = False
        mock_db.scalar.return_value = mock_setting

        with patch("app.services.discovery_service.enqueue_task") as mock_enqueue:
            check_and_trigger_scheduled_discovery(mock_db)
            mock_enqueue.assert_not_called()

    def test_check_trigger_no_schedule_when_key_missing(self):
        """check_and_trigger_scheduled_discovery should do nothing if key not set."""
        from app.services.scheduler import check_and_trigger_scheduled_discovery

        mock_db = MagicMock()
        mock_db.scalar.return_value = None  # No setting found

        with patch("app.services.discovery_service.enqueue_task") as mock_enqueue:
            check_and_trigger_scheduled_discovery(mock_db)
            mock_enqueue.assert_not_called()

    def test_check_trigger_enqueues_when_enabled_and_due(self):
        """When enabled and last run is old enough, a new task is enqueued.

        check_and_trigger_scheduled_discovery makes 4 sequential scalar() calls:
          1. scheduled_discovery_enabled  → value_bool=True
          2. scheduled_discovery_frequency → value_text='daily'
          3. last_scheduled_discovery_at  → value_text=<25h ago ISO>
          4. active Task check             → None (no running task)
        """
        from app.services.scheduler import check_and_trigger_scheduled_discovery

        mock_db = MagicMock()

        # Build responses in call order using side_effect list
        old_dt = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
        enabled_mock = MagicMock(); enabled_mock.value_bool = True
        freq_mock = MagicMock(); freq_mock.value_text = "daily"
        last_run_mock = MagicMock(); last_run_mock.value_text = old_dt

        mock_db.scalar.side_effect = [enabled_mock, freq_mock, last_run_mock, None, None]

        plat_mock = MagicMock(); plat_mock.platform_id = "internshala"; plat_mock.enabled = True
        with patch("app.services.discovery_service.enqueue_task") as mock_enqueue, \
             patch("app.services.profile_service.set_text_control"), \
             patch("app.services.platform_service.ensure_platforms_seeded", return_value=[plat_mock]), \
             patch("app.services.scheduler.PersistedEvent"):
            check_and_trigger_scheduled_discovery(mock_db)
            mock_enqueue.assert_called_once()

    def test_check_trigger_skips_when_task_already_running(self):
        """Should not enqueue if a discovery task is already pending/running."""
        from app.services.scheduler import check_and_trigger_scheduled_discovery

        mock_db = MagicMock()

        def scalar_side_effect(stmt):
            stmt_str = str(stmt)
            if "scheduled_discovery_enabled" in stmt_str:
                s = MagicMock(); s.value_bool = True; return s
            elif "scheduled_discovery_frequency" in stmt_str:
                s = MagicMock(); s.value_text = "daily"; return s
            elif "last_scheduled_discovery_at" in stmt_str:
                old = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
                s = MagicMock(); s.value_text = old; return s
            else:
                # Return a fake running task (non-None → task already active)
                return MagicMock()

        mock_db.scalar.side_effect = scalar_side_effect

        with patch("app.services.discovery_service.enqueue_task") as mock_enqueue:
            check_and_trigger_scheduled_discovery(mock_db)
            mock_enqueue.assert_not_called()


# ---------------------------------------------------------------------------
# ApplicationRecord — multiple owners / isolation
# ---------------------------------------------------------------------------

class TestApplicationRecordIsolation:
    def test_separate_owners_separate_records(self, db_session, sample_job):
        rec1 = get_or_create_application_record(db_session, job_id=sample_job.id, owner_id="user_a")
        rec2 = get_or_create_application_record(db_session, job_id=sample_job.id, owner_id="user_b")
        db_session.commit()
        assert rec1.id != rec2.id

    def test_status_change_does_not_affect_other_owner(self, db_session, sample_job):
        rec1 = get_or_create_application_record(db_session, job_id=sample_job.id, owner_id="user_a")
        rec2 = get_or_create_application_record(db_session, job_id=sample_job.id, owner_id="user_b")
        db_session.commit()

        update_application_status(db_session, rec1.id, ApplicationStatus.INTERVIEW.value)
        db_session.commit()

        assert rec1.status == ApplicationStatus.INTERVIEW.value
        assert rec2.status == ApplicationStatus.SHORTLISTED.value


# ---------------------------------------------------------------------------
# History immutability (guard against direct edits)
# ---------------------------------------------------------------------------

class TestHistoryImmutability:
    def test_history_entries_accumulate(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()

        for status in [
            ApplicationStatus.PREPARING,
            ApplicationStatus.READY_FOR_APPLICATION,
            ApplicationStatus.MANUAL_HANDOFF,
            ApplicationStatus.APPLIED_USER_REPORTED,
        ]:
            update_application_status(db_session, rec.id, status.value)
        db_session.commit()

        # 1 (creation) + 4 transitions = 5 history entries, plus possibly a reminder follow-up
        # We only check that at least 5 entries exist
        assert len(rec.history) >= 5

    def test_history_records_from_to(self, db_session, sample_job):
        rec = get_or_create_application_record(db_session, job_id=sample_job.id)
        db_session.commit()
        update_application_status(db_session, rec.id, ApplicationStatus.INTERVIEW.value)
        db_session.commit()

        h = rec.history[-1]
        assert h.from_status == ApplicationStatus.SHORTLISTED.value
        assert h.to_status == ApplicationStatus.INTERVIEW.value
