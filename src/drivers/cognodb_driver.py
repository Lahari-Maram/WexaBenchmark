"""
CognoDB Cloud Baseline Driver Adapter.
Implements BaseGraphDriver interface using official neo4j Bolt driver over openCypher.
Target Platform: CognoDB Cloud Free C0 Instance (0.5 vCPU burstable, 256 MB RAM, 1 GB disk).
"""

import time
from typing import Any, Dict, List, Optional, Tuple
import neo4j
from neo4j import GraphDatabase, Driver, Session

from src.config import config, CognoDBConfig
from src.drivers.base_driver import BaseGraphDriver


class CognoDBDriver(BaseGraphDriver):
    """
    CognoDB Cloud Graph Database Driver Adapter.
    Communicates via Bolt protocol (bolt+s://) executing openCypher queries.
    """

    def __init__(self, cfg: Optional[CognoDBConfig] = None):
        super().__init__(
            name="CognoDB Cloud",
            protocol="bolt+s://",
            tier_info="Free C0 (Burstable 0.5 vCPU, 256 MB RAM, 1 GB Disk)"
        )
        self.config: CognoDBConfig = cfg or config.cogno
        self._driver: Optional[Driver] = None

    # --------------------------------------------------------------------------
    # Connection Lifecycle
    # --------------------------------------------------------------------------
    def connect(self) -> None:
        """Establish connection pool to CognoDB Cloud instance."""
        if self._is_connected and self._driver:
            return

        if not self.config.uri or not self.config.password:
            raise ValueError(
                "CognoDB Cloud credentials not configured. Please set COGNO_URI and COGNO_PASSWORD in .env"
            )

        self._driver = GraphDatabase.driver(
            self.config.uri,
            auth=(self.config.user, self.config.password),
            max_connection_pool_size=50,
            connection_timeout=config.benchmark.connection_timeout_seconds,
        )
        # Verify connectivity
        self._driver.verify_connectivity()
        self._is_connected = True

    def close(self) -> None:
        """Close driver and active sessions."""
        if self._driver:
            self._driver.close()
            self._driver = None
        self._is_connected = False

    def _get_session(self) -> Session:
        """Get an active Neo4j Bolt session."""
        if not self._is_connected or not self._driver:
            self.connect()
        return self._driver.session(database=self.config.database)

    def ping(self) -> float:
        """
        Execute lightweight probe query to measure baseline network round-trip time (RTT).
        Returns RTT in milliseconds.
        """
        query = "RETURN 1 AS ping"
        start_ns = time.perf_counter_ns()
        with self._get_session() as session:
            result = session.run(query)
            result.single()
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        return round(elapsed_ms, 4)

    # --------------------------------------------------------------------------
    # Database State & Schema Management
    # --------------------------------------------------------------------------
    def clear_database(self) -> None:
        """Completely delete all nodes and relationships to restore an empty state."""
        query = "MATCH (n) DETACH DELETE n"
        with self._get_session() as session:
            session.run(query).consume()

    def create_indexes(self) -> None:
        """Create primary key constraint and secondary property indexes."""
        queries = [
            # Primary Key / Unique constraint on Developer(id)
            "CREATE CONSTRAINT developer_id_unique IF NOT EXISTS FOR (d:Developer) REQUIRE d.id IS UNIQUE",
            # Secondary index on Developer(developer_type)
            "CREATE INDEX developer_type_idx IF NOT EXISTS FOR (d:Developer) ON (d.developer_type)",
        ]
        with self._get_session() as session:
            for q in queries:
                try:
                    session.run(q).consume()
                except neo4j.exceptions.DatabaseError:
                    # Fallback for older openCypher dialects without IF NOT EXISTS
                    fallback_q = q.replace(" IF NOT EXISTS", "")
                    try:
                        session.run(fallback_q).consume()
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
        query = """
        UNWIND $batch AS row
        CREATE (d:Developer {
            id: row.id,
            name: row.name,
            developer_type: row.developer_type
        })
        """
        with self._get_session() as session:
            summary = session.run(query, batch=nodes_batch).consume()
            return summary.counters.nodes_created

    def load_edges(self, edges_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of directed edges using parameterized openCypher UNWIND query.
        Format: [{'source_id': int, 'target_id': int, 'relationship_type': str}, ...]
        """
        query = """
        UNWIND $batch AS row
        MATCH (src:Developer {id: row.source_id})
        MATCH (tgt:Developer {id: row.target_id})
        CREATE (src)-[:FOLLOWS]->(tgt)
        """
        with self._get_session() as session:
            summary = session.run(query, batch=edges_batch).consume()
            return summary.counters.relationships_created

    def count_nodes(self) -> int:
        """Count total Developer nodes in the database."""
        query = "MATCH (d:Developer) RETURN count(d) AS count"
        with self._get_session() as session:
            record = session.run(query).single()
            return record["count"] if record else 0

    def count_edges(self) -> int:
        """Count total FOLLOWS relationships in the database."""
        query = "MATCH ()-[r:FOLLOWS]->() RETURN count(r) AS count"
        with self._get_session() as session:
            record = session.run(query).single()
            return record["count"] if record else 0


    # --------------------------------------------------------------------------
    # Read Workloads (W2 - W7)
    # --------------------------------------------------------------------------
    def point_lookup(self, node_id: int) -> Optional[Dict[str, Any]]:
        """W2: Point Lookup by unique developer ID."""
        query = """
        MATCH (d:Developer {id: $id})
        RETURN d.id AS id, d.name AS name, d.developer_type AS developer_type
        """
        with self._get_session() as session:
            record = session.run(query, id=node_id).single()
            if record:
                return {
                    "id": record["id"],
                    "name": record["name"],
                    "developer_type": record["developer_type"],
                }
            return None

    def indexed_lookup(
        self, developer_type: str, min_id: int, max_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """W3: Filtered / Indexed Lookup by developer_type and ID range."""
        query = """
        MATCH (d:Developer)
        WHERE d.developer_type = $dev_type AND d.id >= $min_id AND d.id < $max_id
        RETURN d.id AS id, d.name AS name, d.developer_type AS developer_type
        LIMIT $limit
        """
        with self._get_session() as session:
            result = session.run(
                query, dev_type=developer_type, min_id=min_id, max_id=max_id, limit=limit
            )
            return [
                {"id": rec["id"], "name": rec["name"], "developer_type": rec["developer_type"]}
                for rec in result
            ]

    def one_hop_traversal(self, start_node_id: int) -> List[Dict[str, Any]]:
        """W4: 1-Hop Traversal (Direct Followers)."""
        query = """
        MATCH (d:Developer {id: $id})-[:FOLLOWS]->(f:Developer)
        RETURN f.id AS id, f.name AS name
        """
        with self._get_session() as session:
            result = session.run(query, id=start_node_id)
            return [{"id": rec["id"], "name": rec["name"]} for rec in result]

    def two_hop_traversal(self, start_node_id: int, limit: int = 100) -> List[int]:
        """W5: 2-Hop Traversal (Friends-of-Friends Neighborhood)."""
        query = """
        MATCH (d:Developer {id: $id})-[:FOLLOWS*2..2]->(f:Developer)
        RETURN DISTINCT f.id AS id
        LIMIT $limit
        """
        with self._get_session() as session:
            result = session.run(query, id=start_node_id, limit=limit)
            return [rec["id"] for rec in result]

    def three_hop_traversal(self, start_node_id: int) -> int:
        """W6: 3-Hop Traversal Count."""
        query = """
        MATCH (d:Developer {id: $id})-[:FOLLOWS*3..3]->(f:Developer)
        RETURN COUNT(DISTINCT f.id) AS count
        """
        with self._get_session() as session:
            record = session.run(query, id=start_node_id).single()
            return record["count"] if record else 0

    def aggregation_query(self) -> List[Dict[str, Any]]:
        """W7: Group-by Aggregation over developer_type."""
        query = """
        MATCH (d:Developer)-[:FOLLOWS]->(f:Developer)
        RETURN d.developer_type AS developer_type,
               COUNT(f) AS total_followers,
               COUNT(DISTINCT d) AS total_developers
        """
        with self._get_session() as session:
            result = session.run(query)
            return [
                {
                    "developer_type": rec["developer_type"],
                    "total_followers": rec["total_followers"],
                    "total_developers": rec["total_developers"],
                }
                for rec in result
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
            if random.random() < read_ratio:
                # 80% Read operation (2-hop traversal)
                self.two_hop_traversal(random_node_id, limit=100)
            else:
                # 20% Write operation (insert edge)
                query = """
                MATCH (src:Developer {id: $src})
                MATCH (tgt:Developer {id: $tgt})
                CREATE (src)-[:FOLLOWS]->(tgt)
                """
                with self._get_session() as session:
                    session.run(query, src=new_edge_tuple[0], tgt=new_edge_tuple[1]).consume()
            return True
        except Exception:
            return False

    # --------------------------------------------------------------------------
    # Resource Footprint (W9)
    # --------------------------------------------------------------------------
    def get_footprint(self) -> Dict[str, Any]:
        """W9: Observable resource usage and instance metadata."""
        return {
            "platform": self.name,
            "tier": self.tier_info,
            "protocol": self.protocol,
            "allocated_vcpu": "0.5 (burstable)",
            "allocated_ram": "256 MB",
            "allocated_disk": "1 GB SSD",
            "stored_data_size": "not observable via Bolt client",
            "memory_usage": "not observable via Bolt client",
        }
