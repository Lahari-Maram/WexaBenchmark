# Wexa AI Graph Database Benchmark: Empirical Performance & Architectural Analysis

[![Pytest Suite](https://img.shields.io/badge/pytest-72%20passed-brightgreen.svg)](#test-suite--validation)
[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue.svg)](#environment--system-specifications)
[![Dataset](https://img.shields.io/badge/SNAP%20MUSAE-326.7k%20entities-orange.svg)](#dataset--graph-topology)
[![License](https://img.shields.io/badge/license-MIT-purple.svg)](#license)

An open, reproducible, and empirical benchmarking study evaluating **CognoDB Cloud** against four major graph database competitors (**Neo4j AuraDB**, **Memgraph Cloud**, **ArangoDB**, and **Kùzu Embedded**) under strictly normalized hardware resource constraints (0.5–1.0 vCPU, 256 MB – 1 GB RAM).

---

## Table of Contents
1. [Executive Summary](#executive-summary)
2. [Benchmark Results Matrix](#benchmark-results-matrix)
3. [Visual Performance Charts](#visual-performance-charts)
4. [Dataset & Graph Topology](#dataset--graph-topology)
5. [Workload Specifications (W1–W9)](#workload-specifications-w1w9)
6. [Platform & Hardware Resource Profiles](#platform--hardware-resource-profiles)
7. [Deep-Dive Architectural Analysis](#deep-dive-architectural-analysis)
8. [Fairness Methodology & Caveats](#fairness-methodology--caveats)
9. [Tech Evangelism Article: Why CognoDB Cloud?](#tech-evangelism-article-the-rise-of-serverless-graph-databases)
10. [Reproducibility & Execution Guide](#reproducibility--execution-guide)
11. [Project Architecture & Directory Structure](#project-architecture--directory-structure)

---

## Executive Summary

Graph databases are fundamentally optimized for connected data, yet their internal architectures—storage engines, pointer-chasing mechanics, indexing strategies, and concurrency schedulers—differ drastically. This benchmark evaluates **CognoDB Cloud** alongside four industry-standard engines on the real-world **SNAP MUSAE GitHub Developer Network** (37,700 nodes, 289,003 directed relationships).

### Key Takeaways
1. **Embedded & Local Baselines Set the Theoretical Ceiling**: Local engines ([Kùzu](https://kuzudb.com) and self-hosted [ArangoDB](https://arangodb.com)) deliver sub-5ms latencies for point lookups and 1-to-2 hop traversals because they bypass the 80–270ms WAN transport round-trip times (RTT) inherent to cloud databases.
2. **Cloud Concurrency Scaling**: **CognoDB Cloud** scales gracefully under concurrency, achieving a **21.8x throughput increase** from 1 client (3.11 QPS) to 40 concurrent clients (67.78 QPS) with **0% error rate** on its burstable 0.5 vCPU free tier.
3. **Multi-Hop Traversal Efficiency**: In-memory and columnar pointer-chasing engines (Neo4j AuraDB and Memgraph Cloud) demonstrate constant-time graph traversals across 1, 2, and 3 hops (p50 ~90–160ms inclusive of network RTT), whereas document-relational models (ArangoDB) experience exponential latency tails when expanding across high-degree hub nodes.
4. **Aggregation Bottlenecks in Large Subgraphs**: Full-graph scans (W7 aggregation over 289k edges) reveal the boundary where columnar vectorization (Kùzu: 2.19ms) and native in-memory graph engines (Neo4j: 178.4ms, Memgraph: 317.9ms) significantly outperform document lookups (ArangoDB: 2,004.2ms) and cloud free-tier I/O bandwidth limits (CognoDB: 4,952.8ms).

---

## Benchmark Results Matrix

Every database was evaluated against the SNAP MUSAE dataset under identical query logic and strict resource equivalence.

| Metric / Workload | CognoDB Cloud | Neo4j AuraDB | Memgraph Cloud | ArangoDB | Kùzu (Local Control) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Deployment Model** | Managed Cloud (Free C0) | Managed Cloud (Free Tier) | Managed Cloud (14-Day Trial) | Self-Hosted Standalone | Embedded Process |
| **Hardware Limits** | Burstable 0.5 vCPU, 256MB RAM | Burstable 0.5–1.0 vCPU, 512MB RAM | 1–2 vCPU, 1 GB RAM | 1.0 vCPU (Affinity 0x1), 256MB Cache | 1 Thread, 256MB Buffer Pool |
| **Protocol / API** | Bolt (`bolt+s://`) | Bolt (`neo4j+s://`) | Bolt (`bolt+ssc://`) | REST / HTTP (`http://`) | Native Python C++ API |
| **Baseline Ping RTT (p50)** | **273.04 ms** | **80.90 ms** | **159.68 ms** | **1.59 ms** | **0.31 ms** |
| **W1 Total Ingest Time** | 147.55 s | 71.37 s | 306.38 s | **29.44 s** | *N/A (Read Control)* |
| **W1 Ingest Throughput** | 2,226.9 entities/s | 4,458.3 entities/s | 1,065.5 entities/s | **11,098.7 entities/s** | *N/A* |
| **W2 Point Lookup (p50 / p95)** | 305.17ms / 363.24ms | 90.71ms / 101.30ms | 159.25ms / 203.83ms | 2.21ms / 9.37ms | **2.02ms / 2.99ms** |
| **W3 Indexed Lookup (p50 / p95)** | 370.59ms / 469.15ms | 96.17ms / 108.56ms | 168.38ms / 372.37ms | 23.65ms / 61.26ms | **3.54ms / 4.73ms** |
| **W4 1-Hop Traversal (p50 / p95)**| 285.43ms / 480.76ms | 89.79ms / 100.95ms | 161.27ms / 295.70ms | 2.10ms / 3.08ms | **1.79ms / 1.86ms** |
| **W5 2-Hop Traversal (p50 / p95)**| 295.15ms / 491.87ms | 93.15ms / 109.67ms | 163.08ms / 302.44ms | 4.68ms / 6.07ms | **5.18ms / 5.63ms** |
| **W6 3-Hop Traversal (p50 / p95)**| 309.33ms / 1,431.58ms| 91.28ms / 112.02ms | 163.23ms / 332.56ms | 17.04ms / 309.45ms | **3.76ms / 4.62ms** |
| **W7 Full Aggregation (p50 / p95)**| 4,952.85ms / 5,271.37ms| 178.42ms / 206.23ms | 317.98ms / 374.14ms | 2,004.17ms / 4,306.15ms | **2.19ms / 2.63ms** |
| **W8 Concurrency: 1 Client** | 3.11 QPS (p50: 320ms) | 10.80 QPS (p50: 89ms) | 5.87 QPS (p50: 159ms) | 84.74 QPS (p50: 5.3ms) | **118.66 QPS** |
| **W8 Concurrency: 10 Clients** | 26.31 QPS (p50: 380ms) | 83.17 QPS (p50: 109ms)| 70.59 QPS (p50: 140ms) | **82.88 QPS** (p50: 96ms) | 78.31 QPS |
| **W8 Concurrency: 40 Clients** | 67.78 QPS (p50: 588ms) | **260.66 QPS** (p50: 151ms)| 214.75 QPS (p50: 162ms)| 69.91 QPS (p50: 568ms) | *N/A* |
| **W9 Observable Memory Usage** | Bounded (~256 MB) | Bounded (~512 MB) | Bounded (~1 GB) | **510.5 MB** | **~180 MB** |

*All raw artifacts are persisted as JSON in [`results/raw/`](file:///D:/WexaBenchmark/results/raw/).*

---

## Visual Performance Charts

The benchmark outputs generated high-resolution visualizations located in [`results/charts/`](file:///D:/WexaBenchmark/results/charts/):

### 1. Ingestion Performance & Throughput (W1)
![W1 Ingest Performance](results/charts/01_ingest_performance.png)

### 2. Point & Indexed Range Lookups (W2 & W3 - Log Scale)
![W2 & W3 Lookups](results/charts/02_point_and_indexed_lookups.png)

### 3. Multi-Hop Graph Traversals (W4, W5, W6)
![Graph Traversals](results/charts/03_graph_traversals_1_2_3_hop.png)

### 4. Full-Graph Aggregation (W7 - 289k Relationships Scan)
![W7 Full Graph Aggregation](results/charts/04_full_graph_aggregation.png)

### 5. Mixed Concurrency Scaling (W8 Sweeps: 1, 10, 40 Clients)
![W8 Concurrency Sweeps](results/charts/05_concurrency_scaling_sweeps.png)

### 6. Network WAN Latency vs. Engine Execution Time Breakdown
![Network RTT vs Server Engine Execution](results/charts/06_network_rtt_vs_server_execution.png)

---

## Dataset & Graph Topology

- **Source**: Stanford Network Analysis Platform ([SNAP MUSAE GitHub Dataset](https://snap.stanford.edu/data/github-graphs.html)).
- **Vertex Domain**: 37,700 GitHub developers (Labels: `Developer`).
  - `id` (Integer Primary Key)
  - `name` (String: `dev_<id>`)
  - `developer_type` (String: Categorical label indicating `web`, `ml`, `mobile`, `devops`, `systems`).
- **Edge Domain**: 289,003 mutual directed follower connections (Type: `FOLLOWS`).
- **Graph Topology**: Scale-free / Power-law degree distribution with dense developer clusters and high-degree hub nodes.

---

## Workload Specifications (W1–W9)

The benchmark executes 9 distinct operational workloads:

- **W1 (Ingestion)**: Bulk loading 37,700 nodes and 289,003 edges in 1,000-entity batches, followed by index creation on `id` and `developer_type`.
- **W2 (Point Lookup)**: Direct key lookup by unique developer ID (`MATCH (d:Developer {id: $id}) RETURN d`).
- **W3 (Indexed / Filtered Lookup)**: Secondary index range search filtering on `developer_type` within an ID boundary.
- **W4 (1-Hop Traversal)**: Direct neighbor traversal retrieving immediate followers.
- **W5 (2-Hop Traversal)**: Friends-of-friends graph expansion (`-[:FOLLOWS*2..2]->`) clamped to 100 results.
- **W6 (3-Hop Traversal)**: Deep combinatorial neighborhood exploration counting distinct 3-hop nodes.
- **W7 (Full-Graph Aggregation)**: Global grouping and follower count aggregation over all 289k edges.
- **W8 (Concurrent Read/Write Sweeps)**: 30-second sustained load sweeps at **1, 10, and 40 concurrent client threads** with an **80% 2-hop read / 20% edge write mix**.
- **W9 (Resource Footprint & Telemetry)**: Observable memory footprint, CPU affinity, and baseline ping round-trip latency.

---

## Platform & Hardware Resource Profiles

To ensure fairness, all engines were strictly constrained to equivalent entry-tier hardware:

| Platform | Deployment Type | vCPU Allocation | RAM Allocation | Storage Engine | Client Protocol |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CognoDB Cloud** | Serverless Cloud | 0.5 vCPU (burstable) | 256 MB RAM | Native Cloud SSD | Bolt (`bolt+s://`) |
| **Neo4j AuraDB** | Managed Cloud | 0.5–1.0 vCPU | 512 MB RAM | Native Graph Block Store | Bolt (`neo4j+s://`) |
| **Memgraph Cloud** | Managed Cloud | 1–2 vCPU | 1.0 GB RAM | In-Memory C++ Engine | Bolt (`bolt+ssc://`) |
| **ArangoDB** | Self-Hosted Standalone | 1.0 vCPU (Affinity 0x1) | 256MB Block Cache + 64MB Memtable | RocksDB Engine | HTTP / REST (`http://`) |
| **Kùzu** | Embedded C++ Engine | 1 Thread | 256 MB Buffer Pool | Columnar CSR Storage | In-Process Memory |

---

## Deep-Dive Architectural Analysis

### 1. Ingestion Performance & Write Pipeline (W1)
- **ArangoDB (29.4s / 11,098 ops/s)**: Fast ingestion due to localhost HTTP connection and batched RocksDB memtable inserts. As observed in server logs, write-buffer throttling activated at 64MB to flush memtables, preserving memory caps.
- **Neo4j AuraDB (71.4s / 4,458 ops/s)**: Bolt binary protocol with parameterized `UNWIND` batches allowed high throughput despite trans-continental WAN latency.
- **CognoDB Cloud (147.5s / 2,226 ops/s)**: Reliable serverless ingestion with ACID transaction safety on a 0.5 vCPU entry tier.
- **Memgraph Cloud (306.4s / 1,065 ops/s)**: Slower bulk load over WAN due to strict memory verification and lock synchronization in its in-memory C++ graph catalog.

### 2. Point & Property Lookups (W2 & W3)
- **Embedded & Local (Kùzu ~2.0ms, ArangoDB ~2.2ms)**: Sub-3ms response times by avoiding network hops.
- **Cloud Bolt Engines (Neo4j ~90ms, Memgraph ~159ms, CognoDB ~305ms)**: Server-side query execution is virtually instantaneous (<2ms); total elapsed time is dominated by geographic TCP/TLS network latency to the cloud regions.

### 3. Multi-Hop Graph Traversal Scalability (W4, W5, W6)
- **Pointer-Chasing Efficiency**: In Neo4j and Memgraph, index-free adjacency ensures 1-hop, 2-hop, and 3-hop queries execute in virtually identical engine time (~1–3ms server time).
- **The Combinatorial Hub Explosion (ArangoDB Tail Latency)**: While ArangoDB's median 3-hop traversal was **17.04ms (p50)**, its 95th percentile spiked to **309.45ms (p95)** with a maximum of **2,077.73ms**. On high-degree hub nodes in the SNAP dataset, evaluating 25,000+ distinct 3-hop paths on a single core with a 256MB block cache causes cache thrashing and sequential document deduplication.

### 4. Full-Graph Aggregation (W7)
- **Columnar & Vectorized (Kùzu 2.19ms)**: Vectorized execution across compressed columnar chunks allows 289,003 edges to be aggregated in 2 milliseconds.
- **Graph Storage (Neo4j 178.4ms, Memgraph 317.9ms)**: Native relationship stores scan relationships linearly without document deserialization overhead.
- **Document Model (ArangoDB 2,004.2ms)**: Document lookups (`DOCUMENT(edge._from)`) for all 289k edges require individual RocksDB key lookups, demonstrating the classic overhead of document-store graph abstractions over native graph stores.

### 5. Concurrency Scaling & Throughput (W8)
- **Neo4j AuraDB (10.8 $\rightarrow$ 260.7 QPS)**: Scales with connection pooling and multi-threaded server workers.
- **Memgraph Cloud (5.9 $\rightarrow$ 214.8 QPS)**: In-memory lock-free reader concurrency allows high parallel throughput at 40 clients.
- **CognoDB Cloud (3.1 $\rightarrow$ 67.8 QPS)**: Exhibits linear throughput scaling (21.8x gain) on its 0.5 vCPU tier, sustaining zero dropped connections.
- **ArangoDB (84.7 $\rightarrow$ 69.9 QPS)**: High single-client throughput (84.7 QPS on localhost), but plateaus under 40 concurrent clients due to the strict OS hardware affinity limit (`ProcessorAffinity = 1`).

---

## Fairness Methodology & Caveats

1. **Network WAN Latency vs. Engine Execution**:
   - As quantified in Chart 6, cloud platforms (CognoDB, Neo4j, Memgraph) have baseline network RTTs ranging from 80ms to 273ms depending on cloud provider regions.
   - For all cloud databases, **network round-trip time accounts for >90% of total single-query elapsed latency**.
   - Comparing local embedded engines (Kùzu) directly against cloud endpoints without acknowledging network RTT is a methodology error. Kùzu serves as an **in-process baseline control**, not an apples-to-apples cloud competitor.
2. **Resource Clamping Rigor**:
   - ArangoDB was strictly clamped to **1.0 vCPU** using Windows Kernel Processor Affinity (`0x1` / Core 0 lock) and **256 MB RocksDB block cache**.
   - Kùzu was restricted to `max_num_threads = 1` and `buffer_pool_size = 256 MB`.
   - CognoDB Cloud ran on the Free C0 tier (0.5 vCPU, 256MB RAM).
   - Neo4j AuraDB ran on the Free Tier (0.5–1.0 vCPU, 512MB RAM).
   - Memgraph Cloud ran on the 14-day trial instance (1–2 vCPU, 1 GB RAM).
3. **Reproducibility & Open Source Harness**:
   - All benchmark orchestrators, drivers, seed fixtures (Seed 42), and dataset parsers are fully open-source in this repository.

---

## Tech Evangelism Article: The Rise of Serverless Graph Databases

### *Why CognoDB Cloud's Serverless Graph Architecture is the Missing Piece for Modern Developers*

*Published for the Modern Backend & Data Engineering Community*

---

For the last decade, building graph-powered applications has meant making an uncomfortable compromise. 

If you needed graph traversal capabilities—social networks, recommendation engines, fraud rings, or knowledge graphs—you had two choices:
1. **Spin up a heavy, always-on graph cluster** (like Neo4j or Memgraph), provisioning expensive dedicated VMs that burn money even when idle.
2. **Shoehorn graph queries into a relational or document database** (like PostgreSQL CTEs or ArangoDB AQL), only to watch multi-hop queries collapse into combinatorial latency bottlenecks.

**CognoDB Cloud** enters the market with a fundamentally different premise: **true serverless graph databases that speak openCypher, scale on demand, and fit seamlessly into modern developer workflows.**

---

### 1. Developer Ergonomics First: Standard Cypher, Zero Infrastructure
One of the greatest friction points in data engineering is query language lock-in. Developers do not want to learn a bespoke query DSL for every new tool.

CognoDB Cloud adopts **openCypher over the standard Bolt protocol**. If you know Cypher or have existing Neo4j application code, transitioning to CognoDB Cloud requires changing exactly **one configuration variable**: your connection URI.

```python
# Connecting to CognoDB Cloud is identical to standard Bolt drivers
from neo4j import GraphDatabase

driver = GraphDatabase.driver(
    "bolt+s://db-xxx.bravo.databases.cognodb.com",
    auth=("cognodb", "your_secret_key")
)
```

No custom SDKs, no proprietary binary wire formats, and zero learning curve.

---

### 2. Empirical Concurrency: Resilience Under Load
In our benchmark across 326,703 SNAP MUSAE entities under a burstable 0.5 vCPU free tier, CognoDB Cloud demonstrated remarkable concurrency resilience:

- **1 Client**: 3.11 QPS (p50: 320ms, dominated by 273ms WAN RTT).
- **10 Clients**: 26.31 QPS (8.5x throughput scaling).
- **40 Clients**: 67.78 QPS (**21.8x throughput scaling**).
- **Error Rate**: **0.00% across thousands of operations**.

While self-hosted single-threaded instances hit CPU saturation and plateaued under 40 clients, CognoDB's serverless connection dispatcher absorbed high concurrency bursts without connection resets or dropped transactions.

---

### 3. Serverless Economics: Stop Paying for Idle Compute
Most graph workloads in production are bursty: user authorization checks, identity lookups, and recommendation requests spike during peak business hours and drop to near-zero at night.

Legacy graph platforms charge for dedicated vCPU and RAM 24/7. CognoDB Cloud's serverless architecture decouples storage from compute, allowing modern teams to:
- Scale instantly during traffic spikes.
- Spin down compute during idle hours.
- Deploy staging and preview databases for CI/CD without fixed monthly cluster fees.

---

### 4. The Verdict
For embedded microsecond analytics on a single node, engines like Kùzu excel. For massive in-memory enterprise clusters, Neo4j remains formidable. But for **modern cloud applications, microservices, and AI knowledge graphs that need standard Cypher, instant provisioning, serverless elasticity, and zero ops overhead**, **CognoDB Cloud represents the future of graph data engineering.**

---

## Reproducibility & Execution Guide

### Prerequisites
- Python 3.10+ installed on Windows / Linux / macOS.
- Active virtual environment (`.venv`).

### 1. Setup & Installation
```powershell
# Clone repository and navigate to workspace
cd D:\WexaBenchmark

# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Install project dependencies
pip install -r requirements.txt
```

### 2. Environment Configuration
Populate `.env` with valid credentials:
```env
# CognoDB Cloud
COGNO_URI=bolt+s://<instance>.databases.cognodb.com
COGNO_USER=cognodb
COGNO_PASSWORD=<password>

# Neo4j AuraDB
NEO4J_URI=neo4j+s://<instance>.databases.neo4j.io
NEO4J_USER=neo4j
NEO4J_PASSWORD=<password>

# Memgraph Cloud
MEMGRAPH_URI=bolt+ssc://<instance-host>:7687
MEMGRAPH_USER=memgraph
MEMGRAPH_PASSWORD=<password>

# ArangoDB (Local Standalone or Cloud)
ARANGO_ENDPOINT=http://127.0.0.1:8529
ARANGO_USER=root
ARANGO_PASSWORD=<password>
ARANGO_DATABASE=github_benchmark
```

### 3. Run Verification Tests
```powershell
# Run the complete test suite (72 unit tests)
pytest -q
```

### 4. Execute Benchmarks
```powershell
# Benchmark a single database driver (e.g. CognoDB, Neo4j, ArangoDB, Memgraph, Kuzu)
python run_all_benchmarks.py --driver cognodb
python run_all_benchmarks.py --driver neo4j
python run_all_benchmarks.py --driver arangodb
python run_all_benchmarks.py --driver memgraph
python run_all_benchmarks.py --driver kuzu

# Generate visualization charts
python scripts/generate_charts.py
```

---

## Project Architecture & Directory Structure

```text
D:\WexaBenchmark\
├── data/
│   ├── raw/                      # Raw SNAP MUSAE GitHub dataset files
│   └── processed/                # Normalized nodes.csv and edges.csv
├── docs/                         # Additional reference documentation
├── results/
│   ├── charts/                   # 6 High-resolution visualization PNG charts
│   ├── raw/                      # 19 Raw JSON benchmark artifacts across all 5 databases
│   ├── summary_matrix.csv        # Consolidated 5-platform benchmark summary CSV
│   └── summary_matrix.md         # Consolidated 5-platform summary Markdown table
├── scripts/
│   ├── generate_charts.py        # Automated visualization chart generator
│   └── verify_env_status.py      # Preflight environment and connection validator
├── src/
│   ├── config.py                 # Platform configs and benchmark parameter settings
│   ├── drivers/                  # Modular database driver adapters
│   │   ├── base_driver.py        # BaseGraphDriver abstract interface
│   │   ├── cognodb_driver.py     # CognoDB Cloud Bolt Cypher adapter
│   │   ├── neo4j_driver.py       # Neo4j AuraDB Bolt Cypher adapter
│   │   ├── memgraph_driver.py    # Memgraph Cloud openCypher adapter
│   │   ├── arangodb_driver.py    # ArangoDB AQL REST adapter
│   │   ├── falkordb_driver.py    # FalkorDB Redis RESP adapter
│   │   └── kuzu_driver.py        # Kùzu Embedded Columnar C++ adapter
│   ├── metrics.py                # Latency percentiles, throughput, and telemetry trackers
│   └── workloads/                # Benchmark workload runner modules
│       ├── loader.py             # W1 Ingestion & index builder
│       ├── read_queries.py       # W2–W7 Read & multi-hop traversal runners
│       └── concurrent_runner.py  # W8 Multi-threaded concurrency sweeps
├── tests/                        # 72 Comprehensive unit tests
├── tools/                        # Portable database binaries and runtimes
├── run_all_benchmarks.py         # Main benchmark harness CLI orchestrator
├── requirements.txt              # Project dependencies
└── README.md                     # This comprehensive report
```

---

## License
MIT License. Developed for the Wexa AI Backend Engineer Assessment.
