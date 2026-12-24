from __future__ import annotations

import zipfile
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.services.metadata_extractor import DEX_FILE_RE

MAX_DEX_SCAN_BYTES = 16 * 1024 * 1024

# Static indicators associated with main-thread stalls, heavy tab transitions, or memory pressure
_UI_LAG_INDICATORS: list[tuple[str, str, str, list[bytes], str, list[str]]] = [
    (
        "LAG-SYNC-PREFS-COMMIT",
        "Synchronous SharedPreferences.commit() marker detected",
        "high",
        [b"SharedPreferences$Editor;->commit", b"commit()Z"],
        "Calling commit() blocks the calling thread (often the UI/main thread) until disk I/O completes, which can cause noticeable stutter during tab switches.",
        [
            "Replace SharedPreferences.edit().commit() with .apply() for non-blocking background disk writes.",
            "For frequent reads/writes, migrate to Jetpack DataStore (Preferences or Proto DataStore) using Kotlin Coroutines.",
        ],
    ),
    (
        "LAG-LEGACY-ASYNCTASK",
        "Legacy AsyncTask usage detected",
        "medium",
        [b"Landroid/os/AsyncTask;"],
        "AsyncTask is deprecated and can cause memory leaks, lifecycle bugs, and serial queue delays when multiple tabs trigger background work simultaneously.",
        [
            "Migrate AsyncTask implementations to Kotlin Coroutines (lifecycleScope / viewModelScope with Dispatchers.IO) or WorkManager for deferrable tasks.",
            "Cancel pending coroutines/jobs automatically when a tab or Fragment is destroyed or paused.",
        ],
    ),
    (
        "LAG-BITMAP-DECODE",
        "Direct BitmapFactory decoding markers detected",
        "medium",
        [b"Landroid/graphics/BitmapFactory;"],
        "Decoding full-resolution bitmaps on the UI thread or without downsampling causes GC pauses, high RAM pressure, and janky tab transitions.",
        [
            "Load images asynchronously with Coil, Glide, or Picasso with proper target sizing (inSampleSize / resize).",
            "Convert large PNG/JPEG drawables to WebP and avoid keeping large bitmaps in memory across inactive tabs.",
        ],
    ),
    (
        "LAG-WEBVIEW-HEAVY",
        "WebView component marker detected",
        "medium",
        [b"Landroid/webkit/WebView;"],
        "Initializing or switching between tabs containing WebViews consumes substantial RAM and CPU, often making the phone feel sluggish.",
        [
            "Lazy-initialize WebViews only when the user actually opens that tab, and destroy/detach them properly in onDestroyView().",
            "Disable unnecessary WebView features (e.g., unused JS bridges, hardware layer leaks) and consider Custom Tabs for external pages.",
        ],
    ),
    (
        "LAG-REFLECTION-HEAVY",
        "Java Reflection API markers detected",
        "low",
        [b"Ljava/lang/reflect/Method;", b"Ljava/lang/reflect/Field;"],
        "Heavy runtime reflection (common in unconfigured serializers or dynamic DI) slows cold start and first-time tab inflation.",
        [
            "Prefer compile-time code generation (Moshi/Kotlinx Serialization, Hilt/Dagger, ViewBinding) instead of runtime reflection.",
            "Enable R8 full mode with minimal targeted keep rules.",
        ],
    ),
    (
        "LAG-THREAD-SLEEP",
        "Thread.sleep() marker detected",
        "medium",
        [b"Ljava/lang/Thread;->sleep", b"Thread;->sleep"],
        "If called on the main/UI thread or holding a lock needed by the UI, Thread.sleep() directly freezes tab switching and triggers ANR risk.",
        [
            "Search your source code for Thread.sleep() and replace delays on the UI thread with coroutine delay() or Handler.postDelayed().",
        ],
    ),
    (
        "LAG-LISTVIEW-LEGACY",
        "Legacy ListView/GridView marker detected",
        "low",
        [b"Landroid/widget/ListView;", b"Landroid/widget/GridView;"],
        "Older ListView layouts without strict ViewHolder reuse or modern diffing can cause dropped frames when loading tab lists.",
        [
            "Migrate to RecyclerView with ListAdapter + DiffUtil, or Jetpack Compose LazyColumn with stable item keys.",
        ],
    ),
]

