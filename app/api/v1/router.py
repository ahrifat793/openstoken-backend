from fastapi import APIRouter

from app.api.v1 import auth, menus, profile, users

# Each feature router is included here as its sprint is built.
api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(users.router)
api_router.include_router(menus.router)
