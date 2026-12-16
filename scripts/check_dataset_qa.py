"""Lightweight dataset guardrails for the academic prototype."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


DATASET_DIRS = (
    Path("data"),
    Path("datasets"),
    Path("backend") / "data",
    Path("frontend") / "public" / "data",
)
EXCLUDED_PARTS = {".git", ".venv", "node_modules", "dist", "__pycache__"}
PAYLOAD_EXTENSIONS = {
    ".avi",
    ".ckpt",
    ".flv",
    ".jpeg",
    ".jpg",
    ".m4v",
    ".mkv",
    ".mlpackage",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".onnx",
    ".png",
    ".pt",
    ".pth",
    ".safetensors",
    ".tar",
    ".tgz",
    ".webp",
    ".webm",
    ".zip",
}
MAX_DATASET_FILE_BYTES = 25 * 1024 * 1024
ALLOWED_DATA_METADATA = {
    Path("data") / ".gitkeep",
    Path("data") / "frames" / ".gitkeep",
    Path("data") / "sample_videos" / ".gitkeep",
    Path("data") / "source_catalog.json",
}


def is_excluded(path: Path) -> bool:
    return any(part in EXCLUDED_PARTS for part in path.parts)


def candidate_files(root: Path) -> list[Path]:
    command = ["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard"]
    completed = subprocess.run(command, capture_output=True, check=False, text=True)
    if completed.returncode == 0:
        return [root / line for line in completed.stdout.splitlines() if line.strip()]

    return [path for path in root.rglob("*") if path.is_file() and not is_excluded(path.relative_to(root))]


def is_dataset_path(path: Path) -> bool:
    return any(path == directory or directory in path.parents for directory in DATASET_DIRS)


def collect_issues(root: Path) -> list[str]:
    issues: list[str] = []

    for path in candidate_files(root):
        if not path.exists() or not path.is_file():
            continue
        relative_path = path.relative_to(root)
        if is_excluded(relative_path):
            continue
        if path.suffix.lower() in PAYLOAD_EXTENSIONS and is_dataset_path(relative_path):
            issues.append(f"dataset/media payload is staged or unignored: {relative_path}")
        if is_dataset_path(relative_path) and relative_path not in ALLOWED_DATA_METADATA:
            if path.suffix.lower() not in PAYLOAD_EXTENSIONS and path.stat().st_size <= MAX_DATASET_FILE_BYTES:
                issues.append(f"unexpected dataset metadata path is staged or unignored: {relative_path}")
        if path.stat().st_size > MAX_DATASET_FILE_BYTES:
            issues.append(f"merge candidate exceeds {MAX_DATASET_FILE_BYTES} bytes: {relative_path}")

    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root to scan")
    args = parser.parse_args()

    root = args.root.resolve()
    issues = collect_issues(root)
    if issues:
        for issue in issues:
            print(f"FAIL: {issue}")
        return 1

    print("PASS: no dataset/media payloads found in tracked or unignored merge candidates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
