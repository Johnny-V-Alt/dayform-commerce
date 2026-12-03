"""Daily encrypted rehearsal backups, supervised with the web and workers."""
from datetime import datetime, timezone
import json
import os
import sys
import time
from common import APP, ROOT, RUNTIME, EVIDENCE, PYTHON, environment, run, write_json
sys.path.insert(0, str(APP))
from store.operations import report_health

interval = max(60, int(os.environ.get("REHEARSAL_BACKUP_INTERVAL", "86400")))
last = RUNTIME / "backup-schedule.json"
if last.exists():
    next_run = float(json.loads(last.read_text())["next_run_epoch"])
else:
    next_run = time.time() + 15
while True:
    if time.time() >= next_run:
        try:
            run([PYTHON, ROOT / "backup_restore.py", "backup"], env=environment(), output=EVIDENCE / "scheduled-backup.log")
            succeeded = True
            next_run = time.time() + interval
        except Exception:
            succeeded = False
            next_run = time.time() + 300
        write_json(last, {"healthy": succeeded, "last_run": datetime.now(timezone.utc).isoformat(), "next_run_epoch": next_run,
                          "next_run_at": datetime.fromtimestamp(next_run, timezone.utc).isoformat(), "interval_seconds": interval})
        report_health("backup", succeeded)
    time.sleep(5)
