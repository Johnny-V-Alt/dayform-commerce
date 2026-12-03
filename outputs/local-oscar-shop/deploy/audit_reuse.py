"""Report exact copies separately from adapted configuration and dependencies."""
import difflib
import hashlib
import json
from pathlib import Path
from common import APP, ROOT, EVIDENCE, write_json

upstream = ROOT / "vendor/cookiecutter-django/template"
copied = [
    ("compose/production/django/entrypoint", "deploy/linux/entrypoint"),
    ("compose/production/postgres/maintenance/backup", "deploy/linux/maintenance/backup"),
    ("compose/production/postgres/maintenance/_sourced/constants.sh", "deploy/linux/maintenance/_sourced/constants.sh"),
    ("compose/production/postgres/maintenance/_sourced/messages.sh", "deploy/linux/maintenance/_sourced/messages.sh"),
]
adapted = [
    ("compose/production/django/Dockerfile", "deploy/linux/Dockerfile"),
    ("compose/production/django/start", "deploy/linux/start"),
    ("docker-compose.production.yml", "deploy/compose.yml"),
    ("config/settings/production.py", "shop/settings_production.py"),
    ("compose/production/traefik/traefik.yml", "deploy/render_proxy.py"),
    ("compose/production/nginx/default.conf", "deploy/render_proxy.py"),
]
report = {"upstream_commit": "45baa3dc901c81fc9981e1759be74c4df6f65345", "unchanged": [], "adapted": []}
for group, pairs in [("unchanged", copied), ("adapted", adapted)]:
    for source, target in pairs:
        original = (upstream / source).read_text(encoding="utf-8")
        current = (APP / target).read_text(encoding="utf-8")
        if group == "unchanged":
            assert original == current, target
        a, b = [[line.strip() for line in text.splitlines() if line.strip()] for text in (original, current)]
        matches = sum(block.size for block in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
        report[group].append({"source": source, "target": target, "nonblank_upstream_lines": len(a), "literal_matched_lines": matches})
report.update(unchanged_runtime_files=len(copied), adapted_upstream_files=len(adapted), adapted_target_files=len(set(t for _, t in adapted)),
              unchanged_nonblank_lines=sum(row["literal_matched_lines"] for row in report["unchanged"]),
              adapted_literal_matched_lines=sum(row["literal_matched_lines"] for row in report["adapted"]),
              retained_reference_files=len(json.loads((ROOT / "vendor/cookiecutter-django/SOURCE.json").read_text())["files"]))
write_json(EVIDENCE / "reuse.json", report)
print(json.dumps({key: value for key, value in report.items() if key not in {"unchanged", "adapted"}}))
