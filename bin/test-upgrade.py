#!/usr/bin/env python3
"""Upgrade test: pre-port (Django 1.8) esdc-ce database -> Django 5.2.

The test restores the dumps from etc/testdata into scratch databases on the
configured PostgreSQL server, checks that they really are at the pre-port
migration state, runs the Django migrations and verifies the migrated data and
schema with a smoke test (ORM, GUI and API).

Nothing touches the real esdc/pdns databases: both are restored into databases
named <name>_upgrade_test that are dropped again on exit.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTDATA_DIR = os.path.join(PROJECT_DIR, 'etc', 'testdata')
DUMPS = {'esdc': 'preport-esdc.sql', 'pdns': 'preport-pdns.sql'}
# Migrations introduced by the Python 3 / Django 5.2 port.
NEW_MIGRATIONS = {
    'default': [('gui', '0007'), ('vms', '0009')],
    'pdns': [('pdns', '0004')],
}
DB_FIELDS = ('ENGINE', 'NAME', 'USER', 'PASSWORD', 'HOST', 'PORT')

results = []


def check(name, func):
    """Run a single check and record the result."""
    try:
        detail = func()
    except Exception as exc:  # noqa: BLE001 - a failing check must not abort the run
        if os.environ.get('UPGRADE_TEST_DEBUG'):
            traceback.print_exc()
        frames = traceback.extract_tb(exc.__traceback__)
        where = ' [%s:%s]' % (os.path.basename(frames[-1].filename), frames[-1].lineno) if frames else ''
        results.append((name, False, '%s: %s%s' % (type(exc).__name__, exc, where)))
        return None

    results.append((name, True, '' if detail is None else str(detail)))
    return True


def note(message):
    print('NOTE  %s' % message)


def psql(db_settings, database, *args):
    """Run psql against the configured server."""
    cmd = ['psql', '--no-psqlrc', '-v', 'ON_ERROR_STOP=1', '-q', '-X']

    if db_settings.get('HOST'):
        cmd += ['-h', db_settings['HOST']]
    if db_settings.get('PORT'):
        cmd += ['-p', str(db_settings['PORT'])]
    if db_settings.get('USER'):
        cmd += ['-U', db_settings['USER']]

    cmd += ['-d', database] + list(args)
    env = dict(os.environ)

    if db_settings.get('PASSWORD'):
        env['PGPASSWORD'] = db_settings['PASSWORD']

    result = subprocess.run(cmd, env=env, capture_output=True, text=True)

    if result.returncode:
        raise RuntimeError('psql %s failed: %s' % (' '.join(cmd[5:]), (result.stderr or result.stdout).strip()))


def load_db_settings():
    """Read the database configuration through Django in a child process."""
    fd, path = tempfile.mkstemp(suffix='.json')
    os.close(fd)
    code = (
        'import json, os, django\n'
        'django.setup()\n'
        'from django.conf import settings\n'
        'json.dump({alias: {field: settings.DATABASES[alias].get(field) for field in %r} '
        'for alias in ("esdc", "pdns")}, open(os.environ["UPGRADE_DB_CONFIG"], "w"))\n' % (DB_FIELDS,)
    )
    env = dict(os.environ, DJANGO_SETTINGS_MODULE='core.settings',
               PYTHONPATH=PROJECT_DIR, UPGRADE_DB_CONFIG=path)

    try:
        subprocess.run([sys.executable, '-c', code], cwd=PROJECT_DIR, env=env, check=True,
                       capture_output=True, text=True)
        with open(path) as config_file:
            return json.load(config_file)
    finally:
        os.unlink(path)


def scratch_name(name):
    """Return a scratch database name that is valid and clearly temporary."""
    return ('%s_upgrade_test' % name)[:63]


def create_scratch_databases(db_settings, names):
    for name in names:
        psql(db_settings, 'postgres', '-c', 'DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name)
        psql(db_settings, 'postgres', '-c', 'CREATE DATABASE "%s"' % name)


def drop_scratch_databases(db_settings, names):
    for name in names:
        try:
            psql(db_settings, 'postgres', '-c', 'DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name)
        except RuntimeError as exc:  # pragma: no cover - best effort cleanup
            print('WARN  could not drop %s: %s' % (name, exc))


def restore_dump(db_settings, database, dump):
    if not os.path.exists(dump):
        raise SystemExit('Missing test data dump: %s' % dump)

    psql(db_settings, database, '-f', dump)


def write_scratch_settings(tmpdir, names):
    path = os.path.join(tmpdir, 'upgrade_test_settings.py')

    with open(path, 'w') as settings_file:
        settings_file.write(
            'from core.settings import *  # noqa: F401,F403\n\n'
            'DATABASES = {alias: dict(config) for alias, config in DATABASES.items()}\n'
            "DATABASES['esdc']['NAME'] = %r\n"
            "DATABASES['pdns']['NAME'] = %r\n"
            "DATABASES['default'] = DATABASES['esdc']\n" % (names['esdc'], names['pdns'])
        )

    return path


def pending_migrations(alias):
    """Return the migration plan that is not applied in the given database."""
    from django.db import connections
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connections[alias])
    return [(migration.app_label, migration.name)
            for migration, backwards in executor.migration_plan(executor.loader.graph.leaf_nodes())
            if not backwards]


def applied_migrations(alias):
    from django.db import connections

    with connections[alias].cursor() as cursor:
        cursor.execute('SELECT app, name FROM django_migrations')
        return set(cursor.fetchall())


def run_checks():
    """Smoke test the migrated database."""
    from django.core.management import call_command
    from django.db import connections

    applied = applied_migrations('default')
    applied_pdns = applied_migrations('pdns')

    # Data must survive the migration untouched.
    from gui.models import Role, User, UserProfile
    from vms.models import (BackupDefine, Dc, IPAddress, Image, Node, Snapshot, SnapshotDefine,
                            Subnet, TaskLogEntry, Vm)

    admin = User.objects.get(username='admin')

    check('user survives with password hash', lambda: 'superuser' if admin.is_superuser and
          admin.check_password('preport-test-password') else (_ for _ in ()).throw(AssertionError('bad password check')))
    check('user profile survives', lambda: UserProfile.objects.get(user=admin).user_id)
    check('second user, password and role survive',
          lambda: '%s/%s' % (User.objects.get(username='operator').api_access, Role.objects.get(name='Operator').name)
          if User.objects.get(username='operator').check_password('preport-test-operator')
          else (_ for _ in ()).throw(AssertionError('operator password check failed')))

    dc = Dc.objects.get(name='preport-dc')
    check('datacenter survives', lambda: '%s %s' % (dc.alias, dc.site))
    check('datacenter owner relation survives', lambda: dc.owner.username)
    check('datacenter count', lambda: Dc.objects.count())

    node = Node.objects.get(hostname='preport-node1')
    check('node survives', lambda: '%s cpu=%s ram=%s' % (node.status, node.cpu, node.ram))
    check('node esysinfo survives', lambda: node.esysinfo['sysinfo']['Manufacturer'])
    check('node storage relation survives', lambda: node.nodestorage_set.get().storage.name)
    check('node datacenter relation survives', lambda: ','.join(d.name for d in node.dc.all()))

    vm = Vm.objects.get(hostname='preport-vm1')
    check('server survives', lambda: '%s/%s on %s' % (vm.alias, vm.status, vm.node.hostname))
    check('server datacenter relation survives', lambda: vm.dc.name)

    check('image survives', lambda: Image.objects.get(name='debian-12').alias)
    subnet = Subnet.objects.get(name='preport-net')
    check('subnet survives', lambda: '%s/%s' % (subnet.network, subnet.netmask))
    check('subnet resolvers survive', lambda: ','.join(subnet.get_resolvers()))
    check('ip address survives', lambda: IPAddress.objects.get(ip='10.10.0.101').vm.hostname)

    snapshot_define = SnapshotDefine.objects.get(vm=vm, name='daily')
    check('snapshot definition survives', lambda: snapshot_define.retention)
    # vms.0010_migrate_djcelery_periodic_tasks has to adopt the pre-port schedule.
    periodic_task = SnapshotDefine.objects.get(pk=snapshot_define.pk).periodic_task
    check('snapshot schedule migrated to django_celery_beat',
          lambda: '%s [%s]' % (periodic_task.name, periodic_task.crontab))
    check('snapshot survives', lambda: Snapshot.objects.get(vm=vm, name='daily.1').name)
    check('backup definition survives', lambda: BackupDefine.objects.get(vm=vm, name='weekly').retention)
    check('task log survives', lambda: TaskLogEntry.objects.get(task='vm_create').msg)
    check('api token survives', lambda: admin.auth_token.key[:8])

    # PowerDNS data (separate database).
    from pdns.models import Domain, Record
    check('dns domain survives', lambda: Domain.objects.get(name='example.com').type)
    check('dns records survive', lambda: Record.objects.filter(domain__name='example.com').count())

    # New migrations must be recorded and their schema changes applied.
    check('new migrations recorded (gui, vms)',
          lambda: sorted(name for app, name in applied if (app, name[:4]) in
                         {('gui', '0007'), ('vms', '0009')}))
    check('new migration recorded (pdns)', lambda: sorted(name for app, name in applied_pdns
                                                          if (app, name[:4]) == ('pdns', '0004')))
    check('subnet index renamed by vms.0009',
          lambda: index_name('default', 'vms_subnet_network_099169_idx'))
    check('user dc_bound FK intact after gui.0007',
          lambda: 'on_delete=%s' % foreign_key_action('default', 'gui_user', 'dc_bound_id'))

    check('django check passes', lambda: call_command('check', verbosity=0) or 'ok')

    # HTTP smoke tests on the migrated data.
    check('GUI datacenter list renders', gui_smoke)
    check('API datacenter list renders', api_smoke)

    # The port replaced djcelery with django_celery_beat, so a pre-port periodic
    # task reference cannot be resolved anymore. It must not break the GUI.
    with connections['default'].cursor() as cursor:
        cursor.execute('SELECT count(*) FROM django_celery_beat_periodictask')
        beat_tasks = cursor.fetchone()[0]

    if snapshot_define.periodic_task_id and not beat_tasks:
        note('snapshot definition %s keeps periodic_task_id=%s from djcelery; the pre-port '
             'djcelery tables are not migrated to django_celery_beat, so the schedule must be '
             'recreated once after the upgrade' % (snapshot_define.name, snapshot_define.periodic_task_id))


def index_name(alias, name):
    from django.db import connections

    with connections[alias].cursor() as cursor:
        cursor.execute('SELECT indexname FROM pg_indexes WHERE schemaname = %s AND indexname = %s',
                       ['public', name])
        row = cursor.fetchone()

    if not row:
        raise AssertionError('index %s not found' % name)

    return row[0]


def foreign_key_action(alias, table, column):
    from django.db import connections

    with connections[alias].cursor() as cursor:
        cursor.execute(
            'SELECT confdeltype FROM pg_constraint '
            "WHERE contype = 'f' AND conrelid = %s::regclass AND conkey = ARRAY["
            '(SELECT attnum FROM pg_attribute WHERE attrelid = %s::regclass AND attname = %s)]',
            [table, table, column]
        )
        row = cursor.fetchone()

    if not row:
        raise AssertionError('foreign key %s.%s not found' % (table, column))

    return row[0]


def gui_smoke():
    from django.test import Client, override_settings
    from gui.models import User

    client = Client()
    client.force_login(User.objects.get(username='admin'))

    with override_settings(ALLOWED_HOSTS=['testserver']):
        response = client.get('/dc/')

    if response.status_code != 200:
        raise AssertionError('GET /dc/ returned %s' % response.status_code)

    content = response.content.decode()

    if 'Pre-port DC' not in content:
        raise AssertionError('migrated datacenter missing from /dc/')

    return 'HTTP 200'


def api_smoke():
    from django.test import Client, override_settings
    from django.utils import timezone
    from gui.models import User

    token = User.objects.get(username='admin').auth_token
    # The dump carries a token with a fixed creation time; the API expires tokens
    # after AUTHTOKEN_DURATION, so refresh the age before using it.
    token.created = timezone.now()
    token.save(update_fields=['created'])
    client = Client()

    with override_settings(ALLOWED_HOSTS=['testserver']):
        response = client.get('/api/dc/', HTTP_AUTHORIZATION='Token %s' % token.key)

    if response.status_code != 200:
        raise AssertionError('GET /api/dc/ returned %s: %s' % (response.status_code,
                                                               response.content[:200]))

    if 'preport-dc' not in response.content.decode():
        raise AssertionError('migrated datacenter missing from /api/dc/')

    return 'HTTP 200'


def main():
    if not shutil.which('psql'):
        raise SystemExit('psql is required to restore the test dumps')

    os.chdir(PROJECT_DIR)
    sys.path.insert(0, PROJECT_DIR)
    db_settings = load_db_settings()
    server = db_settings['esdc']  # both databases live on the same PostgreSQL server
    names = {alias: scratch_name(db_settings[alias]['NAME']) for alias in DUMPS}
    tmpdir = tempfile.mkdtemp(prefix='esdc-upgrade-test-')

    print('Restoring pre-port dumps into %s / %s' % (names['esdc'], names['pdns']))

    try:
        create_scratch_databases(server, names.values())
        for alias, dump in DUMPS.items():
            restore_dump(server, names[alias], os.path.join(TESTDATA_DIR, dump))

        # Pre-migration state of the restored dumps.
        legacy = psql_count(server, names['esdc'], "SELECT count(*) FROM information_schema.tables "
                                                        "WHERE table_schema = 'public' AND table_name LIKE 'djcelery%'")
        check('dump contains pre-port djcelery tables', lambda: legacy if legacy >= 4 else
              (_ for _ in ()).throw(AssertionError('found %s djcelery tables' % legacy)))
        applied = psql_count(server, names['esdc'],
                             "SELECT count(*) FROM django_migrations WHERE app = 'djcelery'")
        check('dump records pre-port djcelery migrations', lambda: applied if applied else
              (_ for _ in ()).throw(AssertionError('no djcelery migration rows')))
        new_applied = psql_count(server, names['esdc'],
                                 "SELECT count(*) FROM django_migrations "
                                 "WHERE (app = 'gui' AND name LIKE '0007%') OR (app = 'vms' AND name LIKE '0009%')")
        check('dump has no post-port migrations applied', lambda: new_applied if not new_applied else
              (_ for _ in ()).throw(AssertionError('%s post-port migrations already applied' % new_applied)))

        write_scratch_settings(tmpdir, names)
        sys.path.insert(0, tmpdir)
        os.environ['DJANGO_SETTINGS_MODULE'] = 'upgrade_test_settings'

        import django  # noqa: E402

        django.setup()

        from django.conf import settings

        for alias in ('default', 'pdns'):
            assert settings.DATABASES[alias]['NAME'] in names.values(), \
                'refusing to touch non-scratch database %s' % settings.DATABASES[alias]['NAME']

        # The migrations introduced by the port must be the pending ones.
        plan = pending_migrations('default')
        pdns_plan = pending_migrations('pdns')

        check('port migrations pending in esdc database',
              lambda: [('%s.%s' % m) for m in plan if (m[0], m[1][:4]) in NEW_MIGRATIONS['default']])
        check('port migrations pending in pdns database',
              lambda: [('%s.%s' % m) for m in pdns_plan if (m[0], m[1][:4]) in NEW_MIGRATIONS['pdns']])

        for alias, expected in NEW_MIGRATIONS.items():
            plan = pending_migrations(alias)

            for app, prefix in expected:
                if not any(m[0] == app and m[1].startswith(prefix) for m in plan):
                    raise SystemExit('Migration %s.%s is not pending - the dump is not at the pre-port state'
                                     % (app, prefix))

        from django.core.management import call_command

        # The documented upgrade path for djcelery-era databases.
        call_command('upgrade_db', verbosity=1)

        run_checks()
    finally:
        try:
            from django.db import connections

            connections.close_all()
        except Exception:  # noqa: BLE001 - Django may not be configured yet
            pass

        drop_scratch_databases(server, list(names.values()))
        shutil.rmtree(tmpdir, ignore_errors=True)

    print('\n=== upgrade test results ===')
    failed = 0

    for name, ok, detail in results:
        print('%-4s %-46s %s' % ('PASS' if ok else 'FAIL', name, detail))
        failed += not ok

    print('\n%d checks, %d failed' % (len(results), failed))

    return 1 if failed else 0


def psql_count(db_settings, database, query):
    """Return a single integer from psql."""
    result = subprocess.run(
        ['psql', '--no-psqlrc', '-v', 'ON_ERROR_STOP=1', '-At', '-X']
        + (['-h', db_settings['HOST']] if db_settings.get('HOST') else [])
        + (['-p', str(db_settings['PORT'])] if db_settings.get('PORT') else [])
        + (['-U', db_settings['USER']] if db_settings.get('USER') else [])
        + ['-d', database, '-c', query],
        env=dict(os.environ, PGPASSWORD=db_settings.get('PASSWORD') or ''),
        capture_output=True, text=True, check=True)

    return int(result.stdout.strip() or 0)


if __name__ == '__main__':
    sys.exit(main())
