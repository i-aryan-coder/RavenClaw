from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path


def load_catalog(catalog_path: Path) -> list[dict[str, str]]:
    with catalog_path.open("r", encoding="utf-8") as catalog_file:
        payload = json.load(catalog_file)
    return list(payload["sources"])


def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as response, target.open("wb") as output_file:
        output_file.write(response.read())


def main() -> None:
    parser = argparse.ArgumentParser(description="Download safe academic sample videos.")
    parser.add_argument("--catalog", default="data/source_catalog.json")
    parser.add_argument("--data-root", default="data")
    parser.add_argument("--source-id", default="ucf-aerial-actions1")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()

    catalog_path = Path(args.catalog)
    data_root = Path(args.data_root)
    sources = load_catalog(catalog_path)

    if args.list:
        for source in sources:
            print(f"{source['id']}: {source['name']} -> {source['target_path']}")
        return

    matching_source = next((source for source in sources if source["id"] == args.source_id), None)
    if matching_source is None:
        raise SystemExit(f"Unknown source id: {args.source_id}")

    target = data_root / matching_source["target_path"]
    if target.exists():
        print(f"Already exists: {target}")
        return

    print(f"Downloading {matching_source['name']} from {matching_source['source_page']}")
    download(matching_source["url"], target)
    print(f"Saved: {target}")


if __name__ == "__main__":
    main()
