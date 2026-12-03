"""Traefik/NGINX configuration adapted from the retained Cookiecutter sources."""
import os
from pathlib import Path
import re
import yaml
from common import ROOT, RUNTIME, environment


def render(rehearsal=True, destination=None):
    target = Path(destination or RUNTIME / "config")
    target.mkdir(parents=True, exist_ok=True)
    if rehearsal:
        rule, web, secure = "Host(`localhost`) || Host(`127.0.0.1`)", "127.0.0.1:8080", "127.0.0.1:8443"
        django, media = "http://127.0.0.1:8101", "http://127.0.0.1:8102"
        dynamic_file = str(target / "dynamic.yml")
    else:
        domain = os.environ["SHOP_DOMAIN"]
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", domain) or "." not in domain:
            raise ValueError("Use a DNS hostname for SHOP_DOMAIN")
        rule, web, secure = f"Host(`{domain}`)", ":80", ":443"
        django, media, dynamic_file = "http://web:5000", "http://media:8080", "/etc/traefik/dynamic.yml"
    static = {"log": {"level": "INFO"}, "entryPoints": {"web": {"address": web, "http": {"redirections": {"entryPoint": {"to": "web-secure", "scheme": "https"}}}}, "web-secure": {"address": secure}}, "providers": {"file": {"filename": dynamic_file, "watch": True}}}
    tls = {} if rehearsal else {"certResolver": "letsencrypt"}
    dynamic = {"http": {"routers": {
        "web-secure-router": {"rule": rule, "entryPoints": ["web-secure"], "service": "django", "tls": tls},
        "web-media-router": {"rule": f"({rule}) && PathPrefix(`/media/`)", "entryPoints": ["web-secure"], "service": "django-media", "tls": tls, "priority": 100},
    }, "services": {"django": {"loadBalancer": {"servers": [{"url": django}]}}, "django-media": {"loadBalancer": {"servers": [{"url": media}]}}}}}
    if rehearsal:
        dynamic["tls"] = {"certificates": [{"certFile": str(RUNTIME / "tls/server.pem"), "keyFile": str(RUNTIME / "tls/server.key")}]}
    else:
        static["certificatesResolvers"] = {"letsencrypt": {"acme": {"email": os.environ["ACME_EMAIL"], "storage": "/etc/traefik/acme/acme.json", "httpChallenge": {"entryPoint": "web"}}}}
    (target / "traefik.yml").write_text(yaml.safe_dump(static, sort_keys=False), encoding="utf-8")
    (target / "dynamic.yml").write_text(yaml.safe_dump(dynamic, sort_keys=False), encoding="utf-8")
    if rehearsal:
        nginx_root = next((RUNTIME / "tools/nginx-1.30.8").glob("nginx-*"))
        mime = (nginx_root / "conf/mime.types").as_posix()
        media_path = (RUNTIME / "app-data/media").as_posix()
        log_path = (RUNTIME / "logs").as_posix()
        nginx = f'''pid "{(RUNTIME / 'nginx.pid').as_posix()}";
error_log "{log_path}/nginx-error.log";
events {{ worker_connections 128; }}
http {{ include "{mime}"; access_log "{log_path}/nginx-access.log";
server {{ listen 127.0.0.1:8102; server_name localhost;
 location /media/images/ {{ alias "{media_path}/images/"; add_header X-Content-Type-Options nosniff; }}
 location /media/cache/ {{ alias "{media_path}/cache/"; add_header X-Content-Type-Options nosniff; }}
 location / {{ return 404; }}
}} }}
'''
    else:
        nginx = '''pid /tmp/nginx.pid;
events { worker_connections 1024; }
http { include /etc/nginx/mime.types;
server { listen 8080; server_name _;
 location /media/images/ { alias /usr/share/nginx/data/media/images/; add_header X-Content-Type-Options nosniff; }
 location /media/cache/ { alias /usr/share/nginx/data/media/cache/; add_header X-Content-Type-Options nosniff; }
 location / { return 404; }
} }
'''
    (target / "nginx.conf").write_text(nginx, encoding="utf-8")
    return target


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(render(not args.production, args.output))
