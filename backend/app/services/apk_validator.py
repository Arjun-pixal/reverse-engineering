from __future__ import annotations

import hashlib
import os
import posixpath
import re
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import InvalidApkError, PayloadTooLargeError

ZIP_MAGIC_PREFIXES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
WINDOWS_DRIVE_RE = re.compile(r"^[a-zA-Z]:")
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class ValidatedApkInfo:
    sanitized_filename: str
    sha256: str
    file_size_bytes: int
    entry_count: int
    uncompressed_size_bytes: int
    compression_ratio: float


def sanitize_display_filename(filename: str | None) -> str:
    if not filename:
        return "uploaded.apk"
    base = os.path.basename(filename.replace("\\", "/")).strip()
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "uploaded.apk"
    if not cleaned.lower().endswith(".apk"):
        cleaned = f"{cleaned}.apk"
    return cleaned[:200]


def compute_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _is_unsafe_archive_path(entry_name: str) -> bool:
    if not entry_name or "\x00" in entry_name:
        return True
    normalized_raw = entry_name.replace("\\", "/")
    if normalized_raw.startswith("/") or WINDOWS_DRIVE_RE.match(normalized_raw):
        return True
    # Check explicit parent traversal segments before and after normalization
    parts = normalized_raw.split("/")
    if any(part == ".." for part in parts):
        return True
    norm = posixpath.normpath(normalized_raw)
    if norm.startswith("/") or norm == ".." or norm.startswith("../"):
        return True
    return False


def validate_apk_file(
    file_path: Path,
    original_filename: str | None,
    settings: Settings,
) -> ValidatedApkInfo:
    """Validate an uploaded APK archive defensively before any metadata parsing.

    Checks performed:
    - .apk extension check
    - Non-empty file and maximum upload size restriction
    - ZIP magic bytes signature
    - Valid ZIP structure
    - Safe entry paths (blocks path traversal, drive letters, null bytes, symlinks)
    - Entry count, single-entry size, total uncompressed size, and compression ratio (zip-bomb defense)
    - Presence of AndroidManifest.xml
    """
    if not original_filename or not original_filename.lower().endswith(".apk"):
        raise InvalidApkError("Only Android .apk files are supported.")

    if not file_path.is_file():
        raise InvalidApkError("Uploaded file could not be read.")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise InvalidApkError("Uploaded APK file is empty.")
    if file_size > settings.max_upload_size_bytes:
        raise PayloadTooLargeError(
            f"APK file exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    with file_path.open("rb") as handle:
        magic = handle.read(4)
    if not any(magic.startswith(prefix) for prefix in ZIP_MAGIC_PREFIXES):
        raise InvalidApkError("File is not a valid APK/ZIP archive (invalid file signature).")

    sha256_hash = compute_file_sha256(file_path)

    try:
        with zipfile.ZipFile(file_path, mode="r") as archive:
            infos = archive.infolist()
    except zipfile.BadZipFile as exc:
        raise InvalidApkError("Uploaded file is corrupted or not a valid ZIP/APK archive.") from exc
    except zipfile.LargeZipFile as exc:
        raise InvalidApkError("Uploaded archive uses unsupported ZIP64 limits.") from exc

    entry_count = len(infos)
    if entry_count == 0:
        raise InvalidApkError("APK archive is empty.")
    if entry_count > settings.MAX_ARCHIVE_ENTRIES:
        raise InvalidApkError(
            f"APK archive contains too many entries ({entry_count}; max {settings.MAX_ARCHIVE_ENTRIES})."
        )

    total_uncompressed = 0
    total_compressed = 0
    has_manifest = False

    for info in infos:
        if _is_unsafe_archive_path(info.filename):
            raise InvalidApkError(
                "APK archive rejected due to unsafe entry path.",
                details={"entry": info.filename[:120]},
            )

        # Reject POSIX symbolic links embedded in ZIP external_attr
        unix_mode = (info.external_attr >> 16) & 0xFFFF
        if unix_mode and stat.S_ISLNK(unix_mode):
            raise InvalidApkError(
                "APK archive rejected because it contains symbolic link entries.",
                details={"entry": info.filename[:120]},
            )

        if info.file_size > settings.max_single_entry_uncompressed_bytes:
            raise InvalidApkError(
                "APK archive rejected because a single entry exceeds the safe extraction size limit.",
                details={"entry": info.filename[:120]},
            )

        total_uncompressed += max(info.file_size, 0)
        total_compressed += max(info.compress_size, 0)

        if info.filename == "AndroidManifest.xml":
            has_manifest = True

    if total_uncompressed > settings.max_uncompressed_size_bytes:
        raise InvalidApkError(
            f"APK uncompressed size exceeds safe limit of {settings.MAX_UNCOMPRESSED_SIZE_MB} MB."
        )

    denominator = max(total_compressed, file_size, 1)
    compression_ratio = round(total_uncompressed / denominator, 2)
    if total_uncompressed > 10 * 1024 * 1024 and compression_ratio > settings.MAX_COMPRESSION_RATIO:
        raise InvalidApkError(
            f"APK archive rejected due to excessive expansion ratio ({compression_ratio}x).",
            details={"max_ratio": settings.MAX_COMPRESSION_RATIO},
        )

    if not has_manifest:
        raise InvalidApkError("Archive is missing AndroidManifest.xml and does not appear to be a valid APK.")

    return ValidatedApkInfo(
        sanitized_filename=sanitize_display_filename(original_filename),
        sha256=sha256_hash,
        file_size_bytes=file_size,
        entry_count=entry_count,
        uncompressed_size_bytes=total_uncompressed,
        compression_ratio=compression_ratio,
    )
