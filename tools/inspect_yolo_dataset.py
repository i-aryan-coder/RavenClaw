"""Inspect a YOLO detection dataset for split, pairing, and label issues."""

from __future__ import annotations

import argparse
import ast
import json
from collections import Counter
from pathlib import Path
from typing import Any

IMAGE_EXTENSIONS = {".bmp", ".jpeg", ".jpg", ".png", ".webp"}
DEFAULT_SPLITS = ("train", "val", "test")


def parse_dataset_yaml(dataset_root: Path) -> dict[str, Any]:
    yaml_path = dataset_root / "dataset.yaml"
    if not yaml_path.exists():
        return {"names": [], "splits": {split: f"{split}/images" for split in DEFAULT_SPLITS}}

    text = yaml_path.read_text(encoding="utf-8")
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


def validate_label_file(
    label_file: Path,
    class_count: int,
    class_distribution: Counter[int],
    max_errors: int,
) -> list[str]:
    errors: list[str] = []
    for line_number, raw_line in enumerate(
        label_file.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line:
            continue

        parts = line.split()
        if len(parts) != 5:
            errors.append(f"{label_file}:{line_number}: expected 5 fields, found {len(parts)}")
            if len(errors) >= max_errors:
                return errors
            continue

        try:
            class_id = int(parts[0])
            x_center, y_center, width, height = (float(value) for value in parts[1:])
        except ValueError:
            errors.append(f"{label_file}:{line_number}: non-numeric YOLO label")
            if len(errors) >= max_errors:
                return errors
            continue

        if class_id < 0 or (class_count and class_id >= class_count):
            errors.append(
                f"{label_file}:{line_number}: class id {class_id} outside configured range"
            )
        if not all(0.0 <= value <= 1.0 for value in (x_center, y_center, width, height)):
            errors.append(
                f"{label_file}:{line_number}: bounding box values must be normalized 0..1"
            )
        if width <= 0.0 or height <= 0.0:
            errors.append(f"{label_file}:{line_number}: width and height must be greater than 0")

        if len(errors) >= max_errors:
            return errors
        class_distribution[class_id] += 1
    return errors


def inspect_dataset(dataset_root: Path, max_errors: int) -> tuple[dict[str, Any], list[str]]:
    config = parse_dataset_yaml(dataset_root)
    names = config["names"]
    class_distribution: Counter[int] = Counter()
    report: dict[str, Any] = {
        "dataset_root": str(dataset_root),
        "class_names": names,
        "splits": {},
        "class_distribution": {},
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
        }
        report["splits"][split] = split_report

        for missing in split_report["missing_label_files"]:
            errors.append(f"{split}: image {missing} has no matching label file")
        for orphan in split_report["orphan_label_files"]:
            errors.append(f"{split}: label {orphan} has no matching image file")

        for label in labels:
            if label.stat().st_size == 0:
                split_report["empty_label_files"] += 1
            if len(errors) >= max_errors:
                break
            errors.extend(
                validate_label_file(label, len(names), class_distribution, max_errors - len(errors))
            )

    report["class_distribution"] = {
        names[class_id] if 0 <= class_id < len(names) else str(class_id): count
        for class_id, count in sorted(class_distribution.items())
    }
    return report, errors[:max_errors]


def print_text_report(report: dict[str, Any], errors: list[str]) -> None:
    print(f"Dataset: {report['dataset_root']}")
    print(f"Classes ({len(report['class_names'])}): {', '.join(report['class_names'])}")
    print("\nSplits:")
    for split, details in report["splits"].items():
        print(
            f"  {split}: {details['images']} images, {details['labels']} labels, "
            f"{len(details['missing_label_files'])} missing labels shown, "
            f"{len(details['orphan_label_files'])} orphan labels shown, "
            f"{details['empty_label_files']} empty labels"
        )
    print("\nClass distribution:")
    for class_name, count in report["class_distribution"].items():
        print(f"  {class_name}: {count}")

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
    args = parser.parse_args()

    dataset_root = args.dataset_root.resolve()
    report, errors = inspect_dataset(dataset_root, args.max_errors)
    if args.json:
        print(json.dumps({"report": report, "errors": errors}, indent=2))
    else:
        print_text_report(report, errors)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
