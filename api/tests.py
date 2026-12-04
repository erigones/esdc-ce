import datetime
import decimal
import io
import json
import os
import subprocess
import tempfile
import uuid
from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.utils.translation import gettext_lazy

from api.authentication import SessionAuthentication
from api.compat import is_non_str_iterable, total_seconds, unicode_http_header
from api.exceptions import ParseError, PermissionDenied
from api.fields import CharField, Field, get_component, humanize_strptime, is_simple_callable
from api.parsers import JSONParser
from api.renderers import JSONRenderer
from api.request import Request, is_form_media_type
from api.response import Response
from api.utils.encoders import JSONEncoder
from api.utils.formatting import camelcase_to_spaces, dedent, remove_trailing_string
from api.utils.mediatypes import MediaType, media_type_matches, order_by_precedence
from api.validators import (
    cidr_validator,
    cron_validator,
    ip_or_nic_validator,
    ip_validator,
    mac_address_validator,
    placeholder_validator,
)


class SessionAuthenticationCsrfTests(SimpleTestCase):
    """La verifica CSRF deve usare la HttpRequest sottostante anche con corpi form-encoded."""

    databases = []
    token = 'a' * 32

    def _api_request(self, body, content_type, **extra):
        request = RequestFactory().post('/dc/form/', body, content_type=content_type, **extra)
        request.COOKIES[settings.CSRF_COOKIE_NAME] = self.token
        request.META['CSRF_COOKIE'] = self.token
        return Request(request)

    def test_form_encoded_post_passes_csrf(self):
        body = urlencode({'csrfmiddlewaretoken': self.token, 'name': 'playtestdc'})
        SessionAuthentication().enforce_csrf(
            self._api_request(body, 'application/x-www-form-urlencoded'))

    def test_missing_token_is_rejected(self):
        body = urlencode({'name': 'playtestdc'})
        with self.assertRaises(PermissionDenied):
            SessionAuthentication().enforce_csrf(
                self._api_request(body, 'application/x-www-form-urlencoded'))

    def test_json_post_uses_csrf_header(self):
        SessionAuthentication().enforce_csrf(
            self._api_request('{"name": "playtestdc"}', 'application/json', **{settings.CSRF_HEADER_NAME: self.token}))


class ApiJSONEncoderTests(SimpleTestCase):
    """Verifica la codifica JSON usata dalle risposte API."""

    databases = []

    def test_encodes_common_api_types(self):
        value = {
            'datetime': datetime.datetime(2026, 12, 3, 12, 30, tzinfo=datetime.timezone.utc),
            'date': datetime.date(2026, 12, 3),
            'time': datetime.time(12, 30),
            'decimal': decimal.Decimal('1.25'),
            'uuid': uuid.UUID('12345678-1234-5678-1234-567812345678'),
            'timedelta': datetime.timedelta(seconds=90),
            'bytes': b'ok',
        }

        encoded = json.dumps(value, cls=JSONEncoder)

        self.assertEqual(json.loads(encoded), {
            'datetime': '2026-12-03T12:30:00Z',
            'date': '2026-12-03',
            'time': '12:30:00',
            'decimal': 1.25,
            'uuid': '12345678-1234-5678-1234-567812345678',
            'timedelta': '90.0',
            'bytes': 'ok',
        })

    def test_encodes_lazy_translation_strings(self):
        self.assertEqual(json.dumps({'label': gettext_lazy('VM')}, cls=JSONEncoder), '{"label": "VM"}')


class ApiCompatTests(SimpleTestCase):
    """Verifica gli helper di compatibilita' rimasti dopo la rimozione di six."""

    databases = []

    def test_is_non_str_iterable_rejects_strings_and_lazy_strings(self):
        self.assertFalse(is_non_str_iterable('text'))
        self.assertFalse(is_non_str_iterable(gettext_lazy('testo')))

    def test_is_non_str_iterable_accepts_containers(self):
        self.assertTrue(is_non_str_iterable([1, 2]))
        self.assertTrue(is_non_str_iterable({'a': 1}))
        self.assertTrue(is_non_str_iterable(item for item in (1, 2)))
        self.assertFalse(is_non_str_iterable(42))

    def test_unicode_http_header_decodes_latin1_bytes(self):
        self.assertEqual(unicode_http_header(b'caf\xe9'), 'caf\xe9')

    def test_unicode_http_header_passes_string_through(self):
        self.assertEqual(unicode_http_header('caffe'), 'caffe')

    def test_total_seconds_uses_timedelta_seconds(self):
        self.assertEqual(total_seconds(datetime.timedelta(seconds=90)), 90.0)


