"""Native Waitress WSGI runner for the Windows deployment rehearsal."""
import os
import sys
from common import APP, environment

sys.path.insert(0, str(APP))
if not os.environ.get("STOREFRONT_DATA_DIR"):
    os.environ.update(environment())
from shop.wsgi import application
from waitress import serve

serve(application, host="127.0.0.1", port=int(os.environ.get("REHEARSAL_PORT", "8101")), threads=4, trusted_proxy="127.0.0.1",
      trusted_proxy_headers={"x-forwarded-proto", "x-forwarded-host", "x-forwarded-for", "x-forwarded-port"},
      clear_untrusted_proxy_headers=True, expose_tracebacks=False)
