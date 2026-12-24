from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class SigningInfoSchema(BaseModel):
    present: bool = False
    signature_schemes: list[str] = []
    certificate_files: list[str] = []
    subject: str | None = None
    issuer: str | None = None
    serial_number: str | None = None
    sha256_fingerprint: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    notes: list[str] = []


class ApkMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    artifact_id: str
    app_name: str | None = None
    package_name: str | None = None
    version_name: str | None = None
    version_code: str | None = None
    min_sdk: str | None = None
    target_sdk: str | None = None
    compile_sdk: str | None = None
    has_icon: bool = False
    icon_url: str | None = None
    icon_content_type: str | None = None
    has_manifest: bool = False
    has_dex: bool = False
    dex_count: int = 0
    native_abis: list[str] = []
    declared_permissions: list[str] = []
    signing_info: dict[str, Any] = {}
    extraction_engine: str
    extraction_limitations: list[str] = []
    extracted_at: datetime


class ApkArtifactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    original_filename: str
    sha256: str
    file_size_bytes: int
    entry_count: int
    uncompressed_size_bytes: int
    compression_ratio: float
    is_duplicate: bool
    duplicate_of_artifact_id: str | None = None
    uploaded_at: datetime
    metadata: ApkMetadataResponse | None = None
