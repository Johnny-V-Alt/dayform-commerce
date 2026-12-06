# Third-party checkout components

## Order and aftercare Agent (2026-12-05)

New project-specific adapters reuse the existing Django/Oscar order, shipment, return and transactional email implementations. PraisonAI Agents 1.8.5 (MIT), LiteLLM 1.105.7, OpenAI Python 2.54.0 and official MCP Python SDK 1.30.0 are installed dependencies; no upstream functional source file was copied. PostgreSQL/pgvector is the sole optional vector store. Original notices and licenses remain in place. See AFTERCARE_DESIGN.md for actual integration and verification boundaries. ask-matt/codebase-design were local design workflows, not runtime dependencies or remote reviewers.

## PayPal staging phase (2026-11-25)

Existing Oscar, official PayPal Server SDK, Post Office, PostgreSQL, Waitress, Traefik and NGINX implementations are reused as listed in `STAGING_REUSE.md`. No new upstream functional source file is copied. The added official cloudflared 2026.11.2 binary is verified against the publisher SHA256; its Apache-2.0 license is retained in `licenses/cloudflared-2026.11.2.txt`. The binary is private runtime state, excluded from source/Docker context. Its version was checked; no public tunnel was started in this phase.

## Production deployment phase (2026-11-25)

Cookiecutter Django is used under BSD-3-Clause, pinned to commit `45baa3dc901c81fc9981e1759be74c4df6f65345`. Four runtime shell files are copied unchanged; six source configurations/scripts are adapted into five project files. The copyright/license notice is retained in `deploy/linux/LICENSE-cookiecutter-django` and `deploy/vendor/cookiecutter-django/LICENSE`; exact source mappings and hashes are recorded in `PRODUCTION_REUSE.md` and `deploy/vendor/cookiecutter-django/SOURCE.json`.

Official PostgreSQL, restic, Traefik, NGINX and Compose releases and unmodified Python packages are used as documented in `PRODUCTION_REUSE.md`. Their release packages/wheels retain their upstream notices. Runtime binaries, local secrets and databases are excluded from the source build context. Healthchecks is an API integration only; no Healthchecks server source is copied. No third-party installed source file is modified in this phase.

## Transactional email phase (2026-11-25)

