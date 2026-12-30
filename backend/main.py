"""FastAPI Production Backend for Multi-Agent AI Research & Visual Blog Studio.

Provides:
- Passwordless Email OTP authentication & HttpOnly cookie sessions.
- Exact-match CSRF Origin/Referer verification & CORS middleware.
- REST endpoints for articles, revisions, diffs, and LLMOps telemetry.
- Healthcheck endpoint with live TiDB status verification.
- Static serving for Next.js 15 production UI.
- Per-IP rate limiting on all API endpoints.
"""

from __future__ import annotations

import collections
import logging
import os
import sys
import time
import threading
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Dict, Any, Optional, Deque
from urllib.parse import urlsplit

# Ensure project root is always first on sys.path across all platforms/runners
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# Load .env before any auth/build configuration is resolved. Existing process
# environment variables always win (override=False), so tests/CI keep control.
try:  # pragma: no cover - exercised implicitly at import time
    from dotenv import load_dotenv

    load_dotenv(override=False)
except Exception:  # pragma: no cover - dotenv is a declared dependency
    logging.getLogger(__name__).warning("python-dotenv unavailable; relying on process environment only.")

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import database as db
from auth.config import load_auth_config
from backend.routes import auth, articles, revisions, telemetry, research, visuals, documents

logger = logging.getLogger(__name__)

