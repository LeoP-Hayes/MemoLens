import hashlib
import io
import warnings
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import UploadFile, status
from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

from app.config import Settings
from app.db import Database, utc_now
from app.errors import AppError

ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


def _safe_original_name(value: str | None) -> str:
    decoded = unquote(value or "upload")
    basename = Path(decoded.replace("\\", "/")).name
    normalized = "".join(
        character for character in basename if character >= " " and character != "\x7f"
    )
    return normalized.strip()[:255] or "upload"


def _captured_at(image: Image.Image, timezone_name: str) -> str | None:
    exif = image.getexif()
    raw = exif.get(36867) or exif.get(306)
    if not raw:
        try:
            nested = exif.get_ifd(ExifTags.IFD.Exif)
        except (AttributeError, KeyError, TypeError):
            nested = {}
        raw = nested.get(36867) or nested.get(36868)
    if not raw:
        return None
    try:
        captured = datetime.strptime(str(raw), "%Y:%m:%d %H:%M:%S")
        return captured.replace(tzinfo=ZoneInfo(timezone_name)).isoformat()
    except ValueError:
        return None


async def save_image(
    upload: UploadFile, settings: Settings, database: Database
) -> tuple[dict, bool]:
    raw = await upload.read(settings.max_upload_bytes + 1)
    if not raw:
        raise AppError(status.HTTP_400_BAD_REQUEST, "empty_upload", "上传文件为空", False)
    if len(raw) > settings.max_upload_bytes:
        raise AppError(
            status.HTTP_413_CONTENT_TOO_LARGE,
            "file_too_large",
            "上传文件超过大小限制",
            False,
        )
    sha256 = hashlib.sha256(raw).hexdigest()
    existing = database.get_asset_by_hash(sha256)
    if existing:
        return existing, True

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                image_format = (image.format or "").upper()
                if image_format not in ALLOWED_FORMATS:
                    raise AppError(
                        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                        "unsupported_media_type",
                        "仅支持 JPEG、PNG 和 WEBP 图片",
                        False,
                    )
                width, height = image.size
                if width <= 0 or height <= 0 or width * height > settings.max_image_pixels:
                    raise AppError(
                        status.HTTP_413_CONTENT_TOO_LARGE,
                        "image_too_large",
                        "图片像素数量超过处理限制",
                        False,
                    )
                image.load()
                captured_at = _captured_at(image, settings.app_timezone)
                normalized = ImageOps.exif_transpose(image).convert("RGB")
    except AppError:
        raise
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError) as exc:
        raise AppError(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "unsupported_media_type",
            "图片格式不受支持或文件已损坏",
            False,
        ) from exc

    asset_id = f"asset_{uuid4().hex}"
    originals = settings.data_dir / "assets" / "originals"
    processed = settings.data_dir / "assets" / "processed"
    originals.mkdir(parents=True, exist_ok=True)
    processed.mkdir(parents=True, exist_ok=True)
    safe_suffix = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}[image_format]
    original_path = originals / f"{asset_id}{safe_suffix}"
    processed_path = processed / f"{asset_id}.jpg"
    try:
        original_path.write_bytes(raw)
        normalized.thumbnail(
            (settings.image_max_edge, settings.image_max_edge), Image.Resampling.LANCZOS
        )
        normalized.save(processed_path, "JPEG", quality=88, optimize=True)
        original_name = _safe_original_name(upload.filename)
        asset = {
            "id": asset_id,
            "sha256": sha256,
            "original_name": original_name,
            "media_type": ALLOWED_FORMATS[image_format],
            "original_path": str(original_path),
            "processed_path": str(processed_path),
            "width": normalized.width,
            "height": normalized.height,
            "captured_at": captured_at,
            "size_bytes": len(raw),
            "created_at": utc_now(),
        }
        stored, deduplicated = database.insert_asset_or_get_existing(asset)
        if deduplicated:
            original_path.unlink(missing_ok=True)
            processed_path.unlink(missing_ok=True)
            return stored, True
    except AppError:
        original_path.unlink(missing_ok=True)
        processed_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        original_path.unlink(missing_ok=True)
        processed_path.unlink(missing_ok=True)
        raise AppError(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "asset_processing_failed",
            "图片处理失败，请稍后重试",
            True,
        ) from exc
    finally:
        normalized.close()
    return asset, False
