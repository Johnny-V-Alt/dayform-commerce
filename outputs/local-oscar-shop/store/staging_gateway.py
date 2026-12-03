"""A path-limited WSGI entry point around the unchanged Django application."""
import json

PAYPAL_HEADERS = {"HTTP_PAYPAL_AUTH_ALGO", "HTTP_PAYPAL_CERT_URL", "HTTP_PAYPAL_TRANSMISSION_ID",
                  "HTTP_PAYPAL_TRANSMISSION_SIG", "HTTP_PAYPAL_TRANSMISSION_TIME"}
MAX_BODY = 262144


class ReadOnlyQAMiddleware:
    def __init__(self, response):
        self.response = response

    def __call__(self, request):
        if request.method not in {"GET", "HEAD", "OPTIONS"} and request.path not in {"/dashboard/login/", "/dashboard/logout/"}:
            from django.http import HttpResponse
            return HttpResponse("Offline QA is read-only. Provider results in this database were simulated.", status=405)
        return self.response(request)


def callback_only(application):
    def gateway(environ, start_response):
        def reply(status, body):
            start_response(status, [("Content-Type", "application/json"), ("Cache-Control", "no-store")])
            return [json.dumps(body).encode()]
        path, method = environ.get("PATH_INFO"), environ.get("REQUEST_METHOD")
        if path == "/health/callback/" and method == "GET":
            return reply("200 OK", {"status": "ok", "environment": "paypal-sandbox-callback"})
        if path != "/payments/paypal/webhook/" or environ.get("QUERY_STRING"):
            return reply("404 Not Found", {"status": "not_found"})
        if method != "POST":
            return reply("405 Method Not Allowed", {"status": "post_required"})
        try:
            size = int(environ.get("CONTENT_LENGTH") or 0)
            if size < 0:
                raise ValueError()
        except ValueError:
            return reply("400 Bad Request", {"status": "invalid_length"})
        if size > MAX_BODY:
            return reply("413 Content Too Large", {"status": "too_large"})
        # Do not forward arbitrary public Host, Cookie, Authorization or proxy
        # headers into the private browser UI's session/authentication stack.
        clean = {key: value for key, value in environ.items() if not key.startswith("HTTP_") or key in PAYPAL_HEADERS}
        clean.update(HTTP_HOST="127.0.0.1:8003", SERVER_NAME="127.0.0.1", SERVER_PORT="8003")
        clean["wsgi.url_scheme"] = "http"
        def response(status, headers, exc_info=None):
            headers = [(key, value) for key, value in headers if key.lower() not in {"set-cookie", "location"}]
            return start_response(status, headers, exc_info)
        return application(clean, response)
    return gateway