class ApiRequestParsingTests(SimpleTestCase):
    """Verifica il parsing di media type e JSON senza database."""

    databases = []

    def test_is_form_media_type_accepts_urlencoded_with_charset(self):
        self.assertTrue(is_form_media_type('application/x-www-form-urlencoded; charset=UTF-8'))

    def test_is_form_media_type_accepts_multipart_with_boundary(self):
        self.assertTrue(is_form_media_type('multipart/form-data; boundary=xyz'))

    def test_is_form_media_type_rejects_json(self):
        self.assertFalse(is_form_media_type('application/json'))

    def test_json_parser_reads_utf8_stream(self):
        self.assertEqual(JSONParser().parse(io.BytesIO(b'{"name": "esdc"}')), {'name': 'esdc'})

    def test_json_parser_wraps_invalid_json_in_parse_error(self):
        with self.assertRaises(ParseError) as ctx:
            JSONParser().parse(io.BytesIO(b'{invalid'))

        self.assertIn('JSON parse error', str(ctx.exception))


class ApiRendererTests(SimpleTestCase):
    """Verifica il renderer JSON e la lettura dei parametri di media type."""

    databases = []

    def test_json_renderer_returns_bytes_with_compact_separators(self):
        self.assertEqual(JSONRenderer().render({'a': 1}), b'{"a":1}')

    def test_json_renderer_returns_empty_bytes_for_none(self):
        self.assertEqual(JSONRenderer().render(None), b'')

    def test_json_renderer_escapes_line_separators(self):
        self.assertEqual(JSONRenderer().render({'x': '\u2028\u2029'}), b'{"x":"\\u2028\\u2029"}')

    def test_json_renderer_reads_indent_from_media_type(self):
        renderer = JSONRenderer()

        self.assertEqual(renderer.get_indent('application/json; indent=4', {}), 4)
        self.assertEqual(renderer.get_indent('application/json; indent=99', {}), 8)
        self.assertIsNone(renderer.get_indent('application/json; indent=0', {}))

    def test_json_renderer_falls_back_to_context_indent(self):
        self.assertEqual(JSONRenderer().get_indent(None, {'indent': 2}), 2)


class ApiResponseTests(SimpleTestCase):
    """Verifica la risposta API di base."""

    databases = []

    def test_status_text_uses_http_client_responses(self):
        self.assertEqual(Response(status=200).status_text, 'OK')
        self.assertEqual(Response(status=404).status_text, 'Not Found')

    def test_unknown_status_has_empty_text(self):
        self.assertEqual(Response(status=499).status_text, '')

    def test_headers_are_applied(self):
        self.assertEqual(Response({'a': 1}, headers={'X-Test': 'value'})['X-Test'], 'value')


class ApiMediaTypeTests(SimpleTestCase):
    """Verifica il confronto dei media type usato dalla negoziazione."""

    databases = []

    def test_media_type_matches_with_parameters(self):
        self.assertTrue(media_type_matches('application/json', 'application/json; indent=4'))

    def test_media_type_mismatch(self):
        self.assertFalse(media_type_matches('text/plain', 'application/json'))

    def test_media_type_precedence(self):
        media_type = MediaType('application/json; indent=4')

        self.assertEqual((media_type.main_type, media_type.sub_type), ('application', 'json'))
        self.assertEqual(media_type.precedence, 3)
        self.assertEqual(str(media_type), 'application/json; indent=4')

    def test_order_by_precedence(self):
        ordered = order_by_precedence(['*/*', 'text/*', 'application/json', 'application/json; indent=4'])

        self.assertEqual(ordered, [
            {'application/json; indent=4'},
            {'application/json'},
            {'text/*'},
            {'*/*'},
        ])


class ApiFormattingTests(SimpleTestCase):
    """Verifica gli helper di formattazione delle descrizioni delle view."""

    databases = []

    def test_dedent_removes_common_indent(self):
        self.assertEqual(dedent('Summary\n    line one\n    line two'), 'Summary\nline one\nline two')

    def test_remove_trailing_string(self):
        self.assertEqual(remove_trailing_string('VMView', 'View'), 'VM')
        self.assertEqual(remove_trailing_string('View', 'View'), 'View')

    def test_camelcase_to_spaces(self):
        self.assertEqual(camelcase_to_spaces('CamelCaseNames'), 'Camel Case Names')
        self.assertEqual(camelcase_to_spaces('some_name'), 'Some Name')


