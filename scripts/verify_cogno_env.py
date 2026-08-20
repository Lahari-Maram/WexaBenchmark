"""
Read-only checker for CognoDB environment configuration status.
Does not print secrets or passwords.
"""

import sys
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import config

env_file = BASE_DIR / ".env"
print(f"ENV_FILE_EXISTS: {env_file.exists()}")
print(f"COGNO_IS_CONFIGURED: {config.cogno.is_configured}")

if config.cogno.is_configured:
    uri = config.cogno.uri or ""
    if "@" in uri:
        masked_uri = "bolt+s://***@" + uri.split("@")[-1]
    elif len(uri) > 15:
        masked_uri = uri[:10] + "..." + uri[-8:]
    else:
        masked_uri = "***"
    print(f"COGNO_URI (MASKED): {masked_uri}")
    print(f"COGNO_USER: {config.cogno.user}")
    print(f"COGNO_DATABASE: {config.cogno.database}")
else:
    print("COGNO_STATUS: NOT_CONFIGURED (Check .env file)")
