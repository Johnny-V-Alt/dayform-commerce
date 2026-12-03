"""Separate native rehearsal process identity from the normal shop scripts."""
import sys
from common import APP
sys.path.insert(0, str(APP))
import django
django.setup()
from django.core.management import call_command

commands = {"email": "run_email_worker", "paypal": "run_payment_worker"}
call_command(commands[sys.argv[1]])