# Known third-party analytics, ads, and telemetry host keywords
_TRACKER_KEYWORDS = {
    "Analytics / Telemetry": (
        "google-analytics",
        "analytics.",
        "firebase",
        "app-measurement",
        "amplitude",
        "mixpanel",
        "appsflyer",
        "adjust.com",
        "segment.io",
        "segment.com",
        "graph.facebook.com",
        "clevertap",
        "moengage",
        "branch.io",
    ),
    "Ads / Marketing": (
        "googlesyndication",
        "doubleclick",
        "admob",
        "googleadservices",
        "unityads",
        "applovin",
        "ironsource",
        "vungle",
        "chartboost",
        "mopub",
    ),
    "Crash / Monitoring": (
        "sentry.io",
        "crashlytics",
        "bugsnag",
        "datadoghq",
        "newrelic",
        "instabug",
    ),
}

_HEAVY_INIT_SDK_KEYWORDS = (
    "firebase",
    "google play services",
    "facebook sdk",
    "sentry",
    "onesignal",
    "stripe",
    "realm",
    "exoplayer",
    "webview",
)


def _classify_host(host: str) -> str:
    h = host.lower()
    for category, keywords in _TRACKER_KEYWORDS.items():
        if any(k in h for k in keywords):
            return category
    return "App Backend / Other"


