"""
Visualization Chart Generator for Wexa Graph Database Benchmark.
Reads directly from results/raw/*.json and generates publication-grade charts in results/charts/.
"""

import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

# Set style
plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")
plt.rcParams["font.sans-serif"] = "Segoe UI, Arial, DejaVu Sans, Helvetica"
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["axes.titlesize"] = 14
plt.rcParams["axes.titleweight"] = "bold"
plt.rcParams["axes.labelsize"] = 12
plt.rcParams["axes.labelweight"] = "bold"
plt.rcParams["xtick.labelsize"] = 10
plt.rcParams["ytick.labelsize"] = 10
plt.rcParams["figure.titlesize"] = 16
plt.rcParams["figure.titleweight"] = "bold"

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "results" / "raw"
CHARTS_DIR = BASE_DIR / "results" / "charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

# Load raw JSONs
def load_json(filename: str):
    path = RAW_DIR / filename
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

cogno = load_json("cognodb_cloud_full.json")
neo4j = load_json("neo4j_auradb_full.json")
kuzu = load_json("kùzu_local_control_full.json")
arango = load_json("arangodb_full.json")
memgraph = load_json("memgraph_cloud_full.json")

# Harmonious color palette
COLORS = {
    "CognoDB Cloud": "#6366F1",       # Indigo
    "Neo4j AuraDB": "#3B82F6",        # Blue
    "Memgraph Cloud": "#EC4899",      # Pink/Magenta
    "ArangoDB": "#F59E0B",            # Amber
    "Kùzu (Local Control)": "#10B981" # Emerald Green
}

# ------------------------------------------------------------------------------
# Chart 1: W1 Ingest Throughput and Wall-Clock Time
# ------------------------------------------------------------------------------
def plot_chart_1_ingest():
    platforms = ["ArangoDB", "Neo4j AuraDB", "CognoDB Cloud", "Memgraph Cloud"]
    wall_times = [
        arango.get("ingest", {}).get("total_wall_clock_s", 0),
        neo4j.get("ingest", {}).get("total_wall_clock_s", 0),
        cogno.get("ingest", {}).get("total_wall_clock_s", 0),
        memgraph.get("ingest", {}).get("total_wall_clock_s", 0),
    ]
    throughputs = [
        arango.get("ingest", {}).get("entities_per_sec", 0),
        neo4j.get("ingest", {}).get("entities_per_sec", 0),
        cogno.get("ingest", {}).get("entities_per_sec", 0),
        memgraph.get("ingest", {}).get("entities_per_sec", 0),
    ]
    colors = [COLORS[p] for p in platforms]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6), dpi=300)

    # Subplot 1: Wall Clock Ingest Time (Lower is Better)
    bars1 = ax1.bar(platforms, wall_times, color=colors, edgecolor="black", alpha=0.85, width=0.55)
    ax1.set_ylabel("Total Wall-Clock Time (seconds)")
    ax1.set_title("W1: Total Ingest Time (326,703 Entities)\n(Lower is Better)")
    ax1.grid(axis="y", linestyle="--", alpha=0.7)
    for bar in bars1:
        yval = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2.0, yval + 5, f"{yval:.1f}s", ha="center", va="bottom", fontweight="bold")
    ax1.set_ylim(0, max(wall_times) * 1.15)

    # Subplot 2: Ingestion Throughput (Higher is Better)
    bars2 = ax2.bar(platforms, throughputs, color=colors, edgecolor="black", alpha=0.85, width=0.55)
    ax2.set_ylabel("Ingest Throughput (Entities / sec)")
    ax2.set_title("W1: Ingest Throughput\n(Higher is Better)")
    ax2.grid(axis="y", linestyle="--", alpha=0.7)
    for bar in bars2:
        yval = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2.0, yval + 300, f"{yval:,.0f}/s", ha="center", va="bottom", fontweight="bold")
    ax2.set_ylim(0, max(throughputs) * 1.15)

    plt.suptitle("Workload 1: Bulk Ingestion & Index Creation Benchmark (SNAP MUSAE Dataset)", fontsize=15, fontweight="bold")
    plt.tight_layout()
    out_file = CHARTS_DIR / "01_ingest_performance.png"
    plt.savefig(out_file)
    plt.close()
    print(f"[Chart] Saved -> {out_file}")

