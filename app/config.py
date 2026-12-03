"""
Unified Configuration for Farm EZ Agricultural Advisory System
===============================================================
Supports local development, Docker, and Cloudflare deployment.
"""
import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class GeminiConfig:
    """Google Gemini API configuration."""
    api_key: str = os.getenv("GEMINI_API_KEY", "")
    model: str = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
    temperature: float = float(os.getenv("GEMINI_TEMPERATURE", "0.3"))
    max_output_tokens: int = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
    top_p: float = float(os.getenv("GEMINI_TOP_P", "0.95"))
    top_k: int = int(os.getenv("GEMINI_TOP_K", "40"))


@dataclass
class MCPConfig:
    """Model Context Protocol configuration."""
    enabled: bool = os.getenv("MCP_ENABLED", "true").lower() == "true"
    transport: str = os.getenv("MCP_TRANSPORT", "stdio")  # "stdio" or "sse"
    host: str = os.getenv("MCP_HOST", "127.0.0.1")
    port: int = int(os.getenv("MCP_PORT", "8001"))
    server_name: str = "farm-ez-advisory"
    server_version: str = "1.0.0"


@dataclass
class DatabaseConfig:
    """Database configuration (SQLite for local, D1 for Cloudflare)."""
    path: str = os.getenv("DB_PATH", "data/chat_history.db")
    # For Cloudflare D1
    d1_database_id: Optional[str] = os.getenv("D1_DATABASE_ID")
    d1_database_name: Optional[str] = os.getenv("D1_DATABASE_NAME", "farm-ez-chat")

    @property
    def url(self) -> str:
        """Get database URL from environment or default to SQLite."""
        db_url = os.getenv("DATABASE_URL")
        if db_url:
            return db_url
        # Default to SQLite with absolute path
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return f"sqlite:///{os.path.join(base_dir, self.path)}?check_same_thread=false"

    @property
    def echo(self) -> bool:
        """Whether to echo SQL statements."""
        return os.getenv("DB_ECHO", "false").lower() == "true"


@dataclass
class AuthConfig:
    """Authentication configuration."""
    secret_key: str = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = int(os.getenv("TOKEN_EXPIRE_MINUTES", "1440"))  # 24 hours
    refresh_token_expire_days: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "30"))


@dataclass
class DeploymentConfig:
    """Deployment target configuration."""
    target: str = os.getenv("DEPLOYMENT_TARGET", "local")  # "local", "docker", "cloudflare"
    environment: str = os.getenv("ENVIRONMENT", "development")
    debug: bool = os.getenv("DEBUG", "true").lower() == "true"
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    workers: int = int(os.getenv("WORKERS", "4"))
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))


@dataclass
class WeatherConfig:
    """Open-Meteo weather API configuration."""
    base_url: str = "https://api.open-meteo.com/v1/forecast"
    geocoding_url: str = "https://geocoding-api.open-meteo.com/v1/search"
    timeout: int = 10


@dataclass
class AppConfig:
    """Main application configuration aggregator."""
    gemini: GeminiConfig = field(default_factory=GeminiConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    deployment: DeploymentConfig = field(default_factory=DeploymentConfig)
    weather: WeatherConfig = field(default_factory=WeatherConfig)

    # Paths
    base_dir: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir: str = os.path.join(base_dir, "data")
    fertilizer_model_dir: str = os.path.join(base_dir, "fertilizer_model")


# Global config instance
config = AppConfig()


def get_config() -> AppConfig:
    """Get the global configuration instance."""
    return config


def validate_config() -> list[str]:
    """Validate configuration and return list of warnings/errors."""
    issues = []

    if not config.gemini.api_key:
        issues.append("WARNING: GEMINI_API_KEY not set. LLM features will not work.")

    if config.deployment.target == "cloudflare" and not config.database.d1_database_id:
        issues.append("WARNING: D1_DATABASE_ID not set for Cloudflare deployment.")

    if config.auth.secret_key == "dev-secret-change-in-production" and config.deployment.environment == "production":
        issues.append("ERROR: SECRET_KEY must be changed in production!")

    return issues