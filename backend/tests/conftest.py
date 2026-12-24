from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import create_app
from app.models import Base
from app.services.storage import LocalStorageAdapter, get_storage_adapter


def _build_string_pool(strings: list[str]) -> bytes:
    """Build a valid UTF-16LE Android binary XML string pool chunk."""
    encoded_entries: list[bytes] = []
    offsets: list[int] = []
    cursor = 0
    for s in strings:
        offsets.append(cursor)
        u16 = s.encode("utf-16-le")
        entry = struct.pack("<H", len(s)) + u16 + b"\x00\x00"
        encoded_entries.append(entry)
        cursor += len(entry)

    string_data = b"".join(encoded_entries)
    padding = b"\x00" * ((4 - (len(string_data) % 4)) % 4)
    string_data += padding

    header_size = 28
    strings_start = header_size + len(strings) * 4
    chunk_size = strings_start + len(string_data)

    header = struct.pack(
        "<HHIIIIII",
        0x0001,  # RES_STRING_POOL_TYPE
        header_size,
        chunk_size,
        len(strings),
        0,  # style_count
        0,  # flags (UTF-16)
        strings_start,
        0,  # styles_start
    )
    offsets_bytes = struct.pack(f"<{len(offsets)}I", *offsets) if offsets else b""
    return header + offsets_bytes + string_data


def _build_start_element(
    strings: list[str],
    element_name: str,
    attrs: list[tuple[str, str | int]],
) -> bytes:
    """Build a minimal RES_XML_START_ELEMENT_TYPE chunk."""
    idx = {s: i for i, s in enumerate(strings)}
    attr_bytes = bytearray()
    for name, val in attrs:
        if isinstance(val, int):
            raw_val_idx = 0xFFFFFFFF
            val_type = 0x10  # TYPE_INT_DEC
            val_data = val & 0xFFFFFFFF
        else:
            raw_val_idx = idx[val]
            val_type = 0x03  # TYPE_STRING
            val_data = idx[val]
        attr_bytes.extend(
            struct.pack(
                "<IIIHBBI",
                0xFFFFFFFF,  # ns_idx
                idx[name],
                raw_val_idx,
                8,  # value size
                0,  # res0
                val_type,
                val_data,
            )
        )

    body = struct.pack(
        "<IIHHHHH",
        0xFFFFFFFF,  # namespace
        idx[element_name],
        20,  # attr_start
        20,  # attr_size
        len(attrs),
        0,  # id_index
        0,  # class_index
    ) + struct.pack("<H", 0)  # style_index
    chunk_size = 16 + len(body) + len(attr_bytes)
    header = struct.pack("<HHI", 0x0102, 16, chunk_size) + struct.pack("<II", 1, 0xFFFFFFFF)
    return header + body + bytes(attr_bytes)


def build_synthetic_axml_manifest(
    package_name: str = "com.example.reverseaistudio",
    version_name: str = "1.4.2",
    version_code: int = 42,
    min_sdk: int = 24,
    target_sdk: int = 34,
    app_label: str = "Sample Analyzer App",
    permissions: list[str] | None = None,
) -> bytes:
    perms = permissions if permissions is not None else ["android.permission.INTERNET"]
    string_list = [
        "manifest",
        "package",
        package_name,
        "versionName",
        version_name,
        "versionCode",
        "uses-sdk",
        "minSdkVersion",
        "targetSdkVersion",
        "application",
        "label",
        app_label,
        "uses-permission",
        "name",
        *perms,
    ]
    # Deduplicate preserving order
    unique_strings = list(dict.fromkeys(string_list))

    chunks = [
        _build_string_pool(unique_strings),
        _build_start_element(
            unique_strings,
            "manifest",
            [
                ("package", package_name),
                ("versionName", version_name),
                ("versionCode", version_code),
            ],
        ),
        _build_start_element(
            unique_strings,
            "uses-sdk",
            [("minSdkVersion", min_sdk), ("targetSdkVersion", target_sdk)],
        ),
        _build_start_element(
            unique_strings,
            "application",
            [("label", app_label)],
        ),
    ]
    for perm in perms:
        chunks.append(
            _build_start_element(unique_strings, "uses-permission", [("name", perm)])
        )

    payload = b"".join(chunks)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(payload)) + payload


def build_test_apk(
    dest: Path,
    package_name: str = "com.example.reverseaistudio",
    include_icon: bool = True,
    extra_entries: dict[str, bytes] | None = None,
) -> Path:
    manifest = build_synthetic_axml_manifest(
        package_name=package_name,
        permissions=[
            "android.permission.INTERNET",
            "android.permission.ACCESS_NETWORK_STATE",
        ],
    )
    # 1x1 PNG bytes
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00"
        b"\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("AndroidManifest.xml", manifest)
        zf.writestr("classes.dex", b"dex\n035\x00" + b"\x00" * 64)
        zf.writestr("lib/arm64-v8a/libnative.so", b"\x7fELF" + b"\x00" * 32)
        zf.writestr("META-INF/CERT.RSA", b"MOCK-CERT-CONTAINER")
        if include_icon:
            zf.writestr("res/mipmap-xxxhdpi/ic_launcher.png", tiny_png)
        if extra_entries:
            for name, content in extra_entries.items():
                zf.writestr(name, content)
    return dest


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        ENVIRONMENT="testing",
        DATABASE_URL=f"sqlite:///{tmp_path / 'test.db'}",
        SECRET_KEY="test-secret-key-for-pytest-only-32bytes!",
        LOCAL_STORAGE_PATH=str(tmp_path / "storage"),
        MAX_UPLOAD_SIZE_MB=20,
    )


@pytest.fixture()
def client(test_settings: Settings) -> Iterator[TestClient]:
    engine = create_engine(
        test_settings.DATABASE_URL,
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    storage = LocalStorageAdapter(test_settings.local_storage_dir)

    app = create_app()

    def override_get_db() -> Iterator[Session]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_storage_adapter] = lambda: storage

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    engine.dispose()
