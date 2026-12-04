import time
from django.core.management.base import BaseCommand
from store.product_agents import run_one


class Command(BaseCommand):
    help = "Run the durable product content Agent worker (optional New API configuration)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        try:
            while True:
                run_id = run_one()
                if run_id:
                    self.stdout.write("Processed task " + str(run_id))
                if options["once"]:
                    return
                if not run_id:
                    time.sleep(2)
        except KeyboardInterrupt:
            return
