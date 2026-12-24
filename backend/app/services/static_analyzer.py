from __future__ import annotations

import os
import re
import shutil
import struct
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from app.services.metadata_extractor import (
    DEX_FILE_RE,
    NATIVE_LIB_RE,
    RES_STRING_POOL_TYPE,
    RES_XML_START_ELEMENT_TYPE,
    TYPE_INT_DEC,
    TYPE_INT_HEX,
    TYPE_STRING,
    _parse_axml_string_pool,
)
from app.services.secret_redactor import find_secret_indicators, mask_url_sensitive_params

TYPE_INT_BOOLEAN = 0x12

URL_RE = re.compile(rb"https?://[A-Za-z0-9._\-]+(?::\d{1,5})?(?:/[A-Za-z0-9._\-/?&=%~:+@#]*)?")
PRINTABLE_ASCII_MIN = 6
MAX_DEX_SCAN_BYTES = 16 * 1024 * 1024  # Cap per-DEX scan for safety/latency
MAX_TEXT_ASSET_BYTES = 512 * 1024
MAX_SOURCE_INDEX_ENTRIES = 600
MAX_API_REFERENCES = 150

# Standard XML/schema URLs that are boilerplate, not application API endpoints
_BOILERPLATE_HOSTS = {
    "schemas.android.com",
    "www.w3.org",
    "ns.adobe.com",
    "xmlpull.org",
    "xml.org",
    "schemas.xmlsoap.org",
    "apache.org",
    "www.apache.org",
    "purl.org",
    "iptc.org",
    "creativecommons.org",
    "example.com",
}

_PERMISSION_CATALOG: dict[str, tuple[str, str, str]] = {
    "android.permission.INTERNET": (
        "Network",
        "info",
        "Allows opening network sockets. Commonly required by apps that communicate with remote APIs or load web content.",
    ),
    "android.permission.ACCESS_NETWORK_STATE": (
        "Network",
        "info",
        "Allows checking whether network connectivity is available before making requests.",
    ),
    "android.permission.ACCESS_WIFI_STATE": (
        "Network",
        "info",
        "Allows reading basic Wi-Fi connection status information.",
    ),
    "android.permission.CAMERA": (
        "Hardware",
        "medium",
        "Grants access to the device camera hardware (e.g., photos, QR scanning, video calls).",
    ),
    "android.permission.RECORD_AUDIO": (
        "Hardware",
        "high",
        "Allows capturing audio from the microphone.",
    ),
    "android.permission.ACCESS_FINE_LOCATION": (
        "Location",
        "high",
        "Allows precise GPS/network location access.",
    ),
    "android.permission.ACCESS_COARSE_LOCATION": (
        "Location",
        "medium",
        "Allows approximate location access via Wi-Fi/cell towers.",
    ),
    "android.permission.ACCESS_BACKGROUND_LOCATION": (
        "Location",
        "high",
        "Allows reading location while the app is not in the foreground.",
    ),
    "android.permission.READ_CONTACTS": (
        "Personal Data",
        "high",
        "Allows reading the user's contacts list.",
    ),
    "android.permission.WRITE_CONTACTS": (
        "Personal Data",
        "high",
        "Allows modifying the user's contacts list.",
    ),
    "android.permission.READ_SMS": (
        "Messaging",
        "high",
        "Allows reading SMS messages stored on the device.",
    ),
    "android.permission.SEND_SMS": (
        "Messaging",
        "high",
        "Allows sending SMS messages, which may incur charges or transmit data.",
    ),
    "android.permission.READ_PHONE_STATE": (
        "Device Identity",
        "medium",
        "Allows reading cellular network info and certain phone state attributes.",
    ),
    "android.permission.READ_EXTERNAL_STORAGE": (
        "Storage",
        "medium",
        "Allows reading files from shared external storage.",
    ),
    "android.permission.WRITE_EXTERNAL_STORAGE": (
        "Storage",
        "medium",
        "Allows writing files to shared external storage (legacy on Android 10+).",
    ),
    "android.permission.MANAGE_EXTERNAL_STORAGE": (
        "Storage",
        "high",
        "Grants broad access to all files in shared storage.",
    ),
    "android.permission.SYSTEM_ALERT_WINDOW": (
        "System",
        "high",
        "Allows drawing overlays on top of other apps.",
    ),
    "android.permission.REQUEST_INSTALL_PACKAGES": (
        "System",
        "high",
        "Allows requesting installation of additional APK packages.",
    ),
    "android.permission.POST_NOTIFICATIONS": (
        "Notifications",
        "info",
        "Allows posting notifications on Android 13+.",
    ),
    "android.permission.WAKE_LOCK": (
        "Background",
        "low",
        "Allows keeping the CPU awake for background processing or media playback.",
    ),
    "android.permission.RECEIVE_BOOT_COMPLETED": (
        "Background",
        "low",
        "Allows starting receivers automatically after device reboot.",
    ),
    "android.permission.FOREGROUND_SERVICE": (
        "Background",
        "low",
        "Allows running persistent foreground services with a visible notification.",
    ),
}

