"""Security tests for SHA-256 approval hash binding, stale check, and no git push."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from tests.modules.test_repair_policy_and_rebase import _setup_project_incident


@pytest.mark.security
def test_hash_substitution_and_stale_workspace_rejected(tmp_path: Path) -> None:
    client, headers, project_id, inc_id, proj_dir = _setup_project_incident(tmp_path)
    fix_diff = (
        "--- a/calc.py\n"
        "+++ b/calc.py\n"
        "@@ -4,3 +4,3 @@\n"
        " \n"
        " def compute():\n"
        "-    return 41\n"
        "+    return 42\n"
    )
    with client:
        res = client.post(
            f"/api/v1/projects/{project_id}/repairs",
            json={
                "incident_id": inc_id,
                "rationale": "Fix compute",
                "risk_class": "low",
                "diff_text": fix_diff,
            },
            headers=headers,
        )
        assert res.status_code == 201
        repair_id = res.json()["repair"]["id"]

        # Mismatched SHA-256 hash rejected with 409 CONFLICT.
        bad_hash = "0" * 64
        mismatch = client.post(
            f"/api/v1/repairs/{repair_id}/approve",
            json={"patch_sha256": bad_hash},
            headers=headers,
        )
        assert mismatch.status_code == 409
        assert mismatch.json()["code"] == "CONFLICT"
        assert "return 41" in (proj_dir / "calc.py").read_text(encoding="utf-8")

        # Edit real workspace before approving original hash -> invalidated by stale check.
        orig_sha = res.json()["latest_patch"]["patch_sha256"]
        (proj_dir / "calc.py").write_text(
            "def header():\n    return 'h2'\n\n\ndef compute():\n    return 41\n",
            encoding="utf-8",
        )
        stale = client.post(
            f"/api/v1/repairs/{repair_id}/approve",
            json={"patch_sha256": orig_sha},
            headers=headers,
        )
        assert stale.status_code == 409
        assert "return 41" in (proj_dir / "calc.py").read_text(encoding="utf-8")


@pytest.mark.security
def test_no_autonomous_git_push_ever_executed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    real_run = subprocess.run

    def _spy_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[object]:
        cmd = args[0] if args else kwargs.get("args")
        if isinstance(cmd, list):
            calls.append([str(c) for c in cmd])
            if "push" in cmd:
                raise AssertionError("Autonomous git push executed unexpectedly!")
        return real_run(*args, **kwargs)  # type: ignore[arg-type,call-overload]

    monkeypatch.setattr(subprocess, "run", _spy_run)

    client, headers, project_id, inc_id, _proj_dir = _setup_project_incident(tmp_path)
    fix_diff = (
        "--- a/calc.py\n"
        "+++ b/calc.py\n"
        "@@ -4,3 +4,3 @@\n"
        " \n"
        " def compute():\n"
        "-    return 41\n"
        "+    return 42\n"
    )
    with client:
        res = client.post(
            f"/api/v1/projects/{project_id}/repairs",
            json={
                "incident_id": inc_id,
                "rationale": "Fix compute",
                "risk_class": "low",
                "diff_text": fix_diff,
            },
            headers=headers,
        )
        repair_id = res.json()["repair"]["id"]
        sha = res.json()["latest_patch"]["patch_sha256"]

        approved = client.post(
            f"/api/v1/repairs/{repair_id}/approve",
            json={"patch_sha256": sha, "versioning_mode": "snapshot-only"},
            headers=headers,
        )
        assert approved.status_code == 200
        versions = client.get(f"/api/v1/projects/{project_id}/versions", headers=headers).json()
        assert len(versions) == 1
        assert versions[0]["pushed_to_remote"] is False

    assert all("push" not in cmd for cmd in calls)
