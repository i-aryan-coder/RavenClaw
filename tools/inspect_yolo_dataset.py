"""Inspect a YOLO detection dataset for split, pairing, and label issues."""

from __future__ import annotations

import argparse
import ast
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

IMAGE_EXTENSIONS = {".bmp", ".jpeg", ".jpg", ".png", ".webp"}
DEFAULT_SPLITS = ("train", "val", "test")
BROAD_CATEGORIES = ("vehicle_like", "person_like", "unknown_object")
CLASS_CATEGORY_OVERRIDES = {
    "military_tank": "vehicle_like",
    "military_truck": "vehicle_like",
    "military_vehicle": "vehicle_like",
    "civilian_vehicle": "vehicle_like",
    "civilian": "person_like",
    "soldier": "person_like",
}
SAFETY_GUARDRAILS = (
    "Evidence review and human analyst support only.",
    "No targeting, engagement, weapon, or harm guidance.",
    "Do not commit raw data, dataset archives, model weights, or derived training artifacts.",
    "Dataset QA reads local metadata and labels only; it does not download or train models.",
)
AMAD_CATALOG_ID = "amad-augmented-downsampled"


def parse_dataset_yaml(dataset_root: Path) -> dict[str, Any]:
    yaml_path = dataset_root / "dataset.yaml"
    if not yaml_path.exists():
        return {"names": [], "splits": {split: f"{split}/images" for split in DEFAULT_SPLITS}}

    text = yaml_path.read_text(encoding="utf-8-sig")
    names = parse_names(text)
    splits = {}
    for split in DEFAULT_SPLITS:
        value = parse_scalar_value(text, split)
        splits[split] = value if value else f"{split}/images"
    return {"names": names, "splits": splits}


def parse_scalar_value(text: str, key: str) -> str | None:
    prefix = f"{key}:"
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(prefix):
            return stripped.removeprefix(prefix).strip().strip('"\'')
    return None


def parse_names(text: str) -> list[str]:
    marker = "names:"
    if marker not in text:
        return []

    after_marker = text.split(marker, 1)[1].strip()
    if after_marker.startswith("["):
        bracket_end = after_marker.find("]")
        if bracket_end == -1:
            return []
        try:
            parsed = ast.literal_eval(after_marker[: bracket_end + 1])
        except (SyntaxError, ValueError):
            parsed = [
                item.strip().strip('"\'')
                for item in after_marker[1:bracket_end].split(",")
                if item.strip()
            ]
        return [str(item) for item in parsed]

    names: list[str] = []
    for line in after_marker.splitlines():
        stripped = line.strip()
        if not stripped.startswith("-"):
            break
        names.append(stripped.removeprefix("-").strip().strip('"\''))
    return names


def image_files(path: Path) -> list[Path]:
    if not path.exists():
        return []
    return sorted(
        file
        for file in path.iterdir()
        if file.is_file() and file.suffix.lower() in IMAGE_EXTENSIONS
    )


def label_files(path: Path) -> list[Path]:
    if not path.exists():
        return []
    return sorted(
        file for file in path.iterdir() if file.is_file() and file.suffix.lower() == ".txt"
    )


def labels_path_for_images(images_path: Path) -> Path:
    if images_path.name == "images":
        return images_path.with_name("labels")
    return images_path.parent / "labels"


def category_for_class_name(class_name: str) -> str:
    return CLASS_CATEGORY_OVERRIDES.get(class_name, "unknown_object")


def category_mapping_for_classes(class_names: list[str]) -> dict[str, str]:
    return {class_name: category_for_class_name(class_name) for class_name in class_names}


def class_name_for_id(class_id: int, class_names: list[str]) -> str:
    if 0 <= class_id < len(class_names):
        return class_names[class_id]
    return str(class_id)


def class_distribution_report(counter: Counter[int], class_names: list[str]) -> dict[str, int]:
    if class_names:
        return {class_name: counter[index] for index, class_name in enumerate(class_names)}
    return {str(class_id): count for class_id, count in sorted(counter.items())}


def category_distribution_report(counter: Counter[str]) -> dict[str, int]:
    return {category: counter[category] for category in BROAD_CATEGORIES}


def default_source_catalog_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "source_catalog.json"


def is_relative_to_path(path: Path, possible_parent: Path) -> bool:
    try:
        path.resolve().relative_to(possible_parent.resolve())
    except ValueError:
        return False
    return True


