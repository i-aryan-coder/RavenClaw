"""Create a cleaned YOLO dataset copy with invalid label rows removed."""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from inspect_yolo_dataset import (
    SAFETY_GUARDRAILS,
    image_files,
    label_files,
    labels_path_for_images,
    parse_dataset_yaml,
)

CLEANING_POLICY = (
    "Cleaned datasets are derivative local artifacts and must remain under ignored data paths.",
    "Raw labels are not modified in place; valid rows are rewritten into output_root.",
    "Invalid, empty, malformed, out-of-range, non-normalized, or zero-area rows are omitted.",
)


def parse_valid_yolo_line(raw_line: str, class_count: int) -> tuple[str | None, str | None]:
    line = raw_line.strip()
    if not line:
        return None, None

    parts = line.split()
    if len(parts) != 5:
        return None, "expected 5 fields"

    try:
        class_id = int(parts[0])
        x_center, y_center, width, height = (float(value) for value in parts[1:])
    except ValueError:
        return None, "non-numeric YOLO label"

    if class_id < 0 or (class_count and class_id >= class_count):
        return None, f"class id {class_id} outside configured range"
    if not all(0.0 <= value <= 1.0 for value in (x_center, y_center, width, height)):
        return None, "bounding box values must be normalized 0..1"
    if width <= 0.0 or height <= 0.0:
        return None, "width and height must be greater than 0"

    return " ".join(parts), None


def link_or_copy_image(source: Path, destination: Path, image_mode: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if image_mode == "none" or destination.exists():
        return
    if image_mode == "copy":
        shutil.copy2(source, destination)
        return
    try:
        destination.hardlink_to(source)
    except OSError:
        shutil.copy2(source, destination)


def clean_dataset(dataset_root: Path, output_root: Path, image_mode: str) -> dict[str, Any]:
    config = parse_dataset_yaml(dataset_root)
    names = config["names"]
    output_root.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {
        "report_kind": "yolo_dataset_cleaning",
        "generated_at": datetime.now(tz=UTC).isoformat(),
        "dataset_root": str(dataset_root),
        "output_root": str(output_root),
        "image_mode": image_mode,
        "class_names": names,
        "safety_guardrails": list(SAFETY_GUARDRAILS),
        "cleaning_policy": list(CLEANING_POLICY),
        "splits": {},
        "removed_labels": [],
    }

    for split, image_path_text in config["splits"].items():
        source_images_path = dataset_root / image_path_text
        source_labels_path = labels_path_for_images(source_images_path)
        target_images_path = output_root / split / "images"
        target_labels_path = output_root / split / "labels"
        target_labels_path.mkdir(parents=True, exist_ok=True)

        copied_images = 0
        for image in image_files(source_images_path):
            link_or_copy_image(image, target_images_path / image.name, image_mode)
            copied_images += 1

        kept_rows = 0
        removed_rows = 0
        for label in label_files(source_labels_path):
            cleaned_lines: list[str] = []
            for line_number, raw_line in enumerate(
                label.read_text(encoding="utf-8-sig").splitlines(), start=1
            ):
                cleaned_line, reason = parse_valid_yolo_line(raw_line, len(names))
                if cleaned_line is None:
                    if reason is not None:
                        removed_rows += 1
                        report["removed_labels"].append(
                            {"file": str(label), "line": line_number, "reason": reason}
                        )
                    continue
                cleaned_lines.append(cleaned_line)
                kept_rows += 1
            (target_labels_path / label.name).write_text(
                "\n".join(cleaned_lines) + ("\n" if cleaned_lines else ""),
                encoding="utf-8",
            )

        report["splits"][split] = {
            "images": copied_images,
            "labels": len(label_files(source_labels_path)),
            "kept_rows": kept_rows,
            "removed_rows": removed_rows,
        }

    write_dataset_yaml(output_root, names)
    (output_root / "cleaning_report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )
    return report


def write_dataset_yaml(output_root: Path, names: list[str]) -> None:
    names_text = ", ".join(f'"{name}"' for name in names)
    (output_root / "dataset.yaml").write_text(
        "train: train/images\n"
        "val: val/images\n"
        "test: test/images\n\n"
        f"nc: {len(names)}\n"
        f"names: [{names_text}]\n",
        encoding="utf-8",
    )


def print_report(report: dict[str, Any]) -> None:
    print(f"Cleaned dataset: {report['output_root']}")
    print(f"Image mode: {report['image_mode']}")
    for split, details in report["splits"].items():
        print(
            f"{split}: {details['images']} images, {details['labels']} labels, "
            f"{details['kept_rows']} kept rows, {details['removed_rows']} removed rows"
        )
    print(f"Removed invalid rows: {len(report['removed_labels'])}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_root", type=Path, help="Original YOLO dataset root")
    parser.add_argument("output_root", type=Path, help="Cleaned YOLO dataset output root")
    parser.add_argument(
        "--image-mode",
        choices=["none", "hardlink", "copy"],
        default="hardlink",
        help="How to populate cleaned split image folders",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    args = parser.parse_args()

    report = clean_dataset(args.dataset_root.resolve(), args.output_root.resolve(), args.image_mode)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
