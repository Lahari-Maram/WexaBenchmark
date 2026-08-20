"""
Kùzu Local Control Baseline Driver Adapter.
Implements BaseGraphDriver interface using official kuzu library.
Target: Embedded C++ Graph Engine clamped to 1 thread and 256 MB buffer pool as local control baseline.
"""

import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import kuzu

from src.config import config, KuzuConfig
from src.drivers.base_driver import BaseGraphDriver


class KuzuDriver(BaseGraphDriver):
    """
    Kùzu Local Embedded Graph Database Driver Adapter.
    Executes Cypher directly against embedded C++ engine with strict 256MB memory clamp.
    """

    def __init__(self, cfg: Optional[KuzuConfig] = None):
        super().__init__(
            name="Kùzu (Local Control)",
            protocol="embedded://",
            tier_info="Local Embedded Control (1 Thread, 256 MB Buffer Pool, Columnar C++ Engine)"
        )
        self.config: KuzuConfig = cfg or config.kuzu
        self._db: Optional[kuzu.Database] = None
        self._conn: Optional[kuzu.Connection] = None

    # --------------------------------------------------------------------------
    # Connection Lifecycle
    # --------------------------------------------------------------------------
    def connect(self) -> None:
        """Initialize embedded Kùzu database and connection."""
        if self._is_connected and self._conn:
            return

        db_path = Path(self.config.database_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        self._db = kuzu.Database(
            str(db_path),
            buffer_pool_size=self.config.buffer_pool_size_bytes,
        )
        self._conn = kuzu.Connection(
            self._db,
            num_threads=self.config.max_num_threads,
        )
        self._is_connected = True

    def close(self) -> None:
        """Close connection and database instances."""
        self._conn = None
        self._db = None
        self._is_connected = False

    def _ensure_connected(self) -> None:
        if not self._is_connected or not self._conn:
            self.connect()

    def ping(self) -> float:
        """
        Execute lightweight probe query to measure baseline in-process query overhead.
        Returns latency in milliseconds.
        """
        self._ensure_connected()
        query = "RETURN 1 AS ping"
        start_ns = time.perf_counter_ns()
        result = self._conn.execute(query)
        result.get_next()
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        return round(elapsed_ms, 4)

    # --------------------------------------------------------------------------
    # Database State & Schema Management
    # --------------------------------------------------------------------------
    def clear_database(self) -> None:
        """Drop existing tables and restore clean schema."""
        self.close()
        db_path = Path(self.config.database_path)
        if db_path.exists():
            if db_path.is_dir():
                shutil.rmtree(db_path, ignore_errors=True)
            else:
                db_path.unlink(missing_ok=True)

        self.connect()
        # Initialize schema tables
        try:
            self._conn.execute(
                "CREATE NODE TABLE Developer(id INT64, name STRING, developer_type STRING, PRIMARY KEY (id))"
            )
            self._conn.execute(
                "CREATE REL TABLE FOLLOWS(FROM Developer TO Developer, relationship_type STRING)"
            )
        except Exception:
            pass

    def create_indexes(self) -> None:
        """Primary key index is auto-created by Kùzu upon table creation."""
        pass

    # --------------------------------------------------------------------------
    # Ingestion Workloads (W1)
    # --------------------------------------------------------------------------
    def load_nodes(self, nodes_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of Developer nodes.
        Format: [{'id': int, 'name': str, 'developer_type': str}, ...]
        """
        self._ensure_connected()
        for row in nodes_batch:
            query = "CREATE (d:Developer {id: $id, name: $name, developer_type: $dev_type})"
            self._conn.execute(
                query,
                {"id": row["id"], "name": row["name"], "dev_type": row["developer_type"]},
            )
        return len(nodes_batch)

    def load_edges(self, edges_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of FOLLOWS relationships.
        Format: [{'source_id': int, 'target_id': int, 'relationship_type': str}, ...]
        """
        self._ensure_connected()
        for row in edges_batch:
            query = """
            MATCH (src:Developer), (tgt:Developer)
            WHERE src.id = $src AND tgt.id = $tgt
            CREATE (src)-[:FOLLOWS {relationship_type: $rel_type}]->(tgt)
            """
            self._conn.execute(
                query,
                {"src": row["source_id"], "tgt": row["target_id"], "rel_type": row["relationship_type"]},
            )
        return len(edges_batch)

    # --------------------------------------------------------------------------
    # Read Workloads (W2 - W7)
    # --------------------------------------------------------------------------
    def point_lookup(self, node_id: int) -> Optional[Dict[str, Any]]:
        """W2: Point Lookup by unique developer ID."""
        self._ensure_connected()
        query = "MATCH (d:Developer) WHERE d.id = $id RETURN d.id, d.name, d.developer_type"
        result = self._conn.execute(query, {"id": node_id})
        if result.has_next():
            row = result.get_next()
            return {"id": row[0], "name": row[1], "developer_type": row[2]}
        return None

    def indexed_lookup(
        self, developer_type: str, min_id: int, max_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """W3: Filtered / Indexed Lookup by developer_type and ID range."""
        self._ensure_connected()
        query = """
        MATCH (d:Developer)
        WHERE d.developer_type = $dev_type AND d.id >= $min_id AND d.id < $max_id
        RETURN d.id, d.name, d.developer_type
        LIMIT $limit
        """
        result = self._conn.execute(
            query,
            {"dev_type": developer_type, "min_id": min_id, "max_id": max_id, "limit": limit},
        )
        nodes = []
        while result.has_next():
            row = result.get_next()
            nodes.append({"id": row[0], "name": row[1], "developer_type": row[2]})
        return nodes

    def one_hop_traversal(self, start_node_id: int) -> List[Dict[str, Any]]:
        """W4: 1-Hop Traversal (Direct Followers)."""
        self._ensure_connected()
        query = """
        MATCH (d:Developer)-[:FOLLOWS]->(f:Developer)
        WHERE d.id = $id
        RETURN f.id, f.name
        """
        result = self._conn.execute(query, {"id": start_node_id})
        neighbors = []
        while result.has_next():
            row = result.get_next()
            neighbors.append({"id": row[0], "name": row[1]})
        return neighbors

    def two_hop_traversal(self, start_node_id: int, limit: int = 100) -> List[int]:
        """W5: 2-Hop Traversal (Friends-of-Friends Neighborhood)."""
        self._ensure_connected()
        query = """
        MATCH (d:Developer)-[:FOLLOWS*2..2]->(f:Developer)
        WHERE d.id = $id
        RETURN DISTINCT f.id
        LIMIT $limit
        """
        result = self._conn.execute(query, {"id": start_node_id, "limit": limit})
        targets = []
        while result.has_next():
            row = result.get_next()
            targets.append(row[0])
        return targets

    def three_hop_traversal(self, start_node_id: int) -> int:
        """W6: 3-Hop Traversal Count."""
        self._ensure_connected()
        query = """
        MATCH (d:Developer)-[:FOLLOWS*3..3]->(f:Developer)
        WHERE d.id = $id
        RETURN COUNT(DISTINCT f.id)
        """
        result = self._conn.execute(query, {"id": start_node_id})
        if result.has_next():
            row = result.get_next()
            return int(row[0])
        return 0

    def aggregation_query(self) -> List[Dict[str, Any]]:
        """W7: Group-by Aggregation over developer_type."""
        self._ensure_connected()
        query = """
        MATCH (d:Developer)-[:FOLLOWS]->(f:Developer)
        RETURN d.developer_type, COUNT(f), COUNT(DISTINCT d)
        """
        result = self._conn.execute(query)
        summary = []
        while result.has_next():
            row = result.get_next()
            summary.append({
                "developer_type": row[0],
                "total_followers": row[1],
                "total_developers": row[2],
            })
        return summary

    # --------------------------------------------------------------------------
    # Mutating / Concurrent Workload (W8)
    # --------------------------------------------------------------------------
    def concurrent_mixed_step(
        self, read_ratio: float, random_node_id: int, new_edge_tuple: Tuple[int, int]
    ) -> bool:
        """
        W8: Atomic step (80% 2-hop read, 20% edge creation).
        """
        import random
        try:
            self._ensure_connected()
            if random.random() < read_ratio:
                self.two_hop_traversal(random_node_id, limit=100)
            else:
                query = """
                MATCH (src:Developer), (tgt:Developer)
                WHERE src.id = $src AND tgt.id = $tgt
                CREATE (src)-[:FOLLOWS {relationship_type: 'FOLLOWS'}]->(tgt)
                """
                self._conn.execute(query, {"src": new_edge_tuple[0], "tgt": new_edge_tuple[1]})
            return True
        except Exception:
            return False

    # --------------------------------------------------------------------------
    # Resource Footprint (W9)
    # --------------------------------------------------------------------------
    def get_footprint(self) -> Dict[str, Any]:
        """W9: Observable resource usage and instance metadata."""
        db_path = Path(self.config.database_path)
        disk_size_mb = 0.0
        if db_path.exists():
            if db_path.is_dir():
                total_bytes = sum(f.stat().st_size for f in db_path.glob("**/*") if f.is_file())
                disk_size_mb = total_bytes / (1024 * 1024)
            else:
                disk_size_mb = db_path.stat().st_size / (1024 * 1024)

        return {
            "platform": self.name,
            "tier": self.tier_info,
            "protocol": self.protocol,
            "allocated_vcpu": "1 thread (clamped)",
            "allocated_ram": "256 MB Buffer Pool (clamped)",
            "allocated_disk": f"{disk_size_mb:.2f} MB on disk",
            "stored_data_size": f"{disk_size_mb:.2f} MB",
            "memory_usage": "256 MB buffer pool",
        }
