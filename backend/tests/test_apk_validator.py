from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.exceptions import InvalidApkError, PayloadTooLargeError
from app.services.apk_validator import validate_apk_file
from tests.conftest import build_test_apk


def _settings(max_mb: int = 5, max_ratio: float = 10.0) -> Settings:
    return Settings(
        MAX_UPLOAD_SIZE_MB=max_mb,
        MAX_COMPRESSION_RATIO=max_ratio,
        MAX_UNCOMPRESSED_SIZE_MB=50,
        MAX_ARCHIVE_ENTRIES=100,
    )


def test_accepts_valid_apk(tmp_path: Path) -> None:
    apk = build_test_apk(tmp_path / "valid.apk")
    info = validate_apk_file(apk, "My Safe App.apk", _settings())
    assert info.sanitized_filename == "My_Safe_App.apk"
    assert len(info.sha256) == 64
    assert info.entry_count >= 4


def test_rejects_non_apk_extension(tmp_path: Path) -> None:
    apk = build_test_apk(tmp_path / "valid.zip")
    with pytest.raises(InvalidApkError, match="Only Android .apk"):
        validate_apk_file(apk, "valid.zip", _settings())


def test_rejects_invalid_magic_bytes(tmp_path: Path) -> None:
    fake = tmp_path / "fake.apk"
    fake.write_bytes(b"NOT_A_ZIP_FILE_CONTENT")
    with pytest.raises(InvalidApkError, match="invalid file signature"):
        validate_apk_file(fake, "fake.apk", _settings())


def test_rejects_missing_manifest(tmp_path: Path) -> None:
    no_manifest = tmp_path / "no_manifest.apk"
    with zipfile.ZipFile(no_manifest, "w") as zf:
        zf.writestr("classes.dex", b"dex")
    with pytest.raises(InvalidApkError, match="AndroidManifest.xml"):
        validate_apk_file(no_manifest, "no_manifest.apk", _settings())


def test_rejects_path_traversal_entry(tmp_path: Path) -> None:
    evil = tmp_path / "evil.apk"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("AndroidManifest.xml", b"data")
        zf.writestr("../../etc/passwd", b"blocked")
    with pytest.raises(InvalidApkError, match="unsafe entry path"):
        validate_apk_file(evil, "evil.apk", _settings())


def test_rejects_excessive_expansion_ratio(tmp_path: Path) -> None:
    bomb = tmp_path / "bomb.apk"
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("AndroidManifest.xml", b"data")
        # 12 MB of zeros compresses to ~12 KB (~1000x ratio)
        zf.writestr("res/raw/blob.bin", b"\x00" * (12 * 1024 * 1024))
    with pytest.raises(InvalidApkError, match="expansion ratio"):
        validate_apk_file(bomb, "bomb.apk", _settings(max_ratio=5.0))


def test_rejects_oversized_upload(tmp_path: Path) -> None:
    big = tmp_path / "big.apk"
    big.write_bytes(b"PK\x03\x04" + b"\x00" * (2 * 1024 * 1024))
    with pytest.raises(PayloadTooLargeError):
        validate_apk_file(big, "big.apk", _settings(max_mb=1))
