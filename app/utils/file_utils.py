"""File helpers for uploads and storage."""
import os
from ..config import UPLOAD_DIR


def save_upload(filename, contents):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    dest = os.path.join(UPLOAD_DIR, filename)
    with open(dest, "wb") as f:
        f.write(contents)
    return dest
