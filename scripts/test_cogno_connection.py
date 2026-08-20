"""
Safe connection verifier for CognoDB Cloud.
Establishes connection and performs a single lightweight ping query (RETURN 1).
Does not print passwords or modify database state.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.drivers.cognodb_driver import CognoDBDriver


def main():
    print("=" * 70)
    print(" CognoDB Cloud — Safe Connection Verification")
    print("=" * 70)
    
    driver = CognoDBDriver()
    try:
        print("[1/3] Initializing Bolt driver...")
        driver.connect()
        print("[2/3] Driver connected and authenticated successfully.")
        
        print("[3/3] Sending lightweight probe query ('RETURN 1 AS ping')...")
        rtt_ms = driver.ping()
        print(f"-> SUCCESS: Probe query returned in {rtt_ms:.2f} ms.")
        
    except Exception as e:
        print(f"-> FAILED: Could not connect to CognoDB Cloud: {e}")
    finally:
        driver.close()
        print("[Done] Connection closed cleanly.")
    print("=" * 70)


if __name__ == "__main__":
    main()
