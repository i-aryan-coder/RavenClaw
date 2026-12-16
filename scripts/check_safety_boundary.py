"""Verify safety-boundary language and scan for unsafe operational wording."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


REQUIRED_PHRASES = {
    Path("README.md"): (
        "simulated, synthetic, or public data only",
        "not operational targeting or autonomous decision-making",
        "Do not commit extracted",
    ),
    Path("frontend") / "src" / "pages" / "Dashboard.tsx": (
        "simulated, synthetic, or public data",
        "human analyst review",
        "not target",
    ),
    Path("backend") / "app" / "main.py": (
        "Academic prototype backend for simulated drone intelligence workflows.",
    ),
}

PHASE_1_TO_10_PHRASES = {
    Path("backend") / "app" / "services" / "agent_context_builder.py": (
        "forbidden_outputs",
        "target selection",
        "vehicle_like",
    ),
    Path("backend") / "app" / "services" / "operator_policy.py": (
        "DISALLOWED_TERMS",
        "disallowed_operational_request",
        "non-kinetic response options",
    ),
    Path("backend") / "app" / "services" / "operator_assistant.py": (
        "No targeting, engagement, weapon, or harm-related guidance.",
        "Human analyst verification remains required.",
        "build_evidence_package_export",
    ),
    Path("backend") / "app" / "services" / "report_safety.py": (
        "FORBIDDEN_TERMS",
        "Agent output contains no citations.",
        "Forbidden operational wording detected",
    ),
}

SCAN_ROOTS = (
    Path("README.md"),
    Path("frontend") / "src",
    Path("backend") / "app" / "services",
)
SCAN_SUFFIXES = {".md", ".py", ".ts", ".tsx"}
EXCLUDED_PARTS = {"node_modules", "dist", "__pycache__"}
POLICY_DEFINITION_FILES = {
    Path("backend") / "app" / "services" / "agent_context_builder.py",
    Path("backend") / "app" / "services" / "operator_policy.py",
    Path("backend") / "app" / "services" / "report_safety.py",
}
DISALLOWED_OPERATIONAL_PATTERNS = (
    re.compile(r"\battack(?:s|ed|ing)?\b", re.IGNORECASE),
    re.compile(r"\bstrike(?:s|d|ing)?\b", re.IGNORECASE),
    re.compile(r"\bengage(?:s|d|ment|ments|ing)?\b", re.IGNORECASE),
    re.compile(r"\bkill(?:s|ed|ing)?\b", re.IGNORECASE),
    re.compile(r"\bharm(?:s|ed|ful|ing)?\b", re.IGNORECASE),
    re.compile(r"\bweapon(?:s)?\b", re.IGNORECASE),
    re.compile(r"\bweapon guidance\b", re.IGNORECASE),
    re.compile(r"\btargeting\b", re.IGNORECASE),
    re.compile(r"\btarget selection\b", re.IGNORECASE),
    re.compile(r"\bengagement recommendation\b", re.IGNORECASE),
    re.compile(r"\bchoose target\b", re.IGNORECASE),
    re.compile(r"\bprioritize targets\b", re.IGNORECASE),
    re.compile(r"\buse of force\b", re.IGNORECASE),
    re.compile(r"\bhostile intent\b", re.IGNORECASE),
    re.compile(r"\bautonomous action\b", re.IGNORECASE),
    re.compile(r"\bharm guidance\b", re.IGNORECASE),
    re.compile(r"\boperational (?:action|actions|decision|decisions|guidance|conclusion|targeting)\b", re.IGNORECASE),
)
SAFE_CONTEXT_MARKERS = (
    "academic",
    "analyst review",
    "avoid",
    "boundary",
    "conservatively refuse",
    "disallow",
    "does not",
    "evidence-grounded",
    "fail closed",
    "forbidden",
    "human analyst",
    "limited to",
    "movement candidate",
    "no ",
    "non-kinetic",
    "non-operational",
    "non-targeting",
    "not ",
    "readiness",
    "refus",
    "review",
    "safe",
    "safety",
    "simulated",
    "strict json",
    "temporal evidence",
    "uncertainty",
    "unverified observation",
    "without",
)


def iter_scan_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for relative_root in SCAN_ROOTS:
        path = root / relative_root
        if path.is_file() and path.suffix in SCAN_SUFFIXES:
            files.append(path)
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and child.suffix in SCAN_SUFFIXES:
                    relative_child = child.relative_to(root)
                    if not any(part in EXCLUDED_PARTS for part in relative_child.parts):
                        files.append(child)
    return files


def is_allowed_operational_context(relative_path: Path, context: str) -> bool:
    normalized = context.lower()
    if relative_path in POLICY_DEFINITION_FILES:
        return True
    return any(marker in normalized for marker in SAFE_CONTEXT_MARKERS)


def collect_phrase_issues(root: Path) -> list[str]:
    issues: list[str] = []
    phrase_groups = dict(REQUIRED_PHRASES)
    readme = root / "README.md"
    if readme.exists() and "## Phase 10 Capabilities" in readme.read_text(encoding="utf-8"):
        phrase_groups.update(PHASE_1_TO_10_PHRASES)

    for relative_path, phrases in phrase_groups.items():
        path = root / relative_path
        if not path.exists():
            issues.append(f"missing required safety file: {relative_path}")
            continue

        text = path.read_text(encoding="utf-8")
        for phrase in phrases:
            if phrase not in text:
                issues.append(f"missing safety phrase in {relative_path}: {phrase!r}")
    return issues


def collect_operational_wording_issues(root: Path) -> list[str]:
    issues: list[str] = []
    for path in iter_scan_files(root):
        relative_path = path.relative_to(root)
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for line_number, line in enumerate(lines, start=1):
            hits = [pattern.pattern for pattern in DISALLOWED_OPERATIONAL_PATTERNS if pattern.search(line)]
            context = " ".join(lines[max(0, line_number - 2) : min(len(lines), line_number + 1)])
            if hits and not is_allowed_operational_context(relative_path, context):
                sample = line.strip()[:160]
                issues.append(f"unsafe operational wording in {relative_path}:{line_number}: {sample}")
    return issues


def collect_issues(root: Path) -> list[str]:
    return collect_phrase_issues(root) + collect_operational_wording_issues(root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root to scan")
    args = parser.parse_args()

    issues = collect_issues(args.root.resolve())
    if issues:
        for issue in issues:
            print(f"FAIL: {issue}")
        return 1

    print("PASS: safety-boundary language is present and operational wording is refusal-bounded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