_SDK_SIGNATURES: list[tuple[str, str, list[bytes]]] = [
    ("OkHttp", "Networking", [b"Lokhttp3/", b"okhttp3."]),
    ("Retrofit", "Networking", [b"Lretrofit2/", b"retrofit2."]),
    ("Volley", "Networking", [b"Lcom/android/volley/"]),
    ("Firebase Core/Analytics", "Analytics & Cloud", [b"Lcom/google/firebase/"]),
    ("Firebase Crashlytics", "Monitoring", [b"Lcom/google/firebase/crashlytics/"]),
    ("Google Play Services", "Platform SDK", [b"Lcom/google/android/gms/"]),
    ("Jetpack Compose", "UI Framework", [b"Landroidx/compose/"]),
    ("AndroidX Core", "AndroidX", [b"Landroidx/core/"]),
    ("Room Database", "Storage", [b"Landroidx/room/"]),
    ("SQLCipher", "Encrypted Storage", [b"Lnet/sqlcipher/", b"libsqlcipher.so"]),
    ("Realm", "Storage", [b"Lio/realm/", b"librealm-jni.so"]),
    ("Gson", "Serialization", [b"Lcom/google/gson/"]),
    ("Moshi", "Serialization", [b"Lcom/squareup/moshi/"]),
    ("Kotlinx Serialization", "Serialization", [b"Lkotlinx/serialization/"]),
    ("Kotlin Coroutines", "Concurrency", [b"Lkotlinx/coroutines/"]),
    ("RxJava", "Concurrency", [b"Lio/reactivex/"]),
    ("Dagger / Hilt", "Dependency Injection", [b"Ldagger/hilt/", b"Ldagger/"]),
    ("Koin", "Dependency Injection", [b"Lorg/koin/"]),
    ("Glide", "Media / Images", [b"Lcom/bumptech/glide/"]),
    ("Coil", "Media / Images", [b"Lcoil/"]),
    ("Picasso", "Media / Images", [b"Lcom/squareup/picasso/"]),
    ("ExoPlayer / Media3", "Media", [b"Lcom/google/android/exoplayer2/", b"Landroidx/media3/"]),
    ("Lottie", "Animation", [b"Lcom/airbnb/lottie/"]),
    ("Sentry", "Monitoring", [b"Lio/sentry/"]),
    ("Stripe SDK", "Payments", [b"Lcom/stripe/android/"]),
    ("Facebook SDK", "Social / Analytics", [b"Lcom/facebook/FacebookSdk"]),
    ("OneSignal", "Notifications", [b"Lcom/onesignal/"]),
    ("WebView / Chromium Bridge", "Web", [b"Landroid/webkit/WebView"]),
    ("SharedPreferences", "Storage", [b"Landroid/content/SharedPreferences"]),
    ("EncryptedSharedPreferences", "Encrypted Storage", [b"Landroidx/security/crypto/"]),
]


def detect_available_tools() -> dict[str, bool]:
    try:
        import androguard  # type: ignore[import-not-found]  # noqa: F401

        has_androguard = True
    except ImportError:
        has_androguard = False

    return {
        "builtin_inspector": True,
        "androguard": has_androguard,
        "jadx": shutil.which("jadx") is not None,
        "apktool": shutil.which("apktool") is not None,
    }


def _classify_origin(entry_name: str) -> str:
    lower = entry_name.lower()
    if lower == "androidmanifest.xml" or lower.endswith(".arsc"):
        return "binary_metadata"
    if lower.startswith("res/") and lower.endswith(".xml"):
        return "binary_metadata"
    if lower.endswith((".txt", ".json", ".properties", ".cfg", ".ini", ".html", ".js", ".css", ".md")):
        return "original_resource"
    if lower.endswith(".dex"):
        return "compiled_bytecode"
    return "raw_asset"


