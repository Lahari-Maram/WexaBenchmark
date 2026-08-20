"""
FalkorDB Cloud Driver Adapter.
Implements BaseGraphDriver interface using official falkordb library over Redis RESP protocol.
Target Platform: FalkorDB Cloud Free Tier (0.5 vCPU, 100 MB - 256 MB RAM, GraphBLAS / C Sparse Engine).
"""

import time
from typing import Any, Dict, List, Optional, Tuple
from falkordb import FalkorDB

from src.config import config, FalkorDBConfig
from src.drivers.base_driver import BaseGraphDriver


class FalkorDBDriver(BaseGraphDriver):
    """
    FalkorDB Cloud Graph Database Driver Adapter.
    Communicates via Redis RESP protocol executing openCypher queries on GraphBLAS engine.
    """

    def __init__(self, cfg: Optional[FalkorDBConfig] = None):
        super().__init__(
            name="FalkorDB Cloud",
            protocol="redis://",
            tier_info="Free Tier (Burstable 0.5 vCPU, 100-256 MB RAM, GraphBLAS Engine)"
        )
        self.config: FalkorDBConfig = cfg or config.falkordb
        self._client: Optional[FalkorDB] = None
        self._graph = None

    # --------------------------------------------------------------------------
    # Connection Lifecycle
    # --------------------------------------------------------------------------
    def connect(self) -> None:
        """Establish connection pool to FalkorDB Cloud instance."""
        if self._is_connected and self._client and self._graph:
            return

        if not self.config.host or not self.config.password:
            raise ValueError(
                "FalkorDB Cloud credentials not configured. Please set FALKORDB_HOST and FALKORDB_PASSWORD in .env"
            )

        self._client = FalkorDB(
            host=self.config.host,
            port=self.config.port,
            password=self.config.password,
            socket_timeout=config.benchmark.connection_timeout_seconds,
        )
        self._graph = self._client.select_graph(self.config.graph_name)
        # Verify connectivity via ping
        self.ping()
        self._is_connected = True

    def close(self) -> None:
        """Close FalkorDB connection and release resources."""
        if self._client:
            try:
                self._client.connection.close()
            except Exception:
                pass
            self._client = None
            self._graph = None
        self._is_connected = False

    def ping(self) -> float:
        """
        Execute lightweight probe query to measure baseline network round-trip time (RTT).
        Returns RTT in milliseconds.
        """
        if not self._graph:
            if not self._client:
                self.connect()
            else:
                self._graph = self._client.select_graph(self.config.graph_name)

        query = "RETURN 1 AS ping"
        start_ns = time.perf_counter_ns()
        self._graph.query(query)
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        return round(elapsed_ms, 4)

    # --------------------------------------------------------------------------
    # Database State & Schema Management
    # --------------------------------------------------------------------------
    def clear_database(self) -> None:
        """Completely drop/delete graph to restore an empty state."""
        if not self._graph:
            self.connect()
        try:
            self._graph.delete()
        except Exception:
            # Fallback if graph does not exist or delete is unsupported
            try:
                self._graph.query("MATCH (n) DETACH DELETE n")
            except Exception:
                pass
        # Re-select graph after deletion
        self._graph = self._client.select_graph(self.config.graph_name)

    def create_indexes(self) -> None:
        """Create property indexes on :Developer(id) and :Developer(developer_type)."""
        if not self._graph:
            self.connect()
        queries = [
            "CREATE INDEX FOR (d:Developer) ON (d.id)",
            "CREATE INDEX FOR (d:Developer) ON (d.developer_type)",
        ]
        for q in queries:
            try:
                self._graph.query(q)
            except Exception:
                pass

    # --------------------------------------------------------------------------
    # Ingestion Workloads (W1)
    # --------------------------------------------------------------------------
    def load_nodes(self, nodes_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of nodes using parameterized openCypher UNWIND query.
        Format: [{'id': int, 'name': str, 'developer_type': str}, ...]
        """
        if not self._graph:
            self.connect()

        query = """
        UNWIND $batch AS row
        CREATE (d:Developer {
            id: row.id,
            name: row.name,
            developer_type: row.developer_type
        })
        """
        res = self._graph.query(query, {"batch": nodes_batch})
        nodes_created = getattr(res, "nodes_created", None)
        return nodes_created if nodes_created is not None else len(nodes_batch)

    def load_edges(self, edges_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of directed edges using parameterized openCypher UNWIND query.
        Format: [{'source_id': int, 'target_id': int, 'relationship_type': str}, ...]
        """
        if not self._graph:
            self.connect()

        query = """
        UNWIND $batch AS row
        MATCH (src:Developer {id: row.source_id})
        MATCH (tgt:Developer {id: row.target_id})
        CREATE (src)-[:FOLLOWS]->(tgt)
        """
        res = self._graph.query(query, {"batch": edges_batch})
        rels_created = getattr(res, "relationships_created", None)
        return rels_created if rels_created is not None else len(edges_batch)

    # --------------------------------------------------------------------------
    # Read Workloads (W2 - W7)
    # --------------------------------------------------------------------------
    def point_lookup(self, node_id: int) -> Optional[Dict[str, Any]]:
        """W2: Point Lookup by unique developer ID."""
        if not self._graph:
            self.connect()

        query = """
        MATCH (d:Developer {id: $id})
        RETURN d.id, d.name, d.developer_type
        """
        res = self._graph.query(query, {"id": node_id})
        result_set = getattr(res, "result_set", [])
        if result_set:
            row = result_set[0]
            return {
                "id": row[0],
                "name": row[1],
                "developer_type": row[2],
            }
        return None

    def indexed_lookup(
        self, developer_type: str, min_id: int, max_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """W3: Filtered / Indexed Lookup by developer_type and ID range."""
        if not self._graph:
            self.connect()

        query = """
        MATCH (d:Developer)
        WHERE d.developer_type = $dev_type AND d.id >= $min_id AND d.id < $max_id
        RETURN d.id, d.name, d.developer_type
        LIMIT $limit
        """
        res = self._graph.query(
            query, {"dev_type": developer_type, "min_id": min_id, "max_id": max_id, "limit": limit}
        )
        result_set = getattr(res, "result_set", [])
        return [
            {"id": row[0], "name": row[1], "developer_type": row[2]}
            for row in result_set
        ]

    def one_hop_traversal(self, start_node_id: int) -> List[Dict[str, Any]]:
        """W4: 1-Hop Traversal (Direct Followers)."""
        if not self._graph:
            self.connect()

        query = """
        MATCH (d:Developer {id: $id})-[:FOLLOWS]->(f:Developer)
        RETURN f.id, f.name
        """
        res = self._graph.query(query, {"id": start_node_id})
        result_set = getattr(res, "result_set", [])
        return [{"id": row[0], "name": row[1]} for row in result_set]

    def two_hop_traversal(self, start_node_id: int, limit: int = 100) -> List[int]:
        """W5: 2-Hop Traversal (Friends-of-Friends Neighborhood)."""
        if not self._graph:
            self.connect()

        query = """
        MATCH (d:Developer {id: $id})-[:FOLLOWS*2..2]->(f:Developer)
        RETURN DISTINCT f.id
        LIMIT $limit
        """
        res = self._graph.query(query, {"id": start_node_id, "limit": limit})
        result_set = getattr(res, "result_set", [])
        return [row[0] for row in result_set]

    def three_hop_traversal(self, start_node_id: int) -> int:
        """W6: 3-Hop Traversal Count."""
        if not self._graph:
            self.connect()

        query = """
        MATCH (d:Developer {id: $id})-[:FOLLOWS*3..3]->(f:Developer)
        RETURN COUNT(DISTINCT f.id)
        """
        res = self._graph.query(query, {"id": start_node_id})
        result_set = getattr(res, "result_set", [])
        if result_set:
            return int(result_set[0][0])
        return 0

    def aggregation_query(self) -> List[Dict[str, Any]]:
        """W7: Group-by Aggregation over developer_type."""
        if not self._graph:
            self.connect()

        query = """
        MATCH (d:Developer)-[:FOLLOWS]->(f:Developer)
        RETURN d.developer_type,
               COUNT(f),
               COUNT(DISTINCT d)
        """
        res = self._graph.query(query)
        result_set = getattr(res, "result_set", [])
        return [
            {
                "developer_type": row[0],
                "total_followers": row[1],
                "total_developers": row[2],
            }
            for row in result_set
        ]

    # --------------------------------------------------------------------------
    # Mutating / Concurrent Workload (W8)
    # --------------------------------------------------------------------------
    def concurrent_mixed_step(
        self, read_ratio: float, random_node_id: int, new_edge_tuple: Tuple[int, int]
    ) -> bool:
        """
        W8: Atomic concurrent step (80% 2-hop read, 20% edge creation).
        """
        import random
        try:
            if not self._graph:
                self.connect()

            if random.random() < read_ratio:
                # Read operation (2-hop traversal)
                self.two_hop_traversal(random_node_id, limit=100)
            else:
                # Write operation (insert edge)
                query = """
                MATCH (src:Developer {id: $src})
                MATCH (tgt:Developer {id: $tgt})
                CREATE (src)-[:FOLLOWS]->(tgt)
                """
                self._graph.query(query, {"src": new_edge_tuple[0], "tgt": new_edge_tuple[1]})
            return True
        except Exception:
            return False

    # --------------------------------------------------------------------------
    # Resource Footprint (W9)
    # --------------------------------------------------------------------------
    def get_footprint(self) -> Dict[str, Any]:
        """W9: Observable resource usage and instance metadata."""
        memory_used = "not observable"
        if self._client:
            try:
                info = self._client.connection.info("memory")
                if "used_memory_human" in info:
                    memory_used = info["used_memory_human"]
            except Exception:
                pass

        return {
            "platform": self.name,
            "tier": self.tier_info,
            "protocol": self.protocol,
            "allocated_vcpu": "0.5 (burstable)",
            "allocated_ram": "100-256 MB",
            "allocated_disk": "RAM + Redis Append-Only File",
            "stored_data_size": "not observable via FalkorDB query",
            "memory_usage": memory_used,
        }
