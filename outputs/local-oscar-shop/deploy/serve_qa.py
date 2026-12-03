"""Read-only original Oscar dashboard over the isolated offline QA database."""
import json
import os
from staging_common import STAGE, stage_environment

metadata = json.loads((STAGE / "latest-qa.json").read_text())
os.environ.update(stage_environment(metadata["database"]))
os.environ.update(REHEARSAL_PORT="8204", STAGING_READONLY_QA_UI="1")
import serve_rehearsal
