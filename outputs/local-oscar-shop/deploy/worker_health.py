"""Process health probe shared by Compose workers."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

data = json.loads((Path(os.environ["STOREFRONT_DATA_DIR"]) / f"{sys.argv[1]}-health.json").read_text())
age = (datetime.now(timezone.utc) - datetime.fromisoformat(data["checked_at"])).total_seconds()
sys.exit(0 if data["healthy"] and 0 <= age < 100 else 1)
