from django.db import migrations


def create_vectors(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        # Vector search is optional. Ordinary keyword-only upgrades must work
        # on stock PostgreSQL with a non-superuser application role.
        with schema_editor.connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_extension WHERE extname = %s AND to_regtype('vector') IS NOT NULL", ['vector'])
            if not cursor.fetchone():
                return False
        schema_editor.execute('CREATE TABLE IF NOT EXISTS store_carevector ('
            'document_id bigint PRIMARY KEY REFERENCES store_caredocument(id) ON DELETE CASCADE, '
            'embedding vector NOT NULL, model varchar(150) NOT NULL)')
        return True
    return False


def drop_vectors(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP TABLE IF EXISTS store_carevector')


class Migration(migrations.Migration):
    dependencies = [('store', '0006_order_aftercare')]
    operations = [migrations.RunPython(create_vectors, drop_vectors)]
