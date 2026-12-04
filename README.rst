Danube Cloud :: Community Edition
#################################

Danube Cloud web management console.

This is the main repository for the Danube Cloud project.


Web interface notes
===================

The following behaviors are expected and pre-date the Python 3 / Django 5
port; they are not regressions:

- **Support tickets are e-mail only.** Submitting the support form does not
  store a ticket in the database. It sends an e-mail to the datacenter's
  ``SUPPORT_EMAIL`` (and, when enabled, a confirmation to the user) through
  the configured SMTP relay. Without a working relay the request fails with
  HTTP 500.
- **No datacenter detail page.** The GUI has no ``/dc/<name>/`` route. The
  datacenter list is at ``/dc/``, datacenter settings are at ``/dc/settings/``
  or ``/dc/switch/<name>/settings/``, and the REST API detail is at
  ``/api/dc/<name>/``. A GET to ``/dc/<name>/`` returns 404 by design.


Upgrading from a Django 1.8 installation
=======================================

The Django 1.8 releases stored periodic tasks with django-celery (``djcelery``),
which this version replaces with django-celery-beat. On such a database plain
``migrate`` stops with ``InconsistentMigrationHistory`` because
``vms.0001_initial`` is applied while its ``django_celery_beat`` dependency is
not. Use the dedicated command instead, which adopts the celery beat tables and
then runs the ordinary migrations for both databases::

    bin/manage.py upgrade_db

``vms.0010_migrate_djcelery_periodic_tasks`` then copies the old periodic tasks
into django-celery-beat and repoints the snapshot and backup definitions, so
automatic snapshots and backups keep their schedule. Fresh installations do not
need this command.

The upgrade path is covered by ``bin/test-upgrade.py``, which restores the
pre-port dumps from ``etc/testdata/`` into scratch databases, runs
``upgrade_db`` and verifies the migrated data, schema, GUI and API.

Links
=====

- Homepage: https://danube.cloud
- Download: https://github.com/erigones/esdc-ce/wiki/Download
- User guide: https://docs.danube.cloud
- Wiki: https://github.com/erigones/esdc-ce/wiki
- Bug Tracker: https://github.com/erigones/esdc-ce/issues
- Gitter chat: https://gitter.im/erigones/DanubeCloud


License
=======

::

    Copyright 2016-2019 Erigones, s. r. o.

    Licensed under the Apache License, Version 2.0 (the "License");
    you may not use this project except in compliance with the License.
    You may obtain a copy of the License at

        http://www.apache.org/licenses/LICENSE-2.0

    Unless required by applicable law or agreed to in writing, software
    distributed under the License is distributed on an "AS IS" BASIS,
    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
    See the License for the specific language governing permissions and
    limitations under the License.

