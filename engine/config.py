"""Central configuration. All secrets come from environment variables / the project .env file."""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_env() -> None:
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_env()


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def data_dir() -> Path:
    d = Path(env("DATA_DIR", str(ROOT / "data")))
    (d / "uploads").mkdir(parents=True, exist_ok=True)
    return d


def secret_key() -> str:
    k = env("APP_SECRET")
    if k:
        return k
    f = data_dir() / "app_secret"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
        f.chmod(0o600)
    return f.read_text().strip()


MAX_UPLOAD_BYTES = int(env("MAX_UPLOAD_MB", "20")) * 1024 * 1024
ALLOWED_EXT = {".pdf", ".docx", ".txt"}
CORS_ORIGINS = [o.strip() for o in env("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
