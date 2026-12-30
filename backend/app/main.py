import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from app.core.config import ENV_FILE, settings
from app.db.database import create_tables
from app.api.routes import auth, documents, qa, compare, reports, dashboard

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starting ResearchLens...")
    logger.info(
        "Gemini key loaded: %s, length: %d; .env path: %s",
        bool(settings.GEMINI_API_KEY),
        len(settings.GEMINI_API_KEY),
        ENV_FILE,
    )
    create_tables()
    logger.info("Database tables created/verified")
    logger.info("ResearchLens v%s started successfully", settings.APP_VERSION)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Research Document Analysis and Intelligence Platform",
    version=settings.APP_VERSION,
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routes
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(qa.router)
app.include_router(compare.router)
app.include_router(reports.router)
app.include_router(dashboard.router)


@app.get("/api", include_in_schema=False)
def api_root():
    """Give browser visitors a useful entry point to the REST API."""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "health": "/api/health",
        "docs": "/api/docs",
        "openapi": "/api/openapi.json",
    }


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}


# Serve frontend static files
FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_frontend():
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        # Unknown API routes must remain API 404s instead of returning index.html.
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")

        file_path = (FRONTEND_DIR / full_path).resolve()
        if file_path.is_relative_to(FRONTEND_DIR.resolve()) and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(FRONTEND_DIR / "index.html"))
