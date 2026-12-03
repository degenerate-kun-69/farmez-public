"""
Health Check API Routes
=======================
Provides /api/health endpoints for monitoring and load balancers.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import logging

from app.core.database import get_db_session
from app.config import config

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def detailed_health_check():
    """
    Detailed health check with system information.

    Returns service status, version, and configuration info.
    """
    return {
        "status": "healthy",
        "service": "farm-ez-api",
        "version": "2.0.0",
        "deployment": config.deployment.target,
        "environment": config.deployment.environment,
        "debug": config.deployment.debug
    }


@router.get("/health/ready")
async def readiness_check(db: AsyncSession = Depends(get_db_session)):
    """
    Readiness check - verifies database connectivity.

    Used by Kubernetes/load balancers to determine if service can accept traffic.
    """
    try:
        # Test database connection
        await db.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected",
            "checks": {
                "database": "ok"
            }
        }
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return {
            "status": "not_ready",
            "database": "disconnected",
            "error": str(e),
            "checks": {
                "database": "failed"
            }
        }


@router.get("/health/live")
async def liveness_check():
    """
    Liveness check - basic service availability.

    Used by Kubernetes to determine if pod should be restarted.
    """
    return {"status": "alive"}


@router.get("/health/config")
async def config_check():
    """
    Configuration validation endpoint.

    Returns configuration issues (warnings/errors) without exposing secrets.
    """
    from app.config import validate_config

    issues = validate_config()
    return {
        "valid": len([i for i in issues if i.startswith("ERROR")]) == 0,
        "issues": issues,
        "gemini_configured": bool(config.gemini.api_key),
        "mcp_enabled": config.mcp.enabled,
        "deployment_target": config.deployment.target
    }