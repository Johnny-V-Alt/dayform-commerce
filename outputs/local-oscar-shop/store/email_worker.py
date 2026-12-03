"""Project lock/lifecycle only; native Post Office owns sending and retries."""
from contextlib import contextmanager
from pathlib import Path
import os

from django.conf import settings
from django.core.management import call_command
from store.notifications import queue_pending


@contextmanager
def delivery_lock():
    # Post Office's Windows FileLock uses a per-PID filename. Add a shared OS
    # lock so concurrent workers/manual runs cannot deliver the same queue.
    directory = Path(settings.DATA_DIR) / "locks"
    directory.mkdir(parents=True, exist_ok=True)
    handle = (directory / "email-delivery.guard").open("a+b")
    handle.seek(0, 2)
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    handle.seek(0)
    acquired = False
    try:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
        except (OSError, BlockingIOError):
            pass
        yield acquired
    finally:
        if acquired:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def run_once():
    with delivery_lock() as acquired:
        if not acquired:
            return {"busy": True, "rendered": 0}
        rendered = queue_pending()
        call_command("send_queued_mail", processes=1, lockfile=str(Path(settings.DATA_DIR) / "locks/post-office"), verbosity=0)
        return {"busy": False, "rendered": rendered}
