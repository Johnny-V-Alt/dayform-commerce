"""Explicit optional schema provisioning, never run by a customer request."""
from importlib import import_module
from django.core.management.base import BaseCommand, CommandError
from django.db import connection


class Command(BaseCommand):
    help = 'Create the optional vector table after a database administrator installs pgvector.'

    def handle(self, *args, **options):
        if connection.vendor != 'postgresql':
            raise CommandError('Vector provisioning requires PostgreSQL; SQLite keyword search needs no provisioning.')
        migration = import_module('store.migrations.0007_aftercare_pgvector')
        with connection.schema_editor() as editor:
            if not migration.create_vectors(None, editor):
                raise CommandError('pgvector is not installed or its vector type is outside the application search_path. '
                    'Ask the database administrator to install the vector extension and expose its schema in search_path, '
                    'then rerun provision_aftercare_vectors. '
                    'Keyword search does not require this command.')
        self.stdout.write('Optional vector table is ready; existing vectors were retained. Run index_aftercare next.')
