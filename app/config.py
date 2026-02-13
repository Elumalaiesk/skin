"""Env and path configuration."""
import os
from datetime import timedelta
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables with explicit UTF-8 encoding
env_path = Path(__file__).parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path, encoding="utf-8")

BASE_DIR = os.path.dirname(__file__)
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
MASKS_DIR = os.path.join(STATIC_DIR, "masks")
OVERLAYS_DIR = os.path.join(STATIC_DIR, "overlays")

# JWT Configuration
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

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
