"""Read-only business-data audit and HTTP acceptance against the local server.

Only an ordinary dashboard login/session is created. No parcel, return,
inventory or payment mutation is submitted by this script.
"""
import argparse
import json
import os
import sqlite3
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shop.settings")
import django
django.setup()
from django.urls import URLResolver, get_resolver


def leaf_count(patterns):
    return sum(leaf_count(p.url_patterns) if isinstance(p, URLResolver) else 1 for p in patterns)


def audit():
    checks = []
    def check(condition, message):
        assert condition, message
        checks.append(message)

    old = sqlite3.connect(f"file:{(ROOT / 'data/backups/before-fulfilment.sqlite3').as_posix()}?mode=ro", uri=True)
    current = sqlite3.connect(f"file:{(ROOT / 'data/db.sqlite3').as_posix()}?mode=ro", uri=True)
    tables = (
        "catalogue_product", "catalogue_productimage", "catalogue_category",
        "partner_stockrecord", "order_order", "order_line", "order_lineprice",
        "order_shippingaddress", "store_deliveryservice", "store_taxrule",
        "store_checkoutrecord", "shipping_orderanditemcharges", "shipping_weightbased",
    )
    preserved = {}
    for table in tables:
        columns = [row[1] for row in old.execute(f'PRAGMA table_info("{table}")')]
        check(bool(columns), f"Backup table exists: {table}")
        selected = ",".join(f'"{column}"' for column in columns)
        baseline = old.execute(f'SELECT {selected} FROM "{table}" ORDER BY id').fetchall()
        for row in baseline:
            pk = row[columns.index("id")]
            saved = current.execute(f'SELECT {selected} FROM "{table}" WHERE id=?', (pk,)).fetchone()
            check(row == saved, f"Original {table} row {pk} is unchanged")
        preserved[table] = len(baseline)
    counts = {name: current.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in (
        "order_order", "store_fulfilmentshipment", "store_returnrequest",
        "store_returnreceipt", "store_paypalpayment", "store_paypalrefund",
    )}
    check(counts["store_paypalpayment"] == counts["store_paypalrefund"] == 0, "Normal database contains no mocked PayPal capture or refund")
    check(current.execute('PRAGMA integrity_check').fetchone()[0] == "ok", "SQLite integrity check passes")
    check(not current.execute('PRAGMA foreign_key_check').fetchall(), "SQLite foreign-key check passes")
    current.close()
    old.close()

    workflow = json.loads((ROOT / "evidence/fulfilment/local-demo.json").read_text(encoding="utf-8"))
    sample = workflow["snapshot"]
    number = sample["number"]
    parcel = sample["parcels"][0]["id"]
    claim = sample["returns"][0]["id"]
    base = "http://127.0.0.1:8001"
    anon, staff = requests.Session(), requests.Session()
    anon.trust_env = staff.trust_env = False
    response = anon.get(base + "/dashboard/fulfilment/", allow_redirects=False, timeout=15)
    check(response.status_code == 302 and "/dashboard/login/" in response.headers.get("Location", ""), "Anonymous staff access redirects to native dashboard login")
    login = staff.get(base + "/dashboard/login/", timeout=15)
    token = BeautifulSoup(login.text, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
    credentials = json.loads((ROOT / "data/local-admin.json").read_text(encoding="utf-8"))
    response = staff.post(login.url, data={"username": credentials["username"], "password": credentials["password"], "csrfmiddlewaretoken": token, "next": "/dashboard/fulfilment/"}, headers={"Referer": login.url}, timeout=15)
    check(response.status_code == 200 and "Fulfilment &amp; returns" in response.text, "Existing administrator login opens fulfilment dashboard")
    pages = {
        "/dashboard/fulfilment/": number,
        f"/dashboard/fulfilment/orders/{number}/": "DEMO-NOTE",
        f"/dashboard/fulfilment/shipments/{parcel}/": "DEMO-100009-1",
        f"/dashboard/fulfilment/shipments/{parcel}/packing-slip/": "DEMO-NOTE",
        f"/dashboard/fulfilment/returns/{claim}/": "84.24",
        f"/dashboard/orders/{number}/": "Fulfilment",
    }
    for path, expected in pages.items():
        response = staff.get(base + path, timeout=15)
        check(response.status_code == 200 and expected in response.text, f"Live HTTP renders {path}")
    response = anon.get(workflow["customer_url"], timeout=15)
    check(response.status_code == 200 and "DEMO-RETURN" in response.text, "Guest private link shows persisted parcels and return tracking over HTTP")
    check("no-store" in response.headers.get("Cache-Control", "") and response.headers.get("Referrer-Policy") == "no-referrer", "Guest order response protects its private capability link")
    check(anon.get(base + f"/accounts/orders/{number}/fulfilment/", timeout=15).status_code == 404, "Owner route denies anonymous users without a private link")
    check(anon.get(base + f"/orders/{number}/fulfilment/invalid/", timeout=15).status_code == 404, "An invalid guest link cannot expose an order")
    routes = leaf_count(get_resolver().url_patterns)
    check(routes == 196, "URL resolver has 196 registered leaf routes including fulfilment, notifications and health probes")
    return {"checks": checks, "preserved_original_rows": preserved, "counts": counts, "routes": routes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    result = audit()
    if args.compare:
        previous = json.loads(args.compare.read_text(encoding="utf-8"))
        assert result == previous, "Business data or HTTP acceptance changed across restart"
    args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(result["checks"]), "routes": result["routes"], "report": str(args.report)}))
