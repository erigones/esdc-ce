# Upgrade test data

Dumps of an esdc-ce database as the Django 1.8 releases leave it, used by
`bin/test-upgrade.py`.

* `preport-esdc.sql` – the `esdc` database: `gui`, `vms`, `api.authtoken`,
  `admin`, `auth`, `sessions`, `contenttypes`, `taggit` and the celery beat
  tables at their last pre-port migration (`gui 0006`, `vms 0008`, `pdns 0003`,
  `authtoken 0002`, `admin 0001`, `auth 0006`, `django_celery_beat 0001`).
* `preport-pdns.sql` – the separate `pdns` database at `pdns 0003`, including the
  PowerDNS schema and one domain with two records.

The contents are synthetic but complete enough to exercise the upgrade: users
with profiles and permissions, roles, datacenters, a compute node with
`esysinfo` and a zpool, an image, a running server, a subnet with an IP address,
scheduled snapshot and backup definitions, a task log entry, an API token and a
DNS zone.

Celery beat tables, content types and migration records use the pre-port
`djcelery` names, because the Python 3 port switched to `django_celery_beat`.

Restoring the dumps needs `psql`; the test restores them into scratch databases
(`<name>_upgrade_test`) and drops them again. Never restore them over an
existing installation.
