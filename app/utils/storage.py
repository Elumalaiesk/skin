"""Storage helpers for project uploads and generated artifacts."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Tuple

from fastapi import UploadFile

from app.config import MASKS_DIR, OVERLAYS_DIR, UPLOAD_DIR


def ensure_dirs() -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(MASKS_DIR, exist_ok=True)
    os.makedirs(OVERLAYS_DIR, exist_ok=True)


def project_dir(user_id: int, project_id: int) -> str:
    return os.path.join(UPLOAD_DIR, f"user_{user_id}", f"project_{project_id}")


async def save_project_upload(user_id: int, project_id: int, upload: UploadFile) -> Tuple[str, str]:
    """Save an uploaded image and return (absolute_path, static_relative_path)."""
    ensure_dirs()
    dest_dir = project_dir(user_id, project_id)
    os.makedirs(dest_dir, exist_ok=True)

    suffix = Path(upload.filename or "image").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
        suffix = ".jpg"

    filename = f"original{suffix}"
    abs_path = os.path.join(dest_dir, filename)

    contents = await upload.read()
    with open(abs_path, "wb") as f:
        f.write(contents)

    # /static is mounted to app/static; UPLOAD_DIR is app/static/uploads
    # so relative path is uploads/... for templates
    rel_path = os.path.relpath(abs_path, start=os.path.join(os.path.dirname(__file__), "..", "static"))
    rel_path = rel_path.replace("\\", "/")
    return abs_path, rel_path


def abs_static_path(static_relative_path: str) -> str:
    base_static = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
    return os.path.join(base_static, static_relative_path.replace("/", os.sep))
