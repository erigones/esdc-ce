import gettext
import os
import shutil
import tempfile
from io import StringIO
from unittest import mock, skipUnless

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from core.management.commands.build import Command as BuildCommand


class BuildTranslationsTests(SimpleTestCase):
    """Verifica che le traduzioni compilate siano un artefatto del build ufficiale."""

    databases = []

    def _command(self):
        return BuildCommand(stdout=StringIO(), stderr=StringIO())

    def test_build_compiles_messages_before_documentation(self):
        command = self._command()
        calls = []

        def fake_ctlsh(*args, **kwargs):
            calls.append(args)

        with mock.patch.object(BuildCommand, 'ctlsh', side_effect=fake_ctlsh), \
                mock.patch.object(BuildCommand, 'local', return_value='Linux'), \
                mock.patch.object(BuildCommand, 'check_compiled_messages') as check_mock:
            command.build(que_only=False)

        commands = [args[0] for args in calls]

        self.assertIn('compilemessages', commands)
        self.assertIn('gendoc', commands)
        self.assertLess(commands.index('compilemessages'), commands.index('gendoc'))
        check_mock.assert_called_once_with()

    def test_check_fails_when_compiled_catalog_is_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            po_path = self._create_po(tmpdir)

            with self.assertRaisesMessage(CommandError, 'missing .mo'):
                self._command().check_compiled_messages(locale_roots=[tmpdir])

            self._create_mo(po_path)

            self._command().check_compiled_messages(locale_roots=[tmpdir])

    def test_check_fails_when_compiled_catalog_is_outdated(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            po_path = self._create_po(tmpdir)
            mo_path = self._create_mo(po_path)

            # Il catalogo compilato e' piu' vecchio del .po: compilemessages non e' stato rieseguito.
            os.utime(mo_path, (os.path.getmtime(po_path) - 60, os.path.getmtime(po_path) - 60))

            with self.assertRaisesMessage(CommandError, 'outdated .mo'):
                self._command().check_compiled_messages(locale_roots=[tmpdir])

    @skipUnless(shutil.which('msgfmt'), 'msgfmt (gettext) non e\' installato')
    def test_compilemessages_produces_italian_catalog_from_scratch(self):
        source_po = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                 'gui', 'locale', 'it', 'LC_MESSAGES', 'django.po')

        with tempfile.TemporaryDirectory() as tmpdir:
            po_dir = os.path.join(tmpdir, 'gui', 'locale', 'it', 'LC_MESSAGES')
            os.makedirs(po_dir)
            po_path = os.path.join(po_dir, 'django.po')
            shutil.copyfile(source_po, po_path)

            previous_cwd = os.getcwd()

            try:
                os.chdir(tmpdir)
                call_command('compilemessages', verbosity=0)
            finally:
                os.chdir(previous_cwd)

            mo_path = os.path.join(po_dir, 'django.mo')
            self.assertTrue(os.path.isfile(mo_path), 'compilemessages non ha creato django.mo')
            self.assertGreater(os.path.getsize(mo_path), 0)

            with open(mo_path, 'rb') as mo_file:
                translations = gettext.GNUTranslations(mo_file)

            self.assertEqual(translations.gettext('Hint'), 'Suggerimento')
            self.assertEqual(translations.gettext('Press "1g" for 1024 MB'), 'Digitare "1g" per 1024 MB')

    def _create_po(self, root):
        po_dir = os.path.join(root, 'locale', 'it', 'LC_MESSAGES')
        os.makedirs(po_dir)
        po_path = os.path.join(po_dir, 'django.po')

        with open(po_path, 'w', encoding='utf-8') as po_file:
            po_file.write('msgid ""\nmsgstr ""\n"Language: it\\n"\n\n'
                          'msgid "Hint"\nmsgstr "Suggerimento"\n')

        return po_path

    def _create_mo(self, po_path):
        mo_path = po_path[:-3] + '.mo'

        with open(mo_path, 'wb') as mo_file:
            mo_file.write(b'\xde\x12\x04\x95')

        return mo_path
