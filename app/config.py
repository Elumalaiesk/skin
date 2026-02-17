"""Env and path configuration."""

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


def _load_env() -> None:
	"""Load .env from common locations.

	Supports:
	- repo root:   <repo>/.env
	- backend dir: <repo>/backend/.env

	If both exist, backend/.env wins.
	"""

	here = Path(__file__).resolve()
	repo_env = here.parents[2] / ".env"  # .../skin_ai_platform-main/.env
	backend_env = here.parents[1] / ".env"  # .../skin_ai_platform-main/backend/.env

	if repo_env.exists():
		load_dotenv(dotenv_path=repo_env, encoding="utf-8", override=False)
	if backend_env.exists():
		load_dotenv(dotenv_path=backend_env, encoding="utf-8", override=True)


_load_env()

BASE_DIR = os.path.dirname(__file__)
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
MASKS_DIR = os.path.join(STATIC_DIR, "masks")
OVERLAYS_DIR = os.path.join(STATIC_DIR, "overlays")

# JWT Configuration
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

# OTP / Email configuration
DEV_SHOW_OTP = os.getenv("DEV_SHOW_OTP", "0") in ("1", "true", "True", "yes", "YES")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "1") in ("1", "true", "True", "yes", "YES")
SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "0") in ("1", "true", "True", "yes", "YES")
EMAIL_FROM = os.getenv("EMAIL_FROM", SMTP_USER)

# PostgreSQL Configuration
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "TSI")
DB_NAME = os.getenv("DB_NAME", "skindetect")

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# YOLO segmentation weights (optional)
YOLO_SEG_WEIGHTS_PATH = os.getenv(
	"YOLO_SEG_WEIGHTS_PATH",
	str(Path(__file__).parent.parent / "trained_model" / "best.pt"),
)
