"""
ArangoDB / ArangoGraph Driver Adapter.
Implements BaseGraphDriver interface using official python-arango library over HTTP/REST protocol executing AQL.
Target Platform: ArangoGraph Cloud / Free Trial (0.5-1.0 vCPU, 512 MB - 1 GB RAM, RocksDB Engine).
"""

import time
from typing import Any, Dict, List, Optional, Tuple
from arango import ArangoClient

from src.config import config, ArangoDBConfig
from src.drivers.base_driver import BaseGraphDriver


class ArangoDBDriver(BaseGraphDriver):
    """
    ArangoDB / ArangoGraph Graph Database Driver Adapter.
    Communicates via HTTP/REST protocol executing AQL (ArangoDB Query Language) queries.
    """

    def __init__(self, cfg: Optional[ArangoDBConfig] = None):
        self.config: ArangoDBConfig = cfg or config.arango
        protocol = "http://" if (self.config.endpoint and self.config.endpoint.startswith("http://")) else "https://"
        super().__init__(
            name="ArangoDB",
            protocol=protocol,
            tier_info="Self-Hosted Standalone (1.0 vCPU Affinity 0x1, 256 MB Block Cache, 64 MB Memtable, RocksDB)"
        )
        self._client: Optional[ArangoClient] = None
        self._db = None

    # --------------------------------------------------------------------------
    # Connection Lifecycle
    # --------------------------------------------------------------------------
    def connect(self) -> None:
        """Establish HTTP connection and verify database exists."""
        if self._is_connected and self._db:
            return

        if not self.config.endpoint or not self.config.password:
            raise ValueError(
                "ArangoDB credentials not configured. Please set ARANGO_ENDPOINT and ARANGO_PASSWORD in .env"
            )

        self._client = ArangoClient(
            hosts=self.config.endpoint,
            request_timeout=config.benchmark.connection_timeout_seconds,
        )
        
        # Connect to target database
        sys_db = self._client.db(
            "_system",
            username=self.config.user,
            password=self.config.password,
        )
        if not sys_db.has_database(self.config.database):
            try:
                sys_db.create_database(self.config.database)
            except Exception:
                pass

        self._db = self._client.db(
            self.config.database,
            username=self.config.user,
            password=self.config.password,
        )
        # Verify connectivity via ping
        self.ping()
        self._is_connected = True

    def close(self) -> None:
        """Close client connections."""
        if self._client:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None
            self._db = None
        self._is_connected = False

    def _ensure_connected(self) -> None:
        """Helper to guarantee active database connection."""
        if not self._is_connected or not self._db:
            self.connect()

    def ping(self) -> float:
        """
        Execute lightweight probe query to measure baseline network round-trip time (RTT).
        Returns RTT in milliseconds.
        """
        if not self._db:
            if not self._client:
                self.connect()
            else:
                self._db = self._client.db(
                    self.config.database,
                    username=self.config.user,
                    password=self.config.password,
                )

        query = "RETURN 1"
        start_ns = time.perf_counter_ns()
        cursor = self._db.aql.execute(query)
        cursor.next()
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        return round(elapsed_ms, 4)

    # --------------------------------------------------------------------------
    # Database State & Schema Management
    # --------------------------------------------------------------------------
    def clear_database(self) -> None:
        """Completely drop/truncate collections and graph definitions."""
        self._ensure_connected()
        
        if self._db.has_graph("github_graph"):
            try:
                self._db.delete_graph("github_graph", drop_collections=False)
            except Exception:
                pass

        if self._db.has_collection("FOLLOWS"):
            try:
                self._db.delete_collection("FOLLOWS")
            except Exception:
                pass

        if self._db.has_collection("Developer"):
            try:
                self._db.delete_collection("Developer")
            except Exception:
                pass

        # Re-create fresh collections
        self._db.create_collection("Developer")
        self._db.create_collection("FOLLOWS", edge=True)

        if not self._db.has_graph("github_graph"):
            try:
                self._db.create_graph(
                    "github_graph",
                    edge_definitions=[
                        {
                            "edge_collection": "FOLLOWS",
                            "from_vertex_collections": ["Developer"],
                            "to_vertex_collections": ["Developer"],
                        }
                    ],
                )
            except Exception:
                pass

    def create_indexes(self) -> None:
        """Create primary and secondary persistent indexes on Developer and FOLLOWS."""
        self._ensure_connected()
        if self._db.has_collection("Developer"):
            dev_col = self._db.collection("Developer")
            try:
                dev_col.add_persistent_index(fields=["id"], unique=True)
            except Exception:
                pass
            try:
                dev_col.add_persistent_index(fields=["developer_type"])
            except Exception:
                pass

    # --------------------------------------------------------------------------
    # Ingestion Workloads (W1)
    # --------------------------------------------------------------------------
    def load_nodes(self, nodes_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of vertex documents into Developer collection.
        Batch format: [{'id': int, 'name': str, 'developer_type': str}, ...]
        """
        self._ensure_connected()
        dev_col = self._db.collection("Developer")
        documents = [
            {
                "_key": str(row["id"]),
                "id": row["id"],
                "name": row["name"],
                "developer_type": row["developer_type"],
            }
            for row in nodes_batch
        ]
        result = dev_col.insert_many(documents, overwrite=True)
        return len(result)

    def load_edges(self, edges_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of edge documents into FOLLOWS edge collection.
        Batch format: [{'source_id': int, 'target_id': int, 'relationship_type': str}, ...]
        """
        self._ensure_connected()
        edge_col = self._db.collection("FOLLOWS")
        documents = [
            {
                "_from": f"Developer/{row['source_id']}",
                "_to": f"Developer/{row['target_id']}",
                "relationship_type": row["relationship_type"],
            }
            for row in edges_batch
        ]
        result = edge_col.insert_many(documents, overwrite=True)
        return len(result)

    # --------------------------------------------------------------------------
    # Read Workloads (W2 - W7)
    # --------------------------------------------------------------------------
    def point_lookup(self, node_id: int) -> Optional[Dict[str, Any]]:
        """W2: Point Lookup by unique developer ID."""
        self._ensure_connected()
        query = """
        FOR d IN Developer
        FILTER d.id == @id
        RETURN {id: d.id, name: d.name, developer_type: d.developer_type}
        """
        cursor = self._db.aql.execute(query, bind_vars={"id": node_id})
        if not cursor.empty():
            return cursor.next()
        return None

    def indexed_lookup(
        self, developer_type: str, min_id: int, max_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """W3: Filtered / Indexed Lookup by developer_type and ID range."""
        self._ensure_connected()
        query = """
        FOR d IN Developer
        FILTER d.developer_type == @dev_type AND d.id >= @min_id AND d.id < @max_id
        LIMIT @limit
        RETURN {id: d.id, name: d.name, developer_type: d.developer_type}
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "dev_type": developer_type,
                "min_id": min_id,
                "max_id": max_id,
                "limit": limit,
            },
        )
        return list(cursor)

    def one_hop_traversal(self, start_node_id: int) -> List[Dict[str, Any]]:
        """W4: 1-Hop Traversal (Direct Followers)."""
        self._ensure_connected()
        query = """
        FOR v IN 1..1 OUTBOUND CONCAT('Developer/', @id) FOLLOWS
        RETURN {id: v.id, name: v.name}
        """
        cursor = self._db.aql.execute(query, bind_vars={"id": start_node_id})
        return list(cursor)

    def two_hop_traversal(self, start_node_id: int, limit: int = 100) -> List[int]:
        """W5: 2-Hop Traversal (Friends-of-Friends Neighborhood)."""
        self._ensure_connected()
        query = """
        FOR v IN 2..2 OUTBOUND CONCAT('Developer/', @id) FOLLOWS
        LIMIT @limit
        RETURN DISTINCT v.id
        """
        cursor = self._db.aql.execute(query, bind_vars={"id": start_node_id, "limit": limit})
        return list(cursor)

    def three_hop_traversal(self, start_node_id: int) -> int:
        """W6: 3-Hop Traversal Count."""
        self._ensure_connected()
        query = """
        RETURN LENGTH(
            FOR v IN 3..3 OUTBOUND CONCAT('Developer/', @id) FOLLOWS
            RETURN DISTINCT v.id
        )
        """
        cursor = self._db.aql.execute(query, bind_vars={"id": start_node_id})
        return cursor.next() if not cursor.empty() else 0

    def aggregation_query(self) -> List[Dict[str, Any]]:
        """W7: Group-by Aggregation over developer_type."""
        self._ensure_connected()
        query = """
        FOR edge IN FOLLOWS
        LET d = DOCUMENT(edge._from)
        COLLECT dev_type = d.developer_type WITH COUNT INTO total_followers
        RETURN {
            developer_type: dev_type,
            total_followers: total_followers,
            total_developers: 0
        }
        """
        cursor = self._db.aql.execute(query)
        return list(cursor)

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
            self._ensure_connected()
            if random.random() < read_ratio:
                # Read operation (2-hop traversal)
                self.two_hop_traversal(random_node_id, limit=100)
            else:
                # Write operation (insert edge)
                edge_col = self._db.collection("FOLLOWS")
                edge_col.insert({
                    "_from": f"Developer/{new_edge_tuple[0]}",
                    "_to": f"Developer/{new_edge_tuple[1]}",
                    "relationship_type": "FOLLOWS",
                })
            return True
        except Exception:
            return False

    # --------------------------------------------------------------------------
    # Resource Footprint (W9)
    # --------------------------------------------------------------------------
    def get_footprint(self) -> Dict[str, Any]:
        """W9: Observable resource usage and instance metadata."""
        memory_used = "not observable"
        if self._db:
            try:
                stats = self._db.statistics()
                if "system" in stats and "residentSize" in stats["system"]:
                    bytes_val = stats["system"]["residentSize"]
                    memory_used = f"{bytes_val / (1024 * 1024):.1f} MB"
            except Exception:
                pass

        return {
            "platform": self.name,
            "tier": self.tier_info,
            "protocol": self.protocol,
            "allocated_vcpu": "1.0 vCPU (OS Affinity Mask 0x1)",
            "allocated_ram": "256 MB Block Cache + 64 MB Write Buffer",
            "allocated_disk": "Persistent SSD (RocksDB Engine)",
            "stored_data_size": "not observable directly",
            "memory_usage": memory_used,
        }
