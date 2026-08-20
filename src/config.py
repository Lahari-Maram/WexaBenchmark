"""
Configuration and Environment Management Module.
Handles loading environment variables, typed database configs, and benchmark parameters.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional
from dotenv import load_dotenv

# Base Project Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_RAW_DIR = DATA_DIR / "raw"
DATA_PROCESSED_DIR = DATA_DIR / "processed"
NODES_CSV_PATH = DATA_PROCESSED_DIR / "nodes.csv"
EDGES_CSV_PATH = DATA_PROCESSED_DIR / "edges.csv"
DATASET_SUMMARY_PATH = DATA_PROCESSED_DIR / "dataset_summary.json"

RESULTS_DIR = BASE_DIR / "results"
RESULTS_RAW_DIR = RESULTS_DIR / "raw"
RESULTS_CHARTS_DIR = RESULTS_DIR / "charts"
SUMMARY_MATRIX_CSV = RESULTS_DIR / "summary_matrix.csv"
SUMMARY_MATRIX_MD = RESULTS_DIR / "summary_matrix.md"

# Load .env if present
ENV_PATH = BASE_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()


def _get_default_concurrency_sweeps() -> List[int]:
    """Parse concurrency sweeps from environment or return defaults."""
    raw = os.getenv("CONCURRENCY_SWEEPS", "1,10,40")
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


@dataclass(frozen=True)
class CognoDBConfig:
    """CognoDB Cloud (Free C0 Baseline) Configuration."""
    uri: Optional[str] = os.getenv("COGNO_URI")
    user: str = os.getenv("COGNO_USER", "cognodb")
    password: Optional[str] = os.getenv("COGNO_PASSWORD")
    database: str = os.getenv("COGNO_DATABASE", "cognodb")

    @property
    def is_configured(self) -> bool:
        return bool(self.uri and self.password and "<" not in self.uri)


@dataclass(frozen=True)
class Neo4jConfig:
    """Neo4j AuraDB Free Configuration."""
    uri: Optional[str] = os.getenv("NEO4J_URI")
    user: str = os.getenv("NEO4J_USER", "neo4j")
    password: Optional[str] = os.getenv("NEO4J_PASSWORD")
    database: str = os.getenv("NEO4J_DATABASE", "neo4j")

    @property
    def is_configured(self) -> bool:
        return bool(self.uri and self.password and "<" not in self.uri)


@dataclass(frozen=True)
class MemgraphConfig:
    """Memgraph Cloud Configuration."""
    uri: Optional[str] = os.getenv("MEMGRAPH_URI")
    user: str = os.getenv("MEMGRAPH_USER", "memgraph")
    password: Optional[str] = os.getenv("MEMGRAPH_PASSWORD")

    @property
    def is_configured(self) -> bool:
        return bool(self.uri and self.password and "<" not in self.uri)


@dataclass(frozen=True)
class FalkorDBConfig:
    """FalkorDB Cloud Configuration."""
    host: Optional[str] = os.getenv("FALKORDB_HOST")
    port: int = int(os.getenv("FALKORDB_PORT", "6379"))
    password: Optional[str] = os.getenv("FALKORDB_PASSWORD")
    graph_name: str = os.getenv("FALKORDB_GRAPH_NAME", "github_benchmark")

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.password and "<" not in self.host)


@dataclass(frozen=True)
class ArangoDBConfig:
    """ArangoDB / ArangoGraph Configuration."""
    endpoint: Optional[str] = os.getenv("ARANGO_ENDPOINT")
    user: str = os.getenv("ARANGO_USER", "root")
    password: Optional[str] = os.getenv("ARANGO_PASSWORD")
    database: str = os.getenv("ARANGO_DATABASE", "github_benchmark")

    @property
    def is_configured(self) -> bool:
        return bool(self.endpoint and self.password and "<" not in self.endpoint)


@dataclass(frozen=True)
class KuzuConfig:
    """Kùzu Local Embedded Control Baseline Configuration."""
    database_path: Path = BASE_DIR / "data" / "kuzu_db"
    buffer_pool_size_bytes: int = 256 * 1024 * 1024  # Exact 256 MB buffer clamp
    max_num_threads: int = 1                         # Equivalent to 1 thread

    @property
    def is_configured(self) -> bool:
        return True


@dataclass(frozen=True)
class BenchmarkSettings:
    """Standardized Benchmark Execution Settings."""
    batch_size: int = int(os.getenv("BATCH_SIZE", "1000"))
    warmup_iterations: int = int(os.getenv("WARMUP_ITERATIONS", "20"))
    read_iterations: int = int(os.getenv("READ_ITERATIONS", "100"))
    concurrency_sweeps: List[int] = field(default_factory=_get_default_concurrency_sweeps)
    concurrent_duration_seconds: int = int(os.getenv("CONCURRENT_DURATION_SECONDS", "30"))
    random_seed: int = int(os.getenv("RANDOM_SEED", "42"))
    connection_timeout_seconds: int = int(os.getenv("CONNECTION_TIMEOUT_SECONDS", "15"))
    query_timeout_seconds: int = int(os.getenv("QUERY_TIMEOUT_SECONDS", "60"))
    max_retries: int = int(os.getenv("MAX_RETRIES", "3"))


class Config:
    """Global configuration registry."""
    def __init__(self):
        self.cogno = CognoDBConfig()
        self.neo4j = Neo4jConfig()
        self.memgraph = MemgraphConfig()
        self.falkordb = FalkorDBConfig()
        self.arango = ArangoDBConfig()
        self.kuzu = KuzuConfig()
        self.benchmark = BenchmarkSettings()

    def get_configured_platforms(self) -> Dict[str, bool]:
        """Return status dictionary of all platforms."""
        return {
            "cognoDB": self.cogno.is_configured,
            "neo4j": self.neo4j.is_configured,
            "memgraph": self.memgraph.is_configured,
            "falkordb": self.falkordb.is_configured,
            "arangodb": self.arango.is_configured,
            "kuzu": self.kuzu.is_configured,
        }


# Global instance
config = Config()