def analyze_deep_diagnostics(
    apk_path: Path,
    file_size_bytes: int,
    dex_count: int,
    native_abis: list[str],
    components: dict[str, Any],
    dependencies: list[dict[str, Any]],
    api_references: list[dict[str, Any]],
    resources_summary: dict[str, Any],
    security_findings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build an evidence-based diagnostic report for UI/tab lag indicators, unwanted APIs, app holes, and a prioritized fix plan."""
    disclaimer = (
        "Static analysis only: exact millisecond tab-switch lag and live API call frequency "
        "must be measured on a physical phone using Android Studio Profiler, Network Inspector, or Perfetto."
    )

    # 1. Scan DEX files for UI-thread / tab-switch lag indicators
    lag_indicators: list[dict[str, Any]] = []
    matched_ids: set[str] = set()
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            dex_names = [n for n in zf.namelist() if DEX_FILE_RE.match(n)]
            for dex_name in dex_names[:4]:
                info = zf.getinfo(dex_name)
                if info.file_size > MAX_DEX_SCAN_BYTES:
                    continue
                data = zf.read(dex_name)
                for ind_id, title, severity, markers, why, fixes in _UI_LAG_INDICATORS:
                    if ind_id in matched_ids:
                        continue
                    for marker in markers:
                        if marker in data:
                            matched_ids.add(ind_id)
                            lag_indicators.append(
                                {
                                    "id": ind_id,
                                    "title": title,
                                    "severity": severity,
                                    "evidence": f"Matched bytecode marker in {dex_name} ({marker.decode('ascii', errors='ignore')})",
                                    "why_it_matters": why,
                                    "fix_steps": fixes,
                                }
                            )
                            break
    except (zipfile.BadZipFile, OSError):
        pass

    # Check extractNativeLibs=true (increases install size / disk footprint)
    app_flags = (components or {}).get("application_flags", {}) or {}
    if app_flags.get("extractNativeLibs") is True:
        lag_indicators.append(
            {
                "id": "LAG-EXTRACT-NATIVE-LIBS",
                "title": "extractNativeLibs=true doubles native library disk usage on install",
                "severity": "low",
                "evidence": "AndroidManifest.xml sets android:extractNativeLibs=true",
                "why_it_matters": "Forces Android to copy .so files out of the APK during installation, slowing installs and using extra phone storage.",
                "fix_steps": [
                    "Set android:extractNativeLibs=false (default in modern AGP) so Android maps page-aligned native libs directly from the APK.",
                ],
            }
        )

    # Check startup SDK density
    heavy_sdks = [
        d["name"]
        for d in (dependencies or [])
        if any(k in d["name"].lower() for k in _HEAVY_INIT_SDK_KEYWORDS)
    ]
    if len(heavy_sdks) >= 3:
        lag_indicators.append(
            {
                "id": "LAG-HEAVY-STARTUP-SDKS",
                "title": f"{len(heavy_sdks)} heavy SDKs detected (potential slow cold start / RAM pressure)",
                "severity": "medium",
                "evidence": f"Detected SDKs: {', '.join(heavy_sdks[:8])}",
                "why_it_matters": "Many SDKs auto-initialize inside Application.onCreate() via ContentProviders, delaying startup and increasing baseline memory usage on the phone.",
                "fix_steps": [
                    "Audit merged AndroidManifest.xml for auto-initialized ContentProviders and disable unneeded auto-init flags.",
                    "Use Jetpack App Startup or lazy-initialize analytics/payments/media SDKs after the first frame renders.",
                ],
            }
        )

    # 2. Unwanted / Third-party / Excessive API & Host Audit
    host_counts: Counter[str] = Counter()
    host_schemes: dict[str, set[str]] = {}
    host_sources: dict[str, set[str]] = {}
    host_categories: dict[str, str] = {}

    for ref in api_references or []:
        raw_url = ref.get("url", "")
        try:
            parts = urlsplit(raw_url)
            host = parts.netloc.lower()
        except ValueError:
            continue
        if not host:
            continue
        host_counts[host] += 1
        host_schemes.setdefault(host, set()).add(ref.get("scheme", "http"))
        host_sources.setdefault(host, set()).add(ref.get("source_file", "unknown"))
        host_categories[host] = _classify_host(host)

    network_audit: list[dict[str, Any]] = []
    unwanted_count = 0
    for host, count in host_counts.most_common(40):
        cat = host_categories[host]
        schemes = sorted(host_schemes[host])
        is_third_party_noise = cat in ("Analytics / Telemetry", "Ads / Marketing", "Crash / Monitoring")
        if is_third_party_noise:
            unwanted_count += 1
        network_audit.append(
            {
                "host": host,
                "category": cat,
                "reference_count": count,
                "schemes": schemes,
                "uses_cleartext_http": "http" in schemes,
                "is_potential_unwanted_call": is_third_party_noise,
                "source_files": sorted(host_sources[host])[:4],
                "recommendation": (
                    "Verify in Android Studio Network Inspector whether this third-party host fires repeatedly on tab switches; batch or defer calls if unnecessary."
                    if is_third_party_noise
                    else (
                        "Migrate this host to HTTPS to avoid slow cleartext redirects or platform blocking."
                        if "http" in schemes
                        else "Cache responses with OkHttp Cache-Control and avoid re-fetching identical data on every tab switch."
                    )
                ),
            }
        )

    # 3. Prioritized Developer Fix Plan (P0 -> P3)
    fix_plan: list[dict[str, Any]] = []

    for sf in security_findings or []:
        sev = sf.get("severity", "info")
        priority = "P0 Critical" if sev == "high" else "P1 High" if sev == "medium" else "P3 Low"
        fix_plan.append(
            {
                "priority": priority,
                "area": "Security / App Hole",
                "issue": sf["title"],
                "evidence": sf.get("evidence", ""),
                "why_it_matters": "Potential security, privacy, or misconfiguration gap found statically in the APK.",
                "fix_steps": [sf.get("remediation", "Review and harden this configuration.")],
                "verify_with": "Re-scan rebuilt release APK in Reverse AI Studio + inspect merged AndroidManifest.xml.",
            }
        )

    for lag in lag_indicators:
        sev = lag.get("severity", "low")
        priority = "P1 High" if sev == "high" else "P2 Medium"
        fix_plan.append(
            {
                "priority": priority,
                "area": "Tab Switch / UI Lag",
                "issue": lag["title"],
                "evidence": lag["evidence"],
                "why_it_matters": lag["why_it_matters"],
                "fix_steps": lag["fix_steps"],
                "verify_with": "Android Studio CPU Profiler (System Trace) & JankStats while switching tabs on a real phone.",
            }
        )

    if unwanted_count > 0:
        tracker_hosts = ", ".join(
            item["host"] for item in network_audit if item["is_potential_unwanted_call"]
        )[:180]
        fix_plan.append(
            {
                "priority": "P2 Medium",
                "area": "Unwanted Network Calls",
                "issue": f"Found {unwanted_count} third-party analytics/ads/telemetry host reference(s)",
                "evidence": tracker_hosts,
                "why_it_matters": "Background telemetry or ad beacons firing on every tab change consume battery, CPU, and mobile data.",
                "fix_steps": [
                    "Batch analytics events instead of sending them immediately on every screen/tab change.",
                    "Remove unused analytics/ad SDKs from build.gradle.",
                    "Add OkHttp caching and cancel in-flight tab API calls when the user switches away.",
                ],
                "verify_with": "Android Studio Network Inspector while switching tabs repeatedly.",
            }
        )

    if dex_count > 3 or file_size_bytes > 40 * 1024 * 1024:
        fix_plan.append(
            {
                "priority": "P2 Medium",
                "area": "Startup / Install Bloat",
                "issue": f"Large package footprint ({round(file_size_bytes / (1024 * 1024), 1)} MB, {dex_count} DEX files, {len(native_abis)} ABI(s))",
                "evidence": f"Total uncompressed entries: {resources_summary.get('total_entries', 0)}",
                "why_it_matters": "Larger APKs increase install time, disk pressure, and cold-start class loading overhead.",
                "fix_steps": [
                    "Enable minifyEnabled = true and shrinkResources = true in your release Gradle build (R8).",
                    "Publish as an Android App Bundle (.aab) so phones only download their matching CPU ABI and screen density.",
                    "Compress oversized images/assets to WebP/AVIF.",
                ],
                "verify_with": "Android Studio APK Analyzer before and after enabling R8 + App Bundle.",
            }
        )

    # Always include a practical tab-switching checklist item for real-device profiling
    fix_plan.append(
        {
            "priority": "P3 Measurement",
            "area": "Tab-Switch Profiling Checklist",
            "issue": "Verify actual frame drops & API calls during tab switching on a physical device",
            "evidence": disclaimer,
            "why_it_matters": "Only a runtime trace on your phone can pinpoint the exact function causing the 1–2s tab stall.",
            "fix_steps": [
                "In Android Studio, open View → Tool Windows → App Inspection → Network Inspector and switch tabs to spot duplicate/repeated API calls.",
                "Run CPU Profiler (System Trace) while tapping between tabs; look for main-thread blocks > 16 ms (red frames).",
                "Check ViewPager2 / BottomNavigationView: avoid recreating fragments or re-fetching API data on every tab re-selection.",
                "If using Flutter/React Native, test in release/profile mode (debug mode is always much slower than release).",
            ],
            "verify_with": "Android Studio Profiler / Perfetto / Flutter DevTools.",
        }
    )

    priority_order = {"P0 Critical": 0, "P1 High": 1, "P2 Medium": 2, "P3 Low": 3, "P3 Measurement": 4}
    fix_plan.sort(key=lambda item: priority_order.get(item["priority"], 9))

    # Simple honest overall static pressure rating
    high_sec = sum(1 for s in (security_findings or []) if s.get("severity") == "high")
    high_lag = sum(1 for l in lag_indicators if l.get("severity") == "high")
    if high_sec > 0 or high_lag > 0 or len(lag_indicators) >= 4:
        pressure_level = "High"
    elif len(lag_indicators) >= 2 or unwanted_count >= 2 or file_size_bytes > 50 * 1024 * 1024:
        pressure_level = "Medium"
    else:
        pressure_level = "Low"

    return {
        "static_pressure_level": pressure_level,
        "disclaimer": disclaimer,
        "summary": {
            "lag_indicators_count": len(lag_indicators),
            "unwanted_or_third_party_hosts": unwanted_count,
            "total_unique_hosts": len(network_audit),
            "app_holes_count": len(security_findings or []),
            "heavy_startup_sdks_count": len(heavy_sdks),
            "heavy_startup_sdks": heavy_sdks,
        },
        "lag_indicators": lag_indicators,
        "network_audit": network_audit,
        "fix_plan": fix_plan,
    }
