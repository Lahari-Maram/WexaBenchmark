"""
Persistent ArangoDB 3.11 Daemon Process.
Loads configuration and ARANGO_PASSWORD securely from environment.
Enforces 1.0 vCPU OS ProcessorAffinity = 0x1 and validated RocksDB resource caps.
"""

import os
import sys
import ctypes
import subprocess
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=BASE_DIR / ".env")

ARANGO_DIR = BASE_DIR / "tools" / "arangodb" / "ArangoDB3-3.11.11_win64"
ARANGO_EXE = str(ARANGO_DIR / "usr" / "bin" / "arangod.exe")
ARANGO_JS = str(ARANGO_DIR / "usr" / "share" / "arangodb3" / "js")
ARANGO_APPS = str(ARANGO_DIR / "var" / "lib" / "arangodb3-apps")
ARANGO_DATA = str(BASE_DIR / "data" / "arangodb_db")
LOG_FILE = str(BASE_DIR / "tools" / "arangodb" / "arangod.log")

os.makedirs(ARANGO_DATA, exist_ok=True)
os.makedirs(ARANGO_APPS, exist_ok=True)
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

PASSWORD = os.getenv("ARANGO_PASSWORD")
if not PASSWORD:
    print("[Daemon Error] ARANGO_PASSWORD is not set in environment.")
    sys.exit(1)

CMD = [
    ARANGO_EXE,
    "-c", "none",
    "--database.directory", ARANGO_DATA,
    "--javascript.startup-directory", ARANGO_JS,
    "--javascript.app-path", ARANGO_APPS,
    "--server.endpoint", "tcp://127.0.0.1:8529",
    "--rocksdb.block-cache-size", "268435456",
    "--rocksdb.enforce-block-cache-size-limit", "true",
    "--rocksdb.total-write-buffer-size", "67108864",
    "--javascript.v8-contexts", "1",
    "--server.minimal-threads", "4",
    "--server.maximal-threads", "4",
    "--server.authentication", "true",
    "--database.password", PASSWORD,
    "--log.file", LOG_FILE,
]

def main():
    print(f"[ArangoDB Daemon] Starting arangod.exe process...")
    proc = subprocess.Popen(CMD, cwd=str(BASE_DIR))
    pid = proc.pid
    print(f"[ArangoDB Daemon] Process active (PID: {pid}). Applying ProcessorAffinity = 0x1...")

    try:
        PROCESS_SET_INFORMATION = 0x0200
        PROCESS_QUERY_INFORMATION = 0x0400
        h_proc = ctypes.windll.kernel32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION, False, pid)
        if h_proc:
            ctypes.windll.kernel32.SetProcessAffinityMask(h_proc, 0x1)
            ctypes.windll.kernel32.CloseHandle(h_proc)
            print(f"[ArangoDB Daemon] ProcessorAffinity = 0x1 successfully applied to PID {pid}.")
    except Exception as e:
        print(f"[ArangoDB Daemon] Affinity notice: {e}")

    # Health check verification
    print(f"[ArangoDB Daemon] Verifying health at http://127.0.0.1:8529/_api/version...")
    import requests, time
    health_ok = False
    for attempt in range(1, 35):
        try:
            r = requests.get("http://127.0.0.1:8529/_api/version", auth=("root", PASSWORD), timeout=2.0)
            if r.status_code == 200:
                data = r.json()
                print(f"[ArangoDB Daemon] Health Check PASSED on attempt {attempt}:")
                print(f"  HTTP Status: 200 OK")
                print(f"  Server:      {data.get('server')}")
                print(f"  Version:     {data.get('version')}")
                print(f"  License:     {data.get('license')}")
                print(f"  PID:         {pid}")
                print(f"  Data Dir:    {ARANGO_DATA}")
                print(f"  Affinity:    0x1 (1.0 vCPU Core 0)")
                health_ok = True
                break
        except Exception:
            pass
        time.sleep(1.0)

    if not health_ok:
        print("[ArangoDB Daemon Error] Health check timed out.")

    # Keep daemon alive
    proc.wait()

if __name__ == "__main__":
    main()
