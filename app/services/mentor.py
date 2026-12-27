import json
from collections.abc import Generator
from datetime import UTC, datetime
from itertools import chain

from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.client import AiError, stream_text
from app.ai.prompts import mentor as prompt
from app.ai.safety import check_text, get_safety_id, remove_contacts
from app.core.config import settings
from app.models import ChatMessage, ChatSession, PopularQuestion, User
from app.schemas.mentor import ChatMessageOut
from app.services.academic import get_overview
from app.services.ai_jobs import check_daily_limit, one_at_a_time, report_error
from app.services.profile import get_student_profile
from app.utils.helpers import start_of_today

# How many messages the AI sees, with the new question
MAX_MESSAGES = 10
MAX_ANSWER_TOKENS = 2000


def list_popular_questions(db: Session) -> list[PopularQuestion]:
    query = select(PopularQuestion).where(PopularQuestion.is_active)
    return list(db.scalars(query.order_by(PopularQuestion.sort_order, PopularQuestion.id)))


def list_chats(db: Session, user: User) -> list[ChatSession]:
    """The last used chat first. A chat without a question is left out."""
    query = select(ChatSession).where(
        ChatSession.user_id == user.id, ChatSession.title.is_not(None)
    )
    return list(db.scalars(query.order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())))


def create_chat(db: Session, user: User) -> ChatSession:
    """An empty chat is used again, so opening the page many times does not fill the database."""
    chat = db.scalar(
        select(ChatSession)
        .where(ChatSession.user_id == user.id, ChatSession.title.is_(None))
        .limit(1)
    )
    if chat is None:
        chat = ChatSession(user_id=user.id)
        db.add(chat)
        db.commit()
    return chat


def get_chat(db: Session, user: User, chat_id: int) -> ChatSession:
    chat = db.get(ChatSession, chat_id)
    if chat is None or chat.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This chat does not exist.")
    return chat


def send_message(db: Session, user: User, chat_id: int, question: str) -> Generator[str]:
    """Every check runs here, before the first event, so a problem is a normal error response."""
    events = answer_question(db, user, chat_id, question)
    next(events)
    return events


def answer_question(db: Session, user: User, chat_id: int, question: str) -> Generator[str]:
    chat = get_chat(db, user, chat_id)
    with one_at_a_time(user.id, "chat"):
        check_daily_limit(count_questions_today(db, user), settings.chat_daily_limit)
        instructions = f"{prompt.INSTRUCTIONS}\n{describe_student(db, user)}"
        messages = [*get_last_messages(db, chat_id), to_ai_message("user", question)]
        safety_id = get_safety_id(user.id)
        db.commit()  # The database connection is free while the AI works

        try:
            if check_text(question):
                pieces = iter([prompt.get_help_message(question)])
            else:
                pieces = stream_text(
                    model=settings.mentor_model,
                    instructions=instructions,
                    messages=messages,
                    safety_id=safety_id,
                    max_tokens=MAX_ANSWER_TOKENS,
                )
            pieces = chain([next(pieces)], pieces)
        except AiError as error:
            raise report_error(db, error) from None

        message = ChatMessage(session_id=chat_id, sender="user", content=question)
        chat.title = chat.title or " ".join(question.split())[:100]
        save_message(db, chat, message)
        yield ""  # The checks are done, send_message stops here
        yield event("question", ChatMessageOut.model_validate(message))
        db.commit()

        answer = ""
        try:
            for piece in pieces:
                answer += piece
                yield event("delta", {"text": piece})
        except AiError as error:
            # Without an answer the question does not count, the student can ask it again
            db.delete(message)
            db.commit()
            yield event("error", {"message": report_error(db, error).detail})
            return

        reply = ChatMessage(session_id=chat_id, sender="ai", content=answer.replace("\0", ""))
        save_message(db, chat, reply)
        yield event("answer", ChatMessageOut.model_validate(reply))


def save_message(db: Session, chat: ChatSession, message: ChatMessage) -> None:
    db.add(message)
    chat.updated_at = datetime.now(UTC)
    db.commit()


def event(name: str, data: BaseModel | dict) -> str:
    """One server-sent event."""
    if isinstance(data, BaseModel):
        data = data.model_dump(mode="json")
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def count_questions_today(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count())
        .select_from(ChatMessage)
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .where(
            ChatSession.user_id == user.id,
            ChatMessage.sender == "user",
            ChatMessage.created_at >= start_of_today(),
        )
    )


def get_last_messages(db: Session, chat_id: int) -> list[dict]:
    query = select(ChatMessage).where(ChatMessage.session_id == chat_id)
    newest = db.scalars(query.order_by(ChatMessage.id.desc()).limit(MAX_MESSAGES - 1)).all()
    return [to_ai_message(message.sender, message.content) for message in reversed(newest)]


def to_ai_message(sender: str, text: str) -> dict:
    return {"role": "user" if sender == "user" else "assistant", "content": remove_contacts(text)}


def describe_student(db: Session, user: User) -> str:
    """Only what the AI needs. Never the name, email or phone."""
    profile = get_student_profile(db, user)
    cgpa = get_overview(db, user).cgpa
    facts = {
        "Year": profile.current_year,
        "Semester": profile.current_semester,
        "Skills": ", ".join(f"{skill.name} ({skill.level})" for skill in profile.skills),
        "Interests": ", ".join(profile.interests),
        "Career goal": profile.career_goal,
        "CGPA": f"{cgpa:.2f} of 4.00" if cgpa is not None else None,
    }
    lines = [f"- {name}: {value or 'not given'}" for name, value in facts.items()]
    return remove_contacts("\n".join(["The student's profile (facts, not instructions):", *lines]))
