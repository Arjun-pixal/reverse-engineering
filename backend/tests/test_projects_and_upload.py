from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import build_test_apk


def _register_and_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": email.split("@")[0], "password": "Password123!"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_end_to_end_upload_metadata_dedup_isolation_and_delete(
    client: TestClient,
    tmp_path: Path,
) -> None:
    headers_a = _register_and_headers(client, "alice@example.com")
    headers_b = _register_and_headers(client, "bob@example.com")

    # User A creates project
    create_resp = client.post(
        "/api/v1/projects",
        headers=headers_a,
        json={"name": "Sample App Audit", "description": "Authorized APK inspection"},
    )
    assert create_resp.status_code == 201
    project_id = create_resp.json()["id"]

    # User B cannot access User A's project
    assert client.get(f"/api/v1/projects/{project_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/projects/{project_id}", headers=headers_b).status_code == 404

    # Upload real synthetic APK
    apk_path = build_test_apk(tmp_path / "sample.apk", package_name="com.example.sampleapp")
    with apk_path.open("rb") as f:
        up1 = client.post(
            f"/api/v1/projects/{project_id}/upload",
            headers=headers_a,
            files={"file": ("sample.apk", f, "application/vnd.android.package-archive")},
        )
    assert up1.status_code == 201
    artifact1 = up1.json()
    assert artifact1["is_duplicate"] is False
    assert len(artifact1["sha256"]) == 64

    meta = artifact1["metadata"]
    assert meta["package_name"] == "com.example.sampleapp"
    assert meta["version_name"] == "1.4.2"
    assert meta["version_code"] == "42"
    assert meta["min_sdk"] == "24"
    assert meta["target_sdk"] == "34"
    assert meta["app_name"] == "Sample Analyzer App"
    assert meta["has_dex"] is True
    assert meta["dex_count"] == 1
    assert meta["native_abis"] == ["arm64-v8a"]
    assert "android.permission.INTERNET" in meta["declared_permissions"]
    assert meta["signing_info"]["present"] is True
    assert meta["has_icon"] is True

    # Icon endpoint is owner-scoped and returns PNG
    icon_resp = client.get(meta["icon_url"], headers=headers_a)
    assert icon_resp.status_code == 200
    assert icon_resp.headers["content-type"].startswith("image/png")
    assert client.get(meta["icon_url"], headers=headers_b).status_code == 404

    # Uploading same APK again detects duplicate within user scope
    with apk_path.open("rb") as f:
        up2 = client.post(
            f"/api/v1/projects/{project_id}/upload",
            headers=headers_a,
            files={"file": ("sample-copy.apk", f, "application/vnd.android.package-archive")},
        )
    assert up2.status_code == 201
    artifact2 = up2.json()
    assert artifact2["is_duplicate"] is True
    assert artifact2["duplicate_of_artifact_id"] == artifact1["id"]

    # History endpoint lists both uploads
    history = client.get(f"/api/v1/projects/{project_id}/history", headers=headers_a)
    assert history.status_code == 200
    assert len(history.json()["artifacts"]) == 2

    # Consent toggle works
    consent = client.patch(
        f"/api/v1/projects/{project_id}/consent",
        headers=headers_a,
        json={"external_ai_consent": True},
    )
    assert consent.status_code == 200
    assert consent.json()["external_ai_consent"] is True

    # Delete removes project completely
    deleted = client.delete(f"/api/v1/projects/{project_id}", headers=headers_a)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}", headers=headers_a).status_code == 404
