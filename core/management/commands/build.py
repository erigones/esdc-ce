import glob
import os

from ._base import DanubeCloudCommand, CommandOption, CommandError


class Command(DanubeCloudCommand):
    help = 'Install project and python dependencies and build a software package suitable for deployment.'
    options = (
        CommandOption('-q', '--que', '--node', action='store_true', dest='que_only', default=False,
                      help='Build only compute node related stuff.'),
    )

    def build(self, que_only=False):
        """Helper for the build and build_que commands"""
        ctlsh = self.ctlsh
        pip_install = ['pip_install', '--update']
        compile_cmd = ['compile']

        if que_only:
            pip_install.append('--node')
            compile_cmd.append('--node')
        else:
            uname = self.local('uname -s', capture=True, raise_on_error=False).strip()

            if isinstance(uname, bytes):
                uname = uname.decode('utf-8', errors='replace')

            if uname == 'SunOS':
                raise CommandError('Running on compute node, did you forget to specify "--node"?')

        ctlsh(*pip_install)
        ctlsh(*compile_cmd)
        ctlsh('patch_envs')
        ctlsh('compilemessages')
        self.check_compiled_messages()

        if not que_only:
            ctlsh('gendoc')
            ctlsh('collectstatic', '--noinput', '--clear')
            self.local('git checkout var/www/static/.gitignore', raise_on_error=False)
            ctlsh('compress', '--force')

    def check_compiled_messages(self, locale_roots=None):
        """
        Fail the build when a translation catalog has no compiled .mo file or the .mo is older than the .po.
        This keeps translations an output of the official build instead of a manually produced artifact.
        """
        if locale_roots is None:
            # Non usare INSTALLED_APPS: il build gira con core.minimal_settings,
            # dove le app della GUI non sono installate.
            project_dir = os.path.realpath(self.PROJECT_DIR)
            locale_roots = []

            for entry in sorted(os.listdir(project_dir)):
                app_path = os.path.join(project_dir, entry)

                if os.path.isdir(os.path.join(app_path, 'locale')):
                    locale_roots.append(app_path)

        missing = []
        stale = []

        for root in locale_roots:
            for po_path in glob.glob(os.path.join(root, 'locale', '*', 'LC_MESSAGES', '*.po')):
                mo_path = po_path[:-3] + '.mo'
                rel_path = os.path.relpath(po_path, self.PROJECT_DIR)

                if not os.path.isfile(mo_path):
                    missing.append(rel_path)
                elif os.path.getmtime(mo_path) < os.path.getmtime(po_path):
                    stale.append(rel_path)

        if missing or stale:
            problems = []

            if missing:
                problems.append('missing .mo: %s' % ', '.join(sorted(missing)))

            if stale:
                problems.append('outdated .mo: %s' % ', '.join(sorted(stale)))

            raise CommandError('Compiled translation catalogs are missing or out of date (%s). '
                               'The build must run compilemessages before using these files.' % '; '.join(problems))

    def handle(self, que_only=False, **options):
        self.build(que_only=que_only)
        self.display('Success.', color='green')
