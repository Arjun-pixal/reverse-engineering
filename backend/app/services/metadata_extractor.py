from __future__ import annotations

import hashlib
import logging
import re
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Android binary XML chunk types
RES_STRING_POOL_TYPE = 0x0001
RES_XML_START_ELEMENT_TYPE = 0x0102

# Android resource value types
TYPE_STRING = 0x03
TYPE_INT_DEC = 0x10
TYPE_INT_HEX = 0x11

APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
DEX_FILE_RE = re.compile(r"^classes\d*\.dex$")
NATIVE_LIB_RE = re.compile(r"^lib/([^/]+)/[^/]+\.so$")
CERT_FILE_RE = re.compile(r"^META-INF/[^/]+\.(RSA|DSA|EC)$", re.IGNORECASE)
ICON_CANDIDATE_RE = re.compile(
    r"^res/(?:mipmap|drawable)(?:-[^/]+)?/(?:ic_launcher|app_icon|icon)(?:_round)?\.(png|webp)$",
    re.IGNORECASE,
)


@dataclass
class ExtractedApkMetadata:
    app_name: str | None = None
    package_name: str | None = None
    version_name: str | None = None
    version_code: str | None = None
    min_sdk: str | None = None
    target_sdk: str | None = None
    compile_sdk: str | None = None
    icon_bytes: bytes | None = None
    icon_content_type: str | None = None
    has_manifest: bool = False
    has_dex: bool = False
    dex_count: int = 0
    native_abis: list[str] = field(default_factory=list)
    declared_permissions: list[str] = field(default_factory=list)
    signing_info: dict[str, Any] = field(default_factory=dict)
    extraction_engine: str = "zip+axml_fallback"
    extraction_limitations: list[str] = field(default_factory=list)


def _detect_apk_signature_block(apk_path: Path) -> bool:
    """Detect whether an APK Signing Block (v2/v3) magic marker exists before the EOCD/CD."""
    try:
        file_size = apk_path.stat().st_size
        with apk_path.open("rb") as handle:
            read_len = min(file_size, 65557)
            handle.seek(file_size - read_len)
            tail = handle.read(read_len)
            eocd_pos = tail.rfind(b"PK\x05\x06")
            if eocd_pos == -1 or len(tail) - eocd_pos < 22:
                return False
            cd_offset = struct.unpack_from("<I", tail, eocd_pos + 16)[0]
            if cd_offset < 24 or cd_offset > file_size:
                return False
            handle.seek(cd_offset - 16)
            return handle.read(16) == APK_SIG_BLOCK_MAGIC
    except OSError:
        return False


def _parse_axml_string_pool(data: bytes, offset: int) -> tuple[list[str], int]:
    """Parse an Android binary XML string pool chunk into a list of strings."""
    if offset + 28 > len(data):
        return [], offset
    chunk_type, _header_size, chunk_size = struct.unpack_from("<HHI", data, offset)
    if chunk_type != RES_STRING_POOL_TYPE or chunk_size < 28 or offset + chunk_size > len(data):
        return [], offset

    string_count, _style_count, flags, strings_start, _styles_start = struct.unpack_from(
        "<IIIII", data, offset + 8
    )
    is_utf8 = bool(flags & (1 << 8))
    offsets_base = offset + 28
    pool_base = offset + strings_start

    strings: list[str] = []
    for i in range(string_count):
        if offsets_base + (i + 1) * 4 > offset + chunk_size:
            break
        str_rel_off = struct.unpack_from("<I", data, offsets_base + i * 4)[0]
        pos = pool_base + str_rel_off
        if pos >= offset + chunk_size:
            strings.append("")
            continue
        try:
            if is_utf8:
                # Skip UTF-16 length (1 or 2 bytes)
                u16_len = data[pos]
                pos += 2 if (u16_len & 0x80) else 1
                if pos >= offset + chunk_size:
                    strings.append("")
                    continue
                u8_len = data[pos]
                if u8_len & 0x80 and pos + 1 < offset + chunk_size:
                    u8_len = ((u8_len & 0x7F) << 8) | data[pos + 1]
                    pos += 2
                else:
                    pos += 1
                raw = data[pos : min(pos + u8_len, offset + chunk_size)]
                strings.append(raw.decode("utf-8", errors="replace"))
            else:
                u16_len = struct.unpack_from("<H", data, pos)[0]
                if u16_len & 0x8000 and pos + 4 <= offset + chunk_size:
                    u16_len = ((u16_len & 0x7FFF) << 16) | struct.unpack_from("<H", data, pos + 2)[0]
                    pos += 4
                else:
                    pos += 2
                byte_len = u16_len * 2
                raw = data[pos : min(pos + byte_len, offset + chunk_size)]
                strings.append(raw.decode("utf-16-le", errors="replace"))
        except (struct.error, IndexError):
            strings.append("")

    return strings, offset + chunk_size


