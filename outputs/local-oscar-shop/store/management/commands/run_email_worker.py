import json
import time
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone
from store.email_worker import run_once


class Command(BaseCommand):
    help = "Render the durable outbox and run the original Post Office sending/retry command."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--interval", type=int, default=5)

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            state = {"checked_at": timezone.now().isoformat()}
            try:
                state.update(run_once(), healthy=True)
            except Exception as exc:
                state.update(healthy=False, error=f"{type(exc).__name__}: {exc}"[:250])
                self.stderr.write(state["error"])
                if options["once"]:
                    raise
            temporary = Path(settings.DATA_DIR) / f"email-worker-state.{os.getpid()}.tmp"
            temporary.write_text(json.dumps(state), encoding="utf-8")
            temporary.replace(Path(settings.DATA_DIR) / "email-worker-state.json")
            from store.operations import heartbeat
            heartbeat("email", state.get("healthy", False))
            if options["once"]:
                self.stdout.write(json.dumps(state))
                return
            time.sleep(max(1, options["interval"]))
