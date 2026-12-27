"""Every model is imported here so that Alembic can find all the tables."""

from app.models.academic import StudentCourse, StudentSemester, StudyPlan
from app.models.auth import BlacklistedToken, OtpCode
from app.models.base import Base
from app.models.career import CareerAnalysis, CareerRecommendation
from app.models.chat import ChatMessage, ChatSession, PopularQuestion
from app.models.job import InterviewAnswer, InterviewSession, Job, Resume, ResumeScore
from app.models.menu import Menu, RoleMenu, UserMenu
from app.models.resource import LearningResource, ResourceCategory, SocialLink
from app.models.task import Activity, RatingPoint, Task
from app.models.user import Department, Skill, StudentProfile, StudentSkill, User, UserSettings

__all__ = [
    "Activity",
    "Base",
    "BlacklistedToken",
    "CareerAnalysis",
    "CareerRecommendation",
    "ChatMessage",
    "ChatSession",
    "Department",
    "InterviewAnswer",
    "InterviewSession",
    "Job",
    "LearningResource",
    "Menu",
    "OtpCode",
    "PopularQuestion",
    "RatingPoint",
    "ResourceCategory",
    "Resume",
    "ResumeScore",
    "RoleMenu",
    "Skill",
    "SocialLink",
    "StudentCourse",
    "StudentProfile",
    "StudentSemester",
    "StudentSkill",
    "StudyPlan",
    "Task",
    "User",
    "UserMenu",
    "UserSettings",
]
