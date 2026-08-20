"""
Unit tests for Neo4jDriver (src/drivers/neo4j_driver.py) using mocks.
Validates complete driver logic and Cypher queries locally without cloud access.
"""

from unittest.mock import MagicMock, patch
import pytest

from src.config import Neo4jConfig
from src.drivers.neo4j_driver import Neo4jDriver


def test_neo4j_driver_metadata():
    """Verify Neo4jDriver metadata and default properties."""
    cfg = Neo4jConfig(uri="neo4j+s://test.databases.neo4j.io", password="dummy_password")
    driver = Neo4jDriver(cfg=cfg)
    assert driver.name == "Neo4j AuraDB"
    assert driver.protocol == "neo4j+s://"
    assert "Free Tier" in driver.tier_info
    assert driver.is_connected is False


def test_neo4j_connect_missing_credentials():
    """Verify connect() raises ValueError when credentials are not configured."""
    cfg = Neo4jConfig(uri=None, password=None)
    driver = Neo4jDriver(cfg=cfg)
    with pytest.raises(ValueError, match="Neo4j AuraDB credentials not configured"):
        driver.connect()


@patch("neo4j.GraphDatabase.driver")
def test_neo4j_connect_and_close(mock_driver_cls):
    """Verify connect() and close() lifecycle with mocked neo4j driver."""
    mock_driver_instance = MagicMock()
    mock_driver_cls.return_value = mock_driver_instance

    cfg = Neo4jConfig(uri="neo4j+s://mock.databases.neo4j.io", user="neo4j", password="mock_password")
    driver = Neo4jDriver(cfg=cfg)

    driver.connect()
    assert driver.is_connected is True
    mock_driver_cls.assert_called_once()
    mock_driver_instance.verify_connectivity.assert_called_once()

    driver.close()
    assert driver.is_connected is False
    mock_driver_instance.close.assert_called_once()


@patch("neo4j.GraphDatabase.driver")
def test_neo4j_ping(mock_driver_cls):
    """Verify ping probe query execution."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = Neo4jConfig(uri="neo4j+s://mock.databases.neo4j.io", password="pass")
    driver = Neo4jDriver(cfg=cfg)
    driver.connect()

    rtt = driver.ping()
    assert isinstance(rtt, float)
    assert rtt >= 0.0
    mock_session.run.assert_called_with("RETURN 1 AS ping")


@patch("neo4j.GraphDatabase.driver")
def test_neo4j_clear_and_indexes(mock_driver_cls):
    """Verify clear_database() and create_indexes() query execution."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = Neo4jConfig(uri="neo4j+s://mock.databases.neo4j.io", password="pass")
    driver = Neo4jDriver(cfg=cfg)
    driver.connect()

    # Clear database
    driver.clear_database()
    mock_session.run.assert_called_with("MATCH (n) DETACH DELETE n")

    # Create indexes
    driver.create_indexes()
    assert mock_session.run.call_count >= 2


@patch("neo4j.GraphDatabase.driver")
def test_neo4j_batch_loading(mock_driver_cls):
    """Verify batch loading of nodes and edges."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_summary = MagicMock()
    mock_summary.counters.nodes_created = 2
    mock_summary.counters.relationships_created = 1
    mock_session.run.return_value.consume.return_value = mock_summary
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = Neo4jConfig(uri="neo4j+s://mock.databases.neo4j.io", password="pass")
    driver = Neo4jDriver(cfg=cfg)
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
def test_neo4j_traversals_and_aggregations(mock_driver_cls):
    """Verify read workloads (point lookup, indexed, 1/2/3 hop, aggregation)."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = Neo4jConfig(uri="neo4j+s://mock.databases.neo4j.io", password="pass")
    driver = Neo4jDriver(cfg=cfg)
    driver.connect()

    # W2: Point lookup
    mock_single_rec = MagicMock()
    mock_single_rec.single.return_value = {"id": 10, "name": "dev_10", "developer_type": "web"}
    mock_session.run.return_value = mock_single_rec
    node = driver.point_lookup(10)
    assert node == {"id": 10, "name": "dev_10", "developer_type": "web"}

    # W3: Indexed lookup
    mock_session.run.return_value = [{"id": 10, "name": "dev_10", "developer_type": "web"}]
    indexed = driver.indexed_lookup("web", 0, 100, limit=10)
    assert len(indexed) == 1

    # W4: 1-hop traversal
    mock_session.run.return_value = [{"id": 20, "name": "dev_20"}]
    one_hop = driver.one_hop_traversal(10)
    assert len(one_hop) == 1

    # W5: 2-hop traversal
    mock_session.run.return_value = [{"id": 30}, {"id": 40}]
    two_hop = driver.two_hop_traversal(10, limit=100)
    assert two_hop == [30, 40]

    # W6: 3-hop count
    mock_count_rec = MagicMock()
    mock_count_rec.single.return_value = {"count": 42}
    mock_session.run.return_value = mock_count_rec
    three_hop = driver.three_hop_traversal(10)
    assert three_hop == 42

    # W7: Aggregation
    mock_session.run.return_value = [
        {"developer_type": "web", "total_followers": 100, "total_developers": 50}
    ]
    agg = driver.aggregation_query()
    assert len(agg) == 1


@patch("neo4j.GraphDatabase.driver")
def test_neo4j_concurrent_and_footprint(mock_driver_cls):
    """Verify W8 concurrent step and W9 footprint."""
    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session
    mock_driver_cls.return_value = mock_driver

    cfg = Neo4jConfig(uri="neo4j+s://mock.databases.neo4j.io", password="pass")
    driver = Neo4jDriver(cfg=cfg)
    driver.connect()

    assert driver.concurrent_mixed_step(1.0, 10, (1, 2)) is True
    assert driver.concurrent_mixed_step(0.0, 10, (1, 2)) is True

    footprint = driver.get_footprint()
    assert footprint["platform"] == "Neo4j AuraDB"
    assert "512 MB" in footprint["allocated_ram"]
