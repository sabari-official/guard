"""Stage and optionally compile Windows sidecar binaries for Guardian AI."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

TARGET_TRIPLE = "x86_64-pc-windows-msvc"

SPECS = [
    {
        "binary_base": "guardian-backend",
        "entrypoint": "apps/backend/guardian/sidecar.py",
        "module": "guardian.sidecar",
        "extra_paths": ["apps/backend"],
        "hidden_imports": [
            "uvicorn.logging",
            "uvicorn.loops.auto",
            "uvicorn.protocols.http.auto",
        ],
        "datas": [
            ("apps/backend/alembic.ini", "backend_assets"),
            ("apps/backend/migrations", "backend_assets/migrations"),
            ("packages/contracts", "contracts"),
        ],
    },
    {
        "binary_base": "guardian",
        "entrypoint": "apps/guardian-cli/guardian_cli/main.py",
        "module": "guardian_cli.main",
        "extra_paths": ["apps/guardian-cli"],
        "hidden_imports": [],
        "datas": [],
    },
    {
        "binary_base": "guardian-mcp",
        "entrypoint": "apps/mcp-server/guardian_mcp/server.py",
        "module": "guardian_mcp.server",
        "extra_paths": ["apps/mcp-server"],
        "hidden_imports": [],
        "datas": [],
    },
]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_entrypoints(repo_root: Path) -> dict[str, object]:
    for extra in ("apps/backend", "apps/guardian-cli", "apps/mcp-server"):
        full = str((repo_root / extra).resolve())
        if full not in sys.path:
            sys.path.insert(0, full)

    verified: list[dict[str, str]] = []
    for spec in SPECS:
        ep = repo_root / str(spec["entrypoint"])
        if not ep.is_file():
            raise FileNotFoundError(f"Missing entrypoint: {ep}")
        importlib.import_module(str(spec["module"]))
        verified.append(
            {
                "binary": f"{spec['binary_base']}-{TARGET_TRIPLE}.exe",
                "entrypoint": str(spec["entrypoint"]),
                "module": str(spec["module"]),
            }
        )
    return {"target_triple": TARGET_TRIPLE, "binaries": verified}


def compile_binaries(repo_root: Path, output_dir: Path) -> dict[str, object]:
    pyinstaller = shutil.which("pyinstaller")
    if not pyinstaller:
        raise RuntimeError(
            "PyInstaller not found. Install it in the build virtualenv (`pip install pyinstaller`) "
            "before building standalone Windows sidecar binaries."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[dict[str, str]] = []
    work_root = repo_root / "artifacts" / "packaging-work"
    work_root.mkdir(parents=True, exist_ok=True)

    for spec in SPECS:
        base_name = str(spec["binary_base"])
        out_name = f"{base_name}-{TARGET_TRIPLE}"
        cmd = [
            pyinstaller,
            "--noconfirm",
            "--clean",
            "--onefile",
            "--name",
            out_name,
            "--distpath",
            str(output_dir),
            "--workpath",
            str(work_root / base_name),
            "--specpath",
            str(work_root),
        ]
        for extra_p in spec["extra_paths"]:
            cmd.extend(["--paths", str(repo_root / str(extra_p))])
        for hidden in spec["hidden_imports"]:
            cmd.extend(["--hidden-import", str(hidden)])
        for src_rel, dst_rel in spec["datas"]:
            cmd.extend(["--add-data", f"{repo_root / str(src_rel)};{dst_rel}"])
        cmd.append(str(repo_root / str(spec["entrypoint"])))

        subprocess.run(cmd, cwd=str(repo_root), check=True, shell=False)
        exe_path = output_dir / f"{out_name}.exe"
        artifacts.append(
            {
                "name": exe_path.name,
                "path": str(exe_path),
                "sha256": _sha256_file(exe_path),
            }
        )

    manifest = {"target_triple": TARGET_TRIPLE, "artifacts": artifacts}
    (output_dir / "sidecar-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build or validate Guardian Windows sidecars"
    )
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    result: dict[str, object]
    if args.check_only:
        result = verify_entrypoints(args.repo_root.resolve())
    else:
        verify_entrypoints(args.repo_root.resolve())
        result = compile_binaries(args.repo_root.resolve(), args.output_dir.resolve())

    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