def load_provenance(dataset_root: Path, catalog_path: Path | None = None) -> dict[str, Any]:
    provenance = {
        "catalog_id": None,
        "source_page": None,
        "license_notes": None,
        "recommended_use": None,
        "raw_data_committed": False,
    }
    resolved_catalog_path = catalog_path or default_source_catalog_path()
    if not resolved_catalog_path.exists():
        return provenance

    catalog = json.loads(resolved_catalog_path.read_text(encoding="utf-8-sig"))
    repo_root = resolved_catalog_path.parents[1]
    for source in catalog.get("sources", []):
        target_path = source.get("target_path")
        if not target_path:
            continue
        catalog_dataset_root = repo_root / "data" / target_path
        normalized_dataset_root = dataset_root.resolve().as_posix().lower()
        normalized_data_target = f"data/{target_path}".lower()
        normalized_target = target_path.lower()
        matches_catalog_target = is_relative_to_path(
            dataset_root, catalog_dataset_root
        ) or (
            normalized_data_target in normalized_dataset_root
            or normalized_target in normalized_dataset_root
        )
        if source.get("id") == AMAD_CATALOG_ID and matches_catalog_target:
            provenance.update(
                {
                    "catalog_id": source.get("id"),
                    "source_page": source.get("source_page"),
                    "license_notes": source.get("license_notes"),
                    "recommended_use": source.get("recommended_use"),
                }
            )
            break
    return provenance


