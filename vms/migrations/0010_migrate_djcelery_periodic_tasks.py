"""Adopt pre-port (djcelery) periodic tasks into django_celery_beat.

The Python 3 port replaced django-celery with django-celery-beat. Databases
created by the Django 1.8 releases keep their schedules in the djcelery_* tables
and reference them from vms_snapshotdefine.periodic_task_id and
vms_backupdefine.periodic_task_id.

This migration copies those schedules into the django_celery_beat tables and
repoints the definitions, so automatic snapshots and backups keep working after
the upgrade. Definitions whose djcelery task cannot be found are detached
(periodic_task_id = NULL) instead of keeping a dangling reference.
"""
from django.db import migrations

# Columns present in the djcelery 0001 tables, which is what a Django 1.8
# installation has.
CRONTAB_COLUMNS = ('minute', 'hour', 'day_of_week', 'day_of_month', 'month_of_year')


def _copy_crontabs(cursor, CrontabSchedule):
    """Copy djcelery crontab schedules and return {old_id: new_instance}."""
    if 'djcelery_crontabschedule' not in cursor.db.introspection.table_names():
        return {}

    cursor.execute('SELECT id, %s FROM djcelery_crontabschedule' % ', '.join(CRONTAB_COLUMNS))
    schedules = {}

    for row in cursor.fetchall():
        values = dict(zip(CRONTAB_COLUMNS, row[1:]))
        schedule, _created = CrontabSchedule.objects.get_or_create(**values)
        schedules[row[0]] = schedule

    return schedules


def _copy_intervals(cursor, IntervalSchedule):
    """Copy djcelery interval schedules and return {old_id: new_instance}."""
    if 'djcelery_intervalschedule' not in cursor.db.introspection.table_names():
        return {}

    cursor.execute('SELECT id, every, period FROM djcelery_intervalschedule')
    schedules = {}

    for old_id, every, period in cursor.fetchall():
        schedule, _created = IntervalSchedule.objects.get_or_create(every=every, period=period)
        schedules[old_id] = schedule

    return schedules


def _drop_legacy_constraints(schema_editor):
    """Drop the foreign keys that point to the pre-port djcelery table."""
    if 'djcelery_periodictask' not in schema_editor.connection.introspection.table_names():
        return

    # Executed through a raw cursor: psycopg would interpret the %I placeholders.
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("""
        DO $$
        DECLARE legacy_fk record;
        BEGIN
            FOR legacy_fk IN
                SELECT conrelid::regclass AS table_name, conname
                FROM pg_constraint
                WHERE contype = 'f' AND confrelid = 'public.djcelery_periodictask'::regclass
            LOOP
                EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', legacy_fk.table_name, legacy_fk.conname);
            END LOOP;
        END $$;
    """)


def _unique_name(PeriodicTask, name, old_id):
    """Return a periodic task name that is not taken yet."""
    name = (name or 'djcelery-%s' % old_id)[:255]

    if not PeriodicTask.objects.filter(name=name).exists():
        return name

    suffix = ' (djcelery %s)' % old_id

    return '%s%s' % (name[:255 - len(suffix)], suffix)


def migrate_djcelery_tasks(apps, schema_editor):
    """Move djcelery periodic tasks to django_celery_beat and repoint definitions."""
    cursor = schema_editor.connection.cursor()

    if 'djcelery_periodictask' not in schema_editor.connection.introspection.table_names():
        return  # Not a database upgraded from the djcelery based releases.

    CrontabSchedule = apps.get_model('django_celery_beat', 'CrontabSchedule')
    IntervalSchedule = apps.get_model('django_celery_beat', 'IntervalSchedule')
    PeriodicTask = apps.get_model('django_celery_beat', 'PeriodicTask')
    SnapshotDefine = apps.get_model('vms', 'SnapshotDefine')
    BackupDefine = apps.get_model('vms', 'BackupDefine')

    # The old foreign keys point to djcelery_periodictask, so they would reject
    # the new task IDs.
    _drop_legacy_constraints(schema_editor)

    crontabs = _copy_crontabs(cursor, CrontabSchedule)
    intervals = _copy_intervals(cursor, IntervalSchedule)
    cursor.execute(
        'SELECT id, name, task, args, kwargs, queue, exchange, routing_key, enabled, description, '
        'crontab_id, interval_id FROM djcelery_periodictask'
    )
    tasks = {}

    for (old_id, name, task, args, kwargs, queue, exchange, routing_key, enabled, description,
         crontab_id, interval_id) in cursor.fetchall():
        periodic_task = PeriodicTask(
            name=_unique_name(PeriodicTask, name, old_id),
            task=task,
            args=args or '[]',
            kwargs=kwargs or '{}',
            queue=queue or '',
            exchange=exchange or '',
            routing_key=routing_key or '',
            enabled=bool(enabled),
            description=description or '',
            crontab=crontabs.get(crontab_id),
            interval=intervals.get(interval_id),
        )
        periodic_task.save()
        tasks[old_id] = periodic_task

    for model in (SnapshotDefine, BackupDefine):
        for pk, old_task_id in model.objects.exclude(periodic_task__isnull=True).values_list(
                'pk', 'periodic_task_id'):
            if not old_task_id:
                continue

            new_task = tasks.get(old_task_id)
            model.objects.filter(pk=pk).update(
                periodic_task_id=new_task.pk if new_task else None)


class Migration(migrations.Migration):

    dependencies = [
        ('vms', '0009_rename_subnet_network_netmask_vms_subnet_network_099169_idx_and_more'),
        ('django_celery_beat', '0019_alter_periodictasks_options'),
    ]

    operations = [
        migrations.RunPython(migrate_djcelery_tasks, migrations.RunPython.noop),
    ]
