"""Exercise the operator handoff using a real install and one fake GitHub Project."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pipeliner import tracker
from tests.test_tracker_remote import GitHub

ROOT = Path(__file__).resolve().parents[1]


class InstalledDelivery(unittest.TestCase):
    def test_feedback_issue_to_showcase_and_verified_beta(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            project = base / 'consumer project'
            project.mkdir()
            config = json.loads((ROOT/'examples/config.json').read_text())
            config['github'].update(repo='acme/demo', owner='acme', number=3,
                                    writer_dir=str(base/'writer'))
            proposal = base / 'proposal.json'
            proposal.write_text(json.dumps(config))

            def invoke(cwd, module, *args):
                p = subprocess.run([sys.executable, '-B', '-m', 'pipeliner.'+module, *args],
                                   cwd=cwd, text=True, capture_output=True)
                self.assertEqual(p.returncode, 0, p.stderr)
                return json.loads(p.stdout) if p.stdout.strip() else {}

            args = ['--project', project, '--source', ROOT, '--config', proposal]
            plan = invoke(ROOT, 'setup', 'plan', *args)
            invoke(ROOT, 'setup', 'apply', *args, '--approve', plan['approval'])
            installed = invoke(ROOT, 'setup', 'effective', '--project', project, '--issue', '1')
            package = Path(installed['package'])
            effective = installed['config']

            def wf(*cmd):
                return invoke(package, 'workflow', '--db', base/'ledger', '--config', effective, *cmd)

            def board(*cmd):
                return tracker.run(['--config', effective, *cmd])

            github = GitHub()
            with patch.object(tracker, 'gh', github):
                github.issues[1]['labels'] = [{'name': 'beta-feedback'}]
                board('intake', '1', '--pm', 'Alex')
                board('start', '1', '--pm', 'Alex')
                wf('start', '--issue', '1', '--pm', 'Alex', '--phase', 'Alpha')
                artifact = base/'alpha.txt'
                artifact.write_text('fixture candidate')
                digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
                wf('candidate', '--agent', 'Alex-agent', '--issue', '1', '--build', digest,
                   '--version', '1.0', '--environment', 'fixture', '--note', 'local artifact')
                wf('qa', '--agent', 'Alex-agent', '--reviewer', 'fixture-qa', '--issue', '1',
                   '--build', digest, '--result', 'approve', '--evidence', 'simulated QA receipt')
                packet = json.loads((package/'examples/showcase.json').read_text())
                packet.update(build=digest, issue='acme/demo#1', version='1.0')
                data = base/'showcase.json'
                data.write_text(json.dumps(packet))
                invoke(package, 'showcase', data, base/'showcase.html')
                self.assertIn(digest, (base/'showcase.html').read_text())
                state = wf('showcase', '--issue', '1', '--pm', 'Alex', '--build', digest,
                           '--result', 'approve', '--evidence', 'simulated PM receipt')
                self.assertEqual(state['active']['step'], 'verify-done')
                board('complete', '1')
                self.assertEqual(board('card', '1')['status'], 'Done')
                self.assertEqual({x['name'] for x in github.issues[1]['labels']}, {'alpha','beta-feedback'})
                wf('finish', '--agent', 'Alex-agent', '--issue', '1', '--build', digest,
                   '--evidence', 'observed Done, closed, labels preserved')
                self.assertNotIn('Beta', wf('status')['heads'])
                wf('promote', '--pm', 'Alex', '--to', 'Beta', '--authority', 'fixture PM request')
                destination = base/'beta.txt'
                shutil.copyfile(artifact, destination)
                actual = hashlib.sha256(destination.read_bytes()).hexdigest()
                state = wf('confirm-release', '--to', 'Beta', '--build', actual,
                           '--evidence', 'read back local fixture destination')
                self.assertEqual(state['heads']['Beta']['candidate']['id'], digest)
