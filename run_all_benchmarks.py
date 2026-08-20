"""
Wexa AI Graph Database Benchmark Orchestrator.
Automates end-to-end benchmark execution (W1 - W9) across CognoDB and competitor databases.
Supports --dry-run mode, single-driver validation, state reseed lifecycle, and results matrix generation.
"""

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import (
    config,
    RESULTS_RAW_DIR,
    RESULTS_CHARTS_DIR,
    SUMMARY_MATRIX_CSV,
    SUMMARY_MATRIX_MD,
    NODES_CSV_PATH,
    EDGES_CSV_PATH,
)
from src.drivers.base_driver import BaseGraphDriver
from src.drivers.cognodb_driver import CognoDBDriver
from src.drivers.neo4j_driver import Neo4jDriver
from src.drivers.memgraph_driver import MemgraphDriver
from src.drivers.falkordb_driver import FalkorDBDriver
from src.drivers.arangodb_driver import ArangoDBDriver
from src.drivers.kuzu_driver import KuzuDriver
from src.workloads.loader import benchmark_loader
from src.workloads.read_queries import run_read_workload_suite
from src.workloads.concurrent_runner import run_concurrency_sweeps


DRIVER_REGISTRY = {
    "cognodb": CognoDBDriver,
    "cogno": CognoDBDriver,
    "neo4j": Neo4jDriver,
    "auradb": Neo4jDriver,
    "memgraph": MemgraphDriver,
    "falkordb": FalkorDBDriver,
    "falkor": FalkorDBDriver,
    "arangodb": ArangoDBDriver,
    "arango": ArangoDBDriver,
    "kuzu": KuzuDriver,
}


def get_driver_instance(driver_name: str) -> BaseGraphDriver:
    """Instantiate the requested database driver adapter."""
    name_lower = driver_name.lower().strip()
    if name_lower in DRIVER_REGISTRY:
        driver_cls = DRIVER_REGISTRY[name_lower]
        return driver_cls()
    else:
        available = ", ".join(sorted(set(DRIVER_REGISTRY.keys())))
        raise ValueError(
            f"Driver '{driver_name}' not recognized. Available drivers: {available}"
        )


def parse_workload_selection(workloads_arg: Optional[str]) -> set:
    """
    Parse workload CLI argument into a normalized set of workload keys.
    Examples: 'W1,W2,W3' -> {'w1', 'w2', 'w3'}
              'W2-W6'    -> {'w2', 'w3', 'w4', 'w5', 'w6'}
              'all'      -> {'w1', 'w2', 'w3', 'w4', 'w5', 'w6', 'w7', 'w8', 'w9'}
    """
    all_workloads = {f"w{i}" for i in range(1, 10)}
    if not workloads_arg or workloads_arg.lower().strip() in ("all", "*"):
        return all_workloads

    selected = set()
    parts = [p.strip().lower() for p in workloads_arg.split(",") if p.strip()]
    for part in parts:
        if "-" in part:
            try:
                start_str, end_str = part.split("-", 1)
                start_num = int(start_str.replace("w", "").strip())
                end_num = int(end_str.replace("w", "").strip())
                for i in range(start_num, end_num + 1):
                    if 1 <= i <= 9:
                        selected.add(f"w{i}")
            except ValueError:
                pass
        else:
            p = part if part.startswith("w") else f"w{part}"
            if p in all_workloads:
                selected.add(p)

    return selected if selected else all_workloads


