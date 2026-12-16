import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from typing import Any
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class SetupCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.project = self.base / 'project'
        self.project.mkdir()
        self.source = self.base / 'source'
        self.source.mkdir()
        for filename in ['VERSION', 'README.md', 'AGENTS.md', 'pipeliner/setup.py', 'templates/a.html', 'skills/setup/SKILL.md', 'docs/setup.md', 'examples/config.json', 'feedback/README.md']:
            path = self.source / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('1.0.0\n' if filename == 'VERSION' else 'sample')
        self.config = self.base / 'proposal.json'
        self.data = {'pairs': [{'pm': 'A', 'agent': 'B'}], 'targets': ['desktop'], 'phases': [{'name': 'Build', 'kind': 'development', 'purpose': 'develop'}, {'name': 'Release', 'kind': 'stable', 'purpose': 'release'}], 'review': {'count': 1, 'selection': 'all', 'restart': 'retain'}}
        self.config.write_text(json.dumps(self.data))

    def cli(self, cmd, *args, ok=True) -> Any:
        proc = subprocess.run([sys.executable, '-B', '-m', 'pipeliner.setup', cmd, '--project', self.project, *args], cwd=ROOT, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}, capture_output=True, text=True)
        if ok:
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertNotIn('Traceback', proc.stderr)
        return proc.stderr

    def apply(self, *args):
        plan = self.cli('plan', *args)
        self.cli('apply', *args, '--approve', plan['approval'])
        return self.cli('effective')

    def install(self):
        return self.apply('--source', self.source, '--config', self.config)

    def test_approval_binds_target_and_exact_source_and_config(self):
        args = ('--source', self.source, '--config', self.config)
        plan = self.cli('plan', *args)
        self.assertFalse((self.project / '.pipeliner').exists())
        (self.source / 'README.md').write_text('changed')
        self.cli('apply', *args, '--approve', plan['approval'], ok=False)
        self.assertFalse((self.project / '.pipeliner').exists())
        effective = self.install()
        self.assertEqual(json.loads(Path(effective['config']).read_text()), self.data)
        self.assertEqual((Path(effective['package']) / 'README.md').read_text(), 'changed')

    def config_change(self, target):
        self.data['targets'] = [target]
        self.config.write_text(json.dumps(self.data))

    def test_resent_plan_keeps_digest_but_replacement_rejects_old_digest(self):
        args = ('--source', self.source, '--config', self.config)
        original = self.cli('plan', *args)
        self.assertEqual(self.cli('plan', *args), original)

        self.config_change('mobile')
        replacement = self.cli('plan', *args)
        self.assertNotEqual(replacement['approval'], original['approval'])
        error = self.cli('apply', *args, '--approve', original['approval'], ok=False)
        self.assertIn('approval does not match this proposal', error)
        self.assertFalse((self.project / '.pipeliner').exists())

        self.cli('apply', *args, '--approve', replacement['approval'])
        effective = self.cli('effective')
        self.assertEqual(json.loads(Path(effective['config']).read_text())['targets'], ['mobile'])

    def test_defer_package_and_config_across_updates_reverts_and_release_pin(self):
        first = self.install()
        active = ('--active-issue', '42',)
        self.config_change('mobile')
        (self.source / 'VERSION').write_text('2.0.0')
        second = self.apply('--config', self.config, '--source', self.source, *active)
        self.assertEqual(second['version'], '2.0.0')
        initial_revision = self.cli('status')['revision']
        result = self.cli('decide-timing', '--issue', '42', '--pm', 'A', '--timing', 'defer', '--note', 'PM message 45', '--expect', str(initial_revision))
        self.assertIsNone(result['pending'])
        self.assertEqual(result['decision']['timing'], 'defer')
        self.assertEqual(self.cli('effective', '--issue', '42'), first)
        self.config_change('web')
        (self.source / 'VERSION').write_text('3.0.0')
        third = self.apply('--config', self.config, *active)  # declined update
        self.assertEqual(third['version'], '2.0.0')
        self.assertEqual(self.cli('effective', '--issue', '42'), first)
        self.assertEqual(self.cli('effective', '--issue', '43'), third)
        self.assertEqual(self.apply('--revert', *active), second)
        self.assertEqual(self.cli('effective', '--issue', '42'), first)
        self.assertEqual(self.apply('--revert', *active), third)
        self.assertEqual(self.cli('status')['pending'], '42')
        self.cli('decide-timing', '--issue', '42', '--pm', 'A', '--timing', 'immediate', '--note', 'stale', '--expect', str(initial_revision), ok=False)
        self.assertEqual(self.cli('effective', '--issue', '42'), first)
        self.apply('--no-active-issue')  # pin-only change leaves second in backup
        self.assertEqual(self.cli('effective', '--issue', '42'), third)
        self.assertEqual(self.apply('--revert', '--no-active-issue'), second)
        self.assertEqual([p.name for p in (self.project / '.pipeliner').rglob('*.zip')], ['backup.zip'])

    def test_post_install_timing_bound_to_issue_and_revision(self):
        first = self.install()
        self.cli('plan', '--config', self.config, ok=False)
        self.cli('plan', '--active-issue', '42', '--timing', 'immediate', ok=False)
        self.config_change('linux')
        active = self.apply('--config', self.config, '--active-issue', '42')
        self.assertEqual(self.cli('effective', '--issue', '42'), first)
        state = self.cli('status')
        self.assertEqual(state['pending'], '42')
        args = ['--issue', '42', '--expect', str(state['revision']), '--pm', 'A', '--note', 'PM message 123', '--timing', 'immediate']
        for i, bad in [(1, '43'), (3, '0'), (5, 'outsider'), (7, '')]:
            wrong = list(args); wrong[i] = bad
            self.cli('decide-timing', *wrong, ok=False)
            self.assertEqual(self.cli('status'), state)
        result = self.cli('decide-timing', *args)
        self.assertIsNone(result['pending'])
        self.assertEqual(result['decision']['pm'], 'A')
        self.cli('decide-timing', *args, ok=False)
        self.assertEqual(self.cli('effective', '--issue', '42'), active)
        self.assertEqual(self.apply('--revert', '--no-active-issue'), first)

    def test_absent_project_is_created_only_by_approved_apply(self):
        self.project = self.project / 'new' / 'nested'
        args = ('--source', self.source, '--config', self.config)
        token = self.cli('plan', *args)['approval']
        self.cli('apply', *args, '--approve', 'wrong', ok=False)
        self.assertFalse(self.project.parent.exists())
        self.project.parent.mkdir()
        self.cli('apply', *args, '--approve', token, ok=False)
        self.assertFalse(self.project.exists())
        self.project.mkdir()
        note = self.project / 'notes'
        note.write_text('mine')
        self.cli('apply', *args, '--approve', token, ok=False)
        self.assertEqual(list(self.project.iterdir()), [note])
        self.assertEqual(note.read_text(), 'mine')
        note.unlink()
        self.project.rmdir()
        self.project.parent.rmdir()
        self.project.parent.write_text('collision')
        self.cli('apply', *args, '--approve', token, ok=False)
        self.assertEqual(self.project.parent.read_text(), 'collision')
        self.project.parent.unlink()
        self.project.parent.symlink_to(self.source, target_is_directory=True)
        self.cli('apply', *args, '--approve', token, ok=False)
        self.assertFalse((self.source / 'nested').exists())
        self.project.parent.unlink()
        self.cli('apply', *args, '--approve', token)
        self.assertTrue(Path(self.cli('effective')['config']).is_file())

    def test_custom_release_paths_are_reachable(self):
        from pipeliner.setup import validate_config
        def check(*kinds):
            validate_config({**self.data, 'phases': [dict(name=f'phase{i}', purpose='custom', kind=k) for i, k in enumerate(kinds)]})
        check('idea', 'development', 'development', 'testing', 'testing', 'stable')
        for kinds in [('development', 'idea', 'stable'), ('development', 'stable', 'development', 'stable'), ('idea', 'testing', 'development', 'stable')]:
            with self.subTest(kinds=kinds), self.assertRaises(ValueError):
                check(*kinds)

    def test_existing_directory_and_symlink_collisions_preserve_project_work(self):
        root = self.project / '.pipeliner'
        root.mkdir()
        note = root / 'user-notes'
        note.write_text('keep')
        self.cli('plan', '--source', self.source, '--config', self.config, ok=False)
        self.assertEqual(note.read_text(), 'keep')
        note.unlink()
        root.rmdir()
        root.symlink_to(self.source, target_is_directory=True)
        self.cli('plan', '--source', self.source, '--config', self.config, ok=False)
        self.assertFalse((self.source / 'backup.zip').exists())
        root.unlink()
        (self.source / 'docs' / 'linked.md').symlink_to(self.config)
        self.cli('plan', '--source', self.source, '--config', self.config, ok=False)
        self.assertFalse(root.exists())

    def test_drift_and_tampered_archive_refused(self):
        current = self.install()
        README = Path(current['package']) / 'README.md'
        README.write_text('local edits')
        self.cli('plan', '--no-active-issue', ok=False)
        self.assertEqual(README.read_text(), 'local edits')
        README.write_text('sample')
        self.config_change('phone')
        self.apply('--config', self.config, '--no-active-issue')
        z = self.project / '.pipeliner' / 'backup.zip'
        with zipfile.ZipFile(z, 'a') as archive:
            archive.writestr('../escape', 'foreign')
        damaged = z.read_bytes()
        self.cli('plan', '--revert', '--no-active-issue', ok=False)
        self.assertEqual(z.read_bytes(), damaged)
        self.assertFalse((self.project / 'escape').exists())

    def test_interrupted_restore_on_either_side_of_atomic_exchange(self):
        first = self.install()
        self.config_change('mobile')
        current = self.apply('--config', self.config, '--no-active-issue')
        note = self.project / 'README.md'
        note.write_text('unrelated')
        args = ['--revert', '--active-issue', '42']
        token = self.cli('plan', *args)['approval']
        for side in ['before', 'after']:
            self.interrupt_exchange(side, 'apply', *args, '--approve', token)
            self.assertEqual(self.cli('effective'), current if side == 'before' else first)
            self.assertEqual(self.cli('effective', '--issue', '42'), current)
            self.assertEqual(self.cli('status')['pending'], None if side == 'before' else '42')
        revision = str(self.cli('status')['revision'])
        for side in ['before', 'after']:
            self.interrupt_exchange(side, 'decide-timing', '--issue', '42', '--expect', revision, '--pm', 'A', '--note', 'PM confirmed', '--timing', 'immediate')
            self.assertEqual(self.cli('effective', '--issue', '42'), current if side == 'before' else first)
            self.assertEqual(self.cli('status')['pending'], '42' if side == 'before' else None)
        self.assertEqual(self.apply(*args), current)  # reverse without consuming the backup on timing decision
        self.assertEqual(note.read_text(), 'unrelated')

    def interrupt_exchange(self, side, command, *args):
        # Kill a real child at the filesystem boundary, bypassing Python cleanup.
        program = '''import os, sys
from pipeliner.setup import main
replace = os.replace
def interrupt(src, dst):
    if os.path.basename(dst) == 'backup.zip':
        if sys.argv[1] == 'after': replace(src, dst)
        os._exit(73)
    return replace(src, dst)
os.replace = interrupt
main(sys.argv[2:])'''
        proc = subprocess.run([sys.executable, '-B', '-c', program, side, command, '--project', self.project, *args], cwd=ROOT, capture_output=True)
        self.assertEqual(proc.returncode, 73, proc.stderr)

    def test_config_validator_rejects_ambiguous_or_unsupported_core_options(self):
        from pipeliner.setup import validate_config
        cases = [dict(targets=['web', 'WEB']), dict(pairs=[{'pm': 'A', 'agent': 'one'}, {'pm': 'B', 'agent': 'one'}]), dict(phases=self.data['phases'][::-1]), dict(delivery={}), dict(feedback={'enabled': True}), dict(github={'repo': 'missing'}), dict(review={'count': True, 'selection': 'all', 'restart': 'retain'}), dict(review={'count': 1, 'selection': 'first', 'restart': 'retain'})]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_config({**self.data, **change})
        validate_config(json.loads((ROOT / 'examples' / 'config.json').read_text()))

    def test_interruption_during_retirement_leaves_reverse_generation_restorable(self):
        first = self.install()
        self.config_change('mobile')
        second = self.apply('--config', self.config, '--no-active-issue')
        args = ['--revert', '--no-active-issue']
        token = self.cli('plan', *args)['approval']
        script = '''import os, sys
from pathlib import Path
from pipeliner.setup import main
rename = os.rename
def interrupt(src, dst, *a, **kw):
    result = rename(src, dst, *a, **kw)
    if Path(dst).parent.name.startswith('retire-'):
        (Path(dst) / 'config.json').unlink()
        os._exit(74)
    return result
os.rename = interrupt
main(sys.argv[1:])'''
        proc = subprocess.run([sys.executable, '-B', '-c', script, 'apply', '--project', self.project, *args, '--approve', token], cwd=ROOT, capture_output=True)
        self.assertEqual(proc.returncode, 74, proc.stderr)
        self.assertEqual(self.cli('effective'), first)
        self.assertEqual(self.apply(*args), second)

    def test_restore_destination_collision_leaves_current_and_backup_unchanged(self):
        first = self.install()
        self.config_change('mobile')
        current = self.apply('--config', self.config, '--no-active-issue')
        args = ['--revert', '--no-active-issue']
        token = self.cli('plan', *args)['approval']
        dest = Path(first['package']).parent
        dest.mkdir()
        foreign = dest / 'personal.txt'
        foreign.write_text('keep')
        backup = self.project / '.pipeliner' / 'backup.zip'
        initial_zip = backup.read_bytes()
        self.cli('apply', *args, '--approve', token, ok=False)
        self.assertEqual(backup.read_bytes(), initial_zip)
        self.assertEqual(foreign.read_text(), 'keep')
        self.assertEqual(self.cli('effective'), current)
