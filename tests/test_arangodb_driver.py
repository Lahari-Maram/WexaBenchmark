"""
Unit tests for ArangoDBDriver (src/drivers/arangodb_driver.py) using mocks.
Validates complete driver logic and AQL queries locally without cloud access.
"""

from unittest.mock import MagicMock, patch
import pytest

from src.config import ArangoDBConfig
from src.drivers.arangodb_driver import ArangoDBDriver


def test_arangodb_driver_metadata():
    """Verify ArangoDBDriver metadata and default properties."""
    cfg = ArangoDBConfig(endpoint="https://test.arangodb.cloud:8529", password="dummy_password")
    driver = ArangoDBDriver(cfg=cfg)
    assert driver.name == "ArangoDB"
    assert driver.protocol == "https://"
    assert "RocksDB" in driver.tier_info
    assert driver.is_connected is False


def test_arangodb_connect_missing_credentials():
    """Verify connect() raises ValueError when credentials are not configured."""
    cfg = ArangoDBConfig(endpoint=None, password=None)
    driver = ArangoDBDriver(cfg=cfg)
    with pytest.raises(ValueError, match="ArangoDB credentials not configured"):
        driver.connect()


@patch("src.drivers.arangodb_driver.ArangoClient")
def test_arangodb_connect_and_close(mock_client_cls):
    """Verify connect() and close() lifecycle with mocked ArangoClient."""
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_sys_db = MagicMock()
    mock_sys_db.has_database.return_value = True
    mock_client.db.side_effect = lambda name, **kwargs: mock_sys_db if name == "_system" else mock_db
    mock_client_cls.return_value = mock_client

    cfg = ArangoDBConfig(endpoint="https://mock.arangodb.cloud:8529", password="mock_password")
    driver = ArangoDBDriver(cfg=cfg)

    driver.connect()
    assert driver.is_connected is True
    mock_client_cls.assert_called_once()

    driver.close()
    assert driver.is_connected is False


@patch("src.drivers.arangodb_driver.ArangoClient")
def test_arangodb_ping(mock_client_cls):
    """Verify ping probe query execution."""
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.next.return_value = 1
    mock_db.aql.execute.return_value = mock_cursor
    mock_client.db.return_value = mock_db
    mock_client_cls.return_value = mock_client

    cfg = ArangoDBConfig(endpoint="https://mock.arangodb.cloud:8529", password="pass")
    driver = ArangoDBDriver(cfg=cfg)
    driver.connect()

    rtt = driver.ping()
    assert isinstance(rtt, float)
    assert rtt >= 0.0
    mock_db.aql.execute.assert_called_with("RETURN 1")


@patch("src.drivers.arangodb_driver.ArangoClient")
def test_arangodb_clear_and_indexes(mock_client_cls):
    """Verify clear_database() and create_indexes() query execution."""
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_col = MagicMock()
    mock_db.collection.return_value = mock_col
    mock_client.db.return_value = mock_db
    mock_client_cls.return_value = mock_client

    cfg = ArangoDBConfig(endpoint="https://mock.arangodb.cloud:8529", password="pass")
    driver = ArangoDBDriver(cfg=cfg)
    driver.connect()

    driver.clear_database()
    assert mock_db.create_collection.call_count >= 2

    driver.create_indexes()
    assert mock_col.add_persistent_index.call_count >= 2


@patch("src.drivers.arangodb_driver.ArangoClient")
def test_arangodb_batch_loading(mock_client_cls):
    """Verify batch loading of nodes and edges in ArangoDB."""
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_col = MagicMock()
    mock_col.insert_many.side_effect = [
        [{"_id": "Developer/0"}, {"_id": "Developer/1"}],  # 2 nodes
        [{"_id": "FOLLOWS/0"}],                              # 1 edge
    ]
    mock_db.collection.return_value = mock_col
    mock_client.db.return_value = mock_db
    mock_client_cls.return_value = mock_client

    cfg = ArangoDBConfig(endpoint="https://mock.arangodb.cloud:8529", password="pass")
    driver = ArangoDBDriver(cfg=cfg)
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


@patch("src.drivers.arangodb_driver.ArangoClient")
def test_arangodb_traversals_and_aggregations(mock_client_cls):
    """Verify read workloads for ArangoDB."""
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_client.db.return_value = mock_db
    mock_client_cls.return_value = mock_client

    cfg = ArangoDBConfig(endpoint="https://mock.arangodb.cloud:8529", password="pass")
    driver = ArangoDBDriver(cfg=cfg)
    driver.connect()

    # W2: Point lookup
    mock_cursor_w2 = MagicMock()
    mock_cursor_w2.empty.return_value = False
    mock_cursor_w2.next.return_value = {"id": 10, "name": "dev_10", "developer_type": "web"}
    mock_db.aql.execute.return_value = mock_cursor_w2
    node = driver.point_lookup(10)
    assert node == {"id": 10, "name": "dev_10", "developer_type": "web"}

    # W3: Indexed lookup
    mock_cursor_w3 = MagicMock()
    mock_cursor_w3.__iter__.return_value = [{"id": 10, "name": "dev_10", "developer_type": "web"}]
    mock_db.aql.execute.return_value = mock_cursor_w3
    indexed = driver.indexed_lookup("web", 0, 100, limit=10)
    assert len(indexed) == 1

    # W4: 1-hop traversal
    mock_cursor_w4 = MagicMock()
    mock_cursor_w4.__iter__.return_value = [{"id": 20, "name": "dev_20"}]
    mock_db.aql.execute.return_value = mock_cursor_w4
    one_hop = driver.one_hop_traversal(10)
    assert len(one_hop) == 1

    # W5: 2-hop traversal
    mock_cursor_w5 = MagicMock()
    mock_cursor_w5.__iter__.return_value = [30, 40]
    mock_db.aql.execute.return_value = mock_cursor_w5
    two_hop = driver.two_hop_traversal(10, limit=100)
    assert two_hop == [30, 40]

    # W6: 3-hop count
    mock_cursor_w6 = MagicMock()
    mock_cursor_w6.empty.return_value = False
    mock_cursor_w6.next.return_value = 42
    mock_db.aql.execute.return_value = mock_cursor_w6
    three_hop = driver.three_hop_traversal(10)
    assert three_hop == 42

    # W7: Aggregation
    mock_cursor_w7 = MagicMock()
    mock_cursor_w7.__iter__.return_value = [
        {"developer_type": "web", "total_followers": 100, "total_developers": 0}
    ]
    mock_db.aql.execute.return_value = mock_cursor_w7
    agg = driver.aggregation_query()
    assert len(agg) == 1


@patch("src.drivers.arangodb_driver.ArangoClient")
def test_arangodb_concurrent_and_footprint(mock_client_cls):
    """Verify W8 concurrent step and W9 footprint."""
    mock_client = MagicMock()
    mock_db = MagicMock()
    mock_col = MagicMock()
    mock_db.collection.return_value = mock_col
    mock_db.statistics.return_value = {"system": {"residentSize": 50 * 1024 * 1024}}
    mock_client.db.return_value = mock_db
    mock_client_cls.return_value = mock_client

    cfg = ArangoDBConfig(endpoint="https://mock.arangodb.cloud:8529", password="pass")
    driver = ArangoDBDriver(cfg=cfg)
    driver.connect()

    assert driver.concurrent_mixed_step(1.0, 10, (1, 2)) is True
    assert driver.concurrent_mixed_step(0.0, 10, (1, 2)) is True

    footprint = driver.get_footprint()
    assert footprint["platform"] == "ArangoDB"
    assert footprint["memory_usage"] == "50.0 MB"
