"""
Unit tests for Workload Suite (src/workloads/).
Validates loader, read queries, concurrency sweeps, and state reseed logic using MockGraphDriver.
"""

from unittest.mock import MagicMock
import pytest

from tests.test_base_driver import MockGraphDriver
from src.workloads.loader import benchmark_loader, load_csv_in_chunks
from src.workloads.read_queries import (
    run_single_workload_benchmark,
    measure_baseline_rtt,
    run_read_workload_suite,
)
from src.workloads.concurrent_runner import (
    run_concurrent_mixed_workload,
    run_concurrency_sweeps,
)


def test_load_csv_in_chunks(tmp_path):
    """Verify CSV chunking logic for nodes and edges."""
    nodes_csv = tmp_path / "test_nodes.csv"
    nodes_csv.write_text(
        "id,name,developer_type\n0,dev_0,web\n1,dev_1,ml\n2,dev_2,web\n",
        encoding="utf-8"
    )

    chunks = load_csv_in_chunks(nodes_csv, chunk_size=2, is_nodes=True)
    assert len(chunks) == 2
    assert len(chunks[0]) == 2
    assert len(chunks[1]) == 1
    assert chunks[0][0] == {"id": 0, "name": "dev_0", "developer_type": "web"}


def test_benchmark_loader(tmp_path):
    """Verify Workload W1 loader runner with MockGraphDriver."""
    nodes_csv = tmp_path / "nodes.csv"
    nodes_csv.write_text("id,name,developer_type\n0,dev_0,web\n1,dev_1,ml\n", encoding="utf-8")
    edges_csv = tmp_path / "edges.csv"
    edges_csv.write_text("source_id,target_id,relationship_type\n0,1,FOLLOWS\n", encoding="utf-8")

    driver = MockGraphDriver()
    driver.connect()

    summary = benchmark_loader(
        driver=driver,
        batch_size=10,
        nodes_csv=nodes_csv,
        edges_csv=edges_csv,
        create_indexes_after=True,
    )

    assert summary["platform"] == "MockDB"
    assert summary["total_nodes"] == 2
    assert summary["total_edges"] == 1
    assert summary["total_entities"] == 3
    assert summary["nodes_per_sec"] > 0
    assert summary["edges_per_sec"] > 0
    assert driver.indexes_created is True


def test_run_single_workload_benchmark():
    """Verify cold-start, warmup, and measured iteration tracking."""
    mock_fn = MagicMock(return_value={"id": 10})
    args_list = [(1,), (2,), (3,)]

    summary = run_single_workload_benchmark(
        workload_name="test_workload",
        query_fn=mock_fn,
        query_args_list=args_list,
        warmup_iterations=5,
        measured_iterations=10,
    )

    assert summary["workload"] == "test_workload"
    assert summary["count"] == 10
    assert summary["cold_latency_ms"] is not None
    assert summary["cold_latency_ms"] >= 0.0
    assert summary["p50_ms"] >= 0.0
    # Total calls = 1 (cold) + 5 (warmup) + 10 (measured) = 16 calls
    assert mock_fn.call_count == 16


def test_measure_baseline_rtt():
    """Verify baseline network RTT probe measurement."""
    driver = MockGraphDriver()
    driver.connect()

    rtt_summary = measure_baseline_rtt(driver, probe_count=10)
    assert rtt_summary["probe_count"] == 10
    assert rtt_summary["p50_rtt_ms"] == 1.25
    assert rtt_summary["p95_rtt_ms"] == 1.25


def test_run_read_workload_suite_dry_run():
    """Verify complete read suite execution in dry-run mode."""
    driver = MockGraphDriver()
    driver.connect()

    results = run_read_workload_suite(driver, dry_run=True)

    assert results["platform"] == "MockDB"
    assert "w2_point_lookup" in results
    assert "w3_indexed_lookup" in results
    assert "w4_1hop_traversal" in results
    assert "w5_2hop_traversal" in results
    assert "w6_3hop_traversal" in results
    assert "w7_aggregation" in results
    assert "network_telemetry" in results
    assert "resource_footprint" in results

    assert results["w2_point_lookup"]["count"] == 3
    assert results["w5_2hop_traversal"]["count"] == 3


