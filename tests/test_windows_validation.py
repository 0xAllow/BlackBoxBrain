"""Portable regression checks for the Windows preflight. No package downloads."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import venv

import startup
from backend import shortcuts
from tests import verify_windows as verify


class Installer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='BBB test ')
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def test_digest_and_selection(self):
        with self.assertRaises(ValueError):
            startup.verify_pdf(self.root)
        wheel=self.root/startup.PDF_WHEEL
        wheel.write_bytes(b'fixture')
        with self.assertRaisesRegex(ValueError,'checksum'):
            startup.verify_pdf(self.root)
        with patch.object(startup,'PDF_DIGEST',hashlib.sha256(b'fixture').hexdigest()):
            startup.verify_pdf(self.root)
            old=self.root/'pymupdf-1.26.6.whl'
            old.write_bytes(wheel.read_bytes())
            with self.assertRaises(ValueError):
                startup.verify_pdf(self.root)
            wheel.unlink()
            with self.assertRaises(ValueError):
                startup.verify_pdf(self.root)

    def test_staged_inputs(self):
        verify.stage(self.root)
        for file in ('startup.py','backend/check_install.py','backend/requirements.txt',
                     'tests/verify_windows.py','tests/test_local.py','index.html',
                     'INSTALL_Windows.bat','START_BlackBoxBrain.bat'):
            self.assertEqual((self.root/file).read_bytes(),(startup.ROOT/file).read_bytes())
        self.assertFalse(any((self.root/name).exists() for name in ('data','.env','.venv','backups')))

    def test_check_diagnostics(self):
        venv.EnvBuilder(with_pip=False).create(self.root)
        py=self.root/startup.PYTHON.relative_to(startup.VENV)
        site=Path(subprocess.check_output([py,'-I','-c',
            "import sysconfig;print(sysconfig.get_path('purelib'))"],text=True).strip())
        dist=site/'example-1.dist-info'
        dist.mkdir()
        (dist/'METADATA').write_text('Name: example\nVersion: 1\n')
        output=io.StringIO()
        with patch.multiple(startup,VENV=self.root,PYTHON=py),contextlib.redirect_stdout(output):
            self.assertTrue(startup.ready(['example==1']))
            self.assertFalse(startup.ready(['example==2']))
            self.assertFalse(output.getvalue())
            self.assertFalse(startup.ready(['example==2','absent==3'],details=True))
        self.assertIn('example: required 2, found 1',output.getvalue())
        self.assertIn('absent: required 3, found missing',output.getvalue())

    def test_windows_shortcut_failure(self):
        ok=subprocess.CompletedProcess([],0)
        failed=subprocess.CompletedProcess([],1)
        with patch.object(startup,'os',name='nt') as platform, patch.object(startup,'ready',return_value=True), \
             patch.object(startup,'record'),patch.object(startup,'command',side_effect=[ok,failed,ok]), \
             patch.object(sys,'argv',['startup.py','--prepare']),contextlib.redirect_stderr(io.StringIO()) as errors:
            platform.name='nt'
            with self.assertRaises(SystemExit) as failure:
                startup.main()
            self.assertEqual(failure.exception.code,1)
            self.assertIn('Windows shortcuts failed',errors.getvalue())
            sys.argv.append('--no-shortcuts')
            self.assertEqual(startup.main(),0)

    def test_shortcut_destinations(self):
        exe=self.root/'.venv/Scripts/pythonw.exe'
        exe.parent.mkdir(parents=True)
        exe.touch()
        with patch.object(shortcuts,'ROOT',self.root),patch.object(subprocess,'run') as run, \
             patch.dict(os.environ,SystemRoot=str(self.root),BBB_CHECK_FOLDER='inherited'):
            shortcuts.windows()
            self.assertEqual(run.call_args.kwargs['env']['BBB_CHECK_FOLDER'],'')
            shortcuts.windows(self.root/'links')
            self.assertEqual(run.call_args.kwargs['env']['BBB_CHECK_FOLDER'],str(self.root/'links'))
            self.assertTrue(run.call_args.kwargs['check'])

    def test_failed_download_report_hides_command_and_path(self):
        error=subprocess.CalledProcessError(1,['private-command',str(self.root)])
        with patch.object(verify,'ROOT',self.root),patch.object(verify,'stage'), \
             patch.object(sys,'platform','win32'),patch.object(sys,'path',sys.path.copy()), \
             patch.object(verify.sysconfig,'get_platform',return_value='win-amd64'), \
             patch.object(subprocess,'run',side_effect=[None,error]) as run, \
             contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(verify.main(self.root),1)
            self.assertEqual(run.call_count,2)
            self.assertIn('--no-index',run.call_args.args[0])
            self.assertFalse(run.call_args.kwargs['cwd'].exists())
        report,=self.root.glob('Windows-check-*.json')
        info=json.loads(report.read_text())
        self.assertEqual(info['status'],'failed')
        self.assertEqual(info['failed_step'],'download pinned binaries')
        self.assertEqual(info['exit_code'],1)
        self.assertNotIn('private-command',report.read_text())
        self.assertNotIn(self.root.name,report.read_text())

    @unittest.skipIf(sys.platform=='win32','Requires a non-Windows host')
    def test_native_guard(self):
        verify.stage(self.root)
        result=subprocess.run([sys.executable,'-I','-B','startup.py','--verify-windows'],
                              cwd=self.root,capture_output=True,text=True,timeout=10)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('native Windows',result.stderr)
