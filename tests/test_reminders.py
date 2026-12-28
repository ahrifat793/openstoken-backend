import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import Job, Skill, StudentProfile, StudentSkill, Task, UserSettings
from app.services import menus, reminders
from app.services.reminders import send_reminders
from app.utils.helpers import BANGLADESH, today

TOMORROW = today() + timedelta(days=1)


@pytest.fixture
def student(db: Session, make_user):
    """Knows Python and has one open task that ends tomorrow."""
    user, _ = make_user()
    skill = db.query(Skill).filter_by(name="Python").one()
    db.add_all(
        [
            StudentProfile(user_id=user.id),
            StudentSkill(user_id=user.id, skill_id=skill.id),
            Task(user_id=user.id, title="Read chapter 1", category="study", due_date=TOMORROW),
        ]
    )
    db.commit()
    return user


def add_job(db: Session, title: str, **values) -> None:
    defaults = {"company": "Foodi", "type": "job", "apply_url": "https://foodi.com/job"}
    db.add(Job(title=title, **(defaults | {"deadline": TOMORROW} | values)))
    db.commit()


def save_settings(db: Session, user, **values) -> None:
    db.add(UserSettings(user_id=user.id, **values))
    db.commit()


def test_only_what_ends_tomorrow_and_suits_the_student(db: Session, student, emails):
    add_job(db, "Python developer")
    add_job(db, "Python later", deadline=TOMORROW + timedelta(days=1))
    add_job(db, "Python today", deadline=today())
    add_job(db, "Accountant")
    for title, values in {
        "Today": {"due_date": today()},
        "No date": {},
        "Done": {"due_date": TOMORROW, "completed_at": datetime.now(BANGLADESH)},
    }.items():
        db.add(Task(user_id=student.id, title=title, category="study", **values))
    db.commit()

    send_reminders(db)
    [(to, subject, body)] = emails
    assert (to, subject) == ("someone@seu.edu.bd", "What ends tomorrow")
    assert "- Read chapter 1\n" in body
    assert "- Python developer, Foodi\n  https://foodi.com/job" in body
    assert TOMORROW.strftime("%d/%m/%Y") in body
    for other in ("Python later", "Python today", "Accountant", "Today", "No date", "Done"):
        assert other not in body


def test_once_a_day(db: Session, student, emails):
    send_reminders(db)
    add_job(db, "Python developer")
    send_reminders(db)
    assert len(emails) == 1
    student.last_reminder_on = today() - timedelta(days=1)
    db.commit()
    send_reminders(db)
    assert len(emails) == 2


def test_two_servers_at_the_same_moment_send_one(db: Session, student):
    assert reminders.mark_reminded(db, student.id)
    assert not reminders.mark_reminded(db, student.id)


def test_nothing_to_say(db: Session, make_user, emails):
    user, _ = make_user()
    add_job(db, "Accountant")
    send_reminders(db)
    assert emails == []
    # Something that comes up later today can still be sent
    assert user.last_reminder_on is None


def test_switch(db: Session, student, emails):
    save_settings(db, student, email_notification=False)
    send_reminders(db)
    assert emails == []
    db.query(UserSettings).update({"email_notification": True})
    db.commit()
    send_reminders(db)
    assert len(emails) == 1


@pytest.mark.parametrize("change", [{"status": "inactive"}, {"is_email_verified": False}])
def test_closed_accounts(db: Session, student, emails, change):
    for field, value in change.items():
        setattr(student, field, value)
    db.commit()
    send_reminders(db)
    assert emails == []


def test_bangla(db: Session, student, emails):
    save_settings(db, student, language="bn")
    add_job(db, "Python developer")
    send_reminders(db)
    [(_, subject, body)] = emails
    assert subject == "আগামীকাল যেগুলোর শেষ দিন"
    assert "যে টাস্ক শেষ করতে হবে:\n- Read chapter 1" in body
    assert "tomorrow" not in body


@pytest.mark.parametrize(
    ("closed", "has_task", "has_job"),
    [({"jobs"}, True, False), ({"dashboard"}, True, True), ({"jobs", "dashboard"}, False, False)],
)
def test_closed_menus(
    db: Session, student, emails, monkeypatch: pytest.MonkeyPatch, closed, has_task, has_job
):
    add_job(db, "Python developer")
    monkeypatch.setattr(
        reminders,
        "get_sidebar",
        lambda *args: [menu for menu in menus.get_sidebar(*args) if menu.slug not in closed],
    )
    send_reminders(db)
    text = "".join(body for _, _, body in emails)
    assert ("Read chapter 1" in text, "Python developer" in text) == (has_task, has_job)


@pytest.mark.parametrize(("hour", "runs"), [(8, 0), (9, 1)])
def test_clock(monkeypatch: pytest.MonkeyPatch, hour, runs):
    """Not at night, and after a problem it tries again but never twice after a success."""
    calls, waits = [], []

    class Clock:
        @staticmethod
        def now(zone):
            return datetime(2027, 1, 5, hour, tzinfo=zone)

    def send_all():
        calls.append(1)
        if len(calls) == 1:
            raise OSError("The database is away")

    async def wait(seconds):
        waits.append(seconds)
        if len(waits) == 4:
            raise asyncio.CancelledError

    monkeypatch.setattr(reminders, "datetime", Clock)
    monkeypatch.setattr(reminders, "send_all", send_all)
    monkeypatch.setattr(reminders.asyncio, "sleep", wait)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(reminders.run_reminders())
    assert len(calls) == 2 * runs
