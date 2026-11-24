import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]

class ShowcaseTests(unittest.TestCase):
    def render(self, folder, payload):
        file = folder / 'input.json'
        file.write_text(json.dumps(payload))
        return subprocess.run([sys.executable, '-m', 'pipeliner.showcase', str(file), str(folder / 'review.html')], cwd=ROOT, capture_output=True)

    def test_candidate_scoped_safe_static_output(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            data = json.loads((ROOT/'examples/showcase.json').read_text())
            data['title'] = '<script>alert(1)</script>'
            self.assertEqual(self.render(folder, data).returncode, 0)
            page = (folder/'review.html').read_text()
            self.assertIn('&lt;script&gt;', page)
            self.assertNotIn('<script>', page)
            self.assertLess(page.index('QA findings'), page.index('Testing checklist'))
            self.assertIn(data['build'], page)
            self.assertIn('type="checkbox"', page)
            self.assertIn('Human findings', page)

    def test_missing_candidate_rejected_without_overwrite(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            output = folder/'review.html'
            output.write_text('existing')
            self.assertNotEqual(self.render(folder, {}).returncode, 0)
            self.assertEqual(output.read_text(), 'existing')
