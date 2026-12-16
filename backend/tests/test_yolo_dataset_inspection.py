import json
import sys
from pathlib import Path

TOOLS_PATH = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS_PATH))

from inspect_yolo_dataset import inspect_dataset  # noqa: E402


def write_dataset_yaml(dataset_root: Path) -> None:
    dataset_root.mkdir(parents=True, exist_ok=True)
    (dataset_root / "dataset.yaml").write_text(
        "train: train/images\n"
        "val: val/images\n"
        "test: test/images\n\n"
        "nc: 3\n"
        "names: ['military_tank', 'soldier', 'other_asset']\n",
        encoding="utf-8",
    )


def write_split(dataset_root: Path, split: str, label_text: str = "") -> None:
    image_path = dataset_root / split / "images" / "sample.jpg"
    label_path = dataset_root / split / "labels" / "sample.txt"
    image_path.parent.mkdir(parents=True)
    label_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"placeholder")
    label_path.write_text(label_text, encoding="utf-8")


def write_empty_splits(dataset_root: Path) -> None:
    for split in ("val", "test"):
        (dataset_root / split / "images").mkdir(parents=True)
        (dataset_root / split / "labels").mkdir(parents=True)


def test_inspection_preserves_existing_keys_and_adds_category_counts(tmp_path: Path) -> None:
    dataset_root = tmp_path / "dataset"
    write_dataset_yaml(dataset_root)
    write_split(
        dataset_root,
        "train",
        "0 0.5 0.5 0.25 0.25\n"
        "1 0.5 0.5 0.25 0.25\n"
        "2 0.5 0.5 0.25 0.25\n",
    )
    write_empty_splits(dataset_root)

    report, errors = inspect_dataset(dataset_root, max_errors=10)

    assert errors == []
    assert report["dataset_root"] == str(dataset_root)
    assert report["class_names"] == ["military_tank", "soldier", "other_asset"]
    assert set(report["splits"]) == {"train", "val", "test"}
    assert set(report["splits"]["train"]) >= {
        "images",
        "labels",
        "missing_label_files",
        "orphan_label_files",
        "empty_label_files",
    }
    assert report["class_distribution"] == {
        "military_tank": 1,
        "soldier": 1,
        "other_asset": 1,
    }
    assert report["broad_category_distribution"] == {
        "vehicle_like": 1,
        "person_like": 1,
        "unknown_object": 1,
    }
    assert report["readiness"]["status"] == "ready"


def test_inspection_marks_invalid_labels_as_needs_cleaning(tmp_path: Path) -> None:
    dataset_root = tmp_path / "dataset"
    write_dataset_yaml(dataset_root)
    write_split(dataset_root, "train", "0 0.5 0.5 0.0 0.25\nmalformed\n")
    write_empty_splits(dataset_root)

    report, errors = inspect_dataset(dataset_root, max_errors=10)

    assert errors
    assert report["valid_label_rows"] == 0
    assert report["readiness"]["status"] == "needs_cleaning"


def test_inspection_attaches_catalog_provenance_without_network(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    dataset_root = repo_root / "data" / "external" / "amad" / "augmented-downsampled" / "cleaned"
    catalog_path = repo_root / "data" / "source_catalog.json"
    catalog_path.parent.mkdir(parents=True)
    catalog_path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "id": "amad-augmented-downsampled",
                        "target_path": "external/amad/augmented-downsampled",
                        "source_page": "https://example.invalid/amad",
                        "license_notes": "Local academic clearance retained.",
                        "recommended_use": "YOLO label QA.",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    write_dataset_yaml(dataset_root)
    write_split(dataset_root, "train", "0 0.5 0.5 0.25 0.25\n")
    write_empty_splits(dataset_root)

    report, errors = inspect_dataset(dataset_root, max_errors=10, catalog_path=catalog_path)

    assert errors == []
    assert report["provenance"] == {
        "catalog_id": "amad-augmented-downsampled",
        "source_page": "https://example.invalid/amad",
        "license_notes": "Local academic clearance retained.",
        "recommended_use": "YOLO label QA.",
        "raw_data_committed": False,
    }
