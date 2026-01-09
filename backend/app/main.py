"""FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.api import health, meetings, audio, sse
from app.models.database import init_db, close_db

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager for startup and shutdown events.

    Args:
        app: FastAPI application instance
    """
    # Startup
    logger.info("Starting Meeting Intelligence Platform Backend")
    logger.info(f"Environment: {settings.environment}")
    logger.info(f"Database: {settings.database_url}")
    logger.info(f"CORS origins: {settings.cors_origins}")

    # Initialize database
    await init_db()

    yield

    # Shutdown
    logger.info("Shutting down Meeting Intelligence Platform Backend")
    await close_db()


# Create FastAPI application
app = FastAPI(
    title="Meeting Intelligence Platform API",
    description="Real-time meeting transcription, summarization, and intelligence extraction",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Configure CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=settings.cors_allow_methods,
    allow_headers=settings.cors_allow_headers,
)

# Include routers
app.include_router(health.router)
app.include_router(meetings.router, prefix="/meetings")
app.include_router(audio.router)
app.include_router(sse.router)


@app.get("/")
async def root():
    """
    Root endpoint.

    Returns:
        dict: Welcome message and API documentation links
    """
    return {
        "message": "Meeting Intelligence Platform API",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
    }
