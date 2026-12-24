from __future__ import annotations

import textwrap
from datetime import datetime, timezone
from typing import Any

from app.models.analysis_result import AnalysisResult
from app.models.apk_artifact import ApkArtifact
from app.models.apk_metadata import ApkMetadata
from app.models.project import Project
from app.services.secret_redactor import redact_secrets


def build_json_report(
    project: Project,
    artifact: ApkArtifact | None,
    meta: ApkMetadata | None,
    result: AnalysisResult | None,
) -> dict[str, Any]:
    return {
        "report_type": "Reverse AI Studio Static APK Analysis Report",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": {
            "id": project.id,
            "name": project.name,
            "description": project.description,
            "status": project.status,
            "external_ai_consent": project.external_ai_consent,
        },
        "artifact": (
            {
                "id": artifact.id,
                "original_filename": artifact.original_filename,
                "sha256": artifact.sha256,
                "file_size_bytes": artifact.file_size_bytes,
                "entry_count": artifact.entry_count,
                "uncompressed_size_bytes": artifact.uncompressed_size_bytes,
                "compression_ratio": artifact.compression_ratio,
                "is_duplicate": artifact.is_duplicate,
                "uploaded_at": artifact.uploaded_at.isoformat(),
            }
            if artifact
            else None
        ),
        "metadata": (
            {
                "app_name": meta.app_name,
                "package_name": meta.package_name,
                "version_name": meta.version_name,
                "version_code": meta.version_code,
                "min_sdk": meta.min_sdk,
                "target_sdk": meta.target_sdk,
                "has_manifest": meta.has_manifest,
                "has_dex": meta.has_dex,
                "dex_count": meta.dex_count,
                "native_abis": meta.native_abis,
                "signing_info": meta.signing_info,
                "extraction_engine": meta.extraction_engine,
                "extraction_limitations": meta.extraction_limitations,
            }
            if meta
            else None
        ),
        "analysis": (
            {
                "frameworks": result.frameworks,
                "components": result.components,
                "dependencies": result.dependencies,
                "api_references": [
                    {**r, "url": redact_secrets(r.get("url", ""))}
                    for r in (result.api_references or [])
                ],
                "resources_summary": result.resources_summary,
                "permission_analysis": result.permission_analysis,
                "security_findings": [
                    {
                        **f,
                        "evidence": redact_secrets(str(f.get("evidence", ""))),
                    }
                    for f in (result.security_findings or [])
                ],
                "performance_findings": result.performance_findings,
                "diagnostics": (result.resources_summary or {}).get("diagnostics"),
                "tools_used": result.tools_used,
                "limitations": result.limitations,
            }
            if result
            else None
        ),
    }


