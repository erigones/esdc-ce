import json
import os
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from celery import states
from django.test import SimpleTestCase, override_settings

from api.task.utils import task_log
from api.vm.base.vm_manage import VmManage
from api.vm.status.vm_status import VmStatus
from que.tasks import _execute
from que.utils import task_id_from_string
from vms.models import Vm

VMADM_STUB = r'''#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys

log = os.environ['STUB_LOG']
zone_root = os.environ['STUB_ZONE_ROOT']
state_file = os.environ['STUB_STATE_FILE']
args = sys.argv[1:]
action = args[0] if args else ''


def record(text):
    with open(log, 'a') as fh:
        fh.write(text + '\n')


def set_state(value):
    with open(state_file, 'w') as fh:
        fh.write(value)


record('call ' + ' '.join(args))

if action == 'create':
    shutil.rmtree(zone_root, ignore_errors=True)
    os.makedirs(zone_root, exist_ok=True)
    set_state('stopped')
    sys.exit(0)

if action == 'get':
    print('{}')
    sys.exit(0)

if action in ('start', 'reboot'):
    vmm = os.path.join(zone_root, 'bhyve.zone')

    if os.path.isfile(vmm):
        record('start-with-override ' + action)
    else:
        vmm = shutil.which('bhyve')
        record('start-with-bhyve ' + action)

    proc = subprocess.run([vmm, '-c', '1', '-m', '512M', '-s', '4,virtio-blk,/dev/zvol/rdsk/zones/disk0',
                           '-l', 'com1,/dev/zconsole'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode:
        sys.stderr.write(proc.stderr)
        set_state('stopped')
        sys.exit(proc.returncode)

    set_state('running')
    sys.exit(0)

if action in ('stop', 'delete', 'destroy'):
    if action != 'stop':
        shutil.rmtree(zone_root, ignore_errors=True)
    set_state('stopped')
    sys.exit(0)

sys.exit(0)
'''

RSHYVE_STUB = r'''#!/usr/bin/env python3
import os
import sys

args = sys.argv[1:]
log = os.environ['RSHYVE_LOG']
refused = []

with open(log, 'a') as fh:
    fh.write('launch ' + ' '.join(args) + '\n')

if any('ahci-hd' in arg for arg in args):
    refused.append('ahci-hd')

for flag in ('-D', '-k', '--json-config'):
    if flag in args:
        refused.append(flag)

if refused:
    with open(log, 'a') as fh:
        fh.write('REFUSED ' + ','.join(refused) + '\n')
    sys.exit(2)

with open(os.environ['RSHYVE_ACCEPTED'], 'a') as fh:
    fh.write('accepted\n')

sys.exit(0)
'''

BHYVE_STUB = r'''#!/usr/bin/env python3
import os
import sys

with open(os.environ['BHYVE_LOG'], 'a') as fh:
    fh.write('launch ' + ' '.join(sys.argv[1:]) + '\n')

sys.exit(0)
'''

ZFS_STUB = r'''#!/usr/bin/env python3
import os
import sys

with open(os.environ['ZFS_LOG'], 'a') as fh:
    fh.write(' '.join(sys.argv[1:]) + '\n')

sys.exit(0)
'''


