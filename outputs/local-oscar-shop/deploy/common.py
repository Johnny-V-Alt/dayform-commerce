"""Shared deployment helpers. Secrets are loaded from ignored files, not argv."""
from pathlib import Path
import json
import os
import subprocess
import sys
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
APP = ROOT.parent
RUNTIME = ROOT / ".runtime"
PYTHON = sys.executable
EVIDENCE = APP / "evidence/production"
EVIDENCE.mkdir(parents=True, exist_ok=True)


def environment(database=None):
    values = {key: value for key, value in dotenv_values(RUNTIME / "rehearsal.env").items() if value is not None}
    result = {**os.environ, **values, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    if database:
        from urllib.parse import urlsplit, urlunsplit
        parsed = urlsplit(result["DATABASE_URL"])
        result["DATABASE_URL"] = urlunsplit(parsed._replace(path="/" + database))
    return result


def run(arguments, env=None, output=None):
    options = dict(cwd=APP, env=env, text=True, encoding="utf-8", errors="replace")
    if output:
        # Native Windows daemon launchers can leave inherited PIPE handles
        # open in a child. A file avoids waiting for that child's lifetime.
        with Path(output).open("w", encoding="utf-8") as log:
            completed = subprocess.run([str(arg) for arg in arguments], stdout=log, stderr=subprocess.STDOUT, **options)
    else:
        completed = subprocess.run([str(arg) for arg in arguments], capture_output=True, **options)
    if completed.returncode:
        # Avoid printing fixture contents or connection credentials on failure.
        raise RuntimeError(f"{Path(str(arguments[0])).name} exited {completed.returncode}; log: {output or 'captured output'}")
    return completed.stdout or ""


def manage(*arguments, env=None, output=None):
    return run([PYTHON, "-X", "utf8", APP / "manage.py", *arguments], env=env or environment(), output=output)


def pg_tool(name):
    return RUNTIME / "tools/postgres-17.12/pgsql/bin" / (name + (".exe" if os.name == "nt" else ""))


def restic_tool():
    return next((RUNTIME / "tools/restic-0.20.0").glob("*.exe"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)
