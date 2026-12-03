"""Recipient-side clean installation; never import the developer's accounts."""
from pathlib import Path
import json
import os
import shutil
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "outputs/local-oscar-shop"
DATA = APP / "data"
MARKER = DATA / "handover-bootstrap.json"
DATA.mkdir(exist_ok=True)
if (DATA / "db.sqlite3").exists() and not MARKER.exists():
    raise SystemExit("An unrelated existing database was found. It was not replaced. Contact the delivery owner.")
state = json.loads(MARKER.read_text()) if MARKER.exists() else {"id":str(uuid.uuid4()),"status":"initializing"}
if not MARKER.exists():
    MARKER.write_text(json.dumps(state,indent=2),encoding="utf-8")
os.environ["DJANGO_SETTINGS_MODULE"] = "shop.settings_handover"
os.environ["STOREFRONT_DATA_DIR"] = str(DATA)
os.environ["STOREFRONT_CHECKOUT_MODE"] = "demo"
os.environ["STOREFRONT_EMAIL_MODE"] = "local"
os.environ["PAYPAL_ENVIRONMENT"] = "sandbox"
for key in ("PAYPAL_CLIENT_ID","PAYPAL_CLIENT_SECRET","PAYPAL_WEBHOOK_ID","PAYPAL_MERCHANT_ID","EASYPOST_API_KEY","STOREFRONT_SMTP_HOST","STOREFRONT_SMTP_USER","STOREFRONT_SMTP_PASSWORD","DJANGO_SECRET_KEY"):
    os.environ.pop(key,None)
sys.path.insert(0,str(APP))
import django
django.setup()
from django.core.management import call_command
from django.contrib.auth import get_user_model
from oscar.core.loading import get_model
call_command("migrate",interactive=False,verbosity=0)
if state["status"] != "complete":
    call_command("seed_demo")
    call_command("loaddata",str(ROOT / "sample-data/catalogue.json"),verbosity=0)
    for source in (ROOT / "sample-data/media").rglob("*"):
        if source.is_file():
            relative = source.relative_to(ROOT / "sample-data/media")
            destination = DATA / "media" / relative
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,destination)
    state["status"] = "complete"
    state["catalogue_imported_once"] = True
    MARKER.write_text(json.dumps(state,indent=2),encoding="utf-8")
call_command("update_index","catalogue",verbosity=0)
call_command("check",verbosity=0)
print(json.dumps({"products":get_model("catalogue","Product").objects.count(),"orders":get_model("order","Order").objects.count(),"administrator_count":get_user_model().objects.filter(is_superuser=True).count(),"credentials_file":"outputs/local-oscar-shop/data/local-admin.json","data_preserved_on_rerun":True}))