Direct runtime and template reuse: [django-oscar/django-oscar](https://github.com/django-oscar/django-oscar), 4.2.1. The project subclasses its order-confirmation dispatch entry point and calls the original Dispatcher/OrderDispatcher and CommunicationEventType rendering/event-record APIs. Five files from `oscar/templates/oscar/communication/emails/` are copied into the project template override directory: `base.html`, `base.txt`, and the order-placed subject/HTML/plain files. Changes add local-test disclosure, accurate payment wording and a private tracking/return link; native layout, CSS, order item/price/address rendering remain. BSD-3-Clause notice: `licenses/django-oscar-4.2.1.txt`.

Direct runtime reuse: [ui/django-post_office](https://github.com/ui/django-post_office), pinned 3.12.0 from PyPI, MIT license `licenses/django-post_office-3.12.0.txt`. Its original EmailBackend, Email/Log models, migrations, MIME extraction, attachment handling, queue command, delivery functions, retry schedule/count and message IDs run unchanged. `store/email_backend.py` adds transport pinning and literal handling around already-rendered content. `store/email_worker.py` adds a Windows OS lock around the original sending command. No third-party package source was modified.

Official distribution reuse: [axllent/mailpit](https://github.com/axllent/mailpit), 1.34.0 Windows amd64 build, MIT license `licenses/Mailpit-1.34.0.txt`. Its SMTP server, web UI, API and persistent database are used directly. The official release ZIP SHA-256 was verified as `8f080d41374bf22686606374a0a483c8563c1bf29ae078179792392ff8c911d7`; the local installation metadata is in `work/tools/mailpit/install.json` under the workspace root.

Business outbox/event bindings, permissions, dashboard and tests are local code. `EMAIL_REUSE.md` distinguishes five copied files (323 matching nonempty source lines) from complete runtime library reuse. Anymail, django-mailer, Celery and Redis are not installed in this phase. Local SMTP acceptance does not establish real-world email delivery or a PayPal sandbox transaction.

## Fulfilment and returns phase (2026-11-25)

Direct runtime reuse: [django-oscar/django-oscar](https://github.com/django-oscar/django-oscar), pinned 4.2.1. `store/fulfilment_service.py` calls the installed native EventHandler's allocation checks/consumption/cancellation, shipping validation/events, captured-price subtotals, status changes and order notes. ShippingEvent/ShippingEventQuantity remain the physical quantity ledger, and original StockRecord/LinePrice models remain authoritative. Ten named native methods and their call sites are documented in [FULFILMENT_REUSE.md](FULFILMENT_REUSE.md). The package source has not been changed; BSD-3-Clause notice: `licenses/django-oscar-4.2.1.txt`.

Direct runtime reuse: [EasyPost/easypost-python](https://github.com/EasyPost/easypost-python), newly installed from PyPI and pinned `easypost==10.7.0`. `store/fulfilment_tracking.py` uses `EasyPostClient`, the original Tracker retrieve service and original object serialization. This adapter only retrieves an operator's existing tracker. It does not register trackers, buy labels, request postage refunds or book collections. MIT license and upstream copyright: `licenses/EasyPost-10.7.0.txt`. Real service access still requires an account/key; offline SDK-contract tests do not establish real parcel tracking.

The prior official PayPal SDK 2.4.0 integration is reused for RMA-linked refunds and native Oscar ledger records. Project-specific code reserves return credit and coordinates physical returns independently of money movement. Tests mock remote responses in an isolated database.

[OCA/rma](https://github.com/OCA/rma) informed the request/approval/receipt/refund workflow only. No Odoo/AGPL implementation code was copied or installed. ERPNext, Karrio and Shippo are not dependencies. New Django models, forms, views and coordination code are local implementation, not upstream code. The design-reference repository contributes no additional executable logistics code in this phase.

## PayPal payment phase (2026-11-25)

Direct runtime reuse: [paypal/PayPal-Python-Server-SDK](https://github.com/paypal/PayPal-Python-Server-SDK), pinned `paypal-server-sdk==2.4.0`, installed from PyPI. `store/paypal_gateway.py` imports its client, environment selection, OAuth provider, OrderRequest model, serialization helper, Orders controller (create/get/capture), and Payments controller (refund/get-refund). Initialization is adapted from the upstream README with local configuration, bounded timeout and persistent request IDs. Upstream code is not modified. Full license: `licenses/PayPal-Server-SDK-2.4.0.txt` (PayPal SDK License, not MIT).

Direct runtime reuse: [django-oscar/django-oscar](https://github.com/django-oscar/django-oscar), 4.2.1. Native checkout and OrderCreator create pending orders, captured prices/addresses and stock allocations; SourceType/Source/Transaction record captures/refunds; EventHandler records payment events and releases stock. Existing order dashboard, authentication and permissions are extended. License: `licenses/django-oscar-4.2.1.txt`.

Direct runtime reuse: [theskumar/python-dotenv](https://github.com/theskumar/python-dotenv), version locked in requirements.txt, loads ignored `data/paypal.env` without overriding process environment variables. Its installed package retains the upstream license.

Webhook verification follows [PayPal's API contract](https://developer.paypal.com/api/webhooks/v1) using SDK OAuth and requests against a fixed official URL; SDK 2.4.0 does not provide this controller. No third-party verification algorithm was copied. Coordination models/service/worker, guards and tests are project-specific code.

No implementation code from dj-stripe, django-payments, django-oscar-paypal, django-oscar-stripe-sca or Stripe was installed or copied in this phase. The earlier design repository is not a payment implementation. Offline tests mock SDK boundaries and do not claim a completed PayPal sandbox transaction.

## django-oscar 4.2.1

Source: https://github.com/django-oscar/django-oscar

The project imports and subclasses Oscar's checkout views, address forms, shipping repository, order/item and weight-band models, offer applicator, money types, calculator and order creator. Its original license and copyright notices remain in the installed distribution. No files in the installed Oscar package were modified.

## google-i18n-address 3.1.1

Source: https://github.com/mirumee/google-i18n-address

Installed from PyPI at the pinned version in requirements.txt. Its packaged international address rules and normalize_address function are called directly by store/checkout_forms.py. The installed distribution retains its BSD-3-Clause license. Address formatting/validation does not establish physical deliverability.

## Saleor address mapping adaptation

Reference: https://github.com/saleor/saleor/blob/main/saleor/account/i18n.py

Retrieved 2026-11-24. The mapping approach between commerce-model fields and i18naddress fields, and mapping country-specific errors back to form fields, informed the small adapter in store/checkout_forms.py. Saleor's models, GraphQL API, frontend and complete form module are not dependencies of this project. The applicable notice is retained below.

BSD 3-Clause License

Copyright (c) 2020-2023, Saleor Commerce
Copyright (c) 2010-2020, Mirumee Software
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.
* Neither the name of the copyright holder nor the names of its
  contributors may be used to endorse or promote products derived from
  this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
