"""
Workloads W2 - W7: Read Benchmark Suite Runner.
Executes Point Lookup (W2), Indexed Lookup (W3), 1-Hop (W4), 2-Hop (W5), 3-Hop (W6), and Aggregation (W7).
Measures Cold-Start, executes 20 unmeasured warm-ups, and records 100 measured iterations with high-resolution timers.
"""

import random
import time
from typing import Any, Dict, List, Optional

from src.config import config
from src.drivers.base_driver import BaseGraphDriver
from src.metrics import calculate_latencies_summary, compute_percentile


def run_single_workload_benchmark(
    workload_name: str,
    query_fn: Any,
    query_args_list: List[tuple],
    warmup_iterations: int = 20,
    measured_iterations: int = 100,
) -> Dict[str, Any]:
    """
    Execute a single read workload with cold-start measurement, unmeasured warm-up,
    and 100 measured iterations using high-resolution timers.
    Isolates failures per-workload so errors/timeouts are recorded without crashing the suite.
    """
    if not query_args_list:
        raise ValueError(f"No query arguments provided for workload {workload_name}")

    total_args = len(query_args_list)

    try:
        # 1. Measure Cold-Start Latency (First run on uncached state)
        cold_args = query_args_list[0]
        start_cold_ns = time.perf_counter_ns()
        query_fn(*cold_args)
        cold_latency_ms = (time.perf_counter_ns() - start_cold_ns) / 1_000_000.0

        # 2. Execute Warm-up Iterations (Unmeasured)
        for i in range(warmup_iterations):
            args = query_args_list[(i + 1) % total_args]
            query_fn(*args)

        # 3. Execute Measured Iterations
        latencies_ms: List[float] = []
        for i in range(measured_iterations):
            args = query_args_list[(i + 1 + warmup_iterations) % total_args]
            start_ns = time.perf_counter_ns()
            query_fn(*args)
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            latencies_ms.append(elapsed_ms)

        # 4. Compute Summary Statistics
        summary = calculate_latencies_summary(
            latencies_ms=latencies_ms,
            cold_latency_ms=cold_latency_ms,
            workload_name=workload_name,
        )
        summary["status"] = "SUCCESS"
        return summary
    except Exception as e:
        print(f"[Warning] Workload '{workload_name}' encountered an error: {type(e).__name__}: {e}")
        return {
            "workload": workload_name,
            "status": "FAILED",
            "error": str(e),
            "error_type": type(e).__name__,
            "count": 0,
            "min_ms": "N/A",
            "max_ms": "N/A",
            "mean_ms": "N/A",
            "std_ms": "N/A",
            "p50_ms": "N/A",
            "p90_ms": "N/A",
            "p95_ms": "N/A",
            "p99_ms": "N/A",
            "cold_latency_ms": None,
            "qps": "N/A",
        }


def measure_baseline_rtt(driver: BaseGraphDriver, probe_count: int = 50) -> Dict[str, Any]:
    """
    Measure baseline client-to-cloud round-trip time (RTT) using lightweight probe queries.
    Reported separately as contextual environment telemetry.
    """
    rtt_samples: List[float] = []
    for _ in range(probe_count):
        try:
            rtt_samples.append(driver.ping())
        except Exception:
            pass

    if not rtt_samples:
        return {"probe_count": 0, "p50_rtt_ms": 0.0, "p95_rtt_ms": 0.0, "mean_rtt_ms": 0.0}

    return {
        "probe_count": len(rtt_samples),
        "p50_rtt_ms": round(compute_percentile(rtt_samples, 50.0), 4),
        "p95_rtt_ms": round(compute_percentile(rtt_samples, 95.0), 4),
        "mean_rtt_ms": round(sum(rtt_samples) / len(rtt_samples), 4),
        "min_rtt_ms": round(min(rtt_samples), 4),
        "max_rtt_ms": round(max(rtt_samples), 4),
    }


