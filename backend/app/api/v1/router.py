"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1 import auth, recovery, schedule, tasks

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(tasks.router)
api_router.include_router(schedule.schedule_router)
api_router.include_router(schedule.proposals_router)
api_router.include_router(recovery.router)
