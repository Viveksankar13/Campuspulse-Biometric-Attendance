from functools import lru_cache
from pathlib import Path
from typing import Any, List
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "College Biometric Attendance System"
    COLLEGE_NAME: str = "JAIN University"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ENROLLMENT_TOKEN_EXPIRE_MINUTES: int = 15
    STEP_UP_TOKEN_EXPIRE_MINUTES: int = 3
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    ALLOWED_ORIGINS: str = "http://localhost:5173"

    FACE_STORAGE_DIR: str = str(ROOT_DIR / "backend" / "storage" / "biometrics")
    FACE_MODELS_DIR: str = str(ROOT_DIR / "backend" / "app" / "assets" / "models")
    FACE_ARCFACE_MODEL: str = "w600k_mbf.onnx"
    FACE_MATCH_THRESHOLD: float = 0.42
    FACE_MAX_UPLOAD_BYTES: int = 8 * 1024 * 1024

    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "face-biometrics"

    DEFAULT_CAMPUS_NAME: str = "JAIN University Head Office, Banashankari"
    DEFAULT_CAMPUS_LATITUDE: float = 12.925002
    DEFAULT_CAMPUS_LONGITUDE: float = 77.570149
    DEFAULT_CAMPUS_RADIUS_METERS: float = 150.0
    DEFAULT_MAX_GPS_ACCURACY_METERS: float = 100.0
    DEFAULT_TIMEZONE: str = "Asia/Kolkata"

    ADMIN_BOOTSTRAP_EMAIL: str = "admin@college.edu"
    ADMIN_BOOTSTRAP_PASSWORD: str = ""

    @field_validator("DATABASE_URL", "TEST_DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str | None) -> str | None:
        if not v:
            return v
        s = v.strip()
        if s.startswith("postgres://"):
            return "postgresql+asyncpg://" + s[len("postgres://") :]
        if s.startswith("postgresql://"):
            return "postgresql+asyncpg://" + s[len("postgresql://") :]
        return s

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if not v or len(v) < 24 or "CHANGE_ME" in v:
            raise ValueError("JWT_SECRET_KEY must be configured with a strong secret (>= 24 chars)")
        return v

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def use_supabase_storage(self) -> bool:
        return bool(self.SUPABASE_URL.strip() and self.SUPABASE_SERVICE_ROLE_KEY.strip())

    @property
    def async_database_url(self) -> str:
        """Strip libpq-only query parameters that asyncpg does not accept."""
        parts = urlsplit(self.DATABASE_URL)
        filtered = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in {"sslmode", "pgbouncer", "channel_binding", "ssl"}
        ]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(filtered), parts.fragment))

    @property
    def async_connect_args(self) -> dict[str, Any]:
        """Configure TLS and disable prepared-statement cache for Supabase / PgBouncer."""
        lower = self.DATABASE_URL.lower()
        if "supabase" in lower or "sslmode=require" in lower or "ssl=require" in lower:
            return {"ssl": "require", "statement_cache_size": 0}
        return {}

    @property
    def sync_database_url(self) -> str:
        sync_url = self.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql+psycopg://")
        parts = urlsplit(sync_url)
        params = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() != "pgbouncer"
        ]
        if "supabase" in parts.netloc.lower() and not any(k.lower() == "sslmode" for k, _ in params):
            params.append(("sslmode", "require"))
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment))


@lru_cache
def get_settings() -> Settings:
    return Settings()