def test_concurrent_runner_and_sweeps_with_reseed():
    """Verify concurrent runner multi-threading and reseed callback lifecycle."""
    driver = MockGraphDriver()
    driver.connect()

    # 1. Single concurrency test (dry run)
    summary = run_concurrent_mixed_workload(
        driver=driver,
        concurrency_clients=2,
        duration_seconds=0.5,
        read_ratio=0.8,
        dry_run=True,
    )
    assert summary["concurrency_clients"] == 2
    assert summary["successful_operations"] > 0
    assert summary["error_rate_pct"] == 0.0

    # 2. Concurrency sweeps with reseed tracking
    reseed_tracker = {"reseed_count": 0}

    def mock_reseed():
        reseed_tracker["reseed_count"] += 1

    sweeps = [1, 2]
    sweep_results = run_concurrency_sweeps(
        driver=driver,
        sweeps=sweeps,
        duration_seconds=0.3,
        reseed_callback=mock_reseed,
        dry_run=True,
    )

    assert len(sweep_results) == 2
    assert reseed_tracker["reseed_count"] == 2


def test_run_single_workload_benchmark_failure_isolation():
    """Verify single workload runner gracefully handles exceptions without raising."""
    def broken_query(*args):
        raise RuntimeError("Connection dropped by database server")

    args_list = [(1,), (2,)]
    summary = run_single_workload_benchmark(
        workload_name="W7_Aggregation",
        query_fn=broken_query,
        query_args_list=args_list,
        warmup_iterations=2,
        measured_iterations=5,
    )

    assert summary["workload"] == "W7_Aggregation"
    assert summary["status"] == "FAILED"
    assert "Connection dropped" in summary["error"]
    assert summary["error_type"] == "RuntimeError"
    assert summary["count"] == 0
    assert summary["p50_ms"] == "N/A"
    assert summary["p95_ms"] == "N/A"
    assert summary["qps"] == "N/A"


def test_run_read_workload_suite_with_failure_isolation():
    """Verify read suite continues executing remaining workloads when one workload fails."""
    driver = MockGraphDriver()
    driver.connect()

    # Intentionally make W7 raise an error
    driver.aggregation_query = MagicMock(side_effect=RuntimeError("Out of memory on aggregation"))

    completed_callbacks = []
    def on_complete(key, data):
        completed_callbacks.append((key, data.get("status")))

    results = run_read_workload_suite(
        driver,
        dry_run=True,
        on_workload_complete=on_complete,
    )

    assert results["platform"] == "MockDB"
    assert results["w2_point_lookup"]["status"] == "SUCCESS"
    assert results["w3_indexed_lookup"]["status"] == "SUCCESS"
    assert results["w4_1hop_traversal"]["status"] == "SUCCESS"
    assert results["w5_2hop_traversal"]["status"] == "SUCCESS"
    assert results["w6_3hop_traversal"]["status"] == "SUCCESS"
    assert results["w7_aggregation"]["status"] == "FAILED"
    assert "Out of memory" in results["w7_aggregation"]["error"]
    assert "network_telemetry" in results
    assert "resource_footprint" in results

    # Verify callback was called for all workloads
    callback_keys = [k for k, _ in completed_callbacks]
    assert "w2_point_lookup" in callback_keys
    assert "w7_aggregation" in callback_keys
    assert "network_telemetry" in callback_keys


def test_run_read_workload_suite_selected_workloads():
    """Verify selective workload filtering executes only requested workloads."""
    driver = MockGraphDriver()
    driver.connect()

    driver.point_lookup = MagicMock(return_value={"id": 1, "name": "dev_1", "developer_type": "web"})
    driver.one_hop_traversal = MagicMock(return_value=[{"id": 2, "name": "dev_2"}])
    driver.aggregation_query = MagicMock()

    results = run_read_workload_suite(
        driver,
        dry_run=True,
        selected_workloads={"w2", "w4"},
    )

    assert "w2_point_lookup" in results
    assert "w4_1hop_traversal" in results
    assert "w3_indexed_lookup" not in results
    assert "w5_2hop_traversal" not in results
    assert "w6_3hop_traversal" not in results
    assert "w7_aggregation" not in results
    assert driver.point_lookup.called
    assert driver.one_hop_traversal.called
    assert not driver.aggregation_query.called