def _pdf_escape(text: str) -> str:
    safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf_report(report: dict[str, Any]) -> bytes:
    """Generate a clean, multi-page PDF 1.4 report using pure Python (no external native libs)."""
    lines: list[tuple[str, int, bool]] = []  # (text, font_size, bold)

    def add_heading(text: str) -> None:
        lines.append(("", 8, False))
        lines.append((text, 13, True))

    def add_body(text: str, width: int = 88) -> None:
        redacted = redact_secrets(text)
        for wrapped in textwrap.wrap(redacted, width=width) or [""]:
            lines.append((wrapped, 9, False))

    proj = report["project"]
    art = report.get("artifact") or {}
    meta = report.get("metadata") or {}
    analysis = report.get("analysis") or {}

    lines.append(("Reverse AI Studio — Static APK Analysis Report", 16, True))
    add_body(f"Generated: {report['generated_at']}")
    add_body(f"Project: {proj['name']} (Status: {proj['status']})")
    add_body("Note: Evidence-based defensive static report. Uploaded APKs are never executed.")

    add_heading("1. Artifact & Application Metadata")
    add_body(f"File: {art.get('original_filename', 'N/A')}  |  Size: {art.get('file_size_bytes', 'N/A')} bytes")
    add_body(f"SHA-256: {art.get('sha256', 'N/A')}")
    add_body(f"Package: {meta.get('package_name') or 'Unavailable'}  |  App Name: {meta.get('app_name') or 'Unavailable'}")
    add_body(f"Version: {meta.get('version_name') or 'N/A'} (code {meta.get('version_code') or 'N/A'})")
    add_body(f"Min SDK: {meta.get('min_sdk') or 'N/A'}  |  Target SDK: {meta.get('target_sdk') or 'N/A'}  |  DEX files: {meta.get('dex_count', 0)}")
    add_body(f"Native ABIs: {', '.join(meta.get('native_abis') or []) or 'None detected'}")

    add_heading("2. Detected Frameworks")
    fws = analysis.get("frameworks") or []
    if fws:
        for fw in fws:
            add_body(f"- {fw['name']} ({fw['category']}, {fw['confidence']}% confidence)")
    else:
        add_body("No framework detection results available yet.")

    add_heading("3. Architecture Components")
    comps = analysis.get("components") or {}
    add_body(
        f"Activities: {len(comps.get('activities', []))} | "
        f"Services: {len(comps.get('services', []))} | "
        f"Receivers: {len(comps.get('receivers', []))} | "
        f"Providers: {len(comps.get('providers', []))}"
    )

    add_heading("4. Permissions & Dependencies")
    perms = analysis.get("permission_analysis") or []
    deps = analysis.get("dependencies") or []
    add_body(f"Declared permissions: {len(perms)}  |  Detected SDKs/libraries: {len(deps)}")
    for p in perms[:12]:
        add_body(f"- [{p.get('risk', 'info').upper()}] {p['name']} ({p.get('category', 'General')})")

    add_heading("5. Defensive Security Observations (Redacted)")
    sec = analysis.get("security_findings") or []
    if sec:
        for f in sec:
            add_body(f"- [{f.get('severity', 'info').upper()}] {f['title']}")
            add_body(f"  Evidence: {f.get('evidence', '')}")
            add_body(f"  Remediation: {f.get('remediation', '')}")
    else:
        add_body("No security observations recorded.")

    add_heading("6. Static Performance Indicators")
    perf = analysis.get("performance_findings") or []
    for pf in perf:
        add_body(f"- [{pf.get('impact', 'info').upper()}] {pf['title']} — {pf.get('evidence', '')}")

    diag = analysis.get("diagnostics") or {}
    if diag:
        add_heading(f"7. Prioritized Fix Plan (Static Pressure: {diag.get('static_pressure_level', 'N/A')})")
        for item in (diag.get("fix_plan") or [])[:12]:
            add_body(f"- [{item['priority']}] ({item['area']}) {item['issue']}")
            if item.get("evidence"):
                add_body(f"  Evidence: {item['evidence']}")
            for step in (item.get("fix_steps") or [])[:2]:
                add_body(f"  Fix: {step}")

    add_heading("8. Analysis Limitations")
    all_limits = list(dict.fromkeys((meta.get("extraction_limitations") or []) + (analysis.get("limitations") or [])))
    if all_limits:
        for lim in all_limits:
            add_body(f"- {lim}")
    else:
        add_body("None reported.")

    # Paginate into Letter-size pages (612 x 792 pt)
    pages: list[list[tuple[str, int, bool]]] = []
    current_page: list[tuple[str, int, bool]] = []
    y = 750
    for item in lines:
        step = item[1] + 6
        if y - step < 48:
            pages.append(current_page)
            current_page = []
            y = 750
        current_page.append(item)
        y -= step
    if current_page:
        pages.append(current_page)

    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder
    pages_id = add_obj(b"")  # placeholder
    font_reg_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []
    for page_lines in pages:
        cmds: list[str] = ["BT"]
        y_pos = 750
        for text, size, bold in page_lines:
            if text:
                font_ref = "/F2" if bold else "/F1"
                cmds.append(f"{font_ref} {size} Tf")
                cmds.append(f"1 0 0 1 48 {y_pos} Tm")
                cmds.append(f"({_pdf_escape(text)}) Tj")
            y_pos -= size + 6
        cmds.append("ET")
        stream_bytes = "\n".join(cmds).encode("latin-1", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)
