"""
SNAP GitHub (musae_git) Dataset Downloader, Validator, and Preprocessor.
Strictly uses Python standard library (urllib, zipfile, csv, json, hashlib, pathlib).

Source: Stanford Network Analysis Platform (SNAP)
URL: https://snap.stanford.edu/data/git_web_ml.zip
"""

import csv
import hashlib
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

SNAP_DATASET_URL = "https://snap.stanford.edu/data/git_web_ml.zip"
EXPECTED_NODES = 37700
EXPECTED_EDGES = 289003

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"


def calculate_sha256(file_path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def download_snap_dataset() -> Path:
    """Download SNAP GitHub dataset zip archive."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    zip_dest = RAW_DIR / "git_web_ml.zip"

    if zip_dest.exists() and zip_dest.stat().st_size > 1_000_000:
        print(f"[Dataset] Found existing archive at {zip_dest} ({zip_dest.stat().st_size:,} bytes).")
        return zip_dest

    print(f"[Dataset] Downloading SNAP GitHub dataset from {SNAP_DATASET_URL}...")

    def report_progress(block_num, block_size, total_size):
        downloaded = block_num * block_size
        if total_size > 0:
            percent = min(100, downloaded * 100 / total_size)
            sys.stdout.write(f"\r[Dataset] Downloading: {percent:.1f}% ({downloaded:,} / {total_size:,} bytes)")
            sys.stdout.flush()

    urllib.request.urlretrieve(SNAP_DATASET_URL, zip_dest, reporthook=report_progress)
    print(f"\n[Dataset] Download complete: {zip_dest.stat().st_size:,} bytes.")
    return zip_dest


def safe_extract_archive(zip_path: Path, target_dir: Path) -> None:
    """
    Extract zip archive safely, preventing Zip Slip / path traversal attacks.
    Guarantees every extracted file resolves strictly within target_dir.
    """
    target_dir_resolved = target_dir.resolve()
    print(f"[Dataset] Safely extracting {zip_path} to {target_dir_resolved}...")

    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        for member in zip_ref.infolist():
            # Prevent absolute paths and resolve destination
            dest_path = (target_dir_resolved / member.filename).resolve()
            
            # Verify destination path is strictly within target directory
            try:
                dest_path.relative_to(target_dir_resolved)
            except ValueError:
                raise ValueError(
                    f"Security Exception: Path traversal attempt detected in ZIP archive: '{member.filename}'"
                )
            
            zip_ref.extract(member, target_dir_resolved)

    print(f"[Dataset] Safe extraction complete in {target_dir_resolved}.")


def preprocess_and_validate() -> dict:
    """
    Parse raw SNAP files using only authentic dataset attributes,
    validate node/edge integrity against ground truth, and emit standardized CSVs:
    1. nodes.csv: id, name, developer_type
    2. edges.csv: source_id, target_id, relationship_type
    """
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    raw_edges_path = RAW_DIR / "musae_git_edges.csv"
    raw_target_path = RAW_DIR / "musae_git_target.csv"

    if not raw_edges_path.exists() or not raw_target_path.exists():
        # Check subfolder if extracted into git_web_ml/
        nested_edges = RAW_DIR / "git_web_ml" / "musae_git_edges.csv"
        nested_target = RAW_DIR / "git_web_ml" / "musae_git_target.csv"
        if nested_edges.exists():
            raw_edges_path = nested_edges
            raw_target_path = nested_target

    if not raw_edges_path.exists() or not raw_target_path.exists():
        raise FileNotFoundError(f"Required SNAP raw files not found in {RAW_DIR}")

    print("[Dataset] Parsing and validating authentic node attributes from musae_git_target.csv...")

    # Process Nodes (using only authentic dataset fields: id, name, ml_target)
    processed_nodes_path = PROCESSED_DIR / "nodes.csv"
    node_count = 0
    with open(raw_target_path, "r", encoding="utf-8") as fin, \
         open(processed_nodes_path, "w", newline="", encoding="utf-8") as fout:
        reader = csv.DictReader(fin)
        writer = csv.writer(fout)
        writer.writerow(["id", "name", "developer_type"])

        for row in reader:
            node_id = int(row["id"])
            name = row.get("name", f"dev_{node_id}")
            # ml_target in MUSAE: 0 = web developer, 1 = ml developer
            ml_target = row.get("ml_target", "0")
            dev_type = "ml" if str(ml_target).strip() == "1" else "web"
            writer.writerow([node_id, name, dev_type])
            node_count += 1

    print(f"[Dataset] Processed {node_count:,} nodes -> {processed_nodes_path}")

    # Process Edges (using authentic musae_git_edges.csv: id_1, id_2)
    processed_edges_path = PROCESSED_DIR / "edges.csv"
    edge_count = 0
    with open(raw_edges_path, "r", encoding="utf-8") as fin, \
         open(processed_edges_path, "w", newline="", encoding="utf-8") as fout:
        reader = csv.reader(fin)
        header = next(reader, None)  # Skip header (id_1, id_2)
        writer = csv.writer(fout)
        writer.writerow(["source_id", "target_id", "relationship_type"])

        for row in reader:
            if len(row) >= 2:
                src, tgt = int(row[0]), int(row[1])
                writer.writerow([src, tgt, "FOLLOWS"])
                edge_count += 1

    print(f"[Dataset] Processed {edge_count:,} edges -> {processed_edges_path}")

    # Validation Checks against SNAP Ground Truth
    assert node_count == EXPECTED_NODES, f"Validation Failure: Expected {EXPECTED_NODES} nodes, found {node_count}"
    assert edge_count == EXPECTED_EDGES, f"Validation Failure: Expected {EXPECTED_EDGES} edges, found {edge_count}"

    summary = {
        "dataset_name": "SNAP GitHub Social Network (musae_git)",
        "source_url": SNAP_DATASET_URL,
        "nodes_count": node_count,
        "edges_count": edge_count,
        "relationship_type": "FOLLOWS",
        "node_attributes": ["id", "name", "developer_type"],
        "nodes_file_bytes": processed_nodes_path.stat().st_size,
        "edges_file_bytes": processed_edges_path.stat().st_size,
        "nodes_sha256": calculate_sha256(processed_nodes_path),
        "edges_sha256": calculate_sha256(processed_edges_path),
        "status": "VALIDATED"
    }

    summary_path = PROCESSED_DIR / "dataset_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"[Dataset] Validation SUCCESS! Summary saved to {summary_path}")
    return summary


def main():
    zip_path = download_snap_dataset()
    safe_extract_archive(zip_path, RAW_DIR)
    summary = preprocess_and_validate()
    print("\n--- DATASET SUMMARY ---")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