# Allowed Origins for CORS / CSRF. Hosted frontend origins must be configured
# explicitly; trusting every tenant on a shared hosting domain is unsafe.
_IS_PRODUCTION = (
    os.getenv("ENVIRONMENT", "").strip().lower() in {"production", "prod"}
    or bool(os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID"))
)
ALLOWED_ORIGINS = [] if _IS_PRODUCTION else [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]
# The Render blueprint declares this exact service name. Other Render origins
# must come from RENDER_EXTERNAL_URL or FRONTEND_ORIGIN below.
ALLOWED_ORIGINS.append("https://research-and-blog-studio.onrender.com")
custom_origin = os.getenv("FRONTEND_ORIGIN")
if custom_origin:
    for orig in custom_origin.split(","):
        orig_clean = orig.strip().rstrip("/")
        if orig_clean and orig_clean not in ALLOWED_ORIGINS:
            ALLOWED_ORIGINS.append(orig_clean)

render_external_url = os.getenv("RENDER_EXTERNAL_URL")
if render_external_url:
    render_clean = render_external_url.strip().rstrip("/")
    if render_clean and render_clean not in ALLOWED_ORIGINS:
        ALLOWED_ORIGINS.append(render_clean)


def _normalize_origin(value: str) -> Optional[str]:
    """Normalize a URL/Origin header to a comparable `scheme://host:port` form.

    Returns None for anything that is not a valid http(s) origin (e.g. the
    literal `null` origin sent by sandboxed iframes, or malformed ports such as
    `http://localhost:3000.evil.com`).
    """
    if not value:
        return None
    try:
        parts = urlsplit(value.strip())
        scheme = (parts.scheme or "").lower()
        if scheme not in ("http", "https"):
            return None
        hostname = parts.hostname
        if not hostname:
            return None
        port = parts.port  # may raise ValueError for malformed netloc
    except ValueError:
        return None

    default_port = 443 if scheme == "https" else 80
    return f"{scheme}://{hostname.lower()}:{port or default_port}"


def _normalize_host_header(host_header: str, scheme: str) -> Optional[str]:
    """Build the request's own origin from the Host header for a given scheme."""
    if not host_header:
        return None
    try:
        parts = urlsplit(f"//{host_header.strip()}")
        hostname = parts.hostname
        if not hostname:
            return None
        port = parts.port
    except ValueError:
        return None

    default_port = 443 if scheme == "https" else 80
    return f"{scheme}://{hostname.lower()}:{port or default_port}"


def _origin_is_allowed(candidate: str, host_header: Optional[str]) -> bool:
    """Return True only for this host or an explicitly configured exact origin."""
    normalized = _normalize_origin(candidate)
    if normalized is None:
        return False

    # Match the actual request Host. Do not trust an arbitrary X-Forwarded-Host
    # supplied by the client for CSRF authorization.
    if host_header:
        for scheme in ("http", "https"):
            if normalized == _normalize_host_header(host_header, scheme):
                return True

    # Check explicit allowlist entries using exact normalized origins.
    for allowed in ALLOWED_ORIGINS:
        if normalized == _normalize_origin(allowed):
            return True

    return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate configuration, initialize schema, and recover interrupted jobs."""
    if os.getenv("RESEARCH_WORKER_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}:
        if not os.getenv("TIDB_HOST"):
            raise RuntimeError("RESEARCH_WORKER_MODE requires shared TiDB credentials on the API service.")
    # 1. Fail fast on insecure/incomplete authentication configuration instead of
    #    letting the first request crash mid-login.
    try:
        load_auth_config()
        logger.info("Authentication configuration validated.")
    except ValueError as exc:
        logger.critical("Invalid authentication configuration; refusing to start: %s", exc)
        raise

    # 2. Initialize database tables and schema migrations.
    try:
        db.init_db()
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.error(f"Database initialization error on startup: {e}")

    # 3. Mark expired worker leases as interrupted. Pending work remains in the
    #    durable queue for the dedicated worker process to claim.
    recover_interrupted_jobs = getattr(db, "recover_interrupted_jobs", None)
    if recover_interrupted_jobs is None:
        logger.warning(
            "db.recover_interrupted_jobs() is unavailable; interrupted research jobs will not be recovered."
        )
    else:
        try:
            recovered = recover_interrupted_jobs(stale_after_seconds=120, resume_checkpointed=True)
            logger.info("Recovered interrupted research jobs: %s", recovered)
        except Exception as e:
            logger.error(f"Failed to recover interrupted research jobs: {e}")

    # 4. Optional embedded background worker so queued research jobs execute even
    #    on single-service deployments (e.g., Render free tier or local dev without
    #    a separate `python worker.py` process). Safe alongside external workers
    #    because _execute_run_worker uses DB-backed claim leases.
    embedded_worker_enabled = os.getenv("RESEARCH_EMBEDDED_WORKER", "true").strip().lower() in {
        "1", "true", "yes", "on",
    }
    worker_stop_event: Optional[threading.Event] = None
    worker_thread: Optional[threading.Thread] = None
    if embedded_worker_enabled:
        worker_stop_event = threading.Event()
        poll_seconds = max(1.0, float(os.getenv("RESEARCH_WORKER_POLL_SECONDS", "2")))

        def _embedded_worker_loop() -> None:
            logger.info("Embedded research worker started (poll=%ss).", poll_seconds)
            while not worker_stop_event.is_set():
                try:
                    pending_jobs = db.get_pending_research_jobs()
                    if not pending_jobs:
                        worker_stop_event.wait(poll_seconds)
                        continue
                    for job in pending_jobs:
                        if worker_stop_event.is_set():
                            break
                        logger.info("Embedded worker claiming research job %s", job["run_id"])
                        research._execute_run_worker(
                            job["run_id"],
                            job["topic"],
                            job.get("user_id") or 0,
                            job.get("tone"),
                            job.get("audience"),
                            job.get("target_length"),
                        )
                except Exception as exc:
                    logger.error("Embedded worker loop error: %s", exc)
                    worker_stop_event.wait(poll_seconds)
            logger.info("Embedded research worker stopped.")

        worker_thread = threading.Thread(
            target=_embedded_worker_loop,
            name="embedded-research-worker",
            daemon=True,
        )
        worker_thread.start()

    try:
        yield
    finally:
        if worker_stop_event is not None:
            worker_stop_event.set()
        if worker_thread is not None:
            worker_thread.join(timeout=2.0)


# ---------------------------------------------------------------------------
# Per-IP sliding-window rate limiter
# ---------------------------------------------------------------------------

def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# Configurable via environment variables so they can be tuned per-deployment.
# Defaults: 120 requests per IP per minute on /api/v1/* endpoints.
_RATE_LIMIT_REQUESTS: int = _env_int("API_RATE_LIMIT_REQUESTS", 120)
_RATE_LIMIT_WINDOW_SECONDS: int = _env_int("API_RATE_LIMIT_WINDOW_SECONDS", 60)
_RATE_LIMIT_GC_INTERVAL = 300  # seconds

from core.distributed import DistributedRateLimiter

_rate_limiter = DistributedRateLimiter(
    max_requests=_RATE_LIMIT_REQUESTS,
    window_seconds=_RATE_LIMIT_WINDOW_SECONDS,
    gc_interval=_RATE_LIMIT_GC_INTERVAL,
)


def _check_rate_limit(ip: str) -> bool:
    """Return True when the IP is within its request budget, False when throttled."""
    return _rate_limiter.allow(ip)


def _maybe_gc_rate_limit_store(now: float) -> None:
    _rate_limiter.maybe_gc(now)


def _client_ip(request: Request) -> str:
    """Extract the real client IP, preferring X-Forwarded-For when behind a proxy."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    if request.client:
        return request.client.host
    return "unknown"


app = FastAPI(
    title="AI Research & Visual Blog Studio API",
    version="1.0.0",
    description="Enterprise Multi-Agent Research Squad & Visual Blog Studio Backend",
    lifespan=lifespan,
)

# 1. CORS Configuration
# Supports same-host requests and explicitly configured origins. Localhost is
# allowed for development; shared hosting domains are never wildcard trusted.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=(
        None if _IS_PRODUCTION else r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Methods that browsers can trigger cross-site without a CORS preflight
UNSAFE_METHODS = frozenset({"POST", "PUT", "DELETE", "PATCH"})


# 2. Per-IP rate limiting on /api/v1/* paths
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Sliding-window per-IP rate limit on all /api/v1/ endpoints.

    Configurable via API_RATE_LIMIT_REQUESTS (default 120) and
    API_RATE_LIMIT_WINDOW_SECONDS (default 60).  /health and static
    assets are exempt.  Returns HTTP 429 with a Retry-After header
    when the budget is exceeded.
    """
    path = request.url.path
    if path.startswith("/api/v1/"):
        now = time.time()
        _maybe_gc_rate_limit_store(now)
        ip = _client_ip(request)
        if not _check_rate_limit(ip):
            logger.warning("Rate limit exceeded for IP %s on %s", ip, path)
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": {
                        "code": "RATE_LIMIT_EXCEEDED",
                        "message": (
                            f"Too many requests. Limit is {_RATE_LIMIT_REQUESTS} requests "
                            f"per {_RATE_LIMIT_WINDOW_SECONDS} seconds."
                        ),
                    }
                },
                headers={"Retry-After": str(_RATE_LIMIT_WINDOW_SECONDS)},
            )
    return await call_next(request)


# 3. CSRF & Origin Validation Middleware
@app.middleware("http")
async def csrf_origin_guard(request: Request, call_next):
    """Reject state-changing requests whose Origin/Referer is not authorized.

    Header/bearer-token clients keep working without an Origin (they are not
    vulnerable to browser-driven CSRF); when either header is present it must
    match the request Host, X-Forwarded-Host, or trusted deployment origins.
    """
    if request.method in UNSAFE_METHODS:
        origin = request.headers.get("origin")
        referer = request.headers.get("referer")
        candidate = origin or referer
        host = request.headers.get("host")

        if candidate and not _origin_is_allowed(candidate, host):
            logger.warning(
                "Rejected cross-origin request from unauthorized origin: %s (host: %s, referer: %s)",
                origin, host, referer,
            )
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"error": {"code": "CSRF_ORIGIN_INVALID", "message": "Cross-origin request rejected."}},
            )

    response = await call_next(request)
    return response


# 3b. Security & Static Asset Caching Headers Middleware
@app.middleware("http")
async def security_and_cache_headers(request: Request, call_next):
    """Attach baseline security headers and long-lived caching for hashed Next.js assets."""
    response = await call_next(request)
    path = request.url.path

    # Long-lived immutable cache for Next.js content-hashed static bundles
    if path.startswith("/_next/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")

    # Allow OAuth popups (e.g., Google Sign-In) to check window.closed without COOP errors
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

    if _IS_PRODUCTION:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )

    # Baseline CSP tuned for Next.js static export, Google OAuth, and blob/data diagram previews
    if "Content-Security-Policy" not in response.headers and not path.startswith("/api/"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' https://accounts.google.com https://apis.google.com; "
            "worker-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com; "
            "font-src 'self' data: https://fonts.gstatic.com; "
            "img-src 'self' data: blob: https:; "
            "connect-src 'self' https://accounts.google.com https://oauth2.googleapis.com https://www.googleapis.com https://securetoken.googleapis.com https://identitytoolkit.googleapis.com https://*.onrender.com; "
            "frame-src 'self' https://accounts.google.com; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'"
        )

    return response


# 4. Mount API Routers
app.include_router(auth.router)
app.include_router(articles.router)
app.include_router(revisions.router)
app.include_router(telemetry.router)
app.include_router(research.router)
app.include_router(visuals.router)
app.include_router(documents.router)


# 4. Global Healthcheck Endpoint
@app.get("/health", tags=["Health"])
def healthcheck() -> JSONResponse:
    """Report whether the configured application database is reachable."""
    is_live, active_backend = db.check_active_database_status()
    return JSONResponse(
        status_code=status.HTTP_200_OK if is_live else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "healthy" if is_live else "unhealthy",
            "active_backend": active_backend,
            "database_live": is_live,
        },
    )


# 5. Standard Error Format Handler
@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled server error on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": {"code": "INTERNAL_SERVER_ERROR", "message": "An unexpected server error occurred."}},
    )


# 6. Mount Next.js Frontend Static Export (if built)
frontend_out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "out")
if os.path.isdir(frontend_out):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=frontend_out, html=True), name="frontend")
    logger.info(f"Mounted Next.js 15 UI from {frontend_out}")