def _parse_binary_manifest(manifest_bytes: bytes) -> dict[str, Any]:
    """Best-effort pure-Python parser for Android binary AndroidManifest.xml (AXML)."""
    result: dict[str, Any] = {
        "package_name": None,
        "version_name": None,
        "version_code": None,
        "min_sdk": None,
        "target_sdk": None,
        "compile_sdk": None,
        "app_name": None,
        "permissions": [],
    }
    if len(manifest_bytes) < 8:
        return result

    file_type, header_size, file_size = struct.unpack_from("<HHI", manifest_bytes, 0)
    if file_type != 0x0003:  # RES_XML_TYPE
        return result

    pos = header_size
    limit = min(file_size, len(manifest_bytes))
    strings: list[str] = []
    permissions: set[str] = set()

    def get_str(idx: int) -> str | None:
        if 0 <= idx < len(strings):
            return strings[idx]
        return None

    while pos + 8 <= limit:
        chunk_type, chunk_header_size, chunk_size = struct.unpack_from("<HHI", manifest_bytes, pos)
        if chunk_size < 8 or pos + chunk_size > len(manifest_bytes):
            break

        if chunk_type == RES_STRING_POOL_TYPE and not strings:
            strings, pos = _parse_axml_string_pool(manifest_bytes, pos)
            continue

        if chunk_type == RES_XML_START_ELEMENT_TYPE and pos + 36 <= len(manifest_bytes):
            name_idx = struct.unpack_from("<I", manifest_bytes, pos + 20)[0]
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", manifest_bytes, pos + 24)
            element_name = get_str(name_idx) or ""

            attr_base = pos + 16 + attr_start
            attrs: dict[str, str] = {}
            for i in range(attr_count):
                a_pos = attr_base + i * attr_size
                if a_pos + 20 > pos + chunk_size:
                    break
                _ns_idx, a_name_idx, raw_val_idx = struct.unpack_from("<III", manifest_bytes, a_pos)
                _val_size, _res0, val_type, val_data = struct.unpack_from("<HBBI", manifest_bytes, a_pos + 12)
                attr_name = get_str(a_name_idx)
                if not attr_name:
                    continue

                value: str | None = None
                if val_type == TYPE_STRING:
                    value = get_str(val_data)
                elif raw_val_idx != 0xFFFFFFFF:
                    value = get_str(raw_val_idx)
                elif val_type == TYPE_INT_DEC:
                    value = str(struct.unpack("<i", struct.pack("<I", val_data))[0])
                elif val_type == TYPE_INT_HEX:
                    value = hex(val_data)

                if value is not None:
                    attrs[attr_name] = value

            if element_name == "manifest":
                result["package_name"] = attrs.get("package") or result["package_name"]
                result["version_name"] = attrs.get("versionName") or result["version_name"]
                result["version_code"] = attrs.get("versionCode") or result["version_code"]
                result["compile_sdk"] = attrs.get("compileSdkVersion") or result["compile_sdk"]
            elif element_name == "uses-sdk":
                result["min_sdk"] = attrs.get("minSdkVersion") or result["min_sdk"]
                result["target_sdk"] = attrs.get("targetSdkVersion") or result["target_sdk"]
            elif element_name == "uses-permission" or element_name == "uses-permission-sdk-23":
                perm_name = attrs.get("name")
                if perm_name:
                    permissions.add(perm_name)
            elif element_name == "application":
                label = attrs.get("label")
                if label and not label.startswith("@"):
                    result["app_name"] = label

        pos += chunk_size

    result["permissions"] = sorted(permissions)
    return result


