from fastapi import APIRouter

from app.api.v1 import (
    academic,
    ai_jobs,
    auth,
    career,
    dashboard,
    jobs,
    mentor,
    menus,
    profile,
    resources,
    users,
)

# Each feature router is included here as its sprint is built.
api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(users.router)
api_router.include_router(menus.router)
api_router.include_router(dashboard.router)
api_router.include_router(academic.router)
api_router.include_router(academic.plans_router)
api_router.include_router(career.router)
api_router.include_router(mentor.router)
api_router.include_router(ai_jobs.router)
api_router.include_router(resources.router)
api_router.include_router(jobs.router)
