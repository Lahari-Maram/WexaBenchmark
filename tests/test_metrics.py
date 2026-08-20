"""
Unit tests for Statistical Metrics Engine (src/metrics.py).
"""

import math
from src.metrics import (
    compute_percentile,
    calculate_latencies_summary,
    calculate_ingest_summary,
    calculate_concurrency_summary,
)


def test_compute_percentile_edge_cases():
    """Test percentile computation on edge cases."""
    assert compute_percentile([], 50.0) == 0.0
    assert compute_percentile([42.0], 50.0) == 42.0
    assert compute_percentile([42.0], 99.0) == 42.0

    # 2-element array
    data_2 = [10.0, 20.0]
    assert compute_percentile(data_2, 0.0) == 10.0
    assert compute_percentile(data_2, 50.0) == 15.0
    assert compute_percentile(data_2, 100.0) == 20.0


def test_compute_percentile_100_elements():
    """Test percentile computation with 100 uniform elements [1, 2, ..., 100]."""
    data = [float(i) for i in range(1, 101)]
    p50 = compute_percentile(data, 50.0)
    p90 = compute_percentile(data, 90.0)
    p95 = compute_percentile(data, 95.0)
    p99 = compute_percentile(data, 99.0)

    assert math.isclose(p50, 50.5, abs_tol=1e-4)
    assert math.isclose(p90, 90.1, abs_tol=1e-4)
    assert math.isclose(p95, 95.05, abs_tol=1e-4)
    assert math.isclose(p99, 99.01, abs_tol=1e-4)


def test_calculate_latencies_summary():
    """Test latency summary statistics calculation."""
    latencies = [10.0, 20.0, 30.0, 40.0, 50.0]
    summary = calculate_latencies_summary(latencies, cold_latency_ms=120.5, workload_name="test_workload")

    assert summary["workload"] == "test_workload"
    assert summary["count"] == 5
    assert summary["min_ms"] == 10.0
    assert summary["max_ms"] == 50.0
    assert summary["mean_ms"] == 30.0
    assert math.isclose(summary["std_ms"], 15.8114, abs_tol=1e-3)
    assert summary["p50_ms"] == 30.0
    assert summary["cold_latency_ms"] == 120.5
    assert math.isclose(summary["qps"], 1000.0 / 30.0, abs_tol=1e-2)


def test_calculate_latencies_summary_empty():
    """Test latency summary on empty input."""
    summary = calculate_latencies_summary([], workload_name="empty")
    assert summary["count"] == 0
    assert summary["mean_ms"] == 0.0
    assert summary["p50_ms"] == 0.0
    assert summary["qps"] == 0.0


def test_calculate_ingest_summary():
    """Test ingestion throughput summary."""
    summary = calculate_ingest_summary(
        total_nodes=37700,
        total_edges=289003,
        nodes_load_time_s=5.0,
        edges_load_time_s=25.0,
        index_creation_time_s=2.0
    )

    assert summary["total_nodes"] == 37700
    assert summary["total_edges"] == 289003
    assert summary["total_entities"] == 326703
    assert summary["total_wall_clock_s"] == 32.0
    assert math.isclose(summary["nodes_per_sec"], 37700 / 5.0, abs_tol=1e-2)
    assert math.isclose(summary["edges_per_sec"], 289003 / 25.0, abs_tol=1e-2)
    assert math.isclose(summary["entities_per_sec"], 326703 / 32.0, abs_tol=1e-2)


def test_calculate_concurrency_summary():
    """Test concurrent mixed workload summary."""
    read_latencies = [5.0, 6.0, 7.0, 8.0, 9.0]
    write_latencies = [15.0, 16.0, 17.0, 18.0, 19.0]

    summary = calculate_concurrency_summary(
        concurrency_clients=10,
        duration_seconds=30.0,
        successful_ops=1500,
        failed_ops=0,
        read_latencies_ms=read_latencies,
        write_latencies_ms=write_latencies
    )

    assert summary["concurrency_clients"] == 10
    assert summary["duration_seconds"] == 30.0
    assert summary["successful_operations"] == 1500
    assert summary["failed_operations"] == 0
    assert summary["error_rate_pct"] == 0.0
    assert summary["throughput_qps"] == 50.0  # 1500 / 30.0
    assert summary["read_p50_ms"] == 7.0
    assert summary["write_p50_ms"] == 17.0
