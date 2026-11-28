import json
import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError, TimeoutError
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect

from app.api import router
from app.config import settings
from app.coordination import redis_client
from app.db import engine
from app.observability import database_ready, router as observability
from app.security import Problem

config = settings()
log = logging.getLogger("eventflow")
log.setLevel(config.log_level)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(message)s"))
log.addHandler(handler)
log.propagate = False


@asynccontextmanager
async def lifespan(app):
    yield
    await engine.dispose()
    client = redis_client()
    if client is not None:
        await client.aclose()


app = FastAPI(title=config.app_name, version="1.0", lifespan=lifespan)


def failure(request, status, code, message):
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "request_id": request.state.request_id,
            }
        },
        status,
    )


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = uuid4().hex
    started = time.perf_counter()
    try:
        if request.method in {"POST", "PUT", "PATCH"}:
            chunks = bytearray()
            async for chunk in request.stream():
                if len(chunks) + len(chunk) > config.max_request_bytes:
                    response = failure(
                        request,
                        413,
                        "REQUEST_TOO_LARGE",
                        "Request exceeds the configured limit.",
                    )
                    break
                chunks.extend(chunk)
            else:
                request._body = bytes(chunks)
                response = await call_next(request)
        else:
            response = await call_next(request)
    except ClientDisconnect:
        response = failure(
            request, 400, "REQUEST_INTERRUPTED", "Request body was interrupted."
        )
    except Exception as exc:
        log.error(
            json.dumps(
                {
                    "event": "internal_error",
                    "type": type(exc).__name__,
                    "request_id": request.state.request_id,
                }
            )
        )
        response = failure(
            request, 500, "INTERNAL_ERROR", "The request could not be completed."
        )
    response.headers["X-Request-ID"] = request.state.request_id
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    route = request.scope.get("route")
    log.info(
        json.dumps(
            {
                "event": "request",
                "request_id": request.state.request_id,
                "method": request.method,
                "route": getattr(route, "path", None),
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        )
    )
    return response


@app.exception_handler(Problem)
async def problem_handler(request, exc):
    return failure(request, exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc):
    fields = sorted(
        {
            str(error["loc"][1])
            for error in exc.errors()
            if len(error["loc"]) > 1
            and error["loc"][1]
            in {
                "email",
                "password",
                "full_name",
                "name",
                "slug",
                "url",
                "status",
                "payload",
                "event_type",
                "source",
                "expires_at",
                "timeout_seconds",
                "start",
                "end",
                "limit",
                "offset",
                "role",
            }
        }
    )
    suffix = f" Check {', '.join(fields)}." if fields else ""
    return failure(
        request, 422, "VALIDATION_ERROR", "Request validation failed." + suffix
    )


@app.exception_handler(IntegrityError)
async def conflict_handler(request, exc):
    if getattr(exc.orig, "sqlstate", "") in {"23503", "23505"}:
        return failure(
            request,
            409,
            "RESOURCE_CONFLICT",
            "The operation conflicts with existing records.",
        )
    return failure(
        request, 422, "DATA_CONSTRAINT", "The operation violates a data constraint."
    )


@app.exception_handler(HTTPException)
async def http_handler(request, exc):
    return failure(
        request, exc.status_code, "HTTP_ERROR", "The request could not be completed."
    )


@app.exception_handler(OSError)
@app.exception_handler(TimeoutError)
@app.exception_handler(OperationalError)
@app.exception_handler(DBAPIError)
async def database_handler(request, exc):
    return failure(
        request, 503, "SERVICE_UNAVAILABLE", "A required service is unavailable."
    )


@app.get("/health/live")
async def live():
    return {"status": "operational"}


@app.get("/health/ready")
async def ready(request: Request):
    if not await database_ready():
        return failure(
            request, 503, "SERVICE_UNAVAILABLE", "A required service is unavailable."
        )
    return {"status": "operational"}


app.include_router(router, prefix="/api/v1")
app.include_router(observability, prefix="/api/v1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-EventFlow-Environment"],
    expose_headers=["X-Request-ID"],
)
