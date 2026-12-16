import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


class Distribution(unittest.TestCase):
    def test_reproducible_committed_source_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tool = root/'tools/package.py'
            tool.parent.mkdir()
            shutil.copyfile(Path(__file__).resolve().parents[1]/'tools/package.py', tool)
            (root/'VERSION').write_text('1.2.3\n')
            (root/'README.md').write_text('approved bytes')
            (root/'INIT.md').write_text('approved entry point')
            for args in (['init', '-q'], ['add', 'VERSION', 'README.md', 'INIT.md', 'tools'],
                         ['-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture']):
                subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)
            (root/'README.md').write_text('uncommitted change')
            (root/'INIT.md').write_text('uncommitted entry point')
            (root/'untracked.txt').write_text('must not ship')
            outputs = []
            for dest in ('first', 'second'):
                subprocess.run([sys.executable, tool, '--output', root/dest], cwd=root, check=True, capture_output=True)
                archive = root/dest/'pipeliner-1.2.3.zip'
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                self.assertEqual(archive.with_suffix('.zip.sha256').read_text(), f'{digest}  {archive.name}\n')
                with ZipFile(archive) as z:
                    self.assertEqual(z.read('pipeliner-1.2.3/README.md'), b'approved bytes')
                    self.assertEqual(z.read('pipeliner-1.2.3/INIT.md'), b'approved entry point')
                    self.assertNotIn('pipeliner-1.2.3/untracked.txt', z.namelist())
                outputs.append(digest)
            self.assertEqual(*outputs)
