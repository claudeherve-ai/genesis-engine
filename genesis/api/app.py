"""Genesis Engine FastAPI application."""

import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from dotenv import load_dotenv

load_dotenv()

from genesis.api.routes import router
from genesis.config import settings
from genesis.orchestrator.executor import build_executor
from genesis.security.rate_limit import RateLimitMiddleware, rate_limit_config
from genesis.security.auth import auth_enabled
from genesis.storage.database import check_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("genesis")

if os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    from azure.monitor.opentelemetry import configure_azure_monitor

    configure_azure_monitor()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    logger.info("Genesis Engine starting...")
    logger.info(
        "  LLM: %s",
        settings.llm_provider if settings.llm_configured else "NOT CONFIGURED",
    )
    logger.info(f"  Database: {os.getenv('GENESIS_DB', 'sqlite:///genesis.db')}")
    logger.info(f"  Target: {os.getenv('AGENTSYSTEM_ENDPOINT', 'not configured')}")
    _rl = rate_limit_config()
    logger.info(
        "  Auth: %s | Rate limit: %s",
        "ENABLED (X-API-Key)" if auth_enabled() else "OPEN (no keys configured)",
        f"{_rl.per_minute}/min" if _rl.enabled else "disabled",
    )
    yield
    logger.info("Genesis Engine shutting down.")


app = FastAPI(
    title="Genesis Engine",
    description="Meta-agent factory — AI that builds AI. Describe a problem, get a deployed multi-agent system. MCP-grounded tools prevent hallucinations.",
    version="0.4.0",
    lifespan=lifespan,
)

# CORS is explicit even in development; production validation rejects wildcards.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key"],
)

# Token-bucket rate limiting (lenient defaults; disable with GENESIS_RATE_LIMIT=0)
app.add_middleware(RateLimitMiddleware)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Apply safe browser defaults to API and static responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(), payment=()"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
        "form-action 'self'"
    )
    return response


app.include_router(router)


@app.get("/")
async def root():
    ui_path = os.path.join(os.path.dirname(__file__), "..", "ui", "index.html")
    if os.path.isfile(ui_path):
        return FileResponse(ui_path, media_type="text/html")
    return {"name": "Genesis Engine", "version": "0.4.0", "status": "running", "docs": "/docs"}


@app.get("/docs-guide")
async def docs_guide():
    guide_path = os.path.join(os.path.dirname(__file__), "..", "ui", "docs.html")
    if os.path.isfile(guide_path):
        return FileResponse(guide_path, media_type="text/html")
    return {"name": "Genesis Engine", "version": "0.4.0", "docs": "/docs"}


@app.get("/health")
async def health():
    return {"status": "alive", "service": "genesis-engine"}


@app.get("/ready")
async def readiness():
    """Report whether this replica can safely accept build traffic."""
    database_ready, database_detail = check_database()
    ready = database_ready and (
        settings.llm_configured or not settings.production
    )
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "environment": settings.environment,
            "checks": {
                "database": {
                    "ready": database_ready,
                    "detail": database_detail,
                    "durable": not settings.database_url.startswith("sqlite"),
                },
                "llm": {
                    "ready": settings.llm_configured,
                    "required": settings.production,
                    "provider": settings.llm_provider,
                },
                "executor": build_executor.snapshot(),
            },
        },
    )


def main():
    """Entry point for `genesis-server` command."""
    import uvicorn

    host = os.getenv("GENESIS_HOST", "0.0.0.0")
    port = int(os.getenv("GENESIS_PORT", "8000"))
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