class ApiFieldHelperTests(SimpleTestCase):
    """Verifica gli helper dei campi serializzatore toccati dal porting."""

    databases = []

    @staticmethod
    def _no_args():
        return None

    @staticmethod
    def _one_arg(value):
        return value

    def test_is_simple_callable_accepts_zero_argument_callables(self):
        self.assertTrue(is_simple_callable(self._no_args))
        self.assertFalse(is_simple_callable(self._one_arg))
        self.assertFalse(is_simple_callable(1))

    def test_is_simple_callable_accepts_bound_method_with_defaults(self):
        class Obj:
            def method(self, value=1):
                return value

        self.assertTrue(is_simple_callable(Obj().method))

    def test_get_component_from_mapping_and_object(self):
        class Obj:
            value = 3

            def computed(self):
                return 4

        self.assertEqual(get_component({'value': 1}, 'value'), 1)
        self.assertEqual(get_component(Obj(), 'value'), 3)
        self.assertEqual(get_component(Obj(), 'computed'), 4)
        self.assertIsNone(get_component({}, 'missing'))

    def test_humanize_strptime(self):
        self.assertEqual(humanize_strptime('%Y-%m-%d %H:%M:%S'), 'YYYY-MM-DD hh:mm:ss')

    def test_field_to_native_keeps_lazy_string_as_string(self):
        self.assertEqual(Field().to_native(gettext_lazy('lazy')), 'lazy')

    def test_field_to_native_handles_list_and_dict(self):
        field = Field()

        self.assertEqual(field.to_native([1, 'a']), [1, 'a'])
        self.assertEqual(list(field.to_native({'b': 2, 'a': 1}).items()), [('b', 2), ('a', 1)])

    def test_char_field_from_native_coerces_values(self):
        field = CharField(allow_none=True)

        self.assertEqual(field.from_native('x'), 'x')
        self.assertIsNone(field.from_native(None))
        self.assertEqual(field.from_native(5), '5')


class ApiValidatorTests(SimpleTestCase):
    """Verifica validatori API che non richiedono accesso al database."""

    databases = []

    def test_mac_address_validator_accepts_unicast(self):
        mac_address_validator('02:00:00:00:00:01')

    def test_mac_address_validator_rejects_reserved_prefix(self):
        with self.assertRaises(ValidationError):
            mac_address_validator('00:00:00:00:00:01')

    def test_cron_validator_accepts_five_columns(self):
        cron_validator('*/5 0 * * *')

    def test_cron_validator_rejects_wrong_column_count(self):
        with self.assertRaises(ValidationError):
            cron_validator('* * *')

    def test_cidr_validator_returns_interface(self):
        interface = cidr_validator('192.0.2.1/24', return_ip_interface=True)

        self.assertEqual(str(interface), '192.0.2.1/24')

    def test_ip_validator_accepts_public_address(self):
        ip_validator('192.0.2.1')

    def test_ip_validator_rejects_reserved_address(self):
        with self.assertRaises(ValidationError):
            ip_validator('240.0.0.1')

    def test_ip_or_nic_validator_accepts_ip_and_nic(self):
        ip_or_nic_validator('192.0.2.1')
        ip_or_nic_validator('nics[0]')

    def test_ip_or_nic_validator_rejects_other_values(self):
        with self.assertRaises(ValidationError):
            ip_or_nic_validator('bogus')

    def test_placeholder_validator_formats_known_placeholders(self):
        self.assertEqual(placeholder_validator('host {host}', host='node1'), 'host node1')

    def test_placeholder_validator_rejects_unknown_placeholders(self):
        with self.assertRaises(ValidationError):
            placeholder_validator('host {missing}', host='node1')


