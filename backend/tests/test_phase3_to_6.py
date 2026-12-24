from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.services.secret_redactor import mask_url_sensitive_params, redact_secrets
from tests.conftest import build_test_apk


def _auth_headers(client: TestClient, email: str = "phase3@example.com") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Phase Test User", "password": "Password123!"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_secret_redactor_and_url_masking() -> None:
    sample = "token=supersecret123456 and Bearer abcdef.ghijkl.mnopqr and AKIAIOSFODNN7EXAMPLE"
    redacted = redact_secrets(sample)
    assert "supersecret123456" not in redacted
    assert "AKIAIOSFODNN7EXAMPLE" not in redacted
    assert "[REDACTED" in redacted

    masked_url, changed = mask_url_sensitive_params("https://api.myapp.example/v1/items?api_key=XYZ999&page=2")
    assert changed is True
    assert "XYZ999" not in masked_url
    assert "page=2" in masked_url


def test_full_phase3_to_6_pipeline_and_endpoints(client: TestClient, tmp_path: Path) -> None:
    headers = _auth_headers(client)
    proj = client.post("/api/v1/projects", headers=headers, json={"name": "Full Analysis App"}).json()
    project_id = proj["id"]

    # Build APK with Flutter marker, API URL, config JSON with secret pattern, and Kotlin marker
    apk = build_test_apk(
        tmp_path / "full.apk",
        package_name="com.example.fullaudit",
        extra_entries={
            "lib/arm64-v8a/libflutter.so": b"\x7fELFflutter",
            "assets/flutter_assets/kernel_blob.bin": b"flutter_asset",
            "classes2.dex": b"dex\n035\x00Lkotlin/Metadata;Lokhttp3/OkHttpClient;Landroid/webkit/WebView;SharedPreferences$Editor;->commit;https://api.myapp.org/v1/auth?token=SECRET123;https://www.google-analytics.com/collect",
            "assets/config.json": b'{"endpoint":"http://insecure.myapp.org/status","api_key":"sk-1234567890abcdefghijklmnop"}',
        },
    )
    with apk.open("rb") as f:
        up = client.post(
            f"/api/v1/projects/{project_id}/upload",
            headers=headers,
            files={"file": ("full.apk", f, "application/vnd.android.package-archive")},
        )
    assert up.status_code == 201

    # Start background analysis job
    start = client.post(f"/api/v1/jobs/projects/{project_id}/analyze", headers=headers)
    assert start.status_code == 202
    job_id = start.json()["id"]

    # Poll until completed
    final_status = None
    for _ in range(40):
        status_resp = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert status_resp.status_code == 200
        final_status = status_resp.json()["status"]
        if final_status in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.15)
    assert final_status == "completed"

    # Fetch analysis results
    latest = client.get(f"/api/v1/projects/{project_id}/analysis/latest", headers=headers)
    assert latest.status_code == 200
    data = latest.json()

    fw_names = [fw["name"] for fw in data["frameworks"]]
    assert "Flutter" in fw_names
    assert "Kotlin" in fw_names

    dep_names = [d["name"] for d in data["dependencies"]]
    assert "OkHttp" in dep_names

    # API references masked & never contain raw secrets
    api_urls = [r["url"] for r in data["api_references"]]
    assert any("api.myapp.org" in u for u in api_urls)
    assert all("SECRET123" not in u for u in api_urls)
    assert any("insecure.myapp.org" in u for u in api_urls)

    # Security findings catch cleartext HTTP and redacted secret match
    sec_ids = [s["id"] for s in data["security_findings"]]
    assert "SEC-HTTP-URLS" in sec_ids
    assert "SEC-POTENTIAL-SECRET" in sec_ids
    for sf in data["security_findings"]:
        assert "sk-1234567890abcdefghijklmnop" not in sf["evidence"]

    # File explorer lists entries & rejects path traversal
    files = client.get(f"/api/v1/projects/{project_id}/files?search=config", headers=headers)
    assert files.status_code == 200
    assert any(f["path"] == "assets/config.json" for f in files.json()["files"])

    content = client.get(
        f"/api/v1/projects/{project_id}/files/content",
        headers=headers,
        params={"path": "assets/config.json"},
    )
    assert content.status_code == 200
    assert content.json()["origin"] == "original_resource"

    bad_content = client.get(
        f"/api/v1/projects/{project_id}/files/content",
        headers=headers,
        params={"path": "../../etc/passwd"},
    )
    assert bad_content.status_code == 400

    # AI Assistant: local evidence engine works without consent; external blocked without consent
    local_chat = client.post(
        f"/api/v1/projects/{project_id}/assistant/chat",
        headers=headers,
        json={"provider": "local_evidence", "question": "What frameworks were detected?"},
    )
    assert local_chat.status_code == 200
    assert "Flutter" in local_chat.json()["answer"]
    assert len(local_chat.json()["citations"]) >= 1

    ext_blocked = client.post(
        f"/api/v1/projects/{project_id}/assistant/chat",
        headers=headers,
        json={"provider": "gemini", "question": "Summarize this app"},
    )
    assert ext_blocked.status_code == 403

    # Reports: JSON & PDF both download cleanly and never leak raw secrets
    json_rep = client.get(f"/api/v1/projects/{project_id}/reports/json", headers=headers)
    assert json_rep.status_code == 200
    assert "sk-1234567890abcdefghijklmnop" not in json_rep.text
    assert "SECRET123" not in json_rep.text

    pdf_rep = client.get(f"/api/v1/projects/{project_id}/reports/pdf", headers=headers)
    assert pdf_rep.status_code == 200
    assert pdf_rep.headers["content-type"] == "application/pdf"
    assert pdf_rep.content.startswith(b"%PDF-1.4")

    # Deep diagnostics & downloadable fix plan
    diag_resp = client.get(f"/api/v1/projects/{project_id}/diagnostics", headers=headers)
    assert diag_resp.status_code == 200
    diag = diag_resp.json()
    lag_ids = [item["id"] for item in diag["lag_indicators"]]
    assert "LAG-SYNC-PREFS-COMMIT" in lag_ids
    assert "LAG-WEBVIEW-HEAVY" in lag_ids
    assert diag["summary"]["unwanted_or_third_party_hosts"] >= 1
    assert len(diag["fix_plan"]) >= 3

    fix_rep = client.get(f"/api/v1/projects/{project_id}/reports/fix-plan", headers=headers)
    assert fix_rep.status_code == 200
    assert "fix_plan" in fix_rep.json()