# ------------------------------------------------------------------------------
# Chart 2: W2 & W3 Lookups Comparison (p50 & p95)
# ------------------------------------------------------------------------------
def plot_chart_2_lookups():
    platforms = ["Kùzu (Local Control)", "ArangoDB", "Neo4j AuraDB", "Memgraph Cloud", "CognoDB Cloud"]
    
    w2_p50 = [kuzu["reads"]["w2_point_lookup"]["p50_ms"], arango["reads"]["w2_point_lookup"]["p50_ms"], neo4j["reads"]["w2_point_lookup"]["p50_ms"], memgraph["reads"]["w2_point_lookup"]["p50_ms"], cogno["reads"]["w2_point_lookup"]["p50_ms"]]
    w2_p95 = [kuzu["reads"]["w2_point_lookup"]["p95_ms"], arango["reads"]["w2_point_lookup"]["p95_ms"], neo4j["reads"]["w2_point_lookup"]["p95_ms"], memgraph["reads"]["w2_point_lookup"]["p95_ms"], cogno["reads"]["w2_point_lookup"]["p95_ms"]]
    
    w3_p50 = [kuzu["reads"]["w3_indexed_lookup"]["p50_ms"], arango["reads"]["w3_indexed_lookup"]["p50_ms"], neo4j["reads"]["w3_indexed_lookup"]["p50_ms"], memgraph["reads"]["w3_indexed_lookup"]["p50_ms"], cogno["reads"]["w3_indexed_lookup"]["p50_ms"]]
    w3_p95 = [kuzu["reads"]["w3_indexed_lookup"]["p95_ms"], arango["reads"]["w3_indexed_lookup"]["p95_ms"], neo4j["reads"]["w3_indexed_lookup"]["p95_ms"], memgraph["reads"]["w3_indexed_lookup"]["p95_ms"], cogno["reads"]["w3_indexed_lookup"]["p95_ms"]]

    x = np.arange(len(platforms))
    width = 0.35

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6), dpi=300)

    # Subplot 1: W2 Point Lookup
    rects1 = ax1.bar(x - width/2, w2_p50, width, label="p50 Latency", color="#6366F1", alpha=0.85, edgecolor="black")
    rects2 = ax1.bar(x + width/2, w2_p95, width, label="p95 Latency", color="#F59E0B", alpha=0.85, edgecolor="black")
    ax1.set_ylabel("Latency (ms) - Log Scale")
    ax1.set_yscale("log")
    ax1.set_title("W2: Point Lookup Latency\n(Lower is Better)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(platforms, rotation=20, ha="right")
    ax1.legend(loc="upper left")
    ax1.grid(True, which="both", ls="--", alpha=0.5)

    for r in rects1:
        h = r.get_height()
        ax1.text(r.get_x() + r.get_width()/2., h * 1.15, f"{h:.1f}", ha="center", va="bottom", fontsize=8, fontweight="bold")
    for r in rects2:
        h = r.get_height()
        ax1.text(r.get_x() + r.get_width()/2., h * 1.15, f"{h:.1f}", ha="center", va="bottom", fontsize=8, fontweight="bold")

    # Subplot 2: W3 Indexed Lookup
    rects3 = ax2.bar(x - width/2, w3_p50, width, label="p50 Latency", color="#3B82F6", alpha=0.85, edgecolor="black")
    rects4 = ax2.bar(x + width/2, w3_p95, width, label="p95 Latency", color="#EC4899", alpha=0.85, edgecolor="black")
    ax2.set_ylabel("Latency (ms) - Log Scale")
    ax2.set_yscale("log")
    ax2.set_title("W3: Filtered / Indexed Range Lookup Latency\n(Lower is Better)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(platforms, rotation=20, ha="right")
    ax2.legend(loc="upper left")
    ax2.grid(True, which="both", ls="--", alpha=0.5)

    for r in rects3:
        h = r.get_height()
        ax2.text(r.get_x() + r.get_width()/2., h * 1.15, f"{h:.1f}", ha="center", va="bottom", fontsize=8, fontweight="bold")
    for r in rects4:
        h = r.get_height()
        ax2.text(r.get_x() + r.get_width()/2., h * 1.15, f"{h:.1f}", ha="center", va="bottom", fontsize=8, fontweight="bold")

    plt.suptitle("Workloads 2 & 3: Direct Key & Filtered Range Lookup Latencies (Log Scale)", fontsize=15, fontweight="bold")
    plt.tight_layout()
    out_file = CHARTS_DIR / "02_point_and_indexed_lookups.png"
    plt.savefig(out_file)
    plt.close()
    print(f"[Chart] Saved -> {out_file}")

# ------------------------------------------------------------------------------
# Chart 3: W4, W5, W6 Multi-Hop Traversals
# ------------------------------------------------------------------------------
def plot_chart_3_traversals():
    platforms = ["Kùzu (Local Control)", "ArangoDB", "Neo4j AuraDB", "Memgraph Cloud", "CognoDB Cloud"]
    
    w4_p50 = [kuzu["reads"]["w4_1hop_traversal"]["p50_ms"], arango["reads"]["w4_1hop_traversal"]["p50_ms"], neo4j["reads"]["w4_1hop_traversal"]["p50_ms"], memgraph["reads"]["w4_1hop_traversal"]["p50_ms"], cogno["reads"]["w4_1hop_traversal"]["p50_ms"]]
    w5_p50 = [kuzu["reads"]["w5_2hop_traversal"]["p50_ms"], arango["reads"]["w5_2hop_traversal"]["p50_ms"], neo4j["reads"]["w5_2hop_traversal"]["p50_ms"], memgraph["reads"]["w5_2hop_traversal"]["p50_ms"], cogno["reads"]["w5_2hop_traversal"]["p50_ms"]]
    w6_p50 = [kuzu["reads"]["w6_3hop_traversal"]["p50_ms"], arango["reads"]["w6_3hop_traversal"]["p50_ms"], neo4j["reads"]["w6_3hop_traversal"]["p50_ms"], memgraph["reads"]["w6_3hop_traversal"]["p50_ms"], cogno["reads"]["w6_3hop_traversal"]["p50_ms"]]

    x = np.arange(len(platforms))
    width = 0.25

    fig, ax = plt.subplots(figsize=(14, 7), dpi=300)

    rects1 = ax.bar(x - width, w4_p50, width, label="W4: 1-Hop p50", color="#10B981", alpha=0.85, edgecolor="black")
    rects2 = ax.bar(x, w5_p50, width, label="W5: 2-Hop p50", color="#3B82F6", alpha=0.85, edgecolor="black")
    rects3 = ax.bar(x + width, w6_p50, width, label="W6: 3-Hop p50", color="#EC4899", alpha=0.85, edgecolor="black")

    ax.set_ylabel("p50 Latency (ms) - Log Scale")
    ax.set_yscale("log")
    ax.set_title("Workloads 4, 5 & 6: 1-Hop, 2-Hop, and 3-Hop Graph Traversal Latency Comparison", pad=15)
    ax.set_xticks(x)
    ax.set_xticklabels(platforms, fontsize=11, fontweight="bold")
    ax.legend(loc="upper left", frameon=True, fontsize=11)
    ax.grid(True, which="both", ls="--", alpha=0.5)

    for r in list(rects1) + list(rects2) + list(rects3):
        h = r.get_height()
        ax.text(r.get_x() + r.get_width()/2., h * 1.15, f"{h:.1f}ms", ha="center", va="bottom", fontsize=8, fontweight="bold")

    plt.tight_layout()
    out_file = CHARTS_DIR / "03_graph_traversals_1_2_3_hop.png"
    plt.savefig(out_file)
    plt.close()
    print(f"[Chart] Saved -> {out_file}")

# ------------------------------------------------------------------------------
# Chart 4: W7 Full-Graph Aggregation
# ------------------------------------------------------------------------------
def plot_chart_4_aggregation():
    platforms = ["Kùzu (Local Control)", "Neo4j AuraDB", "Memgraph Cloud", "ArangoDB", "CognoDB Cloud"]
    p50_times = [
        kuzu["reads"]["w7_aggregation"]["p50_ms"],
        neo4j["reads"]["w7_aggregation"]["p50_ms"],
        memgraph["reads"]["w7_aggregation"]["p50_ms"],
        arango["reads"]["w7_aggregation"]["p50_ms"],
        cogno["reads"]["w7_aggregation"]["p50_ms"],
    ]
    p95_times = [
        kuzu["reads"]["w7_aggregation"]["p95_ms"],
        neo4j["reads"]["w7_aggregation"]["p95_ms"],
        memgraph["reads"]["w7_aggregation"]["p95_ms"],
        arango["reads"]["w7_aggregation"]["p95_ms"],
        cogno["reads"]["w7_aggregation"]["p95_ms"],
    ]

    x = np.arange(len(platforms))
    width = 0.35

    fig, ax = plt.subplots(figsize=(13, 6), dpi=300)

    rects1 = ax.bar(x - width/2, p50_times, width, label="p50 Latency (ms)", color="#6366F1", alpha=0.85, edgecolor="black")
    rects2 = ax.bar(x + width/2, p95_times, width, label="p95 Latency (ms)", color="#F59E0B", alpha=0.85, edgecolor="black")

    ax.set_ylabel("Execution Time (ms) - Log Scale")
    ax.set_yscale("log")
    ax.set_title("Workload 7: Full-Graph Aggregation / Group-By (289,003 Relationships Scan)", pad=15)
    ax.set_xticks(x)
    ax.set_xticklabels(platforms, fontsize=11, fontweight="bold")
    ax.legend(loc="upper left", frameon=True, fontsize=11)
    ax.grid(True, which="both", ls="--", alpha=0.5)

    for r in list(rects1) + list(rects2):
        h = r.get_height()
        ax.text(r.get_x() + r.get_width()/2., h * 1.15, f"{h:,.1f}ms", ha="center", va="bottom", fontsize=8, fontweight="bold")

    plt.tight_layout()
    out_file = CHARTS_DIR / "04_full_graph_aggregation.png"
    plt.savefig(out_file)
    plt.close()
    print(f"[Chart] Saved -> {out_file}")

# ------------------------------------------------------------------------------
# Chart 5: W8 Concurrency Sweeps Scaling (1, 10, 40 Clients)
# ------------------------------------------------------------------------------
def plot_chart_5_concurrency():
    clients = [1, 10, 40]
    
    cogno_qps = [cogno["concurrency"][0]["throughput_qps"], cogno["concurrency"][1]["throughput_qps"], cogno["concurrency"][2]["throughput_qps"]]
    neo4j_qps = [neo4j["concurrency"][0]["throughput_qps"], neo4j["concurrency"][1]["throughput_qps"], neo4j["concurrency"][2]["throughput_qps"]]
    memgraph_qps = [memgraph["concurrency"][0]["throughput_qps"], memgraph["concurrency"][1]["throughput_qps"], memgraph["concurrency"][2]["throughput_qps"]]
    arango_qps = [arango["concurrency"][0]["throughput_qps"], arango["concurrency"][1]["throughput_qps"], arango["concurrency"][2]["throughput_qps"]]
    kuzu_qps = [kuzu["concurrency"][0]["throughput_qps"], kuzu["concurrency"][1]["throughput_qps"]] # 1 and 10 clients

    fig, ax = plt.subplots(figsize=(13, 7), dpi=300)

    ax.plot(clients, neo4j_qps, marker="o", linewidth=2.5, markersize=8, label="Neo4j AuraDB (Cloud Free)", color=COLORS["Neo4j AuraDB"])
    ax.plot(clients, memgraph_qps, marker="s", linewidth=2.5, markersize=8, label="Memgraph Cloud (Trial)", color=COLORS["Memgraph Cloud"])
    ax.plot(clients, arango_qps, marker="^", linewidth=2.5, markersize=8, label="ArangoDB (Local Standalone, 1-core)", color=COLORS["ArangoDB"])
    ax.plot(clients, cogno_qps, marker="D", linewidth=2.5, markersize=8, label="CognoDB Cloud (Free C0, 0.5 vCPU)", color=COLORS["CognoDB Cloud"])
    ax.plot([1, 10], kuzu_qps, marker="x", linewidth=2.5, markersize=8, linestyle="--", label="Kùzu (Local Control, 1-thread)", color=COLORS["Kùzu (Local Control)"])

    ax.set_xlabel("Concurrent Client Workers")
    ax.set_ylabel("Mixed Read/Write Throughput (QPS)")
    ax.set_title("Workload 8: Concurrent Throughput Scaling (80% 2-Hop Read / 20% Edge Write Mix)", pad=15)
    ax.set_xticks(clients)
    ax.legend(loc="upper left", frameon=True, fontsize=11)
    ax.grid(True, ls="--", alpha=0.7)

    # Annotate points
    for c, q in zip(clients, neo4j_qps):
        ax.annotate(f"{q:.1f}", (c, q), textcoords="offset points", xytext=(0,8), ha="center", fontsize=9, fontweight="bold", color=COLORS["Neo4j AuraDB"])
    for c, q in zip(clients, memgraph_qps):
        ax.annotate(f"{q:.1f}", (c, q), textcoords="offset points", xytext=(0,8), ha="center", fontsize=9, fontweight="bold", color=COLORS["Memgraph Cloud"])
    for c, q in zip(clients, arango_qps):
        ax.annotate(f"{q:.1f}", (c, q), textcoords="offset points", xytext=(0,-15), ha="center", fontsize=9, fontweight="bold", color=COLORS["ArangoDB"])
    for c, q in zip(clients, cogno_qps):
        ax.annotate(f"{q:.1f}", (c, q), textcoords="offset points", xytext=(0,8), ha="center", fontsize=9, fontweight="bold", color=COLORS["CognoDB Cloud"])

    plt.tight_layout()
    out_file = CHARTS_DIR / "05_concurrency_scaling_sweeps.png"
    plt.savefig(out_file)
    plt.close()
    print(f"[Chart] Saved -> {out_file}")

# ------------------------------------------------------------------------------
# Chart 6: Network RTT vs Server Execution Time
# ------------------------------------------------------------------------------
def plot_chart_6_network_vs_engine():
    platforms = ["Kùzu (Local Control)", "ArangoDB", "Neo4j AuraDB", "Memgraph Cloud", "CognoDB Cloud"]
    rtts = [
        kuzu["reads"]["network_telemetry"]["p50_rtt_ms"],
        arango["reads"]["network_telemetry"]["p50_rtt_ms"],
        neo4j["reads"]["network_telemetry"]["p50_rtt_ms"],
        memgraph["reads"]["network_telemetry"]["p50_rtt_ms"],
        cogno["reads"]["network_telemetry"]["p50_rtt_ms"],
    ]
    w4_p50 = [
        kuzu["reads"]["w4_1hop_traversal"]["p50_ms"],
        arango["reads"]["w4_1hop_traversal"]["p50_ms"],
        neo4j["reads"]["w4_1hop_traversal"]["p50_ms"],
        memgraph["reads"]["w4_1hop_traversal"]["p50_ms"],
        cogno["reads"]["w4_1hop_traversal"]["p50_ms"],
    ]
    
    # Server execution time = Total W4 latency - Ping RTT
    server_times = [max(0.1, round(tot - rtt, 2)) for tot, rtt in zip(w4_p50, rtts)]

    x = np.arange(len(platforms))
    width = 0.55

    fig, ax = plt.subplots(figsize=(13, 7), dpi=300)

    b1 = ax.bar(platforms, rtts, width, label="Network Transport / WAN Round-Trip Time (RTT)", color="#EF4444", alpha=0.85, edgecolor="black")
    b2 = ax.bar(platforms, server_times, width, bottom=rtts, label="Database Engine Computation Time", color="#3B82F6", alpha=0.85, edgecolor="black")

    ax.set_ylabel("Total End-to-End Latency (ms) - W4 1-Hop Traversal")
    ax.set_title("Architectural Analysis: Network WAN Latency vs. Database Engine Execution Time", pad=15)
    ax.legend(loc="upper left", frameon=True, fontsize=11)
    ax.grid(axis="y", ls="--", alpha=0.7)

    for i, (tot, rtt, srv) in enumerate(zip(w4_p50, rtts, server_times)):
        ax.text(i, tot + 5, f"Total: {tot:.1f}ms\n(RTT: {rtt:.1f}ms)", ha="center", va="bottom", fontsize=9, fontweight="bold")

    plt.tight_layout()
    out_file = CHARTS_DIR / "06_network_rtt_vs_server_execution.png"
    plt.savefig(out_file)
    plt.close()
    print(f"[Chart] Saved -> {out_file}")

def main():
    plot_chart_1_ingest()
    plot_chart_2_lookups()
    plot_chart_3_traversals()
    plot_chart_4_aggregation()
    plot_chart_5_concurrency()
    plot_chart_6_network_vs_engine()
    print("\nAll 6 benchmark visualization charts generated successfully in results/charts/.")

if __name__ == "__main__":
    main()
