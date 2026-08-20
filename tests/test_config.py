"""
Unit tests for Configuration Management (src/config.py).
"""

import os
from pathlib import Path
from src.config import Config, BenchmarkSettings, CognoDBConfig, FalkorDBConfig


def test_config_paths():
    """Verify that all standard dataset and result paths are correctly structured."""
    from src.config import (
        BASE_DIR,
        DATA_PROCESSED_DIR,
        NODES_CSV_PATH,
        EDGES_CSV_PATH,
        DATASET_SUMMARY_PATH,
        RESULTS_RAW_DIR,
        RESULTS_CHARTS_DIR
    )
    assert BASE_DIR.exists()
    assert DATA_PROCESSED_DIR.exists()
    assert NODES_CSV_PATH.name == "nodes.csv"
    assert EDGES_CSV_PATH.name == "edges.csv"
    assert DATASET_SUMMARY_PATH.name == "dataset_summary.json"
    assert RESULTS_RAW_DIR.exists()
    assert RESULTS_CHARTS_DIR.exists()


def test_benchmark_settings_defaults():
    """Verify benchmark settings defaults."""
    settings = BenchmarkSettings()
    assert settings.batch_size == 1000
    assert settings.warmup_iterations == 20
    assert settings.read_iterations == 100
    assert settings.concurrency_sweeps == [1, 10, 40]
    assert settings.concurrent_duration_seconds == 30
    assert settings.random_seed == 42


def test_unconfigured_detection():
    """Verify is_configured returns False when environment variables are not set or contain template placeholders."""
    # Test with unconfigured dummy config
    dummy_cogno = CognoDBConfig(uri="bolt+s://<instance-id>.databases.cognodb.cloud", password="your_password")
    assert dummy_cogno.is_configured is False

    none_cogno = CognoDBConfig(uri=None, password=None)
    assert none_cogno.is_configured is False

    valid_cogno = CognoDBConfig(uri="bolt+s://test123.databases.cognodb.cloud", password="secret_password")
    assert valid_cogno.is_configured is True


def test_get_configured_platforms():
    """Verify global config registry platform discovery."""
    cfg = Config()
    platforms = cfg.get_configured_platforms()
    assert "cognoDB" in platforms
    assert "neo4j" in platforms
    assert "memgraph" in platforms
    assert "falkordb" in platforms
    assert "arangodb" in platforms
    assert "kuzu" in platforms
    # Kuzu is local embedded, so it's always configured
    assert platforms["kuzu"] is True
