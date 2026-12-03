"""The tunnel targets ONLY this listener, never the shop/admin listener."""
import sys
from common import APP
sys.path.insert(0, str(APP))
from shop.wsgi import application
from store.staging_gateway import callback_only, MAX_BODY
from waitress import serve

serve(callback_only(application), host="127.0.0.1", port=8203, threads=2, max_request_body_size=MAX_BODY,
      channel_timeout=30, clear_untrusted_proxy_headers=True, expose_tracebacks=False)
