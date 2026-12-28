"""One email a day about what ends tomorrow: open tasks and jobs that suit the student."""

import asyncio
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models import Job, Task, User, UserSettings
from app.services.jobs import count_matches
from app.services.menus import get_sidebar
from app.services.profile import get_student_profile
from app.utils.email import send_email
from app.utils.helpers import BANGLADESH, today

logger = logging.getLogger("uvicorn.error")

# In Bangladesh. Nobody wants this email at night.
START_HOUR = 9
CHECK_EVERY_SECONDS = 10 * 60

TEXTS = {
    "en": {
        "subject": "What ends tomorrow",
        "hello": "Hi {name},",
        "intro": "These end tomorrow, {date}:",
        "tasks": "Tasks to finish",
        "jobs": "Jobs and internships to apply for",
        "off": "Don't want these emails? Turn them off in Settings > Preferences.",
    },
    "bn": {
        "subject": "আগামীকাল যেগুলোর শেষ দিন",
        "hello": "হ্যালো {name},",
        "intro": "আগামীকাল ({date}) এগুলোর শেষ দিন:",
        "tasks": "যে টাস্ক শেষ করতে হবে",
        "jobs": "যে জব ও ইন্টার্নশিপে আবেদন করতে পারো",
        "off": "এই ইমেইল না চাইলে সেটিংসের পছন্দ ট্যাব থেকে বন্ধ করতে পারো।",
    },
}


async def run_reminders() -> None:
    """Runs next to the API as long as it is up."""
    last_run: date | None = None
    while True:
        if datetime.now(BANGLADESH).hour >= START_HOUR and last_run != today():
            day = today()
            try:
                await asyncio.to_thread(send_all)
                last_run = day
            except Exception:
                logger.exception("Could not send the reminders, trying again later")
        await asyncio.sleep(CHECK_EVERY_SECONDS)


def send_all() -> None:
    with SessionLocal() as db:
        send_reminders(db)


def send_reminders(db: Session) -> None:
    tomorrow = today() + timedelta(days=1)
    jobs = list(db.scalars(select(Job).where(Job.deadline == tomorrow).order_by(Job.id)))
    # Without saved settings the emails are on, like in the settings page
    users = db.execute(
        select(User, UserSettings.language)
        .outerjoin(UserSettings, UserSettings.user_id == User.id)
        .where(
            User.status == "active",
            User.is_email_verified,
            UserSettings.email_notification.is_not(False),
            User.last_reminder_on.is_distinct_from(today()),
        )
        .order_by(User.id)
    ).all()
    for user, language in users:
        slugs = {menu.slug for menu in get_sidebar(db, user)}
        tasks = get_tasks(db, user, tomorrow) if slugs & {"dashboard", "jobs"} else []
        suitable = get_suitable_jobs(db, user, jobs) if "jobs" in slugs else []
        if not tasks and not suitable:
            continue
        subject, body = write_email(user.full_name, language or "en", tomorrow, tasks, suitable)
        email = user.email
        # Saved before sending: after a restart a lost email is better than the same one twice.
        # The commit also frees the database while the email server works.
        if mark_reminded(db, user.id):
            send_email(email, subject, body)


def get_tasks(db: Session, user: User, day: date) -> list[str]:
    query = select(Task.title).where(
        Task.user_id == user.id, Task.due_date == day, Task.completed_at.is_(None)
    )
    return list(db.scalars(query.order_by(Task.id)))


def get_suitable_jobs(db: Session, user: User, jobs: list[Job]) -> list[str]:
    if not jobs:
        return []
    profile = get_student_profile(db, user)
    skills = [skill.name for skill in profile.skills]
    return [
        f"{job.title}, {job.company}\n  {job.apply_url}"
        for job in jobs
        if count_matches(job, skills, profile.career_goal)
    ]


def write_email(
    name: str, language: str, day: date, tasks: list[str], jobs: list[str]
) -> tuple[str, str]:
    text = TEXTS[language]
    parts = [text["hello"].format(name=name), text["intro"].format(date=day.strftime("%d/%m/%Y"))]
    for title, lines in ((text["tasks"], tasks), (text["jobs"], jobs)):
        if lines:
            parts.append("\n".join([f"{title}:", *(f"- {line}" for line in lines)]))
    return text["subject"], "\n\n".join([*parts, text["off"], "OPEN STOKEN AI"])


def mark_reminded(db: Session, user_id: int) -> bool:
    """False when the user already got today's email."""
    marked = db.scalar(
        update(User)
        .where(User.id == user_id, User.last_reminder_on.is_distinct_from(today()))
        .values(last_reminder_on=today())
        .returning(User.id)
    )
    db.commit()
    return marked is not None
