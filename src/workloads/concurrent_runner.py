"""
Workload W8: Concurrent Mixed Read/Write Benchmark Runner.
Executes 80% Read (2-hop traversal) / 20% Write (edge creation) across concurrency sweeps (1, 10, 40 clients)
for 30 seconds per sweep. Supports state reseed lifecycle between sweeps.
"""

import concurrent.futures
import random
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.config import config
from src.drivers.base_driver import BaseGraphDriver
from src.metrics import calculate_concurrency_summary


def worker_task(
    driver: BaseGraphDriver,
    duration_seconds: float,
    read_ratio: float,
    worker_seed: int,
    total_nodes: int,
    results_collector: Dict[str, Any],
    lock: threading.Lock
) -> None:
    """
    Worker thread task executing continuous mixed operations for the specified duration.
    """
    rng = random.Random(worker_seed)
    end_time = time.time() + duration_seconds

    local_successful = 0
    local_failed = 0
    local_read_latencies: List[float] = []
    local_write_latencies: List[float] = []

    while time.time() < end_time:
        is_read = rng.random() < read_ratio
        random_node_id = rng.randint(0, total_nodes - 1)
        # Random edge between two nodes
        new_edge_src = rng.randint(0, total_nodes - 1)
        new_edge_tgt = (new_edge_src + rng.randint(1, 100)) % total_nodes
        new_edge = (new_edge_src, new_edge_tgt)

        start_ns = time.perf_counter_ns()
        success = driver.concurrent_mixed_step(
            read_ratio=1.0 if is_read else 0.0,
            random_node_id=random_node_id,
            new_edge_tuple=new_edge,
        )
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0

        if success:
            local_successful += 1
            if is_read:
                local_read_latencies.append(elapsed_ms)
            else:
                local_write_latencies.append(elapsed_ms)
        else:
            local_failed += 1

    with lock:
        results_collector["successful"] += local_successful
        results_collector["failed"] += local_failed
        results_collector["read_latencies"].extend(local_read_latencies)
        results_collector["write_latencies"].extend(local_write_latencies)


def run_concurrent_mixed_workload(
    driver: BaseGraphDriver,
    concurrency_clients: int,
    duration_seconds: Optional[float] = None,
    read_ratio: float = 0.8,
    random_seed: Optional[int] = None,
    total_nodes: int = 37700,
    dry_run: bool = False
) -> Dict[str, Any]:
    """
    Execute a single concurrent mixed read/write benchmark run for a specific client concurrency.
    """
    duration = 3.0 if dry_run else (duration_seconds or config.benchmark.concurrent_duration_seconds)
    seed = random_seed or config.benchmark.random_seed

    print(
        f"[{driver.name}] Starting Concurrency Test: {concurrency_clients} clients, "
        f"{duration:.1f}s duration (80% Read / 20% Write)..."
    )

    results_collector: Dict[str, Any] = {
        "successful": 0,
        "failed": 0,
        "read_latencies": [],
        "write_latencies": [],
    }
    lock = threading.Lock()

    start_bench_ns = time.perf_counter_ns()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency_clients) as executor:
        futures = [
            executor.submit(
                worker_task,
                driver,
                duration,
                read_ratio,
                seed + i * 1000,
                total_nodes,
                results_collector,
                lock,
            )
            for i in range(concurrency_clients)
        ]
        concurrent.futures.wait(futures)

    actual_duration_s = (time.perf_counter_ns() - start_bench_ns) / 1_000_000_000.0

    summary = calculate_concurrency_summary(
        concurrency_clients=concurrency_clients,
        duration_seconds=actual_duration_s,
        successful_ops=results_collector["successful"],
        failed_ops=results_collector["failed"],
        read_latencies_ms=results_collector["read_latencies"],
        write_latencies_ms=results_collector["write_latencies"],
    )
    summary["platform"] = driver.name
    summary["tier"] = driver.tier_info

    print(
        f"[{driver.name}] {concurrency_clients} Clients Result: "
        f"{summary['successful_operations']:,} ops ({summary['throughput_qps']:.1f} QPS), "
        f"Read p50: {summary['read_p50_ms']}ms, Write p50: {summary['write_p50_ms']}ms, "
        f"Errors: {summary['failed_operations']}"
    )
    return summary


def run_concurrency_sweeps(
    driver: BaseGraphDriver,
    sweeps: Optional[List[int]] = None,
    duration_seconds: Optional[float] = None,
    read_ratio: float = 0.8,
    reseed_callback: Optional[Callable[[], None]] = None,
    dry_run: bool = False
) -> List[Dict[str, Any]]:
    """
    Execute full concurrency sweep suite (e.g. 1, 10, 40 clients).
    Calls `reseed_callback` before each sweep to restore baseline state.
    """
    sweep_list = [1, 2] if dry_run else (sweeps or config.benchmark.concurrency_sweeps)
    sweep_results = []

    print(f"\n[{driver.name}] === STARTING CONCURRENCY SWEEPS: {sweep_list} ===")

    for client_count in sweep_list:
        # Reseed state before sweep to guarantee baseline parity
        if reseed_callback is not None:
            print(f"[{driver.name}] Invoking Reseed Callback before {client_count}-client sweep...")
            reseed_callback()

        sweep_summary = run_concurrent_mixed_workload(
            driver=driver,
            concurrency_clients=client_count,
            duration_seconds=duration_seconds,
            read_ratio=read_ratio,
            dry_run=dry_run,
        )
        sweep_results.append(sweep_summary)

    print(f"[{driver.name}] === CONCURRENCY SWEEPS COMPLETE ===\n")
    return sweep_results
