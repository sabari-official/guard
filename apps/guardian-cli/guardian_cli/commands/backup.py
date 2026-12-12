"""`guardian backup` and `guardian restore` consistent SQLite + artifact archive utilities."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from guardian_cli.errors import GuardianCliError

_ARTIFACT_DIRS = ("logs", "diagnostics", "artifacts")
_FORBIDDEN_NAME_PARTS = (".env", "secret", "token", "credential", ".key", ".pem")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_safe_artifact_file(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    lowered = path.name.lower()
    return not any(part in lowered for part in _FORBIDDEN_NAME_PARTS)


def _validate_zip_member(name: str, info: zipfile.ZipInfo) -> Path:
    if name.startswith("/") or name.startswith("\\") or ":" in name:
        raise GuardianCliError(f"Unsafe archive entry path: {name}")
    rel = Path(name.replace("\\", "/"))
    if rel.is_absolute() or ".." in rel.parts:
        raise GuardianCliError(f"Path traversal blocked in archive entry: {name}")
    unix_mode = (info.external_attr >> 16) & 0o170000
    if unix_mode == stat.S_IFLNK:
        raise GuardianCliError(f"Symlink archive entry rejected: {name}")
    return rel


def create_local_backup(*, data_dir: Path, output_zip: Path) -> Path:
    """Create a consistent backup zip of SQLite DB, logs, and artifacts with SHA-256 manifest."""
    if not data_dir.exists():
        raise GuardianCliError(f"Guardian data directory does not exist: {data_dir}")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    db_file = data_dir / "database" / "guardian.sqlite3"
    checksums: dict[str, str] = {}

    with tempfile.TemporaryDirectory() as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if db_file.is_file() and not db_file.is_symlink():
                snap_db = tmp_dir / "guardian.sqlite3"
                src_conn = sqlite3.connect(str(db_file))
                dst_conn = sqlite3.connect(str(snap_db))
                try:
                    src_conn.backup(dst_conn)
                finally:
                    dst_conn.close()
                    src_conn.close()
                db_arc = "database/guardian.sqlite3"
                checksums[db_arc] = _sha256_file(snap_db)
                zf.write(snap_db, arcname=db_arc)

            for folder_name in _ARTIFACT_DIRS:
                src_folder = data_dir / folder_name
                if not src_folder.is_dir() or src_folder.is_symlink():
                    continue
                for candidate in sorted(src_folder.rglob("*")):
                    if not _is_safe_artifact_file(candidate):
                        continue
                    rel_part = candidate.relative_to(src_folder).as_posix()
                    arcname = f"{folder_name}/{rel_part}"
                    staged = tmp_dir / arcname
                    staged.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(candidate, staged)
                    checksums[arcname] = _sha256_file(staged)
                    zf.write(staged, arcname=arcname)

            manifest = {
                "format_version": 1,
                "created_at": datetime.now(UTC).isoformat(),
                "files": checksums,
            }
            manifest_path = tmp_dir / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            zf.write(manifest_path, arcname="manifest.json")

    return output_zip


def restore_local_backup(
    *,
    archive_zip: Path,
    target_data_dir: Path,
    overwrite: bool = False,
) -> Path:
    """Verify and restore SQLite DB, logs, and artifacts from a backup ZIP archive."""
    if not archive_zip.is_file():
        raise GuardianCliError(f"Backup archive does not exist: {archive_zip}")

    target_db = target_data_dir / "database" / "guardian.sqlite3"
    if target_db.exists() and not overwrite:
        raise GuardianCliError(
            f"Target database already exists at {target_db}. Pass --overwrite to replace safely."
        )

    with (
        tempfile.TemporaryDirectory() as tmp_dir_str,
        zipfile.ZipFile(archive_zip, "r") as zf,
    ):
        tmp_dir = Path(tmp_dir_str)
        members: list[tuple[zipfile.ZipInfo, Path]] = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = _validate_zip_member(info.filename, info)
            members.append((info, rel))

        for info, rel in members:
            dest = (tmp_dir / rel).resolve()
            if not dest.is_relative_to(tmp_dir.resolve()):
                raise GuardianCliError(
                    f"Archive path escapes extraction directory: {info.filename}"
                )
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, dest.open("wb") as dst:
                shutil.copyfileobj(src, dst)

        manifest_file = tmp_dir / "manifest.json"
        if manifest_file.is_file():
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            expected_files = manifest.get("files", {})
            if isinstance(expected_files, dict):
                for arcname, expected_sha in expected_files.items():
                    extracted = tmp_dir / arcname
                    if not extracted.is_file():
                        raise GuardianCliError(f"Backup manifest entry missing: {arcname}")
                    if _sha256_file(extracted) != expected_sha:
                        raise GuardianCliError(f"Checksum mismatch for archive entry: {arcname}")

        target_data_dir.mkdir(parents=True, exist_ok=True)
        extracted_db = tmp_dir / "database" / "guardian.sqlite3"
        if extracted_db.is_file():
            target_db.parent.mkdir(parents=True, exist_ok=True)
            if target_db.exists():
                pre_restore = target_db.with_name("guardian.sqlite3.pre-restore.bak")
                cur_conn = sqlite3.connect(str(target_db))
                bak_conn = sqlite3.connect(str(pre_restore))
                try:
                    cur_conn.backup(bak_conn)
                finally:
                    bak_conn.close()
                    cur_conn.close()

            src_conn = sqlite3.connect(str(extracted_db))
            dst_conn = sqlite3.connect(str(target_db))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
                src_conn.close()

        for folder_name in _ARTIFACT_DIRS:
            src_folder = tmp_dir / folder_name
            if not src_folder.is_dir():
                continue
            for item in src_folder.rglob("*"):
                if not item.is_file():
                    continue
                rel_part = item.relative_to(src_folder)
                dest_item = target_data_dir / folder_name / rel_part
                dest_item.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest_item)

    return target_data_dir
