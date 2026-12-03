"""Use Django serializers for persisted data; derived views are recreated."""
from django.apps import apps
from django.core.management import call_command
from django.core.management.base import BaseCommand
import json
from pathlib import Path


class Command(BaseCommand):
    help = "Export persisted business rows using Django's natural-key serializer."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True)

    def handle(self, *args, **options):
        excluded = ["contenttypes", "auth.permission", "sessions"]
        excluded.extend(model._meta.label for model in apps.get_models() if not model._meta.managed or model._meta.proxy)
        call_command("dumpdata", use_base_manager=True, use_natural_foreign_keys=True, exclude=excluded, output=options["output"], verbosity=0)
        # post-office's custom TextField converts a DB string to a Python list,
        # but inherits TextField.value_to_string. Preserve actual lists so a
        # native loaddata round trip cannot turn [] into the address "[]".
        path = Path(options["output"])
        rows = json.loads(path.read_text(encoding="utf-8"))
        email_model = apps.get_model("post_office", "Email")
        recipients = {email.pk: (email.to, email.cc, email.bcc) for email in email_model.objects.all().only("pk", "to", "cc", "bcc")}
        for row in rows:
            if row["model"] == "post_office.email":
                row["fields"].update(zip(("to", "cc", "bcc"), recipients[row["pk"]]))
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
