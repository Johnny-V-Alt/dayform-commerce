"""Import the existing verified fixture into a fresh local container volume."""
import json
import os
from pathlib import Path
import shutil
import sys
sys.path.insert(0, "/app")
import django
django.setup()
from django.conf import settings
from django.core.management import call_command
from oscar.core.loading import get_model

if not settings.PRODUCTION_REHEARSAL:
    raise RuntimeError("Local fixture import is allowed only in rehearsal mode")
marker = Path(settings.DATA_DIR) / "linux-lab-seeded.json"
if marker.exists():
    print("Local Linux lab was already seeded; existing data was preserved.")
else:
    if get_model("order", "Order").objects.exists() or get_model("catalogue", "Product").objects.exists():
        raise RuntimeError("Existing business data found without a lab marker; import refused")
    call_command("loaddata", "/lab-seed/business.json", verbosity=1)
    shutil.copytree("/lab-seed/media", Path(settings.MEDIA_ROOT), dirs_exist_ok=True)
    marker.write_text(json.dumps({"source": "verified local fixture", "no_external_services": True}))
    print("Verified local fixture and media imported into the isolated container volume.")
