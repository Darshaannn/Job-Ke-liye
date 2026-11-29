from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes import api_router, health_router
from app.core.config import get_settings
from app.core.logging import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Enforce secure configuration at startup
    get_settings()
    from app.services.scheduler import start_scheduler, stop_scheduler
    start_scheduler()
    yield
    stop_scheduler()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()

    application = FastAPI(
        title="CareerPilot Local API",
        version="0.1.0",
        docs_url="/docs",
        redoc_url=None,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["X-CSRF-Token", "Content-Type"],
    )

    application.include_router(health_router)
    application.include_router(api_router)

    @application.exception_handler(SQLAlchemyError)
    async def sqlalchemy_error_handler(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        import logging

        msg = str(exc).lower()
        if "password authentication failed" in msg:
            category = "DATABASE_AUTH_FAILED"
        elif "connection" in msg and "failed" in msg:
            category = "DATABASE_CONNECTION_FAILED"
        elif "does not exist" in msg or "undefined" in msg:
            category = "MISSING_TABLE_OR_COLUMN"
        else:
            category = "DATABASE_QUERY_ERROR"

        logging.getLogger("careerpilot.db").error("Database error category=%s", category)
        return JSONResponse(
            status_code=503,
            content={
                "detail": {
                    "code": category,
                    "message": f"Database error ({category}). Check .env and run alembic upgrade head.",
                }
            },
        )

    return application


app = create_app()
