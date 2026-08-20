"""
Abstract Base Graph Driver Module.
Defines the standard interface contract for all graph database adapters.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class BaseGraphDriver(ABC):
    """
    Abstract Base Class defining the unified interface for all graph database benchmark adapters.
    Ensures identical execution signatures, measurement instrumentation, and lifecycle management.
    """

    def __init__(self, name: str, protocol: str, tier_info: str):
        self.name: str = name
        self.protocol: str = protocol
        self.tier_info: str = tier_info
        self._is_connected: bool = False

    @property
    def is_connected(self) -> bool:
        """Return connection state."""
        return self._is_connected

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    # --------------------------------------------------------------------------
    # Connection Lifecycle
    # --------------------------------------------------------------------------
    @abstractmethod
    def connect(self) -> None:
        """Establish connection to the database instance."""
        pass

    @abstractmethod
    def close(self) -> None:
        """Close client connections and release resources."""
        pass

    @abstractmethod
    def ping(self) -> float:
        """
        Execute a lightweight probe query to measure baseline network round-trip time (RTT).
        Returns round-trip latency in milliseconds.
        """
        pass

    # --------------------------------------------------------------------------
    # Database State & Schema Management
    # --------------------------------------------------------------------------
    @abstractmethod
    def clear_database(self) -> None:
        """Completely drop/delete all nodes, edges, and indexes to restore an empty state."""
        pass

    @abstractmethod
    def create_indexes(self) -> None:
        """Create primary key and secondary indexes on :Developer(id) and :Developer(developer_type)."""
        pass

    # --------------------------------------------------------------------------
    # Ingestion Workloads (W1)
    # --------------------------------------------------------------------------
    @abstractmethod
    def load_nodes(self, nodes_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of nodes into the database.
        Batch format: [{'id': int, 'name': str, 'developer_type': str}, ...]
        Returns the count of successfully inserted nodes.
        """
        pass

    @abstractmethod
    def load_edges(self, edges_batch: List[Dict[str, Any]]) -> int:
        """
        Insert a batch of directed edges into the database.
        Batch format: [{'source_id': int, 'target_id': int, 'relationship_type': str}, ...]
        Returns the count of successfully inserted edges.
        """
        pass

    # --------------------------------------------------------------------------
    # Read Workloads (W2 - W7)
    # --------------------------------------------------------------------------
    @abstractmethod
    def point_lookup(self, node_id: int) -> Optional[Dict[str, Any]]:
        """
        W2: Primary Key Point Lookup.
        Fetch single developer node by unique id.
        Returns {'id': int, 'name': str, 'developer_type': str} or None.
        """
        pass

    @abstractmethod
    def indexed_lookup(
        self, developer_type: str, min_id: int, max_id: int, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        W3: Secondary Index & Filter Lookup.
        Fetch up to `limit` developers where developer_type == $developer_type AND id in [min_id, max_id].
        Returns list of matching node dicts.
        """
        pass

    @abstractmethod
    def one_hop_traversal(self, start_node_id: int) -> List[Dict[str, Any]]:
        """
        W4: 1-Hop Traversal.
        Find all direct neighbors reachable via (d)-[:FOLLOWS]->(f).
        Returns list of neighbor node dicts [{'id': int, 'name': str}].
        """
        pass

    @abstractmethod
    def two_hop_traversal(self, start_node_id: int, limit: int = 100) -> List[int]:
        """
        W5: 2-Hop Traversal (Friends-of-Friends Neighborhood).
        Find distinct 2-hop neighbors reachable via (d)-[:FOLLOWS*2..2]->(f).
        Returns list of unique target node IDs (up to `limit`).
        """
        pass

    @abstractmethod
    def three_hop_traversal(self, start_node_id: int) -> int:
        """
        W6: 3-Hop Traversal Count.
        Count distinct 3-hop reachable nodes: COUNT(DISTINCT f) from (d)-[:FOLLOWS*3..3]->(f).
        Returns integer count.
        """
        pass

    @abstractmethod
    def aggregation_query(self) -> List[Dict[str, Any]]:
        """
        W7: Group-by Aggregation.
        Aggregate follower counts and developer counts grouped by developer_type.
        Returns list of summary dicts [{'developer_type': str, 'total_followers': int, 'total_developers': int}].
        """
        pass

    # --------------------------------------------------------------------------
    # Mutating / Concurrent Workload (W8)
    # --------------------------------------------------------------------------
    @abstractmethod
    def concurrent_mixed_step(
        self, read_ratio: float, random_node_id: int, new_edge_tuple: Tuple[int, int]
    ) -> bool:
        """
        W8: Mixed Read/Write atomic step.
        With probability `read_ratio`, execute W5 (2-hop read);
        otherwise, insert a new directed edge between `new_edge_tuple[0]` and `new_edge_tuple[1]`.
        Returns True on success, False on failure.
        """
        pass

    # --------------------------------------------------------------------------
    # Resource Footprint (W9)
    # --------------------------------------------------------------------------
    @abstractmethod
    def get_footprint(self) -> Dict[str, Any]:
        """
        W9: Observable Resource Footprint.
        Retrieve observable disk storage, memory, and database metrics where exposed by the platform.
        State 'not observable' for fields not exposed.
        """
        pass