def build_readiness(report: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    checks: list[dict[str, str]] = []
    class_status = "pass" if report["class_names"] else "fail"
    checks.append(
        {
            "name": "class_names",
            "status": class_status,
            "detail": f"{len(report['class_names'])} configured classes found.",
        }
    )

    missing_pairs = sum(
        len(details["missing_label_files"]) + len(details["orphan_label_files"])
        for details in report["splits"].values()
    )
    checks.append(
        {
            "name": "image_label_pairing",
            "status": "pass" if missing_pairs == 0 else "fail",
            "detail": f"{missing_pairs} missing/orphan examples shown across inspected splits.",
        }
    )

    checks.append(
        {
            "name": "yolo_label_rows",
            "status": "pass" if not errors else "fail",
            "detail": f"{len(errors)} validation errors shown; increase --max-errors for more examples.",
        }
    )

    empty_labels = sum(details["empty_label_files"] for details in report["splits"].values())
    checks.append(
        {
            "name": "empty_label_files",
            "status": "pass" if empty_labels == 0 else "warn",
            "detail": f"{empty_labels} empty label files found; treat as negative examples if expected.",
        }
    )

    if class_status == "fail":
        status = "blocked"
        summary = "Dataset is blocked because no class names were found in dataset.yaml."
    elif any(check["status"] == "fail" for check in checks):
        status = "needs_cleaning"
        summary = "Dataset needs cleaning before detector training or benchmark reporting."
    else:
        status = "ready"
        summary = "Dataset passed inspected pairing and YOLO label-row checks."

    return {"status": status, "summary": summary, "checks": checks}


def validate_label_file(
    label_file: Path,
    class_names: list[str],
    class_distribution: Counter[int],
    category_distribution: Counter[str],
    max_errors: int,
) -> tuple[int, list[str]]:
    errors: list[str] = []
    valid_rows = 0
    for line_number, raw_line in enumerate(
        label_file.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line:
            continue

        parts = line.split()
        if len(parts) != 5:
            errors.append(f"{label_file}:{line_number}: expected 5 fields, found {len(parts)}")
            if len(errors) >= max_errors:
                return valid_rows, errors
            continue

        try:
            class_id = int(parts[0])
            x_center, y_center, width, height = (float(value) for value in parts[1:])
        except ValueError:
            errors.append(f"{label_file}:{line_number}: non-numeric YOLO label")
            if len(errors) >= max_errors:
                return valid_rows, errors
            continue

        row_errors = False
        if class_id < 0 or (class_names and class_id >= len(class_names)):
            errors.append(
                f"{label_file}:{line_number}: class id {class_id} outside configured range"
            )
            row_errors = True
        if not all(0.0 <= value <= 1.0 for value in (x_center, y_center, width, height)):
            errors.append(
                f"{label_file}:{line_number}: bounding box values must be normalized 0..1"
            )
            row_errors = True
        if width <= 0.0 or height <= 0.0:
            errors.append(f"{label_file}:{line_number}: width and height must be greater than 0")
            row_errors = True

        if len(errors) >= max_errors:
            return valid_rows, errors
        if row_errors:
            continue

        class_name = class_name_for_id(class_id, class_names)
        class_distribution[class_id] += 1
        category_distribution[category_for_class_name(class_name)] += 1
        valid_rows += 1
    return valid_rows, errors


def inspect_dataset(
    dataset_root: Path, max_errors: int, catalog_path: Path | None = None
) -> tuple[dict[str, Any], list[str]]:
    config = parse_dataset_yaml(dataset_root)
    names = config["names"]
    class_distribution: Counter[int] = Counter()
    category_distribution: Counter[str] = Counter()
    report: dict[str, Any] = {
        "report_kind": "yolo_dataset_qa",
        "generated_at": datetime.now(tz=UTC).isoformat(),
        "dataset_root": str(dataset_root),
        "class_names": names,
        "category_mapping": category_mapping_for_classes(names),
        "splits": {},
        "class_distribution": {},
        "broad_category_distribution": {},
        "provenance": load_provenance(dataset_root, catalog_path),
        "safety_guardrails": list(SAFETY_GUARDRAILS),
        "valid_label_rows": 0,
    }
    errors: list[str] = []

    for split, image_path_text in config["splits"].items():
        images_path = dataset_root / image_path_text
        labels_path = labels_path_for_images(images_path)
        images = image_files(images_path)
        labels = label_files(labels_path)
        image_stems = {image.stem for image in images}
        label_stems = {label.stem for label in labels}

        split_report = {
            "images": len(images),
            "labels": len(labels),
            "missing_label_files": sorted(image_stems - label_stems)[:max_errors],
            "orphan_label_files": sorted(label_stems - image_stems)[:max_errors],
            "empty_label_files": 0,
            "valid_label_rows": 0,
            "class_distribution": {},
            "broad_category_distribution": {},
        }
        report["splits"][split] = split_report
        split_class_distribution: Counter[int] = Counter()
        split_category_distribution: Counter[str] = Counter()

        for missing in split_report["missing_label_files"]:
            errors.append(f"{split}: image {missing} has no matching label file")
        for orphan in split_report["orphan_label_files"]:
            errors.append(f"{split}: label {orphan} has no matching image file")

        for label in labels:
            if label.stat().st_size == 0:
                split_report["empty_label_files"] += 1
            if len(errors) >= max_errors:
                break
            valid_rows, label_errors = validate_label_file(
                label,
                names,
                split_class_distribution,
                split_category_distribution,
                max_errors - len(errors),
            )
            split_report["valid_label_rows"] += valid_rows
            errors.extend(label_errors)

        class_distribution.update(split_class_distribution)
        category_distribution.update(split_category_distribution)
        report["valid_label_rows"] += split_report["valid_label_rows"]
        split_report["class_distribution"] = class_distribution_report(
            split_class_distribution, names
        )
        split_report["broad_category_distribution"] = category_distribution_report(
            split_category_distribution
        )

    report["class_distribution"] = class_distribution_report(class_distribution, names)
    report["broad_category_distribution"] = category_distribution_report(category_distribution)
    report["readiness"] = build_readiness(report, errors[:max_errors])
    return report, errors[:max_errors]


def print_text_report(report: dict[str, Any], errors: list[str]) -> None:
    print(f"Dataset: {report['dataset_root']}")
    print(f"Readiness: {report['readiness']['status']} - {report['readiness']['summary']}")
    print("Safety guardrails:")
    for guardrail in report["safety_guardrails"]:
        print(f"  - {guardrail}")
    print(f"Classes ({len(report['class_names'])}): {', '.join(report['class_names'])}")
    print("Categories:")
    for class_name, category in report["category_mapping"].items():
        print(f"  {class_name}: {category}")
    print("\nSplits:")
    for split, details in report["splits"].items():
        print(
            f"  {split}: {details['images']} images, {details['labels']} labels, "
            f"{len(details['missing_label_files'])} missing labels shown, "
            f"{len(details['orphan_label_files'])} orphan labels shown, "
            f"{details['empty_label_files']} empty labels, "
            f"{details['valid_label_rows']} valid label rows"
        )
    print("\nClass distribution:")
    for class_name, count in report["class_distribution"].items():
        print(f"  {class_name}: {count}")
    print("\nCategory distribution:")
    for category, count in report["broad_category_distribution"].items():
        print(f"  {category}: {count}")

    if errors:
        print("\nErrors:")
        for error in errors:
            print(f"  - {error}")
    else:
        print("\nNo pairing or YOLO label-format errors found.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "dataset_root", type=Path, help="Path containing dataset.yaml and split folders"
    )
    parser.add_argument(
        "--max-errors", type=int, default=25, help="Maximum validation errors to show"
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    parser.add_argument(
        "--report-path",
        type=Path,
        help="Optional path for the same JSON object emitted by --json.",
    )
    args = parser.parse_args()

    dataset_root = args.dataset_root.resolve()
    report, errors = inspect_dataset(dataset_root, args.max_errors)
    payload = {"report": report, "errors": errors}
    if args.report_path:
        args.report_path.parent.mkdir(parents=True, exist_ok=True)
        args.report_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print_text_report(report, errors)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
