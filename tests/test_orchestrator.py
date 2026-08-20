"""
Unit tests for Benchmark Orchestrator (run_all_benchmarks.py).
Validates end-to-end dry run, artifact saving, driver registry instantiation, and summary matrix generation.
"""

from pathlib import Path
import pytest

from tests.test_base_driver import MockGraphDriver
from run_all_benchmarks import (
    save_json_results,
    load_json_results,
    parse_workload_selection,
    generate_summary_matrix_artifacts,
    run_benchmark_for_driver,
    get_driver_instance,
    DRIVER_REGISTRY,
)


def test_driver_registry_discovery():
    """Verify all 6 database driver targets are registered in orchestrator."""
    expected_drivers = ["cognodb", "neo4j", "memgraph", "falkordb", "arangodb", "kuzu"]
    for driver_name in expected_drivers:
        assert driver_name in DRIVER_REGISTRY

    # Check that unknown driver raises ValueError
    with pytest.raises(ValueError, match="not recognized"):
        get_driver_instance("non_existent_db")


def test_parse_workload_selection():
    """Verify workload selection parsing across comma lists, ranges, and aliases."""
    assert parse_workload_selection("all") == {f"w{i}" for i in range(1, 10)}
    assert parse_workload_selection(None) == {f"w{i}" for i in range(1, 10)}
    assert parse_workload_selection("*") == {f"w{i}" for i in range(1, 10)}
    assert parse_workload_selection("W2,W3,W4") == {"w2", "w3", "w4"}
    assert parse_workload_selection("w2-w6") == {"w2", "w3", "w4", "w5", "w6"}
    assert parse_workload_selection("w1,w7-w9") == {"w1", "w7", "w8", "w9"}
    assert parse_workload_selection("w8") == {"w8"}


def test_save_and_load_json_results(tmp_path):
    """Verify JSON results saving and loading."""
    test_json = tmp_path / "test_result.json"
    save_json_results({"status": "SUCCESS", "qps": 125.5}, test_json)
    assert test_json.exists()
    assert '"status": "SUCCESS"' in test_json.read_text(encoding="utf-8")

    loaded = load_json_results(test_json)
    assert loaded == {"status": "SUCCESS", "qps": 125.5}


def test_run_benchmark_for_driver_mock(tmp_path, monkeypatch):
    """Verify complete benchmark lifecycle in dry-run mode using MockGraphDriver."""
    # Create temp nodes and edges CSV
    nodes_csv = tmp_path / "nodes.csv"
    nodes_csv.write_text("id,name,developer_type\n0,dev_0,web\n1,dev_1,ml\n", encoding="utf-8")
    edges_csv = tmp_path / "edges.csv"
    edges_csv.write_text("source_id,target_id,relationship_type\n0,1,FOLLOWS\n", encoding="utf-8")

    # Patch paths
    monkeypatch.setattr("run_all_benchmarks.NODES_CSV_PATH", nodes_csv)
    monkeypatch.setattr("run_all_benchmarks.EDGES_CSV_PATH", edges_csv)
    monkeypatch.setattr("run_all_benchmarks.RESULTS_RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr("run_all_benchmarks.SUMMARY_MATRIX_CSV", tmp_path / "summary.csv")
    monkeypatch.setattr("run_all_benchmarks.SUMMARY_MATRIX_MD", tmp_path / "summary.md")

    driver = MockGraphDriver()
    full_result = run_benchmark_for_driver(driver, dry_run=True)

    assert full_result["platform"] == "MockDB"
    assert full_result["dry_run"] is True
    assert "ingest" in full_result
    assert "reads" in full_result
    assert "concurrency" in full_result
    assert len(full_result["concurrency"]) == 2

    # Generate summary matrix artifacts
    generate_summary_matrix_artifacts([full_result])
    assert (tmp_path / "summary.csv").exists()
    assert (tmp_path / "summary.md").exists()
    assert "MockDB" in (tmp_path / "summary.md").read_text(encoding="utf-8")


def test_run_benchmark_selective_workloads(tmp_path, monkeypatch):
    """Verify selective workload execution with skip_load."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr("run_all_benchmarks.RESULTS_RAW_DIR", raw_dir)
    monkeypatch.setattr("run_all_benchmarks.SUMMARY_MATRIX_CSV", tmp_path / "summary.csv")
    monkeypatch.setattr("run_all_benchmarks.SUMMARY_MATRIX_MD", tmp_path / "summary.md")

    driver = MockGraphDriver()
    driver.clear_database = lambda: pytest.fail("clear_database should not be called with skip_load")

    full_result = run_benchmark_for_driver(
        driver,
        dry_run=True,
        skip_load=True,
        workloads="W2,W3",
    )

    assert full_result["platform"] == "MockDB"
    assert "w2_point_lookup" in full_result["reads"]
    assert "w3_indexed_lookup" in full_result["reads"]
    assert "w4_1hop_traversal" not in full_result["reads"]
    # Check persisted files exist
    assert (raw_dir / "mockdb_reads.json").exists()
    assert (raw_dir / "mockdb_full.json").exists()


def test_summary_matrix_with_failed_workload_and_merge(tmp_path, monkeypatch):
    """Verify summary matrix formatting with FAILED status and merging existing raw results."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    summary_csv = tmp_path / "summary.csv"
    summary_md = tmp_path / "summary.md"

    monkeypatch.setattr("run_all_benchmarks.RESULTS_RAW_DIR", raw_dir)
    monkeypatch.setattr("run_all_benchmarks.SUMMARY_MATRIX_CSV", summary_csv)
    monkeypatch.setattr("run_all_benchmarks.SUMMARY_MATRIX_MD", summary_md)

    # Save an existing platform result in raw_dir
    plat_a_data = {
        "platform": "Platform Alpha",
        "tier": "Tier 1",
        "ingest": {"total_wall_clock_s": 10.5, "nodes_per_sec": 1000, "edges_per_sec": 2000},
        "reads": {
            "w2_point_lookup": {"status": "SUCCESS", "p50_ms": 1.2, "p95_ms": 2.5},
            "w7_aggregation": {"status": "FAILED", "error": "Connection reset", "p50_ms": "N/A", "p95_ms": "N/A"},
        },
        "concurrency": [{"concurrency_clients": 1, "throughput_qps": 50.0}],
    }
    save_json_results(plat_a_data, raw_dir / "platform_alpha_full.json")

    # Second platform passed in-memory
    plat_b_data = {
        "platform": "Platform Beta",
        "tier": "Tier 2",
        "ingest": {"total_wall_clock_s": 15.0, "nodes_per_sec": 800, "edges_per_sec": 1500},
        "reads": {
            "w2_point_lookup": {"status": "SUCCESS", "p50_ms": 5.0, "p95_ms": 10.0},
            "w7_aggregation": {"status": "SUCCESS", "p50_ms": 45.0, "p95_ms": 90.0},
        },
        "concurrency": [],
    }

    generate_summary_matrix_artifacts([plat_b_data])

    assert summary_csv.exists()
    assert summary_md.exists()

    md_text = summary_md.read_text(encoding="utf-8")
    assert "Platform Alpha" in md_text
    assert "Platform Beta" in md_text
    assert "FAILED" in md_text
    assert "45.0" in md_text
