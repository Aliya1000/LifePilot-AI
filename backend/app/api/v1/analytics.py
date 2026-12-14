"""Authenticated Productivity Intelligence endpoints (strictly read-only)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.analytics import (
    ProductivityAnalyticsResponse,
    ProductivityOverviewResponse,
)
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Productivity Analytics"])


@router.get(
    "/productivity",
    response_model=ProductivityAnalyticsResponse,
    status_code=status.HTTP_200_OK,
)
def get_productivity_analytics(
    start_date: date | None = Query(
        default=None,
        description="Inclusive local start date (YYYY-MM-DD) in reporting timezone.",
    ),
    end_date: date | None = Query(
        default=None,
        description="Inclusive local end date (YYYY-MM-DD) in reporting timezone.",
    ),
    timezone: str | None = Query(
        default=None,
        description="Optional IANA timezone override (defaults to user preference).",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductivityAnalyticsResponse:
    """Return full deterministic productivity analytics without mutating DB records."""
    result = analytics_service.get_productivity_analytics(
        db,
        current_user.id,
        start_date=start_date,
        end_date=end_date,
        timezone_override=timezone,
    )
    return ProductivityAnalyticsResponse.model_validate(result)


@router.get(
    "/overview",
    response_model=ProductivityOverviewResponse,
    status_code=status.HTTP_200_OK,
)
def get_productivity_overview(
    start_date: date | None = Query(
        default=None,
        description="Inclusive local start date (YYYY-MM-DD) in reporting timezone.",
    ),
    end_date: date | None = Query(
        default=None,
        description="Inclusive local end date (YYYY-MM-DD) in reporting timezone.",
    ),
    timezone: str | None = Query(
        default=None,
        description="Optional IANA timezone override (defaults to user preference).",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductivityOverviewResponse:
    """Return concise dashboard KPIs and top insights without mutating DB records."""
    result = analytics_service.get_productivity_overview(
        db,
        current_user.id,
        start_date=start_date,
        end_date=end_date,
        timezone_override=timezone,
    )
    return ProductivityOverviewResponse.model_validate(result)
