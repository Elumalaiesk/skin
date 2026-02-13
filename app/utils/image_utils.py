"""Image utility helpers."""
from PIL import Image


def open_image(path_or_bytes):
    return Image.open(path_or_bytes)
