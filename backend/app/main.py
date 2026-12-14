"""FastAPI application entry point for LifePilot AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix="/api/v1")

    @application.get("/", tags=["System"])
    def read_root() -> dict[str, str]:
        """Root endpoint confirming the API server is running."""
        return {
            "app": settings.app_name,
            "version": settings.app_version,
            "status": "running",
            "docs": "/docs",
        }

    @application.get("/health", tags=["System"])
    def health_check() -> dict[str, str]:
        """Health check endpoint for local checks and deployment probes."""
        return {
            "status": "ok",
            "service": settings.app_name,
            "environment": settings.environment,
        }

    return application


app = create_app()
