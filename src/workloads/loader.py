"""
Workload W1: Data Loading Benchmark Runner.
Measures batch ingestion throughput (Nodes/sec, Edges/sec, Entities/sec) and total wall-clock time.
"""

import csv
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import config, NODES_CSV_PATH, EDGES_CSV_PATH
from src.drivers.base_driver import BaseGraphDriver
from src.metrics import calculate_ingest_summary


def load_csv_in_chunks(csv_path: Path, chunk_size: int, is_nodes: bool) -> List[List[Dict[str, Any]]]:
    """
    Read processed CSV file and split into parameterized dictionary batches.
    """
    chunks = []
    current_chunk = []

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if is_nodes:
                current_chunk.append({
                    "id": int(row["id"]),
                    "name": row["name"],
                    "developer_type": row["developer_type"],
                })
            else:
                current_chunk.append({
                    "source_id": int(row["source_id"]),
                    "target_id": int(row["target_id"]),
                    "relationship_type": row["relationship_type"],
                })

            if len(current_chunk) >= chunk_size:
                chunks.append(current_chunk)
                current_chunk = []

        if current_chunk:
            chunks.append(current_chunk)

    return chunks


def benchmark_loader(
    driver: BaseGraphDriver,
    batch_size: Optional[int] = None,
    nodes_csv: Optional[Path] = None,
    edges_csv: Optional[Path] = None,
    create_indexes_after: bool = True
) -> Dict[str, Any]:
    """
    Execute Workload W1: Ingestion throughput benchmark on an empty database.
    
    1. Reads processed nodes and edges.
    2. Times chunked batch node loading.
    3. Times primary key index and constraint creation (for fast edge lookups).
    4. Times chunked batch edge loading.
    5. Returns comprehensive ingestion summary.
    """
    batch_size = batch_size or config.benchmark.batch_size
    nodes_path = nodes_csv or NODES_CSV_PATH
    edges_path = edges_csv or EDGES_CSV_PATH

    if not nodes_path.exists() or not edges_path.exists():
        raise FileNotFoundError(
            f"Processed dataset not found. Expected {nodes_path} and {edges_path}."
        )

    print(f"[{driver.name}] Starting Ingestion Benchmark (Batch Size: {batch_size:,})...")

    # 1. Parse and chunk nodes & edges
    node_chunks = load_csv_in_chunks(nodes_path, chunk_size=batch_size, is_nodes=True)
    edge_chunks = load_csv_in_chunks(edges_path, chunk_size=batch_size, is_nodes=False)

    total_nodes_expected = sum(len(c) for c in node_chunks)
    total_edges_expected = sum(len(c) for c in edge_chunks)

    # 2. Ingest Nodes
    print(f"[{driver.name}] Ingesting {total_nodes_expected:,} nodes in {len(node_chunks)} batches...")
    start_nodes_ns = time.perf_counter_ns()
    total_nodes_loaded = 0
    for chunk in node_chunks:
        total_nodes_loaded += driver.load_nodes(chunk)
    nodes_time_s = (time.perf_counter_ns() - start_nodes_ns) / 1_000_000_000.0

    # 3. Create Indexes (Enables O(1) indexed lookups for source/target nodes during edge ingestion)
    index_time_s = 0.0
    if create_indexes_after:
        print(f"[{driver.name}] Creating indexes...")
        start_index_ns = time.perf_counter_ns()
        driver.create_indexes()
        index_time_s = (time.perf_counter_ns() - start_index_ns) / 1_000_000_000.0

    # 4. Ingest Edges
    print(f"[{driver.name}] Ingesting {total_edges_expected:,} edges in {len(edge_chunks)} batches...")
    start_edges_ns = time.perf_counter_ns()
    total_edges_loaded = 0
    for chunk in edge_chunks:
        total_edges_loaded += driver.load_edges(chunk)
    edges_time_s = (time.perf_counter_ns() - start_edges_ns) / 1_000_000_000.0

    # 5. Post-ingestion Ground-Truth Verification
    if total_nodes_loaded != total_nodes_expected:
        raise RuntimeError(
            f"[{driver.name}] Node ingestion verification failed: "
            f"Expected {total_nodes_expected:,} nodes, but driver reported {total_nodes_loaded:,} loaded."
        )
    if total_edges_loaded != total_edges_expected:
        raise RuntimeError(
            f"[{driver.name}] Edge ingestion verification failed: "
            f"Expected {total_edges_expected:,} edges, but driver reported {total_edges_loaded:,} loaded."
        )

    if hasattr(driver, "count_nodes") and callable(driver.count_nodes):
        actual_nodes = driver.count_nodes()
        if actual_nodes != total_nodes_expected:
            raise RuntimeError(
                f"[{driver.name}] Ground-truth database node count verification failed: "
                f"Expected {total_nodes_expected:,} nodes in database, but found {actual_nodes:,}."
            )
    if hasattr(driver, "count_edges") and callable(driver.count_edges):
        actual_edges = driver.count_edges()
        if actual_edges != total_edges_expected:
            raise RuntimeError(
                f"[{driver.name}] Ground-truth database edge count verification failed: "
                f"Expected {total_edges_expected:,} edges in database, but found {actual_edges:,}."
            )

    # 6. Compute Ingestion Summary
    summary = calculate_ingest_summary(
        total_nodes=total_nodes_loaded,
        total_edges=total_edges_loaded,
        nodes_load_time_s=nodes_time_s,
        edges_load_time_s=edges_time_s,
        index_creation_time_s=index_time_s,
    )
    summary["platform"] = driver.name
    summary["tier"] = driver.tier_info
    summary["batch_size"] = batch_size

    print(
        f"[{driver.name}] Ingestion Complete: "
        f"{summary['total_entities']:,} entities loaded in {summary['total_wall_clock_s']:.2f}s "
        f"({summary['entities_per_sec']:,.1f} entities/sec)."
    )
    return summary
