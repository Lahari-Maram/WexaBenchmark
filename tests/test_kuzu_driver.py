"""
Unit tests for KuzuDriver (src/drivers/kuzu_driver.py).
Validates complete embedded driver lifecycle, schemas, batch loading, traversals, and aggregations.
"""

from pathlib import Path
import pytest

from src.config import KuzuConfig
from src.drivers.kuzu_driver import KuzuDriver


def test_kuzu_driver_metadata(tmp_path):
    """Verify KuzuDriver metadata and properties."""
    cfg = KuzuConfig(database_path=tmp_path / "kuzu_test")
    driver = KuzuDriver(cfg=cfg)
    assert driver.name == "Kùzu (Local Control)"
    assert driver.protocol == "embedded://"
    assert "256 MB" in driver.tier_info
    assert driver.is_connected is False


def test_kuzu_lifecycle_and_clear(tmp_path):
    """Verify connect, ping, clear_database, and close lifecycle."""
    cfg = KuzuConfig(database_path=tmp_path / "kuzu_test")
    driver = KuzuDriver(cfg=cfg)

    driver.connect()
    assert driver.is_connected is True

    # Ping latency
    rtt = driver.ping()
    assert isinstance(rtt, float)
    assert rtt >= 0.0

    # Clear and initialize tables
    driver.clear_database()

    driver.close()
    assert driver.is_connected is False


def test_kuzu_workloads_end_to_end(tmp_path):
    """Verify full end-to-end workload execution against local Kùzu embedded database."""
    cfg = KuzuConfig(database_path=tmp_path / "kuzu_test_workloads")
    driver = KuzuDriver(cfg=cfg)

    driver.connect()
    driver.clear_database()

    # W1: Load nodes & edges
    nodes_batch = [
        {"id": 0, "name": "dev_0", "developer_type": "web"},
        {"id": 1, "name": "dev_1", "developer_type": "ml"},
        {"id": 2, "name": "dev_2", "developer_type": "web"},
    ]
    edges_batch = [
        {"source_id": 0, "target_id": 1, "relationship_type": "FOLLOWS"},
        {"source_id": 1, "target_id": 2, "relationship_type": "FOLLOWS"},
    ]

    assert driver.load_nodes(nodes_batch) == 3
    assert driver.load_edges(edges_batch) == 2

    # W2: Point lookup
    p = driver.point_lookup(1)
    assert p is not None
    assert p["id"] == 1
    assert p["name"] == "dev_1"
    assert p["developer_type"] == "ml"

    # Non-existent point lookup
    assert driver.point_lookup(999) is None

    # W3: Indexed lookup
    indexed = driver.indexed_lookup("web", 0, 10, limit=10)
    assert len(indexed) == 2

    # W4: 1-hop traversal (dev_0 follows dev_1)
    one_hop = driver.one_hop_traversal(0)
    assert len(one_hop) == 1
    assert one_hop[0]["id"] == 1

    # W5: 2-hop traversal (dev_0 -> dev_1 -> dev_2)
    two_hop = driver.two_hop_traversal(0, limit=10)
    assert two_hop == [2]

    # W6: 3-hop count
    three_hop_count = driver.three_hop_traversal(0)
    assert three_hop_count == 0

    # W7: Aggregation
    agg = driver.aggregation_query()
    assert len(agg) >= 1

    # W8: Concurrent step
    assert driver.concurrent_mixed_step(1.0, 0, (0, 2)) is True
    assert driver.concurrent_mixed_step(0.0, 0, (0, 2)) is True

    # W9: Footprint
    footprint = driver.get_footprint()
    assert footprint["platform"] == "Kùzu (Local Control)"
    assert "256 MB" in footprint["allocated_ram"]

    driver.close()
