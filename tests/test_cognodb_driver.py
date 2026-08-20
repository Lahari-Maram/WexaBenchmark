"""
Unit tests for CognoDBDriver (src/drivers/cognodb_driver.py) using mocks.
Validates complete driver logic and openCypher queries locally without cloud access.
"""

from unittest.mock import MagicMock, patch
import pytest

from src.config import CognoDBConfig
from src.drivers.cognodb_driver import CognoDBDriver


def test_cognodb_driver_metadata():
    """Verify CognoDBDriver metadata and default properties."""
    cfg = CognoDBConfig(uri="bolt+s://test.databases.cognodb.cloud", password="dummy_password")
    driver = CognoDBDriver(cfg=cfg)
    assert driver.name == "CognoDB Cloud"
    assert driver.protocol == "bolt+s://"
    assert "Free C0" in driver.tier_info
    assert driver.is_connected is False


def test_cognodb_connect_missing_credentials():
    """Verify connect() raises ValueError when credentials are not configured."""
    cfg = CognoDBConfig(uri=None, password=None)
    driver = CognoDBDriver(cfg=cfg)
    with pytest.raises(ValueError, match="CognoDB Cloud credentials not configured"):
        driver.connect()


@patch("neo4j.GraphDatabase.driver")
def test_cognodb_connect_and_close(mock_driver_cls):
    """Verify connect() and close() lifecycle with mocked neo4j driver."""
    mock_driver_instance = MagicMock()
    mock_driver_cls.return_value = mock_driver_instance

    cfg = CognoDBConfig(uri="bolt+s://mock.cognodb.cloud", user="cognodb", password="mock_password")
    driver = CognoDBDriver(cfg=cfg)

    driver.connect()
    assert driver.is_connected is True
    mock_driver_cls.assert_called_once()
    mock_driver_instance.verify_connectivity.assert_called_once()

    driver.close()
    assert driver.is_connected is False
    mock_driver_instance.close.assert_called_once()


@patch("neo4j.GraphDatabase.driver")
def test_cognodb_ping(mock_driver_cls):
    """Verify ping probe query execution."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = CognoDBConfig(uri="bolt+s://mock.cognodb.cloud", password="pass")
    driver = CognoDBDriver(cfg=cfg)
    driver.connect()

    rtt = driver.ping()
    assert isinstance(rtt, float)
    assert rtt >= 0.0
    mock_session.run.assert_called_with("RETURN 1 AS ping")


@patch("neo4j.GraphDatabase.driver")
def test_cognodb_clear_and_indexes(mock_driver_cls):
    """Verify clear_database() and create_indexes() query execution."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = CognoDBConfig(uri="bolt+s://mock.cognodb.cloud", password="pass")
    driver = CognoDBDriver(cfg=cfg)
    driver.connect()

    # Clear database
    driver.clear_database()
    mock_session.run.assert_called_with("MATCH (n) DETACH DELETE n")

    # Create indexes
    driver.create_indexes()
    assert mock_session.run.call_count >= 2


@patch("neo4j.GraphDatabase.driver")
def test_cognodb_batch_loading(mock_driver_cls):
    """Verify batch loading of nodes and edges."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_summary = MagicMock()
    mock_summary.counters.nodes_created = 2
    mock_summary.counters.relationships_created = 1
    mock_session.run.return_value.consume.return_value = mock_summary
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = CognoDBConfig(uri="bolt+s://mock.cognodb.cloud", password="pass")
    driver = CognoDBDriver(cfg=cfg)
    driver.connect()

    nodes_batch = [
        {"id": 0, "name": "dev_0", "developer_type": "web"},
        {"id": 1, "name": "dev_1", "developer_type": "ml"},
    ]
    loaded_nodes = driver.load_nodes(nodes_batch)
    assert loaded_nodes == 2

    edges_batch = [{"source_id": 0, "target_id": 1, "relationship_type": "FOLLOWS"}]
    loaded_edges = driver.load_edges(edges_batch)
    assert loaded_edges == 1


@patch("neo4j.GraphDatabase.driver")
def test_cognodb_point_lookup(mock_driver_cls):
    """Verify W2: Point lookup."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_res = MagicMock()
    mock_res.single.return_value = {"id": 10, "name": "dev_10", "developer_type": "ml"}
    mock_session.run.return_value = mock_res
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = CognoDBConfig(uri="bolt+s://mock.cognodb.cloud", password="pass")
    driver = CognoDBDriver(cfg=cfg)
    driver.connect()

    node = driver.point_lookup(10)
    assert node == {"id": 10, "name": "dev_10", "developer_type": "ml"}


@patch("neo4j.GraphDatabase.driver")
def test_cognodb_traversals(mock_driver_cls):
    """Verify W3, W4, W5, W6, W7 traversals and aggregations."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = CognoDBConfig(uri="bolt+s://mock.cognodb.cloud", password="pass")
    driver = CognoDBDriver(cfg=cfg)
    driver.connect()

    # W3: Indexed lookup
    mock_session.run.return_value = [
        {"id": 10, "name": "dev_10", "developer_type": "ml"}
    ]
    results = driver.indexed_lookup("ml", 0, 100, limit=10)
    assert len(results) == 1
    assert results[0]["developer_type"] == "ml"

    # W4: 1-hop traversal
    mock_session.run.return_value = [{"id": 20, "name": "dev_20"}]
    one_hop = driver.one_hop_traversal(10)
    assert len(one_hop) == 1
    assert one_hop[0]["id"] == 20

    # W5: 2-hop traversal
    mock_session.run.return_value = [{"id": 30}, {"id": 40}]
    two_hop = driver.two_hop_traversal(10, limit=100)
    assert two_hop == [30, 40]

    # W6: 3-hop traversal
    mock_single_res = MagicMock()
    mock_single_res.single.return_value = {"count": 125}
    mock_session.run.return_value = mock_single_res
    three_hop_count = driver.three_hop_traversal(10)
    assert three_hop_count == 125

    # W7: Aggregation
    mock_session.run.return_value = [
        {"developer_type": "web", "total_followers": 150000, "total_developers": 20000},
        {"developer_type": "ml", "total_followers": 139003, "total_developers": 17700},
    ]
    agg = driver.aggregation_query()
    assert len(agg) == 2
    assert agg[0]["developer_type"] == "web"


@patch("neo4j.GraphDatabase.driver")
def test_cognodb_concurrent_and_footprint(mock_driver_cls):
    """Verify W8 concurrent step and W9 footprint retrieval."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = CognoDBConfig(uri="bolt+s://mock.cognodb.cloud", password="pass")
    driver = CognoDBDriver(cfg=cfg)
    driver.connect()

    # Read path (read_ratio = 1.0)
    assert driver.concurrent_mixed_step(read_ratio=1.0, random_node_id=10, new_edge_tuple=(1, 2)) is True

    # Write path (read_ratio = 0.0)
    assert driver.concurrent_mixed_step(read_ratio=0.0, random_node_id=10, new_edge_tuple=(1, 2)) is True

    # Footprint
    footprint = driver.get_footprint()
    assert footprint["platform"] == "CognoDB Cloud"
    assert footprint["allocated_vcpu"] == "0.5 (burstable)"
    assert footprint["allocated_ram"] == "256 MB"
    assert footprint["allocated_disk"] == "1 GB SSD"
