"""Settings for the dashboard service. Every value can be set with an environment variable.

F2_URL, F3_URL and F4_URL are the base URLs of the neighbor components. To switch from a stub to
a teammate's real service, change only that one URL.
"""
import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    version: str = "1.0.0"
    # Neighbor components (paper Table 12). "local" = stub mounted in this process (dev-lite, tests).
    f2_url: str = field(default_factory=lambda: _env("F2_URL", "local"))
    f3_url: str = field(default_factory=lambda: _env("F3_URL", "local"))
    f4_url: str = field(default_factory=lambda: _env("F4_URL", "local"))
    # Redis 7 (paper Table 3). Empty = in-memory fallback (fakeredis, single process only).
    redis_url: str = field(default_factory=lambda: _env("REDIS_URL", ""))
    jwt_secret: str = field(default_factory=lambda: _env("JWT_SECRET", "dev-only-change-me"))
    access_ttl: int = 15 * 60          # access tokens: 15 minutes (Table 6)
    refresh_ttl: int = 7 * 24 * 3600   # refresh tokens: 7 days
    # Report and clip files: "disk" or "s3" (paper uses S3; disk for local runs).
    storage: str = field(default_factory=lambda: _env("STORAGE", "disk"))
    storage_dir: str = field(default_factory=lambda: _env("STORAGE_DIR", "./data/files"))
    s3_bucket: str = field(default_factory=lambda: _env("S3_BUCKET", ""))
    public_base_url: str = field(default_factory=lambda: _env("PUBLIC_BASE_URL", ""))
    signed_url_ttl: int = 300          # signed links valid 5 minutes (D6, Table 12)
    neighbor_timeout: float = 2.0      # every neighbor call: 2 s timeout (2.4.2)
    rate_limit_per_min: int = field(default_factory=lambda: int(_env("RATE_LIMIT", "100")))
    login_tries_per_min: int = field(default_factory=lambda: int(_env("LOGIN_RATE_LIMIT", "10")))
    cors_origins: str = field(default_factory=lambda: _env("CORS_ORIGINS", "*"))
    stats_tick_seconds: float = 10.0


settings = Settings()
