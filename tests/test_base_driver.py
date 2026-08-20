"""
Unit tests for BaseGraphDriver Interface (src/drivers/base_driver.py).
"""

import pytest
from src.drivers.base_driver import BaseGraphDriver


class MockGraphDriver(BaseGraphDriver):
    """Concrete mock driver for testing BaseGraphDriver interface compliance."""

    def __init__(self):
        super().__init__(name="MockDB", protocol="mock://", tier_info="Mock Tier (1GB RAM)")
        self.cleared = False
        self.indexes_created = False

    def connect(self) -> None:
        self._is_connected = True

    def close(self) -> None:
        self._is_connected = False

    def ping(self) -> float:
        return 1.25

    def clear_database(self) -> None:
        self.cleared = True

    def create_indexes(self) -> None:
        self.indexes_created = True

    def load_nodes(self, nodes_batch) -> int:
        return len(nodes_batch)

    def load_edges(self, edges_batch) -> int:
        return len(edges_batch)

    def point_lookup(self, node_id: int):
        return {"id": node_id, "name": f"dev_{node_id}", "developer_type": "web"}

    def indexed_lookup(self, developer_type: str, min_id: int, max_id: int, limit: int = 50):
        return [{"id": min_id, "name": f"dev_{min_id}", "developer_type": developer_type}]

    def one_hop_traversal(self, start_node_id: int):
        return [{"id": start_node_id + 1, "name": f"dev_{start_node_id + 1}"}]

    def two_hop_traversal(self, start_node_id: int, limit: int = 100):
        return [start_node_id + 2, start_node_id + 3]

    def three_hop_traversal(self, start_node_id: int) -> int:
        return 42

    def aggregation_query(self):
        return [{"developer_type": "web", "total_followers": 150000, "total_developers": 20000}]

    def concurrent_mixed_step(self, read_ratio: float, random_node_id: int, new_edge_tuple) -> bool:
        return True

    def get_footprint(self):
        return {"storage_bytes": 1024 * 1024, "memory_usage": "not observable"}


def test_base_driver_cannot_instantiate_directly():
    """Verify that BaseGraphDriver cannot be instantiated without implementing abstract methods."""
    with pytest.raises(TypeError):
        BaseGraphDriver("AbstractDB", "proto://", "tier")


def test_mock_driver_lifecycle():
    """Verify driver connection, context manager, and state methods."""
    driver = MockGraphDriver()
    assert driver.name == "MockDB"
    assert driver.protocol == "mock://"
    assert driver.tier_info == "Mock Tier (1GB RAM)"
    assert driver.is_connected is False

    driver.connect()
    assert driver.is_connected is True

    driver.close()
    assert driver.is_connected is False

    # Context manager
    with MockGraphDriver() as ctx_driver:
        assert ctx_driver.is_connected is True
        assert ctx_driver.ping() == 1.25
        ctx_driver.clear_database()
        assert ctx_driver.cleared is True
        ctx_driver.create_indexes()
        assert ctx_driver.indexes_created is True

    assert ctx_driver.is_connected is False


def test_mock_driver_workloads():
    """Verify all workload interface contracts."""
    with MockGraphDriver() as driver:
        # W1: Ingest
        assert driver.load_nodes([{"id": 0, "name": "dev_0", "developer_type": "web"}]) == 1
        assert driver.load_edges([{"source_id": 0, "target_id": 1, "relationship_type": "FOLLOWS"}]) == 1

        # W2: Point lookup
        point = driver.point_lookup(10)
        assert point == {"id": 10, "name": "dev_10", "developer_type": "web"}

        # W3: Indexed lookup
        indexed = driver.indexed_lookup("web", 0, 100, limit=10)
        assert len(indexed) == 1
        assert indexed[0]["developer_type"] == "web"

        # W4: 1-hop traversal
        one_hop = driver.one_hop_traversal(10)
        assert len(one_hop) == 1
        assert one_hop[0]["id"] == 11

        # W5: 2-hop traversal
        two_hop = driver.two_hop_traversal(10, limit=100)
        assert two_hop == [12, 13]

        # W6: 3-hop traversal
        assert driver.three_hop_traversal(10) == 42

        # W7: Aggregation
        agg = driver.aggregation_query()
        assert len(agg) == 1
        assert agg[0]["total_followers"] == 150000

        # W8: Concurrent step
        assert driver.concurrent_mixed_step(0.8, 10, (10, 20)) is True

        # W9: Footprint
        footprint = driver.get_footprint()
        assert "storage_bytes" in footprint
        assert footprint["memory_usage"] == "not observable"
