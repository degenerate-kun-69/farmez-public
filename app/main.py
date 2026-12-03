"""
Farm EZ - Unified FastAPI Application
======================================
Production-ready agricultural advisory web application with:
- Google Gemini API for LLM
- LangGraph multi-agent orchestration
- MCP (Model Context Protocol) server
- JWT Authentication
- Real-time streaming chat
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging

from app.config import config, validate_config
from app.core.database import init_db, close_db
from app.api.routes import auth, sensor, chat, advisory, health

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.deployment.log_level.upper()),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting Farm EZ Agricultural Advisory System...")

    # Validate configuration
    issues = validate_config()
    for issue in issues:
        if issue.startswith("ERROR"):
            logger.error(issue)
        else:
            logger.warning(issue)

    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise

    logger.info("Application startup complete")

    yield

    # Shutdown
    logger.info("Shutting down Farm EZ...")
    await close_db()
    logger.info("Shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="Farm EZ Agricultural Advisory",
    description="AI-powered fertilizer recommendation system using Google Gemini and LangGraph multi-agent orchestration",
    version="2.0.0",
    docs_url="/docs" if config.deployment.debug else None,
    redoc_url="/redoc" if config.deployment.debug else None,
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if config.deployment.debug else ["https://farm-ez.pages.dev"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.exception(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc) if config.deployment.debug else "Internal server error"}
    )


# Health check at root level for load balancers
@app.get("/health")
async def health_check():
    """Basic health check endpoint."""
    return {"status": "healthy", "service": "farm-ez-api", "version": "2.0.0"}


# Include API routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(sensor.router, prefix="/api/sensor", tags=["Sensor Data"])
app.include_router(chat.router, prefix="/api/chat", tags=["Chat"])
app.include_router(advisory.router, prefix="/api/advisory", tags=["Advisory"])
app.include_router(health.router, prefix="/api", tags=["Health"])


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Farm EZ Agricultural Advisory",
        "version": "2.0.0",
        "description": "AI-powered fertilizer recommendation system",
        "api": {
            "auth": "/api/auth",
            "sensor": "/api/sensor",
            "chat": "/api/chat",
            "advisory": "/api/advisory",
            "health": "/api/health",
            "docs": "/docs"
        },
        "deployment": config.deployment.target,
        "environment": config.deployment.environment
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=config.deployment.host,
        port=config.deployment.port,
        reload=config.deployment.debug,
        workers=1 if config.deployment.debug else config.deployment.workers,
        log_level=config.deployment.log_level.lower()
    )