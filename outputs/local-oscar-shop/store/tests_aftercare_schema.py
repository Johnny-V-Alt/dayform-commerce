"""Optional schema contracts without claiming a live PostgreSQL test."""
from importlib import import_module
from unittest.mock import MagicMock, patch
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase


class OptionalVectorSchemaTests(SimpleTestCase):
    # Value: protects=ordinary PostgreSQL migrations never install optional extensions;
    # fails_when=migrate requires pgvector on stock PostgreSQL; why_new=SQLite suite cannot detect it;
    # seam=none; no_claim=PostgreSQL accepts the table DDL (connection is a protocol double).
    def test_migration_only_creates_table_when_extension_is_installed(self):
        migration = import_module('store.migrations.0007_aftercare_pgvector')
        for vendor, installed in [('sqlite', False), ('postgresql', False), ('postgresql', True)]:
            with self.subTest(vendor=vendor, installed=installed):
                editor = MagicMock()
                editor.connection.vendor = vendor
                editor.connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,) if installed else None
                self.assertEqual(migration.create_vectors(None, editor), installed)
                if vendor == 'postgresql':
                    self.assertIn("to_regtype('vector') IS NOT NULL", editor.connection.cursor.return_value.__enter__.return_value.execute.call_args.args[0])
                statements = [call.args[0] for call in editor.execute.call_args_list]
                self.assertFalse(any('CREATE EXTENSION' in sql for sql in statements))
                self.assertEqual(len(statements), int(installed))
                if installed:
                    self.assertIn('CREATE TABLE IF NOT EXISTS store_carevector', statements[0])

    # Value: protects=late vector provisioning is explicit, idempotent DDL and fails clearly without extension;
    # fails_when=command installs extensions, accepts SQLite or silently succeeds without vector;
    # why_new=migration can already be applied before pgvector installation; seam=none;
    # no_claim=database permissions or live PostgreSQL execution (protocol double).
    def test_explicit_late_provisioning_reports_missing_extension(self):
        command = 'store.management.commands.provision_aftercare_vectors'
        for vendor, installed in [('sqlite', False), ('postgresql', False), ('postgresql', True)]:
            with self.subTest(vendor=vendor, installed=installed), patch(command+'.connection') as connection:
                connection.vendor = vendor
                editor = connection.schema_editor.return_value.__enter__.return_value
                editor.connection.vendor = vendor
                editor.connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,) if installed else None
                if installed:
                    call_command('provision_aftercare_vectors', stdout=MagicMock())
                    self.assertIn('CREATE TABLE IF NOT EXISTS', editor.execute.call_args.args[0])
                else:
                    with self.assertRaises(CommandError):
                        call_command('provision_aftercare_vectors', stdout=MagicMock())
                    editor.execute.assert_not_called()