def run_read_workload_suite(
    driver: BaseGraphDriver,
    warmup_iterations: Optional[int] = None,
    measured_iterations: Optional[int] = None,
    random_seed: Optional[int] = None,
    total_dataset_nodes: int = 37700,
    dry_run: bool = False,
    selected_workloads: Optional[set] = None,
    on_workload_complete: Optional[Any] = None,
    existing_results: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Execute complete read benchmark suite (W2 - W7) alongside baseline RTT and footprint telemetry.
    Supports workload filtering, incremental progress callbacks, and per-workload failure isolation.
    """
    warmup = 1 if dry_run else (warmup_iterations or config.benchmark.warmup_iterations)
    measured = 3 if dry_run else (measured_iterations or config.benchmark.read_iterations)
    seed = random_seed or config.benchmark.random_seed

    rng = random.Random(seed)
    sample_pool_size = max(measured + warmup + 10, 200)

    # Normalize workload filter (defaults to all read workloads + telemetry)
    all_read_workloads = {"w2", "w3", "w4", "w5", "w6", "w7", "w9"}
    active_workloads = set(selected_workloads) if selected_workloads is not None else all_read_workloads

    # Deterministic sample pools for query arguments
    sampled_node_ids = [rng.randint(0, total_dataset_nodes - 1) for _ in range(sample_pool_size)]
    sampled_types = [rng.choice(["web", "ml"]) for _ in range(sample_pool_size)]
    sampled_min_ids = [rng.randint(0, total_dataset_nodes - 500) for _ in range(sample_pool_size)]

    print(f"[{driver.name}] Running Read Suite (Warmup: {warmup}, Measured: {measured}, Seed: {seed}, Selected: {sorted(active_workloads)})...")

    results: Dict[str, Any] = existing_results.copy() if existing_results else {}
    results.update({
        "platform": driver.name,
        "tier": driver.tier_info,
        "protocol": driver.protocol,
        "warmup_iterations": warmup,
        "measured_iterations": measured,
        "random_seed": seed,
    })

    def _ensure_driver_alive():
        """Attempt to re-verify or reconnect driver if a previous query dropped connection."""
        try:
            driver.ping()
        except Exception:
            try:
                driver.close()
                driver.connect()
            except Exception:
                pass

    # W2: Point Lookup
    if "w2" in active_workloads:
        print(f"[{driver.name}] Benchmarking W2: Point Lookup...")
        _ensure_driver_alive()
        w2_args = [(nid,) for nid in sampled_node_ids]
        w2_res = run_single_workload_benchmark(
            "W2_Point_Lookup", driver.point_lookup, w2_args, warmup, measured
        )
        results["w2_point_lookup"] = w2_res
        if on_workload_complete:
            on_workload_complete("w2_point_lookup", w2_res)

    # W3: Indexed / Filtered Lookup
    if "w3" in active_workloads:
        print(f"[{driver.name}] Benchmarking W3: Indexed / Filtered Lookup...")
        _ensure_driver_alive()
        w3_args = [(t, min_id, min_id + 500, 50) for t, min_id in zip(sampled_types, sampled_min_ids)]
        w3_res = run_single_workload_benchmark(
            "W3_Indexed_Lookup", driver.indexed_lookup, w3_args, warmup, measured
        )
        results["w3_indexed_lookup"] = w3_res
        if on_workload_complete:
            on_workload_complete("w3_indexed_lookup", w3_res)

    # W4: 1-Hop Traversal
    if "w4" in active_workloads:
        print(f"[{driver.name}] Benchmarking W4: 1-Hop Traversal...")
        _ensure_driver_alive()
        w4_args = [(nid,) for nid in sampled_node_ids]
        w4_res = run_single_workload_benchmark(
            "W4_1Hop_Traversal", driver.one_hop_traversal, w4_args, warmup, measured
        )
        results["w4_1hop_traversal"] = w4_res
        if on_workload_complete:
            on_workload_complete("w4_1hop_traversal", w4_res)

    # W5: 2-Hop Traversal
    if "w5" in active_workloads:
        print(f"[{driver.name}] Benchmarking W5: 2-Hop Traversal...")
        _ensure_driver_alive()
        w5_args = [(nid, 100) for nid in sampled_node_ids]
        w5_res = run_single_workload_benchmark(
            "W5_2Hop_Traversal", driver.two_hop_traversal, w5_args, warmup, measured
        )
        results["w5_2hop_traversal"] = w5_res
        if on_workload_complete:
            on_workload_complete("w5_2hop_traversal", w5_res)

    # W6: 3-Hop Traversal
    if "w6" in active_workloads:
        print(f"[{driver.name}] Benchmarking W6: 3-Hop Traversal...")
        _ensure_driver_alive()
        w6_args = [(nid,) for nid in sampled_node_ids]
        w6_res = run_single_workload_benchmark(
            "W6_3Hop_Traversal", driver.three_hop_traversal, w6_args, warmup, measured
        )
        results["w6_3hop_traversal"] = w6_res
        if on_workload_complete:
            on_workload_complete("w6_3hop_traversal", w6_res)

    # W7: Aggregation
    if "w7" in active_workloads:
        print(f"[{driver.name}] Benchmarking W7: Aggregation...")
        _ensure_driver_alive()
        w7_args = [() for _ in range(sample_pool_size)]
        w7_res = run_single_workload_benchmark(
            "W7_Aggregation", driver.aggregation_query, w7_args, warmup, measured
        )
        results["w7_aggregation"] = w7_res
        if on_workload_complete:
            on_workload_complete("w7_aggregation", w7_res)

    # W9: Footprint & Contextual Baseline RTT
    if "w9" in active_workloads:
        print(f"[{driver.name}] Measuring Contextual Baseline Network RTT & Footprint...")
        _ensure_driver_alive()
        try:
            telemetry_res = measure_baseline_rtt(driver, probe_count=20 if dry_run else 50)
        except Exception as e:
            telemetry_res = {"probe_count": 0, "status": "FAILED", "error": str(e), "p50_rtt_ms": "N/A", "p95_rtt_ms": "N/A"}
        results["network_telemetry"] = telemetry_res
        if on_workload_complete:
            on_workload_complete("network_telemetry", telemetry_res)

        try:
            footprint_res = driver.get_footprint()
        except Exception as e:
            footprint_res = {"status": "FAILED", "error": str(e)}
        results["resource_footprint"] = footprint_res
        if on_workload_complete:
            on_workload_complete("resource_footprint", footprint_res)

    print(f"[{driver.name}] Read Suite Complete.")
    return results