def load_json_results(file_path: Path) -> Optional[Any]:
    """Load JSON result artifact if it exists, otherwise return None."""
    if file_path.exists():
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def save_json_results(data: Any, file_path: Path) -> None:
    """Save dictionary/list results to JSON artifact with formatting."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    print(f"[Results] Saved artifact -> {file_path}")


def build_reseed_callback(driver: BaseGraphDriver, batch_size: int = 1000):
    """Factory returning a clean reseed callback function for a driver."""
    def reseed():
        driver.clear_database()
        benchmark_loader(
            driver=driver,
            batch_size=batch_size,
            nodes_csv=NODES_CSV_PATH,
            edges_csv=EDGES_CSV_PATH,
            create_indexes_after=True,
        )
    return reseed


def generate_summary_matrix_artifacts(all_results: Optional[List[Dict[str, Any]]] = None) -> None:
    """
    Generate results/summary_matrix.csv and results/summary_matrix.md
    aggregating all metrics from Section 5.2.
    Merges in-memory results with all persisted *_full.json artifacts in results/raw/.
    """
    results_map: Dict[str, Dict[str, Any]] = {}

    # 1. First scan results/raw/*_full.json
    if RESULTS_RAW_DIR.exists():
        for file_path in sorted(RESULTS_RAW_DIR.glob("*_full.json")):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    res = json.load(f)
                    plat = res.get("platform")
                    if plat:
                        results_map[plat] = res
            except Exception:
                pass

    # 2. Layer in any in-memory results
    if all_results:
        for res in all_results:
            plat = res.get("platform")
            if plat:
                results_map[plat] = res

    if not results_map:
        return

    def _fmt(val: Any) -> Any:
        if val is None or val == "" or val == "N/A":
            return "N/A"
        return val

    def _fmt_metric(workload_dict: Any, metric_key: str) -> Any:
        if not isinstance(workload_dict, dict) or not workload_dict:
            return "N/A"
        if workload_dict.get("status") == "FAILED":
            return "FAILED"
        val = workload_dict.get(metric_key)
        return _fmt(val)

    csv_rows = []
    for platform, res in results_map.items():
        tier = res.get("tier", "Unknown")
        ingest = res.get("ingest", {}) if isinstance(res.get("ingest"), dict) else {}
        reads = res.get("reads", {}) if isinstance(res.get("reads"), dict) else {}
        concurrency = res.get("concurrency", []) if isinstance(res.get("concurrency"), list) else []
        telemetry = reads.get("network_telemetry", {}) if isinstance(reads.get("network_telemetry"), dict) else {}

        # Extract concurrency QPS values
        qps_map = {}
        for c in concurrency:
            if isinstance(c, dict):
                clients = c.get("concurrency_clients", 0)
                qps_map[clients] = c.get("throughput_qps", 0.0)

        row = {
            "Platform": platform,
            "Tier / Specs": tier,
            "Total Ingest Time (s)": _fmt(ingest.get("total_wall_clock_s")),
            "Ingest Nodes/s": _fmt(ingest.get("nodes_per_sec")),
            "Ingest Edges/s": _fmt(ingest.get("edges_per_sec")),
            "W2 Point Lookup p50 (ms)": _fmt_metric(reads.get("w2_point_lookup"), "p50_ms"),
            "W2 Point Lookup p95 (ms)": _fmt_metric(reads.get("w2_point_lookup"), "p95_ms"),
            "W3 Indexed Lookup p50 (ms)": _fmt_metric(reads.get("w3_indexed_lookup"), "p50_ms"),
            "W3 Indexed Lookup p95 (ms)": _fmt_metric(reads.get("w3_indexed_lookup"), "p95_ms"),
            "W4 1-Hop Traversal p50 (ms)": _fmt_metric(reads.get("w4_1hop_traversal"), "p50_ms"),
            "W4 1-Hop Traversal p95 (ms)": _fmt_metric(reads.get("w4_1hop_traversal"), "p95_ms"),
            "W5 2-Hop Traversal p50 (ms)": _fmt_metric(reads.get("w5_2hop_traversal"), "p50_ms"),
            "W5 2-Hop Traversal p95 (ms)": _fmt_metric(reads.get("w5_2hop_traversal"), "p95_ms"),
            "W6 3-Hop Traversal p50 (ms)": _fmt_metric(reads.get("w6_3hop_traversal"), "p50_ms"),
            "W6 3-Hop Traversal p95 (ms)": _fmt_metric(reads.get("w6_3hop_traversal"), "p95_ms"),
            "W7 Aggregation p50 (ms)": _fmt_metric(reads.get("w7_aggregation"), "p50_ms"),
            "W7 Aggregation p95 (ms)": _fmt_metric(reads.get("w7_aggregation"), "p95_ms"),
            "W8 QPS (1 Client)": _fmt(qps_map.get(1)),
            "W8 QPS (10 Clients)": _fmt(qps_map.get(10, qps_map.get(2))),
            "W8 QPS (40 Clients)": _fmt(qps_map.get(40)),
            "Baseline Ping RTT p50 (ms)": _fmt_metric(telemetry, "p50_rtt_ms") if telemetry.get("status") == "FAILED" else _fmt(telemetry.get("p50_rtt_ms")),
            "Baseline Ping RTT p95 (ms)": _fmt_metric(telemetry, "p95_rtt_ms") if telemetry.get("status") == "FAILED" else _fmt(telemetry.get("p95_rtt_ms")),
        }
        csv_rows.append(row)

    # 1. Write CSV
    if csv_rows:
        fieldnames = list(csv_rows[0].keys())
        with open(SUMMARY_MATRIX_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(csv_rows)
        print(f"[Results] Summary Matrix CSV -> {SUMMARY_MATRIX_CSV}")

    # 2. Write Markdown
    if csv_rows:
        md_content = "# Graph Database Benchmark Summary Matrix\n\n"
        headers = list(csv_rows[0].keys())
        md_content += "| " + " | ".join(headers) + " |\n"
        md_content += "| " + " | ".join(["---"] * len(headers)) + " |\n"
        for row in csv_rows:
            md_content += "| " + " | ".join(str(row[h]) for h in headers) + " |\n"
        md_content += "\n"

        with open(SUMMARY_MATRIX_MD, "w", encoding="utf-8") as f:
            f.write(md_content)
        print(f"[Results] Summary Matrix Markdown -> {SUMMARY_MATRIX_MD}")


def run_benchmark_for_driver(
    driver: BaseGraphDriver,
    dry_run: bool = False,
    skip_load: bool = False,
    workloads: Optional[str] = "all",
) -> Dict[str, Any]:
    """Execute complete benchmark lifecycle for a single database driver with selective workload execution."""
    safe_name = driver.name.lower().replace("ù", "u").replace(" ", "_").replace("(", "").replace(")", "").replace("-", "_")
    selected_workloads = parse_workload_selection(workloads)
    if skip_load:
        selected_workloads.discard("w1")

    print(f"\n================================================================================")
    print(f" BENCHMARK RUN: {driver.name} ({driver.tier_info}) [Dry Run: {dry_run}]")
    print(f" Active Workloads: {sorted(selected_workloads)}")
    print(f"================================================================================\n")

    # Load existing artifacts if present
    ingest_summary = load_json_results(RESULTS_RAW_DIR / f"{safe_name}_ingest.json") or {}
    reads_summary = load_json_results(RESULTS_RAW_DIR / f"{safe_name}_reads.json") or {}
    concurrency_summary = load_json_results(RESULTS_RAW_DIR / f"{safe_name}_concurrency.json") or []
    full_result = load_json_results(RESULTS_RAW_DIR / f"{safe_name}_full.json") or {
        "platform": driver.name,
        "tier": driver.tier_info,
        "protocol": driver.protocol,
        "dry_run": dry_run,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "ingest": ingest_summary,
        "reads": reads_summary,
        "concurrency": concurrency_summary,
    }

    # 1. Connect
    print(f"[{driver.name}] Establishing connection...")
    driver.connect()
    print(f"[{driver.name}] Connection established successfully. (Protocol: {driver.protocol})")

    # 2. Ingest Benchmark (W1)
    if "w1" in selected_workloads:
        print(f"[{driver.name}] Clearing existing data for W1 Ingest Benchmark...")
        driver.clear_database()
        ingest_summary = benchmark_loader(
            driver=driver,
            batch_size=100 if dry_run else config.benchmark.batch_size,
            create_indexes_after=True,
        )
        save_json_results(ingest_summary, RESULTS_RAW_DIR / f"{safe_name}_ingest.json")
        full_result["ingest"] = ingest_summary
        save_json_results(full_result, RESULTS_RAW_DIR / f"{safe_name}_full.json")

    # 3. Read Workload Suite (W2 - W7, W9)
    read_keys = {"w2", "w3", "w4", "w5", "w6", "w7", "w9"}
    if any(k in selected_workloads for k in read_keys):
        def on_read_workload_complete(key: str, data: Dict[str, Any]):
            reads_summary[key] = data
            full_result["reads"] = reads_summary
            save_json_results(reads_summary, RESULTS_RAW_DIR / f"{safe_name}_reads.json")
            save_json_results(full_result, RESULTS_RAW_DIR / f"{safe_name}_full.json")

        reads_summary = run_read_workload_suite(
            driver=driver,
            dry_run=dry_run,
            selected_workloads=selected_workloads,
            on_workload_complete=on_read_workload_complete,
            existing_results=reads_summary,
        )
        full_result["reads"] = reads_summary
        save_json_results(reads_summary, RESULTS_RAW_DIR / f"{safe_name}_reads.json")
        save_json_results(full_result, RESULTS_RAW_DIR / f"{safe_name}_full.json")

    # 4. Concurrent Mixed Sweeps (W8)
    if "w8" in selected_workloads:
        reseed_fn = None if (dry_run or skip_load or "w1" not in selected_workloads) else build_reseed_callback(driver, batch_size=config.benchmark.batch_size)
        concurrency_summary = run_concurrency_sweeps(
            driver=driver,
            sweeps=[1, 2] if dry_run else config.benchmark.concurrency_sweeps,
            reseed_callback=reseed_fn,
            dry_run=dry_run,
        )
        save_json_results(concurrency_summary, RESULTS_RAW_DIR / f"{safe_name}_concurrency.json")
        full_result["concurrency"] = concurrency_summary
        save_json_results(full_result, RESULTS_RAW_DIR / f"{safe_name}_full.json")

    # 5. Close connection
    driver.close()
    print(f"[{driver.name}] Connection closed cleanly.")

    # Final persist
    full_result["timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    full_result["dry_run"] = dry_run
    save_json_results(full_result, RESULTS_RAW_DIR / f"{safe_name}_full.json")
    return full_result


def main():
    parser = argparse.ArgumentParser(description="Wexa AI Graph Database Benchmark Harness")
    parser.add_argument(
        "--driver",
        type=str,
        default="cognodb",
        help="Database driver to benchmark (e.g. cognodb, all)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Execute rapid dry run (3 iterations, 3s concurrency sweeps) for validation",
    )
    parser.add_argument(
        "--skip-load",
        action="store_true",
        help="Skip data ingestion benchmark W1 if dataset is already loaded",
    )
    parser.add_argument(
        "--workloads",
        type=str,
        default="all",
        help="Comma-separated list or range of workloads to execute (e.g. W1,W2,W3,W4,W5,W6,W7,W8,W9 or W2-W6 or all)",
    )
    args = parser.parse_args()

    # Ensure results directories exist
    RESULTS_RAW_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    requested = args.driver.lower().strip()
    target_drivers: List[str] = []

    if requested == "all":
        target_drivers = ["cognodb", "neo4j", "memgraph", "falkordb", "arangodb", "kuzu"]
    elif "," in requested:
        target_drivers = [d.strip() for d in requested.split(",") if d.strip()]
    else:
        target_drivers = [requested]

    all_results = []
    for driver_key in target_drivers:
        try:
            driver = get_driver_instance(driver_key)
            result = run_benchmark_for_driver(
                driver,
                dry_run=args.dry_run,
                skip_load=args.skip_load,
                workloads=args.workloads,
            )
            all_results.append(result)
        except Exception as e:
            print(f"[Error] Failed running benchmark for driver '{driver_key}': {e}")

    generate_summary_matrix_artifacts(all_results)


if __name__ == "__main__":
    main()