def build_archive_inventory(apk_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    category_counts: Counter[str] = Counter()
    category_bytes: Counter[str] = Counter()
    largest_files: list[dict[str, Any]] = []
    source_index: list[dict[str, Any]] = []
    total_entries = 0
    total_uncompressed = 0

    with zipfile.ZipFile(apk_path, "r") as zf:
        infos = sorted(zf.infolist(), key=lambda i: i.filename)
        total_entries = len(infos)
        for info in infos:
            name = info.filename
            size = max(info.file_size, 0)
            total_uncompressed += size

            if name.startswith("lib/"):
                cat = "Native Libraries"
            elif DEX_FILE_RE.match(name):
                cat = "DEX Bytecode"
            elif name.startswith("res/"):
                cat = "Resources (res/)"
            elif name.startswith("assets/"):
                cat = "Assets (assets/)"
            elif name.startswith("META-INF/"):
                cat = "META-INF / Signatures"
            elif name == "AndroidManifest.xml" or name == "resources.arsc":
                cat = "Manifest & Table"
            else:
                cat = "Other"

            category_counts[cat] += 1
            category_bytes[cat] += size
            largest_files.append({"path": name, "size_bytes": size, "category": cat})

            if len(source_index) < MAX_SOURCE_INDEX_ENTRIES and not name.endswith("/"):
                source_index.append(
                    {
                        "path": name,
                        "size_bytes": size,
                        "compressed_bytes": max(info.compress_size, 0),
                        "category": cat,
                        "origin": _classify_origin(name),
                    }
                )

    largest_files.sort(key=lambda item: item["size_bytes"], reverse=True)
    categories = [
        {
            "name": cat,
            "file_count": count,
            "size_bytes": category_bytes[cat],
        }
        for cat, count in category_counts.most_common()
    ]
    summary = {
        "total_entries": total_entries,
        "total_uncompressed_bytes": total_uncompressed,
        "indexed_entries": len(source_index),
        "truncated_index": total_entries > MAX_SOURCE_INDEX_ENTRIES,
        "categories": categories,
        "largest_files": largest_files[:15],
    }
    return summary, source_index


def detect_frameworks(apk_path: Path) -> list[dict[str, Any]]:
    evidence_map: dict[str, list[str]] = {}
    score_map: dict[str, int] = {}
    cat_map: dict[str, str] = {}

    def add_signal(name: str, category: str, points: int, evidence: str) -> None:
        cat_map[name] = category
        score_map[name] = min(score_map.get(name, 0) + points, 100)
        evidence_map.setdefault(name, [])
        if evidence not in evidence_map[name] and len(evidence_map[name]) < 8:
            evidence_map[name].append(evidence)

    with zipfile.ZipFile(apk_path, "r") as zf:
        names = zf.namelist()
        lower_names = {n.lower(): n for n in names}

        for n in names:
            nl = n.lower()
            # Flutter
            if nl.endswith("libflutter.so"):
                add_signal("Flutter", "Cross-Platform", 60, f"Found {n}")
            elif nl.endswith("libapp.so"):
                add_signal("Flutter", "Cross-Platform", 25, f"Found AOT Dart snapshot {n}")
            elif nl.startswith("assets/flutter_assets/"):
                add_signal("Flutter", "Cross-Platform", 30, f"Found flutter_assets entry ({n})")

            # React Native
            if nl.endswith("index.android.bundle"):
                add_signal("React Native", "Cross-Platform", 65, f"Found JS bundle {n}")
            elif nl.endswith("libreactnativejni.so") or nl.endswith("libhermes.so"):
                add_signal("React Native", "Cross-Platform", 45, f"Found native runtime {n}")

            # Unity
            if nl.endswith("libunity.so"):
                add_signal("Unity", "Game Engine", 65, f"Found {n}")
            elif nl.endswith("libil2cpp.so"):
                add_signal("Unity", "Game Engine", 35, f"Found IL2CPP library {n}")
            elif nl.startswith("assets/bin/data/"):
                add_signal("Unity", "Game Engine", 30, f"Found Unity data asset ({n})")

            # Cordova / Ionic
            if "assets/www/cordova.js" in nl or "assets/public/cordova.js" in nl:
                add_signal("Apache Cordova", "Hybrid Web", 65, f"Found {n}")
            if "capacitor.config.json" in nl or "capacitor.plugins.json" in nl:
                add_signal("Ionic / Capacitor", "Hybrid Web", 65, f"Found {n}")
            if "assets/public/index.html" in nl:
                add_signal("Ionic / Capacitor", "Hybrid Web", 25, f"Found {n}")

            # Xamarin / .NET MAUI
            if nl.endswith("libmonodroid.so") or nl.endswith("libmonosgen-2.0.so"):
                add_signal("Xamarin / .NET MAUI", "Cross-Platform", 60, f"Found Mono runtime {n}")
            elif nl.startswith("assemblies/") and nl.endswith(".dll"):
                add_signal("Xamarin / .NET MAUI", "Cross-Platform", 40, f"Found .NET assembly {n}")

            # Native C/C++
            if NATIVE_LIB_RE.match(n):
                add_signal("Native C/C++ (NDK)", "Native", 30, f"Found ELF shared library {n}")

        # Inspect DEX bytes for Kotlin / Java indicators
        dex_names = [n for n in names if DEX_FILE_RE.match(n)]
        if dex_names:
            add_signal("Android Java / DEX", "Native Android", 50, f"Found {len(dex_names)} DEX file(s)")
            for dex_name in dex_names[:3]:
                try:
                    info = zf.getinfo(dex_name)
                    if info.file_size > MAX_DEX_SCAN_BYTES:
                        continue
                    dex_bytes = zf.read(dex_name)
                    if b"Lkotlin/" in dex_bytes or b"kotlin.Metadata" in dex_bytes:
                        add_signal("Kotlin", "Native Android", 75, f"Detected Kotlin runtime/metadata markers in {dex_name}")
                    if b"Landroidx/compose/" in dex_bytes:
                        add_signal("Jetpack Compose", "UI Framework", 70, f"Detected Compose classes in {dex_name}")
                except (KeyError, zipfile.BadZipFile):
                    continue

        if "kotlin/kotlin.kotlin_builtins" in lower_names:
            add_signal("Kotlin", "Native Android", 40, "Found kotlin/kotlin.kotlin_builtins")

    results: list[dict[str, Any]] = []
    for name, score in sorted(score_map.items(), key=lambda x: x[1], reverse=True):
        results.append(
            {
                "name": name,
                "category": cat_map[name],
                "confidence": min(score, 99),
                "evidence": evidence_map[name],
            }
        )
    return results


def parse_manifest_components(apk_path: Path) -> dict[str, Any]:
    """Extract activities, services, receivers, providers, and key application flags from binary AndroidManifest.xml."""
    parsed: dict[str, Any] = {
        "activities": [],
        "services": [],
        "receivers": [],
        "providers": [],
        "application_flags": {},
        "verified": False,
    }
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            if "AndroidManifest.xml" not in zf.namelist():
                return parsed
            raw = zf.read("AndroidManifest.xml")
            if len(raw) < 8 or len(raw) > 20 * 1024 * 1024:
                return parsed
    except (zipfile.BadZipFile, OSError):
        return parsed

    file_type, header_size, file_size = struct.unpack_from("<HHI", raw, 0)
    if file_type != 0x0003:
        return parsed

    pos = header_size
    limit = min(file_size, len(raw))
    strings: list[str] = []

    def get_str(idx: int) -> str | None:
        return strings[idx] if 0 <= idx < len(strings) else None

    while pos + 8 <= limit:
        chunk_type, _chunk_header_size, chunk_size = struct.unpack_from("<HHI", raw, pos)
        if chunk_size < 8 or pos + chunk_size > len(raw):
            break
        if chunk_type == RES_STRING_POOL_TYPE and not strings:
            strings, pos = _parse_axml_string_pool(raw, pos)
            continue

        if chunk_type == RES_XML_START_ELEMENT_TYPE and pos + 36 <= len(raw):
            name_idx = struct.unpack_from("<I", raw, pos + 20)[0]
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", raw, pos + 24)
            elem = get_str(name_idx) or ""
            attr_base = pos + 16 + attr_start
            attrs: dict[str, Any] = {}
            for i in range(attr_count):
                a_pos = attr_base + i * attr_size
                if a_pos + 20 > pos + chunk_size:
                    break
                _ns_idx, a_name_idx, raw_val_idx = struct.unpack_from("<III", raw, a_pos)
                _val_size, _res0, val_type, val_data = struct.unpack_from("<HBBI", raw, a_pos + 12)
                a_name = get_str(a_name_idx)
                if not a_name:
                    continue
                if val_type == TYPE_STRING:
                    attrs[a_name] = get_str(val_data)
                elif val_type == TYPE_INT_BOOLEAN:
                    attrs[a_name] = bool(val_data != 0)
                elif raw_val_idx != 0xFFFFFFFF:
                    attrs[a_name] = get_str(raw_val_idx)
                elif val_type == TYPE_INT_DEC:
                    attrs[a_name] = str(struct.unpack("<i", struct.pack("<I", val_data))[0])
                elif val_type == TYPE_INT_HEX:
                    attrs[a_name] = hex(val_data)

            if elem == "application":
                for flag in ("debuggable", "allowBackup", "usesCleartextTraffic", "extractNativeLibs", "testOnly"):
                    if flag in attrs:
                        parsed["application_flags"][flag] = attrs[flag]
                parsed["verified"] = True
            elif elem in ("activity", "activity-alias", "service", "receiver", "provider"):
                comp_name = attrs.get("name")
                if comp_name:
                    key = {
                        "activity": "activities",
                        "activity-alias": "activities",
                        "service": "services",
                        "receiver": "receivers",
                        "provider": "providers",
                    }[elem]
                    parsed[key].append(
                        {
                            "name": str(comp_name),
                            "type": elem,
                            "exported": attrs.get("exported"),
                            "permission": attrs.get("permission"),
                            "source": "verified_manifest",
                        }
                    )
                    parsed["verified"] = True

        pos += chunk_size

    return parsed


def classify_permissions(permissions: list[str]) -> list[dict[str, Any]]:
    classified: list[dict[str, Any]] = []
    for perm in sorted(set(permissions)):
        if perm in _PERMISSION_CATALOG:
            category, risk, purpose = _PERMISSION_CATALOG[perm]
        elif perm.startswith("android.permission."):
            category, risk, purpose = (
                "Android System",
                "info",
                "Standard Android platform permission declared in the manifest.",
            )
        else:
            category, risk, purpose = (
                "Custom / Vendor",
                "info",
                "App-defined or third-party SDK permission declared in the manifest.",
            )
        classified.append(
            {
                "name": perm,
                "category": category,
                "risk": risk,
                "purpose": purpose,
                "usage_note": "Declared in AndroidManifest.xml. Static declaration alone does not confirm runtime usage.",
            }
        )
    return classified


def detect_dependencies_and_apis(
    apk_path: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan DEX bytecode strings and small text assets for SDKs, URL references, and secret indicators."""
    deps_found: dict[str, dict[str, Any]] = {}
    api_refs: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    secret_hits: list[dict[str, Any]] = []

    with zipfile.ZipFile(apk_path, "r") as zf:
        names = zf.namelist()

        # Check META-INF/*.version files (often emitted by AndroidX / Jetpack)
        for name in names:
            if name.startswith("META-INF/") and name.endswith(".version"):
                lib_id = os.path.basename(name)[:-len(".version")]
                try:
                    ver = zf.read(name).decode("utf-8", errors="ignore").strip()[:48]
                except (KeyError, zipfile.BadZipFile):
                    ver = ""
                deps_found[lib_id] = {
                    "name": lib_id,
                    "category": "Maven / AndroidX Artifact",
                    "version": ver or None,
                    "confidence": 95,
                    "evidence": f"Found {name}",
                }

        # Scan DEX files (capped for performance)
        for name in names:
            if not DEX_FILE_RE.match(name):
                continue
            try:
                info = zf.getinfo(name)
                if info.file_size > MAX_DEX_SCAN_BYTES:
                    continue
                data = zf.read(name)
            except (KeyError, zipfile.BadZipFile):
                continue

            for sdk_name, category, markers in _SDK_SIGNATURES:
                if sdk_name in deps_found:
                    continue
                for marker in markers:
                    if marker in data:
                        deps_found[sdk_name] = {
                            "name": sdk_name,
                            "category": category,
                            "version": None,
                            "confidence": 85,
                            "evidence": f"Matched marker in {name}",
                        }
                        break

            # URL extraction from DEX
            for m in URL_RE.finditer(data):
                if len(api_refs) >= MAX_API_REFERENCES:
                    break
                raw_url = m.group(0).decode("ascii", errors="ignore").rstrip(").,;\"'")
                if not raw_url or len(raw_url) < 10:
                    continue
                lower_url = raw_url.lower()
                if any(host in lower_url for host in _BOILERPLATE_HOSTS):
                    continue
                masked_url, was_masked = mask_url_sensitive_params(raw_url)
                if masked_url in seen_urls:
                    continue
                seen_urls.add(masked_url)
                api_refs.append(
                    {
                        "url": masked_url,
                        "scheme": "https" if lower_url.startswith("https://") else "http",
                        "source_file": name,
                        "confidence": "medium",
                        "sensitive_masked": was_masked,
                        "note": "Static string reference only; endpoint was NOT contacted.",
                    }
                )

        # Also scan small plain-text config/asset files for URLs and secret patterns
        for name in names:
            lower = name.lower()
            if not lower.endswith((".json", ".properties", ".cfg", ".txt", ".xml")):
                continue
            if lower.startswith("res/") and lower.endswith(".xml"):
                continue  # Binary AXML
            try:
                info = zf.getinfo(name)
                if info.file_size == 0 or info.file_size > MAX_TEXT_ASSET_BYTES:
                    continue
                raw_text = zf.read(name).decode("utf-8", errors="ignore")
            except (KeyError, zipfile.BadZipFile):
                continue

            for m in URL_RE.finditer(raw_text.encode("utf-8", errors="ignore")):
                if len(api_refs) >= MAX_API_REFERENCES:
                    break
                raw_url = m.group(0).decode("ascii", errors="ignore").rstrip(").,;\"'")
                if not raw_url or any(h in raw_url.lower() for h in _BOILERPLATE_HOSTS):
                    continue
                masked_url, was_masked = mask_url_sensitive_params(raw_url)
                if masked_url in seen_urls:
                    continue
                seen_urls.add(masked_url)
                api_refs.append(
                    {
                        "url": masked_url,
                        "scheme": "https" if raw_url.lower().startswith("https://") else "http",
                        "source_file": name,
                        "confidence": "high",
                        "sensitive_masked": was_masked,
                        "note": "Found in readable resource/config file; endpoint was NOT contacted.",
                    }
                )

            if len(secret_hits) < 20:
                for hit in find_secret_indicators(raw_text):
                    secret_hits.append(
                        {
                            "source_file": name,
                            "type": hit["type"],
                            "redacted_preview": hit["redacted_preview"],
                        }
                    )

        # Check native lib names for known SDKs
        for name in names:
            nl = name.lower()
            for sdk_name, category, markers in _SDK_SIGNATURES:
                if sdk_name in deps_found:
                    continue
                for marker in markers:
                    m_str = marker.decode("utf-8", errors="ignore").lower()
                    if m_str.endswith(".so") and nl.endswith(m_str):
                        deps_found[sdk_name] = {
                            "name": sdk_name,
                            "category": category,
                            "version": None,
                            "confidence": 90,
                            "evidence": f"Found native library {name}",
                        }
                        break

    return sorted(deps_found.values(), key=lambda d: (d["category"], d["name"])), api_refs, secret_hits


def build_security_findings(
    components: dict[str, Any],
    api_refs: list[dict[str, Any]],
    permissions: list[dict[str, Any]],
    secret_hits: list[dict[str, Any]],
    signing_info: dict[str, Any],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    flags = components.get("application_flags", {}) or {}

    if flags.get("debuggable") is True:
        findings.append(
            {
                "id": "SEC-DEBUGGABLE",
                "title": "Application appears marked debuggable",
                "severity": "high",
                "confidence": "high",
                "evidence": "AndroidManifest.xml application attribute android:debuggable=true",
                "remediation": "Disable android:debuggable in production release builds.",
            }
        )

    if flags.get("allowBackup") is True:
        findings.append(
            {
                "id": "SEC-ALLOW-BACKUP",
                "title": "Application backup enabled (android:allowBackup=true)",
                "severity": "medium",
                "confidence": "high",
                "evidence": "AndroidManifest.xml application attribute android:allowBackup=true",
                "remediation": "Set android:allowBackup=false or define strict data_extraction_rules / fullBackupContent exclusions for sensitive data.",
            }
        )

    if flags.get("usesCleartextTraffic") is True:
        findings.append(
            {
                "id": "SEC-CLEARTEXT-FLAG",
                "title": "Cleartext HTTP traffic explicitly permitted",
                "severity": "medium",
                "confidence": "high",
                "evidence": "AndroidManifest.xml application attribute android:usesCleartextTraffic=true",
                "remediation": "Enforce HTTPS via android:usesCleartextTraffic=false and a restrictive Network Security Configuration.",
            }
        )

    http_refs = [r for r in api_refs if r.get("scheme") == "http"]
    if http_refs:
        sample = ", ".join(r["url"][:64] for r in http_refs[:3])
        findings.append(
            {
                "id": "SEC-HTTP-URLS",
                "title": f"Found {len(http_refs)} non-TLS http:// URL reference(s)",
                "severity": "low",
                "confidence": "medium",
                "evidence": f"Static string references include: {sample}",
                "remediation": "Review whether these URLs are used for live traffic; migrate active endpoints to HTTPS.",
            }
        )

    exported_no_perm = []
    for key in ("activities", "services", "receivers", "providers"):
        for comp in components.get(key, []) or []:
            if comp.get("exported") is True and not comp.get("permission"):
                exported_no_perm.append(f"{comp.get('type')}: {comp.get('name')}")
    if exported_no_perm:
        findings.append(
            {
                "id": "SEC-EXPORTED-COMPONENTS",
                "title": f"{len(exported_no_perm)} exported component(s) without an explicit permission attribute",
                "severity": "medium",
                "confidence": "medium",
                "evidence": "; ".join(exported_no_perm[:5]),
                "remediation": "Verify each exported component intentionally accepts external intents and validates untrusted input.",
            }
        )

    high_risk_perms = [p["name"] for p in permissions if p.get("risk") == "high"]
    if high_risk_perms:
        findings.append(
            {
                "id": "SEC-HIGH-RISK-PERMS",
                "title": f"{len(high_risk_perms)} sensitive/high-impact permission(s) declared",
                "severity": "low",
                "confidence": "high",
                "evidence": ", ".join(high_risk_perms[:8]),
                "remediation": "Apply least privilege: confirm each declared permission is strictly required by an active user-facing feature.",
            }
        )

    if secret_hits:
        evidence = "; ".join(f"{h['type']} in {h['source_file']} ({h['redacted_preview']})" for h in secret_hits[:4])
        findings.append(
            {
                "id": "SEC-POTENTIAL-SECRET",
                "title": f"Detected {len(secret_hits)} potential secret pattern match(es) (redacted)",
                "severity": "high",
                "confidence": "medium",
                "evidence": evidence,
                "remediation": "Rotate any real credentials immediately and avoid embedding long-lived secrets in client APK packages.",
            }
        )

    if not signing_info.get("present"):
        findings.append(
            {
                "id": "SEC-UNSIGNED",
                "title": "No APK signature container detected",
                "severity": "info",
                "confidence": "medium",
                "evidence": "Neither META-INF signature files nor an APK Signature Block (v2/v3) marker were detected.",
                "remediation": "Release APKs must be signed using APK Signature Scheme v2/v3 before distribution.",
            }
        )

    return findings


def build_performance_findings(
    file_size_bytes: int,
    dex_count: int,
    resources_summary: dict[str, Any],
    native_abis: list[str],
) -> list[dict[str, Any]]:
    disclaimer = (
        "Static indicator only: APK inspection cannot measure actual runtime frame drops, CPU spikes, or startup lag."
    )
    findings: list[dict[str, Any]] = []

    if file_size_bytes > 50 * 1024 * 1024:
        mb = round(file_size_bytes / (1024 * 1024), 1)
        findings.append(
            {
                "id": "PERF-LARGE-APK",
                "title": f"Large APK package size ({mb} MB)",
                "impact": "medium",
                "evidence": f"Compressed APK size is {mb} MB.",
                "recommendation": "Consider Android App Bundles (AAB), ABI splits, and compressing oversized media assets.",
                "disclaimer": disclaimer,
            }
        )

    if dex_count > 3:
        findings.append(
            {
                "id": "PERF-MULTIDEX",
                "title": f"High DEX file count ({dex_count} DEX files)",
                "impact": "medium",
                "evidence": f"Detected {dex_count} classes*.dex files inside the archive.",
                "recommendation": "Review R8/ProGuard shrinking and unused transitive dependencies to reduce bytecode footprint.",
                "disclaimer": disclaimer,
            }
        )

    large_assets = [
        f for f in resources_summary.get("largest_files", [])
        if f.get("size_bytes", 0) >= 5 * 1024 * 1024
    ]
    if large_assets:
        top = ", ".join(
            f"{a['path']} ({round(a['size_bytes'] / (1024 * 1024), 1)} MB)"
            for a in large_assets[:3]
        )
        findings.append(
            {
                "id": "PERF-LARGE-ENTRIES",
                "title": f"{len(large_assets)} large uncompressed archive file(s) (>= 5 MB)",
                "impact": "low",
                "evidence": top,
                "recommendation": "Evaluate lazy loading, WebP/AVIF media conversion, or moving large static assets to on-demand delivery.",
                "disclaimer": disclaimer,
            }
        )

    if len(native_abis) >= 4:
        findings.append(
            {
                "id": "PERF-MANY-ABIS",
                "title": f"Bundles native libraries for {len(native_abis)} ABIs",
                "impact": "low",
                "evidence": f"ABIs present: {', '.join(native_abis)}",
                "recommendation": "Use ABI splits or Play App Bundle delivery so devices download only their matching architecture.",
                "disclaimer": disclaimer,
            }
        )

    if not findings:
        findings.append(
            {
                "id": "PERF-BASELINE",
                "title": "No static bloat thresholds exceeded",
                "impact": "info",
                "evidence": (
                    f"APK size {round(file_size_bytes / (1024 * 1024), 2)} MB, "
                    f"{dex_count} DEX file(s), {len(native_abis)} native ABI(s)."
                ),
                "recommendation": "Use Android Profiler / Macrobenchmark on a real device for actual runtime performance testing.",
                "disclaimer": disclaimer,
            }
        )

    return findings


def read_safe_archive_entry(apk_path: Path, entry_path: str) -> dict[str, Any]:
    """Read-only preview of a single APK entry with strict path-traversal and size caps."""
    if not entry_path or "\x00" in entry_path or entry_path.startswith(("/", "\\")) or ".." in entry_path.split("/"):
        raise ValueError("Invalid or unsafe archive entry path.")

    with zipfile.ZipFile(apk_path, "r") as zf:
        if entry_path not in zf.namelist():
            raise FileNotFoundError("Entry not found inside APK archive.")
        info = zf.getinfo(entry_path)
        origin = _classify_origin(entry_path)

        read_limit = min(info.file_size, 256 * 1024)
        with zf.open(info, "r") as handle:
            data = handle.read(read_limit)

        truncated = info.file_size > read_limit
        lower = entry_path.lower()

        if lower.endswith((".json", ".txt", ".properties", ".cfg", ".ini", ".html", ".js", ".css", ".md", ".version")):
            text = data.decode("utf-8", errors="replace")
            return {
                "path": entry_path,
                "size_bytes": info.file_size,
                "origin": origin,
                "language": (
                    "json" if lower.endswith(".json")
                    else "javascript" if lower.endswith(".js")
                    else "html" if lower.endswith(".html")
                    else "css" if lower.endswith(".css")
                    else "ini" if lower.endswith((".properties", ".cfg", ".ini"))
                    else "plaintext"
                ),
                "content": text,
                "truncated": truncated,
                "note": "Read-only original text resource extracted from the APK archive.",
            }

        # For binary XML/DEX/assets, show an honest structured hex/ASCII preview (never fabricate source code)
        lines: list[str] = []
        preview_bytes = data[:4096]
        for offset in range(0, len(preview_bytes), 16):
            chunk = preview_bytes[offset : offset + 16]
            hex_part = " ".join(f"{b:02x}" for b in chunk)
            ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(f"{offset:08x}  {hex_part:<47}  |{ascii_part}|")

        header_note = (
            "Binary Android file — showing read-only hex/ASCII preview. "
            "Install JADX/APKTool for decompiled Java/Smali approximations."
            if origin in ("binary_metadata", "compiled_bytecode")
            else "Binary asset — showing read-only hex/ASCII preview."
        )
        return {
            "path": entry_path,
            "size_bytes": info.file_size,
            "origin": origin,
            "language": "plaintext",
            "content": "\n".join(lines) if lines else "(Empty entry)",
            "truncated": info.file_size > len(preview_bytes),
            "note": header_note,
        }
