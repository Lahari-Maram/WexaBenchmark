"""
Safe Environment and Driver Readiness Inspector.
Inspects configuration presence for CognoDB and all competitor platforms without printing secrets.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import config, ENV_PATH


def mask_uri(uri: str) -> str:
    if not uri:
        return "NOT_SET"
    if "<" in uri:
        return "TEMPLATE_PLACEHOLDER"
    if "@" in uri:
        return uri.split("@")[0].split(":")[0] + "://***@" + uri.split("@")[-1]
    if len(uri) > 20:
        return uri[:10] + "..." + uri[-8:]
    return "***"


def main():
    print("=" * 80)
    print(" WEXA AI GRAPH BENCHMARK — PLATFORM CONFIGURATION & READINESS STATUS")
    print("=" * 80)
    print(f".env File Location: {ENV_PATH}")
    print(f".env File Present:  {ENV_PATH.exists()}\n")

    platforms = [
        ("CognoDB Cloud (Baseline)", config.cogno.is_configured, mask_uri(config.cogno.uri or ""), config.cogno.user),
        ("Neo4j AuraDB", config.neo4j.is_configured, mask_uri(config.neo4j.uri or ""), config.neo4j.user),
        ("Memgraph Cloud", config.memgraph.is_configured, mask_uri(config.memgraph.uri or ""), config.memgraph.user),
        ("FalkorDB Cloud", config.falkordb.is_configured, mask_uri(config.falkordb.host or ""), f"port={config.falkordb.port}"),
        ("ArangoDB / ArangoGraph", config.arango.is_configured, mask_uri(config.arango.endpoint or ""), config.arango.user),
        ("Kùzu (Local Control)", config.kuzu.is_configured, str(config.kuzu.database_path), "1 thread / 256MB"),
    ]

    for name, is_ready, masked_endpoint, extra in platforms:
        status_tag = "[READY / CONFIGURED]" if is_ready else "[NOT CONFIGURED]"
        print(f"{name:<26} {status_tag:<22} Endpoint: {masked_endpoint:<22} Info: {extra}")

    print("=" * 80)


if __name__ == "__main__":
    main()
