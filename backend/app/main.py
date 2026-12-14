import threading
import uuid
from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from app.config.settings import get_cors_origin_regex, get_cors_origins
from app.database.db import check_db_health
from app.database.indexes import ensure_indexes
from app.routes.ai_chat import router as ai_router
from app.routes.appointments import router as appointments_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.health_insights import router as health_router
from app.routes.notifications import router as notifications_router
from app.routes.reports import router as reports_router
from app.routes.skin import router as skin_router
from app.socket_server import sio
from app.utils.exceptions import AppError
from app.utils.logging_config import configure_logging, get_logger, request_id_ctx

configure_logging()
logger = get_logger("main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(
        target=ensure_indexes,
        daemon=True,
        name="mongo-indexes-init",
    ).start()
    yield


fastapi_app = FastAPI(
    title="MediCare AI - Backend",
    version="1.0.0",
    description="High-performance medical analysis and chat orchestration service.",
    lifespan=lifespan,
)

cors_origins = get_cors_origins()
cors_origin_regex = get_cors_origin_regex()
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


@fastapi_app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    token = request_id_ctx.set(req_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response
    finally:
        request_id_ctx.reset(token)


@fastapi_app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    logger.warning("Handled AppError [%s]: %s", exc.error_code, exc.user_message)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error_code": exc.error_code,
            "message": exc.user_message,
            "detail": exc.user_message,
        },
    )


@fastapi_app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    first_err = exc.errors()[0] if exc.errors() else {}
    msg = first_err.get("msg", "Invalid request payload.")
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error_code": "VALIDATION_ERROR",
            "message": msg,
            "detail": msg,
        },
    )


@fastapi_app.exception_handler(PyMongoError)
async def pymongo_exception_handler(_request: Request, exc: PyMongoError):
    logger.error("Database operation failed: %s", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={
            "success": False,
            "error_code": "DATABASE_ERROR",
            "message": "Database service is temporarily unavailable. Please try again shortly.",
            "detail": "Database service is temporarily unavailable. Please try again shortly.",
        },
    )


@fastapi_app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error_code": "INTERNAL_ERROR",
            "message": "An unexpected server error occurred. Please try again later.",
            "detail": "An unexpected server error occurred. Please try again later.",
        },
    )


@fastapi_app.get("/health")
async def health_check():
    db_ok = check_db_health()
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": "medicare-ai",
        "version": "1.0.0",
        "database": "connected" if db_ok else "unreachable",
    }


fastapi_app.include_router(ai_router, prefix="/ai", tags=["AI"])
fastapi_app.include_router(auth_router, prefix="/auth", tags=["Auth"])
fastapi_app.include_router(reports_router, prefix="/reports", tags=["Reports"])
fastapi_app.include_router(skin_router, prefix="/skin", tags=["Skin"])
fastapi_app.include_router(appointments_router, prefix="/appointments", tags=["Appointments"])
fastapi_app.include_router(dashboard_router, prefix="/dashboard", tags=["Dashboard"])
fastapi_app.include_router(notifications_router, prefix="/notifications", tags=["Notifications"])
fastapi_app.include_router(health_router, prefix="/health-insights", tags=["Health Insights"])


@fastapi_app.get("/")
def home():
    return {"message": "MediCare AI Backend Running"}


app = socketio.ASGIApp(sio, fastapi_app)