class RshyveSupportTests(SimpleTestCase):
    """Verifica il supporto sperimentale rshyve per le VM bhyve."""

    databases = []

    @staticmethod
    def _vm(hvm_type, zpool):
        from vms.models import Vm

        vm = Vm(hvm_type=hvm_type)
        vm.json = {'brand': 'bhyve' if hvm_type == Vm.Hypervisor_BHYVE else 'kvm', 'zpool': zpool}
        return vm

    @staticmethod
    def _run(cmd):
        return subprocess.run(['bash', '-c', cmd], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_rshyve_cmd_is_empty_for_non_bhyve(self):
        from vms.models import Vm

        vm = self._vm(Vm.Hypervisor_KVM, 'zones')

        with override_settings(VMS_RSHYVE_ENABLED=True, VMS_RSHYVE_BIN='/opt/rshyve/rshyve'):
            self.assertEqual(vm.rshyve_cmd(), '')

    def test_rshyve_installs_and_removes_only_its_own_override(self):
        from vms.models import Vm

        with tempfile.TemporaryDirectory() as tmpdir:
            zpool = tmpdir.lstrip('/')
            vm = self._vm(Vm.Hypervisor_BHYVE, zpool)
            zone_root = os.path.join('/', zpool, vm.uuid, 'root')
            os.makedirs(zone_root)
            binary = os.path.join(tmpdir, 'rshyve')

            with open(binary, 'w') as fh:
                fh.write('#!/bin/sh\nexit 0\n')
            os.chmod(binary, 0o755)

            override = os.path.join(zone_root, 'bhyve.zone')
            marker = os.path.join(zone_root, '.esdc-rshyve')

            with override_settings(VMS_RSHYVE_ENABLED=True, VMS_RSHYVE_BIN=binary):
                self._run(vm.rshyve_cmd())

            self.assertTrue(os.path.isfile(override))
            self.assertTrue(os.access(override, os.X_OK))
            self.assertTrue(os.path.isfile(marker))
            with open(override, 'rb') as fh:
                self.assertEqual(fh.read(), b'#!/bin/sh\nexit 0\n')

            with override_settings(VMS_RSHYVE_ENABLED=False, VMS_RSHYVE_BIN=binary):
                self._run(vm.rshyve_cmd())

            self.assertFalse(os.path.lexists(override))
            self.assertFalse(os.path.lexists(marker))

    def test_rshyve_missing_binary_falls_back_without_failing(self):
        from vms.models import Vm

        with tempfile.TemporaryDirectory() as tmpdir:
            zpool = tmpdir.lstrip('/')
            vm = self._vm(Vm.Hypervisor_BHYVE, zpool)
            zone_root = os.path.join('/', zpool, vm.uuid, 'root')
            os.makedirs(zone_root)
            override = os.path.join(zone_root, 'bhyve.zone')
            marker = os.path.join(zone_root, '.esdc-rshyve')

            with override_settings(VMS_RSHYVE_ENABLED=True, VMS_RSHYVE_BIN=os.path.join(tmpdir, 'missing')):
                result = self._run(vm.rshyve_cmd())

            self.assertIn(b'not available', result.stderr)
            self.assertFalse(os.path.lexists(override))
            self.assertFalse(os.path.lexists(marker))

    def test_rshyve_skips_ahci_disks_and_removes_managed_override(self):
        from vms.models import Vm

        with tempfile.TemporaryDirectory() as tmpdir:
            zpool = tmpdir.lstrip('/')
            vm = self._vm(Vm.Hypervisor_BHYVE, zpool)
            vm.json = {'brand': 'bhyve', 'zpool': zpool, 'disks': [{'model': 'ahci'}]}
            zone_root = os.path.join('/', zpool, vm.uuid, 'root')
            os.makedirs(zone_root)
            binary = os.path.join(tmpdir, 'rshyve')
            override = os.path.join(zone_root, 'bhyve.zone')
            marker = os.path.join(zone_root, '.esdc-rshyve')

            with open(binary, 'w') as fh:
                fh.write('#!/bin/sh\nexit 0\n')
            os.chmod(binary, 0o755)
            with open(override, 'wb') as fh:
                fh.write(b'old rshyve copy')
            with open(marker, 'wb') as fh:
                fh.write(b'')

            with override_settings(VMS_RSHYVE_ENABLED=True, VMS_RSHYVE_BIN=binary):
                result = self._run(vm.rshyve_cmd())

            self.assertIn(b'unsupported bhyve disk', result.stderr)
            self.assertFalse(os.path.lexists(override))
            self.assertFalse(os.path.lexists(marker))

    def test_rshyve_start_command_runs_before_vmadm_start(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from api.vm.status.vm_status import VmStatus
        from vms.models import Vm

        vm = self._vm(Vm.Hypervisor_BHYVE, 'zones')
        status = SimpleNamespace(vm=vm, detail='')

        with patch.object(Vm, 'save'), override_settings(VMS_RSHYVE_ENABLED=True,
                                                         VMS_RSHYVE_BIN='/opt/rshyve/rshyve'):
            cmd = VmStatus._start_cmd(status)

        self.assertTrue(cmd.startswith('if [ -x /opt/rshyve/rshyve ]'))
        self.assertLess(cmd.index('bhyve.zone'), cmd.index('vmadm start'))
        self.assertIn('order=c', cmd)

    def test_rshyve_start_command_executes_before_fake_vmadm(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from api.vm.status.vm_status import VmStatus
        from vms.models import Vm

        with tempfile.TemporaryDirectory() as tmpdir:
            zpool = tmpdir.lstrip('/')
            vm = self._vm(Vm.Hypervisor_BHYVE, zpool)
            zone_root = os.path.join('/', zpool, vm.uuid, 'root')
            bin_dir = os.path.join(tmpdir, 'bin')
            os.makedirs(zone_root)
            os.makedirs(bin_dir)
            binary = os.path.join(tmpdir, 'rshyve')
            override = os.path.join(zone_root, 'bhyve.zone')
            vmadm_log = os.path.join(tmpdir, 'vmadm.log')

            with open(binary, 'w') as fh:
                fh.write('#!/bin/sh\nexit 0\n')
            os.chmod(binary, 0o755)

            with open(os.path.join(bin_dir, 'vmadm'), 'w') as fh:
                fh.write('#!/bin/sh\necho "$@" >> "%s"\n' % vmadm_log)
            os.chmod(os.path.join(bin_dir, 'vmadm'), 0o755)

            status = SimpleNamespace(vm=vm, detail='')

            with patch.object(Vm, 'save'), override_settings(VMS_RSHYVE_ENABLED=True, VMS_RSHYVE_BIN=binary):
                cmd = VmStatus._start_cmd(status)

            env = os.environ.copy()
            env['PATH'] = bin_dir + ':' + env['PATH']
            subprocess.run(['bash', '-c', cmd], check=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            self.assertTrue(os.path.isfile(override))
            with open(vmadm_log) as fh:
                self.assertIn('start %s order=c' % vm.uuid, fh.read())


class CeleryExecuteSignatureTests(SimpleTestCase):
    """Verifica che il task que.tasks.execute accetti i kwargs di MetaTask (fix 0644a4c).

    Celery 5 valida gli argomenti del messaggio contro la firma di run() gia' dentro
    apply_async(): senza lock, block e check_user_tasks ogni task verso i nodi
    falliva con TypeError al momento dell'invio, prima di raggiungere il worker.
    """

    databases = []

    def test_execute_accepts_meta_task_keywords(self):
        from unittest.mock import patch

        from que.erigonesd import cq
        from que.tasks import _execute

        # Stessi argomenti che que.tasks.execute() passa a _execute.apply_async().
        kwargs = {
            'meta': {'nolog': False},
            'callback': None,
            'lock': 'lock-que.tasks.execute',
            'block': 'block-que.tasks.execute',
            'check_user_tasks': True,
        }

        with patch.object(cq, 'send_task') as send_task:
            _execute.apply_async(args=('/bin/true', None), kwargs=kwargs, queue='mgmt',
                                 task_id='44d5a2c4-1c53-4a1d-9a49-30a1c4f4dd44', add_to_parent=False)

        # Il mock sostituisce solo l'invio sul broker: la validazione della firma e' gia' avvenuta.
        send_task.assert_called_once()
        self.assertEqual(send_task.call_args[0][0], 'que.tasks.execute')
        self.assertEqual(send_task.call_args[0][2], kwargs)


class SioPayloadEncodingTests(SimpleTestCase):
    """Verifica la codifica dei payload Socket.IO prima del packet encoder (fix 57f0ddb).

    Le risposte API contengono set, datetime e Decimal; se arrivano intatti a
    python-socketio il packet encoder solleva TypeError e l'evento viene perso.
    """

    databases = []

    payload = {
        'tags': {'node1', 'node2'},
        'when': datetime.datetime(2026, 12, 3, 12, 30, tzinfo=datetime.timezone.utc),
        'amount': decimal.Decimal('1.25'),
    }

    def test_emit_converts_api_types_to_json(self):
        from unittest.mock import patch

        from sio import server as sio_server

        with patch.object(sio_server.sio, 'emit') as emit:
            sio_server._emit_to('sid1', 'message', (self.payload,))

        emit.assert_called_once()
        event, data = emit.call_args[0]
        self.assertEqual(event, 'message')
        self.assertEqual(data['when'], '2026-12-03T12:30:00Z')
        self.assertEqual(data['amount'], 1.25)
        self.assertEqual(sorted(data['tags']), ['node1', 'node2'])
        # Questo e' esattamente cio' che fa packet.encode(): con un set al suo interno fallirebbe.
        self.assertIn('2026-12-03T12:30:00Z', json.dumps(data))

    def test_emit_preserves_multiple_arguments(self):
        from unittest.mock import patch

        from sio import server as sio_server

        with patch.object(sio_server.sio, 'emit') as emit:
            sio_server._emit_to('sid1', 'task_status', (self.payload, 'queued'))

        data = emit.call_args[0][1]
        self.assertIsInstance(data, list)
        self.assertEqual(data[0]['amount'], 1.25)
        self.assertEqual(json.loads(json.dumps(data))[1], 'queued')
