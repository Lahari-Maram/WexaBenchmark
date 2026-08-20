"""
Statistical Metrics and Benchmark Analysis Engine.
Computes percentiles (p50, p90, p95, p99), mean, standard deviation, throughput (QPS),
and formats structured summaries for CSV and Markdown reporting.
"""

import math
from typing import Any, Dict, List, Optional


def compute_percentile(data: List[float], percentile: float) -> float:
    """
    Compute the specified percentile (0.0 to 100.0) of a sorted list of numbers
    using linear interpolation between closest ranks (standard method).
    """
    if not data:
        return 0.0
    if len(data) == 1:
        return float(data[0])

    sorted_data = sorted(data)
    n = len(sorted_data)
    rank = (percentile / 100.0) * (n - 1)
    lower_idx = int(math.floor(rank))
    upper_idx = int(math.ceil(rank))

    if lower_idx == upper_idx:
        return float(sorted_data[lower_idx])

    weight = rank - lower_idx
    interpolated = (1.0 - weight) * sorted_data[lower_idx] + weight * sorted_data[upper_idx]
    return float(interpolated)


def calculate_latencies_summary(
    latencies_ms: List[float],
    cold_latency_ms: Optional[float] = None,
    workload_name: str = ""
) -> Dict[str, Any]:
    """
    Calculate comprehensive statistical summary for a series of query latencies in milliseconds.
    """
    if not latencies_ms:
        return {
            "workload": workload_name,
            "count": 0,
            "min_ms": 0.0,
            "max_ms": 0.0,
            "mean_ms": 0.0,
            "std_ms": 0.0,
            "p50_ms": 0.0,
            "p90_ms": 0.0,
            "p95_ms": 0.0,
            "p99_ms": 0.0,
            "cold_latency_ms": round(cold_latency_ms, 4) if cold_latency_ms is not None else None,
            "qps": 0.0,
        }

    count = len(latencies_ms)
    min_val = min(latencies_ms)
    max_val = max(latencies_ms)
    mean_val = sum(latencies_ms) / count

    # Sample standard deviation (Bessel's correction if count > 1)
    if count > 1:
        variance = sum((x - mean_val) ** 2 for x in latencies_ms) / (count - 1)
        std_val = math.sqrt(variance)
    else:
        std_val = 0.0

    p50_val = compute_percentile(latencies_ms, 50.0)
    p90_val = compute_percentile(latencies_ms, 90.0)
    p95_val = compute_percentile(latencies_ms, 95.0)
    p99_val = compute_percentile(latencies_ms, 99.0)

    # QPS derived from mean latency
    qps = 1000.0 / mean_val if mean_val > 0 else 0.0

    return {
        "workload": workload_name,
        "count": count,
        "min_ms": round(min_val, 4),
        "max_ms": round(max_val, 4),
        "mean_ms": round(mean_val, 4),
        "std_ms": round(std_val, 4),
        "p50_ms": round(p50_val, 4),
        "p90_ms": round(p90_val, 4),
        "p95_ms": round(p95_val, 4),
        "p99_ms": round(p99_val, 4),
        "cold_latency_ms": round(cold_latency_ms, 4) if cold_latency_ms is not None else None,
        "qps": round(qps, 2),
    }


def calculate_ingest_summary(
    total_nodes: int,
    total_edges: int,
    nodes_load_time_s: float,
    edges_load_time_s: float,
    index_creation_time_s: float = 0.0
) -> Dict[str, Any]:
    """
    Compute data ingestion throughput and wall-clock summary.
    """
    total_time_s = nodes_load_time_s + edges_load_time_s + index_creation_time_s
    total_entities = total_nodes + total_edges

    nodes_per_sec = total_nodes / nodes_load_time_s if nodes_load_time_s > 0 else 0.0
    edges_per_sec = total_edges / edges_load_time_s if edges_load_time_s > 0 else 0.0
    entities_per_sec = total_entities / total_time_s if total_time_s > 0 else 0.0

    return {
        "total_nodes": total_nodes,
        "total_edges": total_edges,
        "total_entities": total_entities,
        "nodes_load_time_s": round(nodes_load_time_s, 4),
        "edges_load_time_s": round(edges_load_time_s, 4),
        "index_creation_time_s": round(index_creation_time_s, 4),
        "total_wall_clock_s": round(total_time_s, 4),
        "nodes_per_sec": round(nodes_per_sec, 2),
        "edges_per_sec": round(edges_per_sec, 2),
        "entities_per_sec": round(entities_per_sec, 2),
    }


def calculate_concurrency_summary(
    concurrency_clients: int,
    duration_seconds: float,
    successful_ops: int,
    failed_ops: int,
    read_latencies_ms: List[float],
    write_latencies_ms: List[float]
) -> Dict[str, Any]:
    """
    Compute sustained throughput and tail latencies for concurrent mixed read/write workloads.
    """
    total_ops = successful_ops + failed_ops
    throughput_qps = successful_ops / duration_seconds if duration_seconds > 0 else 0.0
    error_rate = (failed_ops / total_ops * 100.0) if total_ops > 0 else 0.0

    read_summary = calculate_latencies_summary(read_latencies_ms, workload_name="concurrent_reads")
    write_summary = calculate_latencies_summary(write_latencies_ms, workload_name="concurrent_writes")

    return {
        "concurrency_clients": concurrency_clients,
        "duration_seconds": round(duration_seconds, 2),
        "total_operations": total_ops,
        "successful_operations": successful_ops,
        "failed_operations": failed_ops,
        "error_rate_pct": round(error_rate, 4),
        "throughput_qps": round(throughput_qps, 2),
        "read_p50_ms": read_summary["p50_ms"],
        "read_p95_ms": read_summary["p95_ms"],
        "read_mean_ms": read_summary["mean_ms"],
        "write_p50_ms": write_summary["p50_ms"],
        "write_p95_ms": write_summary["p95_ms"],
        "write_mean_ms": write_summary["mean_ms"],
    }