def _extract_icon_from_zip(archive: zipfile.ZipFile) -> tuple[bytes | None, str | None]:
    density_rank = {
        "xxxhdpi": 6,
        "xxhdpi": 5,
        "xhdpi": 4,
        "hdpi": 3,
        "mdpi": 2,
        "ldpi": 1,
    }
    candidates: list[tuple[int, str]] = []
    for name in archive.namelist():
        match = ICON_CANDIDATE_RE.match(name)
        if not match:
            continue
        score = 0
        lower = name.lower()
        for density, rank in density_rank.items():
            if density in lower:
                score += rank * 10
                break
        if "ic_launcher." in lower:
            score += 5
        if lower.endswith(".png"):
            score += 2
        candidates.append((score, name))

    if not candidates:
        return None, None
    candidates.sort(key=lambda item: item[0], reverse=True)
    best_name = candidates[0][1]
    try:
        data = archive.read(best_name)
        if len(data) > 5 * 1024 * 1024:
            return None, None
        content_type = "image/webp" if best_name.lower().endswith(".webp") else "image/png"
        return data, content_type
    except (KeyError, zipfile.BadZipFile, OSError):
        return None, None


def _try_androguard_extraction(apk_path: Path) -> ExtractedApkMetadata | None:
    """Use Androguard when available for high-fidelity manifest, cert, and icon extraction."""
    try:
        from androguard.core.apk import APK  # type: ignore[import-not-found]
    except ImportError:
        return None

    try:
        apk = APK(str(apk_path))
        limitations: list[str] = []

        app_name = apk.get_app_name() or None
        package_name = apk.get_package() or None
        version_name = apk.get_androidversion_name() or None
        version_code_raw = apk.get_androidversion_code()
        version_code = str(version_code_raw) if version_code_raw is not None else None
        min_sdk = str(apk.get_min_sdk_version()) if apk.get_min_sdk_version() else None
        target_sdk = str(apk.get_target_sdk_version()) if apk.get_target_sdk_version() else None
        permissions = sorted(set(apk.get_permissions() or []))
        native_abis = sorted(set(apk.get_libraries() or []))

        with zipfile.ZipFile(apk_path, "r") as archive:
            names = archive.namelist()
            dex_files = [n for n in names if DEX_FILE_RE.match(n)]
            abis_from_zip = sorted({m.group(1) for n in names if (m := NATIVE_LIB_RE.match(n))})
            cert_files = sorted([n for n in names if CERT_FILE_RE.match(n)])
            icon_bytes, icon_content_type = None, None
            icon_path = apk.get_app_icon()
            if icon_path and icon_path in names and icon_path.lower().endswith((".png", ".webp")):
                raw = archive.read(icon_path)
                if len(raw) <= 5 * 1024 * 1024:
                    icon_bytes = raw
                    icon_content_type = "image/webp" if icon_path.lower().endswith(".webp") else "image/png"
            if icon_bytes is None:
                icon_bytes, icon_content_type = _extract_icon_from_zip(archive)

        schemes: list[str] = []
        if apk.is_signed_v1():
            schemes.append("v1")
        if apk.is_signed_v2():
            schemes.append("v2")
        if apk.is_signed_v3():
            schemes.append("v3")

        subject = None
        issuer = None
        serial_number = None
        sha256_fp = None
        valid_from = None
        valid_until = None
        certs = apk.get_certificates() or []
        if certs:
            cert = certs[0]
            try:
                subject = cert.subject.human_friendly
                issuer = cert.issuer.human_friendly
                serial_number = hex(cert.serial_number)
                sha256_fp = hashlib.sha256(cert.dump()).hexdigest()
                validity = cert["tbs_certificate"]["validity"]
                valid_from = str(validity["not_before"].native)
                valid_until = str(validity["not_after"].native)
            except Exception:
                limitations.append("Certificate fields could not be fully decoded.")

        signing_info: dict[str, Any] = {
            "present": bool(schemes or cert_files),
            "signature_schemes": schemes,
            "certificate_files": cert_files,
            "subject": subject,
            "issuer": issuer,
            "serial_number": serial_number,
            "sha256_fingerprint": sha256_fp,
            "valid_from": valid_from,
            "valid_until": valid_until,
            "notes": [],
        }

        if not app_name:
            limitations.append("Application label could not be resolved from resources.")
        if not icon_bytes:
            limitations.append("No raster launcher icon (PNG/WebP) was found; adaptive XML icons require resource rendering.")

        return ExtractedApkMetadata(
            app_name=app_name,
            package_name=package_name,
            version_name=version_name,
            version_code=version_code,
            min_sdk=min_sdk,
            target_sdk=target_sdk,
            compile_sdk=None,
            icon_bytes=icon_bytes,
            icon_content_type=icon_content_type,
            has_manifest=True,
            has_dex=bool(dex_files),
            dex_count=len(dex_files),
            native_abis=abis_from_zip or native_abis,
            declared_permissions=permissions,
            signing_info=signing_info,
            extraction_engine="androguard",
            extraction_limitations=limitations,
        )
    except Exception as exc:
        logger.warning("Androguard extraction failed, falling back to ZIP+AXML inspector: %s", exc)
        return None


