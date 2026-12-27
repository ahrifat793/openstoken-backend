import uuid
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException, status

from app.core.config import settings

MAX_IMAGE_MB = 5


def get_image_type(data: bytes) -> str | None:
    """Recognise an image by its first bytes. The name and type sent with a file can be fake."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def save_upload(
    file: BinaryIO,
    folder: str,
    *,
    get_type: Callable[[bytes], str | None],
    allowed: str,
    max_mb: int,
) -> str:
    """Save the file under a new random name and return its address, like /uploads/photos/x.jpg."""
    max_bytes = max_mb * 1024 * 1024
    data = file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"The file is too big. The limit is {max_mb} MB."
        )
    extension = get_type(data)
    if extension is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"Use a {allowed} file.")

    name = f"{uuid.uuid4().hex}{extension}"
    (settings.upload_dir / folder).mkdir(parents=True, exist_ok=True)
    (settings.upload_dir / folder / name).write_bytes(data)
    return f"/uploads/{folder}/{name}"


def save_image(file: BinaryIO, folder: str) -> str:
    return save_upload(
        file, folder, get_type=get_image_type, allowed="JPG, PNG or WebP", max_mb=MAX_IMAGE_MB
    )


def get_upload_path(url: str) -> Path:
    return settings.upload_dir / url.removeprefix("/uploads/")


def delete_upload(url: str) -> None:
    get_upload_path(url).unlink(missing_ok=True)