class RshyveLifecycleTests(SimpleTestCase):
    """Play the complete rshyve lifecycle on a simulated SmartOS zone root."""

    databases = []

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix='rshyve-lifecycle-')
        self.addCleanup(shutil.rmtree, self.tmpdir, ignore_errors=True)
        self.bin = os.path.join(self.tmpdir, 'bin')
        self.zones = os.path.join(self.tmpdir, 'zones')
        os.makedirs(self.bin)
        os.makedirs(self.zones)

        self.zpool = self.zones.lstrip('/')
        self.vm = Vm(hvm_type=Vm.Hypervisor_BHYVE)
        self.vm.json = {
            'brand': 'bhyve',
            'zpool': self.zpool,
            'disks': [{'zpool': self.zpool, 'path': 'disk0', 'model': 'virtio', 'size': 1024}],
            'bhyve_extra_opts': '',
        }
        self.zone_root = '/%s/%s/root' % (self.zpool, self.vm.uuid)
        self.override = os.path.join(self.zone_root, 'bhyve.zone')
        self.marker = os.path.join(self.zone_root, '.esdc-rshyve')
        self.task_log = os.path.join(self.tmpdir, 'task.log')
        self.stub_log = os.path.join(self.tmpdir, 'vmadm.log')
        self.state_file = os.path.join(self.tmpdir, 'vmadm.state')
        self.rshyve_log = os.path.join(self.tmpdir, 'rshyve.log')
        self.rshyve_accepted = os.path.join(self.tmpdir, 'rshyve.accepted')
        self.bhyve_log = os.path.join(self.tmpdir, 'bhyve.log')
        self.zfs_log = os.path.join(self.tmpdir, 'zfs.log')
        self.rshyve_bin = os.path.join(self.bin, 'rshyve')

        self._write_stub('vmadm', VMADM_STUB)
        self._write_stub('rshyve', RSHYVE_STUB)
        self._write_stub('bhyve', BHYVE_STUB)
        self._write_stub('zfs', ZFS_STUB)

        self.env = os.environ.copy()
        self.env.update({
            'PATH': self.bin + os.pathsep + self.env['PATH'],
            'STUB_LOG': self.stub_log,
            'STUB_ZONE_ROOT': self.zone_root,
            'STUB_STATE_FILE': self.state_file,
            'RSHYVE_LOG': self.rshyve_log,
            'RSHYVE_ACCEPTED': self.rshyve_accepted,
            'BHYVE_LOG': self.bhyve_log,
            'ZFS_LOG': self.zfs_log,
        })

    def _write_stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, 'w') as fh:
            fh.write(body)
        os.chmod(path, 0o755)

    @staticmethod
    def _read(path):
        try:
            with open(path) as fh:
                return fh.read()
        except FileNotFoundError:
            return ''

    def _run(self, cmd, stdin=None):
        meta = {'output': {'returncode': 'returncode', 'stderr': 'message', 'stdout': 'json'}}

        # Run the command through the real esdc task executor, so the stderr -> result
        # 'message' mapping is the production one.  VmManage/VmStatus configure exactly
        # this output mapping, and task_log() uses result['message'] as the log detail.
        with patch.dict(os.environ, self.env):
            result = _execute.run(cmd, stdin.encode() if stdin else None, meta, False)

        message = result.get('message', b'').decode(errors='replace').strip()
        stdout = result.get('json', b'').decode(errors='replace')
        user = SimpleNamespace(id=1, username='playtest')
        task_id = task_id_from_string('1', owner_id=1, dc_id=1)

        with patch('api.task.utils.log') as log:
            task_log(task_id, 'playtest', user=user, owner=user, task_status=states.SUCCESS,
                     task_result=dict(result, message=message), dc_id=1, update_user_tasks=False)
            detail = log.call_args[0][0]['detail']

        with open(self.task_log, 'a') as fh:
            fh.write(detail + '\n')

        return SimpleNamespace(returncode=result['returncode'], stdout=stdout, stderr=message)

    def _create(self, recreate=False, enabled=True, binary=None):
        binary = binary or self.rshyve_bin

        with override_settings(VMS_RSHYVE_ENABLED=enabled, VMS_RSHYVE_BIN=binary):
            cmd = VmManage.create_cmd(self.vm, recreate=recreate)

        return self._run(cmd, stdin=json.dumps(self.vm.json))

    def _start(self, enabled=True, binary=None):
        binary = binary or self.rshyve_bin
        status = SimpleNamespace(vm=self.vm, detail='')

        with override_settings(VMS_RSHYVE_ENABLED=enabled, VMS_RSHYVE_BIN=binary), \
                patch.object(Vm, 'save'):
            cmd = VmStatus._start_cmd(status)

        return self._run(cmd)

    def _action(self, action, enabled=True, binary=None):
        binary = binary or self.rshyve_bin
        status = SimpleNamespace(vm=self.vm, detail='')

        with override_settings(VMS_RSHYVE_ENABLED=enabled, VMS_RSHYVE_BIN=binary):
            cmd = VmStatus._action_cmd(status, action)

        return self._run(cmd)

    def _prepare_zone(self):
        os.makedirs(self.zone_root, exist_ok=True)
        with open(self.override, 'wb') as fh:
            fh.write(b'old override')
        with open(self.marker, 'wb') as fh:
            fh.write(b'')

    def test_create_and_recreate_install_override_before_start(self):
        result = self._create()
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertTrue(os.path.isfile(self.override))
        self.assertTrue(os.path.isfile(self.marker))
        self.assertEqual(self._read(self.state_file), 'running')
        self.assertIn('call create', self._read(self.stub_log))
        self.assertIn('start-with-override start', self._read(self.stub_log))
        self.assertIn('launch', self._read(self.rshyve_log))
        self.assertNotIn('REFUSED', self._read(self.rshyve_log))
        self.assertIn('accepted', self._read(self.rshyve_accepted))
        self.assertEqual(self._read(self.bhyve_log), '')

        result = self._create(recreate=True)
        self.assertEqual(result.returncode, 0, result.stderr)

        stub_log = self._read(self.stub_log)
        self.assertIn('call delete', stub_log)
        self.assertEqual(stub_log.count('call create'), 2)
        self.assertEqual(stub_log.count('start-with-override start'), 2)
        self.assertEqual(self._read(self.rshyve_accepted).count('accepted'), 2)
        self.assertTrue(os.path.isfile(self.override))

    def test_start_and_reboot_refresh_override(self):
        self.assertEqual(self._create().returncode, 0)
        self.assertEqual(self._action('stop').returncode, 0)
        self.assertEqual(self._read(self.state_file), 'stopped')

        os.remove(self.override)
        os.remove(self.marker)

        result = self._start()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.isfile(self.override))
        self.assertTrue(os.path.isfile(self.marker))
        self.assertIn('start-with-override start', self._read(self.stub_log))
        self.assertEqual(self._read(self.rshyve_accepted).count('accepted'), 2)

        os.remove(self.override)
        os.remove(self.marker)

        result = self._action('reboot')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.isfile(self.override))
        self.assertTrue(os.path.isfile(self.marker))
        self.assertIn('start-with-override reboot', self._read(self.stub_log))
        self.assertEqual(self._read(self.rshyve_accepted).count('accepted'), 3)
        self.assertEqual(self._read(self.bhyve_log), '')

    def test_disable_removes_only_marked_override(self):
        self.assertEqual(self._create().returncode, 0)
        keep = os.path.join(self.zone_root, 'operator-file')
        with open(keep, 'w') as fh:
            fh.write('keep me')
        self.assertEqual(self._action('stop').returncode, 0)

        result = self._start(enabled=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(self.override))
        self.assertFalse(os.path.exists(self.marker))
        self.assertTrue(os.path.isfile(keep))
        self.assertEqual(self._read(keep), 'keep me')
        self.assertIn('launch', self._read(self.bhyve_log))
        self.assertEqual(self._read(self.rshyve_accepted).count('accepted'), 1)
        self.assertEqual(self._read(self.state_file), 'running')

    def test_missing_binary_falls_back_and_warns_in_task_log(self):
        self.assertEqual(self._create().returncode, 0)
        self.assertEqual(self._action('stop').returncode, 0)
        missing = os.path.join(self.tmpdir, 'missing-rshyve')

        result = self._start(binary=missing)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(self.override))
        self.assertFalse(os.path.exists(self.marker))
        self.assertIn('launch', self._read(self.bhyve_log))
        self.assertEqual(self._read(self.rshyve_accepted).count('accepted'), 1)
        self.assertIn('configured binary is not available; falling back to bhyve', self._read(self.task_log))
        self.assertEqual(self._read(self.state_file), 'running')

    def test_disabled_create_uses_plain_bhyve(self):
        result = self._create(enabled=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(self.override))
        self.assertFalse(os.path.exists(self.marker))
        self.assertIn('launch', self._read(self.bhyve_log))
        self.assertEqual(self._read(self.rshyve_log), '')
        self.assertEqual(self._read(self.state_file), 'running')

    def test_create_with_ahci_disk_does_not_install_override(self):
        self.vm.json = dict(self.vm.json, disks=[{'zpool': self.zpool, 'path': 'disk0', 'model': 'ahci', 'size': 1024}])

        result = self._create()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(self.override))
        self.assertFalse(os.path.exists(self.marker))
        self.assertIn('launch', self._read(self.bhyve_log))
        self.assertEqual(self._read(self.rshyve_log), '')
        self.assertEqual(self._read(self.state_file), 'running')
        self.assertIn('unsupported bhyve disk or option; falling back to bhyve', self._read(self.task_log))

    def test_ahci_disk_falls_back_without_starting_rshyve(self):
        self.vm.json = dict(self.vm.json, disks=[{'zpool': self.zpool, 'path': 'disk0', 'model': 'ahci', 'size': 1024}])
        self._prepare_zone()
        keep = os.path.join(self.zone_root, 'operator-file')
        with open(keep, 'w') as fh:
            fh.write('keep me')

        result = self._start()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(os.path.exists(self.override))
        self.assertFalse(os.path.exists(self.marker))
        self.assertTrue(os.path.isfile(keep))
        self.assertIn('launch', self._read(self.bhyve_log))
        self.assertEqual(self._read(self.rshyve_log), '')
        self.assertEqual(self._read(self.state_file), 'running')
        self.assertIn('unsupported bhyve disk or option; falling back to bhyve', self._read(self.task_log))

    def test_unsupported_extra_opts_fall_back_without_starting_rshyve(self):
        for opt in ('--json-config', '-D', '-k'):
            with self.subTest(option=opt):
                self.vm.json = dict(self.vm.json, bhyve_extra_opts=opt)
                self._prepare_zone()

                result = self._start()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(os.path.exists(self.override))
                self.assertFalse(os.path.exists(self.marker))
                self.assertIn('launch', self._read(self.bhyve_log))
                self.assertEqual(self._read(self.rshyve_log), '')
                self.assertEqual(self._read(self.state_file), 'running')
                self.assertIn('unsupported bhyve disk or option; falling back to bhyve', self._read(self.task_log))

    def test_stub_rshyve_enforces_upstream_constraints(self):
        base = [self.rshyve_bin, '-c', '1', '-m', '512M']

        for args in (['-s', '4,ahci-hd,/dev/zvol/rdsk/zones/disk0'], ['--json-config'], ['-D'], ['-k']):
            with self.subTest(args=args):
                result = subprocess.run(base + args, env=self.env, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True)
                self.assertNotEqual(result.returncode, 0)

        self.assertIn('REFUSED ahci-hd', self._read(self.rshyve_log))
        self.assertIn('REFUSED --json-config', self._read(self.rshyve_log))

        result = subprocess.run(base + ['-s', '4,virtio-blk,/dev/zvol/rdsk/zones/disk0'],
                                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(result.returncode, 0)