def extract_apk_metadata(apk_path: Path) -> ExtractedApkMetadata:
    """Extract real static APK metadata using Androguard when available, else pure-Python ZIP+AXML."""
    androguard_result = _try_androguard_extraction(apk_path)
    if androguard_result is not None:
        return androguard_result

    limitations: list[str] = [
        "Using built-in pure-Python ZIP+AXML inspector (install Androguard in the worker image for full resource & X.509 certificate decoding)."
    ]

    has_manifest = False
    dex_files: list[str] = []
    native_abis: set[str] = set()
    cert_files: list[str] = []
    manifest_data: dict[str, Any] = {}
    icon_bytes: bytes | None = None
    icon_content_type: str | None = None

    with zipfile.ZipFile(apk_path, "r") as archive:
        names = archive.namelist()
        for name in names:
            if name == "AndroidManifest.xml":
                has_manifest = True
            if DEX_FILE_RE.match(name):
                dex_files.append(name)
            abi_match = NATIVE_LIB_RE.match(name)
            if abi_match:
                native_abis.add(abi_match.group(1))
            if CERT_FILE_RE.match(name):
                cert_files.append(name)

        if has_manifest:
            raw_manifest = archive.read("AndroidManifest.xml")
            # Guard against malformed huge manifest
            if len(raw_manifest) <= 20 * 1024 * 1024:
                manifest_data = _parse_binary_manifest(raw_manifest)
            else:
                limitations.append("AndroidManifest.xml exceeded 20 MB parsing limit.")

        icon_bytes, icon_content_type = _extract_icon_from_zip(archive)

    has_v1 = bool(cert_files)
    has_sig_block = _detect_apk_signature_block(apk_path)
    schemes: list[str] = []
    if has_v1:
        schemes.append("v1 (JAR)")
    if has_sig_block:
        schemes.append("v2/v3 (APK Signature Block detected)")

    signing_notes: list[str] = []
    if has_v1 or has_sig_block:
        signing_notes.append(
            "Signature container presence was detected; full X.509 certificate subject/fingerprint verification requires Androguard/apksigner."
        )

    if not manifest_data.get("app_name"):
        limitations.append(
            "App display name could not be resolved without decoding resources.arsc (Androguard/APKTool)."
        )
    if not icon_bytes:
        limitations.append(
            "No raster launcher icon (PNG/WebP) matched standard res/mipmap or res/drawable paths."
        )
    if not manifest_data.get("package_name"):
        limitations.append(
            "Package name could not be parsed from binary AndroidManifest.xml."
        )

    return ExtractedApkMetadata(
        app_name=manifest_data.get("app_name"),
        package_name=manifest_data.get("package_name"),
        version_name=manifest_data.get("version_name"),
        version_code=manifest_data.get("version_code"),
        min_sdk=manifest_data.get("min_sdk"),
        target_sdk=manifest_data.get("target_sdk"),
        compile_sdk=manifest_data.get("compile_sdk"),
        icon_bytes=icon_bytes,
        icon_content_type=icon_content_type,
        has_manifest=has_manifest,
        has_dex=bool(dex_files),
        dex_count=len(dex_files),
        native_abis=sorted(native_abis),
        declared_permissions=manifest_data.get("permissions", []),
        signing_info={
            "present": bool(schemes),
            "signature_schemes": schemes,
            "certificate_files": sorted(cert_files),
            "subject": None,
            "issuer": None,
            "serial_number": None,
            "sha256_fingerprint": None,
            "valid_from": None,
            "valid_until": None,
            "notes": signing_notes,
        },
        extraction_engine="zip+axml_fallback",
        extraction_limitations=limitations,
    )
