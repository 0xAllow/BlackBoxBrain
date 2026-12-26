"""Portable installer integration checks. No executable wheel or real vault."""
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import startup


class PdfInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='BBB test ')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()  # Canonicalize Windows Temp aliases before .venv guard.
        self.source = self.root / startup.PDF_WHEEL
        self.payload = b'checksum fixture'
        self.digest = hashlib.sha256(self.payload).hexdigest()

    def test_missing_and_modified(self):
        with patch.object(sys, 'platform', 'win32'):
            for data, reason in [(None, 'Missing'), (b'invalid', 'checksum')]:
                if data:
                    self.source.write_bytes(data)
                with self.assertRaisesRegex(RuntimeError, reason):
                    with startup.pdf_source(self.root, {}):
                        self.fail('Reached install')

    def test_offline_repair(self):
        self.source.write_bytes(self.payload)
        installed = []
        def run(args, **kw):
            if 'install' in args:
                self.assertIn('--force-reinstall', args)
                self.assertIn('--no-index', args)
                self.assertNotIn('--index-url', args)
                wheel = Path(args[-1])
                self.assertNotEqual(wheel, self.source)
                self.source.write_bytes(b'changed')
                self.assertEqual(wheel.read_bytes(), self.payload)
                installed.append(wheel)
            return subprocess.CompletedProcess(args, 0)
        with patch.object(sys, 'platform', 'win32'), patch.object(subprocess, 'run', side_effect=run), \
             patch.multiple(startup, ROOT=self.root, VENV=self.root/'.venv', PDF_DIGEST=self.digest), \
             patch.object(startup, 'ready', return_value=True), redirect_stdout(io.StringIO()):
            startup.setup(startup.pins(), repair=True, wheelhouse=self.root)
        self.assertEqual(len(installed), 1)
        self.assertFalse(installed[0].exists())
        self.assertFalse((self.root/'.setup.lock').exists())

    def test_online_rejection_and_cleanup(self):
        folders = []
        def download(args, **kw):
            self.assertIn('PyMuPDF==2.2', args)
            self.assertIn('--no-deps', args)
            self.assertTrue(kw['check'])
            folder = Path(args[args.index('--dest')+1])
            folders.append(folder)
            (folder/startup.PDF_WHEEL).write_bytes(b'unexpected')
        with patch.object(sys, 'platform', 'win32'), patch.object(subprocess, 'run', side_effect=download):
            with self.assertRaisesRegex(RuntimeError, 'checksum'):
                with startup.pdf_source(None, {}):
                    self.fail('Reached install')
        self.assertFalse(folders[0].exists())

    def test_linux_passthrough(self):
        with patch.object(sys, 'platform', 'linux'), patch.object(subprocess, 'run') as command:
            with startup.pdf_source(None, {}) as files:
                self.assertEqual(files, [])
            command.assert_not_called()
