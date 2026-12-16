import sys
from pathlib import Path

TOOLS_PATH = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS_PATH))

from clean_yolo_dataset import clean_dataset  # noqa: E402


def write_split(dataset_root: Path, split: str) -> None:
    image_path = dataset_root / split / "images" / "sample.jpg"
    label_path = dataset_root / split / "labels" / "sample.txt"
    image_path.parent.mkdir(parents=True)
    label_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"placeholder")
    label_path.write_text(
        "0 0.5 0.5 0.2 0.2\n"
        "0 0.5 0.5 0.0 0.2\n"
        "9 0.5 0.5 0.2 0.2\n"
        "malformed\n",
        encoding="utf-8",
    )


def test_clean_dataset_removes_invalid_yolo_rows(tmp_path: Path) -> None:
    dataset_root = tmp_path / "raw"
    for split in ("train", "val", "test"):
        write_split(dataset_root, split)
    (dataset_root / "dataset.yaml").write_text(
        "train: train/images\n"
        "val: val/images\n"
        "test: test/images\n\n"
        "nc: 2\n"
        "names: [vehicle, person]\n",
        encoding="utf-8",
    )

    output_root = tmp_path / "cleaned"
    report = clean_dataset(dataset_root, output_root, "none")

    assert report["report_kind"] == "yolo_dataset_cleaning"
    assert report["generated_at"]
    assert "No targeting, engagement, weapon, or harm guidance." in report["safety_guardrails"]
    assert report["cleaning_policy"]
    assert len(report["removed_labels"]) == 9
    cleaned_label = output_root / "train" / "labels" / "sample.txt"
    assert cleaned_label.read_text(encoding="utf-8") == "0 0.5 0.5 0.2 0.2\n"
    assert (output_root / "dataset.yaml").exists()
    assert (output_root / "cleaning_report.json").exists()
