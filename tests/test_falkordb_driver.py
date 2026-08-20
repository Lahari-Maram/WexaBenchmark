"""
Unit tests for FalkorDBDriver (src/drivers/falkordb_driver.py) using mocks.
Validates complete driver logic and Redis RESP queries locally without cloud access.
"""

from unittest.mock import MagicMock, patch
import pytest

from src.config import FalkorDBConfig
from src.drivers.falkordb_driver import FalkorDBDriver


def test_falkordb_driver_metadata():
    """Verify FalkorDBDriver metadata and default properties."""
    cfg = FalkorDBConfig(host="test.falkordb.cloud", password="dummy_password")
    driver = FalkorDBDriver(cfg=cfg)
    assert driver.name == "FalkorDB Cloud"
    assert driver.protocol == "redis://"
    assert "GraphBLAS" in driver.tier_info
    assert driver.is_connected is False


def test_falkordb_connect_missing_credentials():
    """Verify connect() raises ValueError when credentials are not configured."""
    cfg = FalkorDBConfig(host=None, password=None)
    driver = FalkorDBDriver(cfg=cfg)
    with pytest.raises(ValueError, match="FalkorDB Cloud credentials not configured"):
        driver.connect()


@patch("src.drivers.falkordb_driver.FalkorDB")
def test_falkordb_connect_and_close(mock_falkor_cls):
    """Verify connect() and close() lifecycle with mocked FalkorDB client."""
    mock_client = MagicMock()
    mock_graph = MagicMock()
    mock_client.select_graph.return_value = mock_graph
    mock_falkor_cls.return_value = mock_client

    cfg = FalkorDBConfig(host="mock.falkordb.cloud", password="mock_password")
    driver = FalkorDBDriver(cfg=cfg)

    driver.connect()
    assert driver.is_connected is True
    mock_falkor_cls.assert_called_once()
    mock_client.select_graph.assert_called_with("github_benchmark")

    driver.close()
    assert driver.is_connected is False


@patch("src.drivers.falkordb_driver.FalkorDB")
def test_falkordb_ping(mock_falkor_cls):
    """Verify ping probe query execution."""
    mock_client = MagicMock()
    mock_graph = MagicMock()
    mock_client.select_graph.return_value = mock_graph
    mock_falkor_cls.return_value = mock_client

    cfg = FalkorDBConfig(host="mock.falkordb.cloud", password="pass")
    driver = FalkorDBDriver(cfg=cfg)
    driver.connect()

    rtt = driver.ping()
    assert isinstance(rtt, float)
    assert rtt >= 0.0
    mock_graph.query.assert_called_with("RETURN 1 AS ping")


@patch("src.drivers.falkordb_driver.FalkorDB")
def test_falkordb_clear_and_indexes(mock_falkor_cls):
    """Verify clear_database() and create_indexes() query execution."""
    mock_client = MagicMock()
    mock_graph = MagicMock()
    mock_client.select_graph.return_value = mock_graph
    mock_falkor_cls.return_value = mock_client

    cfg = FalkorDBConfig(host="mock.falkordb.cloud", password="pass")
    driver = FalkorDBDriver(cfg=cfg)
    driver.connect()

    driver.clear_database()
    mock_graph.delete.assert_called_once()

    driver.create_indexes()
    assert mock_graph.query.call_count >= 2


@patch("src.drivers.falkordb_driver.FalkorDB")
def test_falkordb_batch_loading(mock_falkor_cls):
    """Verify batch loading of nodes and edges."""
    mock_client = MagicMock()
    mock_graph = MagicMock()
    mock_res_nodes = MagicMock()
    mock_res_nodes.nodes_created = 2
    mock_res_edges = MagicMock()
    mock_res_edges.relationships_created = 1
    mock_graph.query.side_effect = [MagicMock(), mock_res_nodes, mock_res_edges]  # connect ping, nodes, edges
    mock_client.select_graph.return_value = mock_graph
    mock_falkor_cls.return_value = mock_client

    cfg = FalkorDBConfig(host="mock.falkordb.cloud", password="pass")
    driver = FalkorDBDriver(cfg=cfg)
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


@patch("src.drivers.falkordb_driver.FalkorDB")
def test_falkordb_traversals_and_aggregations(mock_falkor_cls):
    """Verify read workloads for FalkorDB."""
    mock_client = MagicMock()
    mock_graph = MagicMock()
    mock_client.select_graph.return_value = mock_graph
    mock_falkor_cls.return_value = mock_client

    cfg = FalkorDBConfig(host="mock.falkordb.cloud", password="pass")
    driver = FalkorDBDriver(cfg=cfg)
    driver.connect()

    # W2: Point lookup
    mock_res_w2 = MagicMock()
    mock_res_w2.result_set = [[10, "dev_10", "web"]]
    mock_graph.query.return_value = mock_res_w2
    node = driver.point_lookup(10)
    assert node == {"id": 10, "name": "dev_10", "developer_type": "web"}

    # W3: Indexed lookup
    mock_res_w3 = MagicMock()
    mock_res_w3.result_set = [[10, "dev_10", "web"]]
    mock_graph.query.return_value = mock_res_w3
    indexed = driver.indexed_lookup("web", 0, 100, limit=10)
    assert len(indexed) == 1

    # W4: 1-hop traversal
    mock_res_w4 = MagicMock()
    mock_res_w4.result_set = [[20, "dev_20"]]
    mock_graph.query.return_value = mock_res_w4
    one_hop = driver.one_hop_traversal(10)
    assert len(one_hop) == 1

    # W5: 2-hop traversal
    mock_res_w5 = MagicMock()
    mock_res_w5.result_set = [[30], [40]]
    mock_graph.query.return_value = mock_res_w5
    two_hop = driver.two_hop_traversal(10, limit=100)
    assert two_hop == [30, 40]

    # W6: 3-hop count
    mock_res_w6 = MagicMock()
    mock_res_w6.result_set = [[42]]
    mock_graph.query.return_value = mock_res_w6
    three_hop = driver.three_hop_traversal(10)
    assert three_hop == 42

    # W7: Aggregation
    mock_res_w7 = MagicMock()
    mock_res_w7.result_set = [["web", 100, 50]]
    mock_graph.query.return_value = mock_res_w7
    agg = driver.aggregation_query()
    assert len(agg) == 1


@patch("src.drivers.falkordb_driver.FalkorDB")
def test_falkordb_concurrent_and_footprint(mock_falkor_cls):
    """Verify W8 concurrent step and W9 footprint."""
    mock_client = MagicMock()
    mock_graph = MagicMock()
    mock_client.select_graph.return_value = mock_graph
    mock_client.connection.info.return_value = {"used_memory_human": "25.4M"}
    mock_falkor_cls.return_value = mock_client

    cfg = FalkorDBConfig(host="mock.falkordb.cloud", password="pass")
    driver = FalkorDBDriver(cfg=cfg)
    driver.connect()

    assert driver.concurrent_mixed_step(1.0, 10, (1, 2)) is True
    assert driver.concurrent_mixed_step(0.0, 10, (1, 2)) is True

    footprint = driver.get_footprint()
    assert footprint["platform"] == "FalkorDB Cloud"
    assert footprint["memory_usage"] == "25.4M"
