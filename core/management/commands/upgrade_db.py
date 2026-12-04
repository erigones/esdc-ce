"""Upgrade a database created by an esdc-ce Django 1.8 (djcelery) release.

Those releases stored periodic tasks with django-celery (app label ``djcelery``)
while this version uses django-celery-beat. Because ``vms.0001_initial`` depends
on ``django_celery_beat.0001_initial``, a database that still has
``vms.0001_initial`` applied but no ``django_celery_beat`` record makes Django
abort with ``InconsistentMigrationHistory`` before running any migration.

This command applies ``django_celery_beat.0001_initial`` (which only creates the
empty celery beat tables and records it) and then runs the regular migrations
for both databases. ``vms.0010_migrate_djcelery_periodic_tasks`` moves the old
periodic tasks over and repoints the snapshot and backup definitions.

Fresh installations do not need this command, plain ``migrate`` is enough.
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connections
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder

CELERY_APP = 'django_celery_beat'
CELERY_INITIAL = '0001_initial'


class Command(BaseCommand):
    help = 'Upgrade a database created by an esdc-ce Django 1.8 (djcelery) release'

    def handle(self, *args, **options):
        connection = connections['default']
        applied = MigrationRecorder(connection).applied_migrations()
        verbosity = options['verbosity']

        if (CELERY_APP, CELERY_INITIAL) not in applied and self._is_djcelery_database(connection):
            self.stdout.write('Preparing djcelery database: applying %s.%s' % (CELERY_APP, CELERY_INITIAL))
            self._apply_celery_initial(connection)

        self.stdout.write('Running migrations (esdc database)')
        call_command('migrate', interactive=False, verbosity=verbosity)
        self.stdout.write('Running migrations (pdns database)')
        call_command('migrate', database='pdns', interactive=False, verbosity=verbosity)

    @staticmethod
    def _is_djcelery_database(connection):
        return 'djcelery_periodictask' in connection.introspection.table_names()

    @staticmethod
    def _apply_celery_initial(connection):
        """Create the celery beat tables and record django_celery_beat.0001_initial.

        The regular migration executor cannot be used here: it renders the project
        state before applying the migration, and that state contains the vms
        models whose periodic_task relation points to django_celery_beat.
        """
        executor = MigrationExecutor(connection)
        migration = executor.loader.get_migration(CELERY_APP, CELERY_INITIAL)
        state = executor.loader.project_state([])

        with connection.schema_editor() as schema_editor:
            migration.apply(state, schema_editor)

        MigrationRecorder(connection).record_applied(CELERY_APP, CELERY_INITIAL)
