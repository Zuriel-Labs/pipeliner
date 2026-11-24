import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


class WorkflowCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.config = self.directory / 'effective.json'
        self.settings: dict[str, Any] = dict(pairs=[dict(pm=p, agent=p+'-agent') for p in ['A', 'B', 'C']],
                             targets=['web', 'linux'],
                             phases=[dict(name=n, kind=k, purpose=n) for n, k in
                                     [('Ideas','idea'), ('Dev','development'), ('Beta','testing'), ('Prod','stable')]],
                             review=dict(count=3, selection='all', restart='retain'))
        self.save()

    def save(self):
        self.config.write_text(json.dumps(self.settings))

    def cmd(self, *args):
        return [sys.executable, '-m', 'pipeliner.workflow', '--config', str(self.config),
                '--db', str(self.directory / 'ledger.sqlite3'), *args]

    def call(self, *args, fail=False) -> Any:
        proc = subprocess.run(self.cmd(*args), cwd=ROOT, capture_output=True, text=True)
        if fail:
            self.assertNotEqual(proc.returncode, 0, proc.stdout)
            self.assertNotIn('Traceback', proc.stderr)
            return proc.stderr
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def start(self, issue='41', pm='A'):
        return self.call('start', '--issue', issue, '--pm', pm, '--phase', 'Dev')

    def test_installed_cli_rejects_unsafe_ledger_paths_before_creating_state(self):
        project = self.directory / 'consumer'
        project.mkdir()
        setup = [sys.executable, '-B', '-m', 'pipeliner.setup']
        options = ['--project', project, '--source', ROOT, '--config', ROOT/'examples/config.json']

        def invoke(*args):
            return json.loads(subprocess.check_output([*setup, *args], cwd=ROOT))

        plan = invoke('plan', *options)
        invoke('apply', *options, '--approve', plan['approval'])
        installed = invoke('effective', '--project', project)
        package = Path(installed['package'])
        managed = project / '.pipeliner'
        alias = self.directory / 'alias'
        alias.symlink_to(managed, target_is_directory=True)
        file_link = self.directory / 'file-link'
        file_link.symlink_to(package/'new-ledger')
        before = set(managed.rglob('*'))
        for command, options in [('status', []), ('history', ['--db', 'relative/ledger']),
                                 ('status', ['--db', package/'state/ledger']),
                                 ('history', ['--db', managed/'state/ledger']),
                                 ('status', ['--db', alias/'state/ledger']),
                                 ('history', ['--db', file_link])]:
            with self.subTest(command=command, options=options):
                proc = subprocess.run([sys.executable, '-B', '-m', 'pipeliner.workflow',
                                       *options, command], cwd=package, capture_output=True, text=True)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn('--db', proc.stderr)
                self.assertEqual(set(managed.rglob('*')), before)
        self.assertEqual(invoke('effective', '--project', project), installed)

    def test_slot_and_immutable_scope(self):
        state = self.start()
        self.assertEqual(state['active']['targets'], ['web', 'linux'])
        self.call('start', '--issue', '42', '--pm', 'B', '--phase', 'Dev', fail=True)
        self.assertEqual(self.call('status'), state)

    def candidate(self, build, pm='A', issue='41'):
        return self.call('candidate', '--issue', issue, '--agent', pm+'-agent', '--build', build,
                         '--version', '1.0', '--environment', 'lab', '--note', 'verified manifest')

    def qa(self, build, pm='A', issue='41', result='approve', **kwargs):
        return self.call('qa', '--issue', issue, '--agent', pm+'-agent', '--build', build,
                         '--reviewer', 'qa-subagent', '--evidence', 'QA report', '--result', result, **kwargs)

    def showcase(self, build, pm='A', issue='41', result='approve', **kwargs):
        return self.call('showcase', '--issue', issue, '--pm', pm, '--build', build,
                         '--evidence', 'showcase and PM reply', '--result', result, **kwargs)

    def finish(self, build, pm='A', issue='41'):
        return self.call('finish', '--issue', issue, '--agent', pm+'-agent', '--build', build,
                         '--evidence', 'closed, Done, labels preserved; observed')

    def test_review_feedback_restart_and_audit(self):
        self.start(); self.candidate('x'); self.qa('x')
        a = self.showcase('x')['active']
        self.assertEqual((a['holder'], a['status']), ('B','waiting-for-review'))
        self.call('start', '--issue', '42', '--pm', 'C', '--phase', 'Dev', fail=True)
        self.call('block', '--issue','41','--pm','B','--note','unavailable')
        self.call('review','--issue','41','--pm','B',fail=True)
        self.call('resume','--issue','41','--pm','B','--note','returned')
        self.call('review','--issue','41','--pm','B')
        self.call('start', '--issue', '42', '--pm', 'C', '--phase', 'Dev', fail=True)
        self.qa('x','B',result='feedback')
        a = self.candidate('y','B')['active']
        self.assertEqual((a['holder'],a['approvals'],a['round'],a['scope']),
                         ('A',[],2,'changes-and-affected-areas'))
        for pm in ['A','B','C']:
            self.call('review','--pm',pm,'--issue','41')
            self.qa('x',pm,fail=True); self.qa('y',pm)
            if pm == 'B':
                self.showcase('y',pm,result='feedback')
                self.call('docs-ready','--agent','B-agent','--issue','41','--note','docs only, same build')
                self.qa('y',pm)
            self.showcase('y', pm)
        self.assertNotIn('Dev', self.call('status')['heads'])
        s = self.finish('y','C')
        self.assertIsNone(s['active'])
        self.assertEqual(s['heads']['Dev']['candidate']['id'], 'y')
        approvals = s['completed']['41']['approvals']
        self.assertEqual([x['pm'] for x in approvals], ['A','B','C'])
        self.assertEqual({x['build'] for x in approvals}, {'y'})
        history = self.call('history')
        self.assertEqual(len(history), s['revision'])
        self.assertTrue(any(x.get('evidence') == 'QA report' and x['result'] == 'feedback' for x in history))

    def one(self, remove_beta=False):
        self.settings['pairs'] = self.settings['pairs'][:1]
        self.settings['review']['count'] = 1
        if remove_beta:
            del self.settings['phases'][2]
        self.save()

    def approved(self, issue, build):
        self.candidate(build,issue=issue); self.qa(build,issue=issue); self.showcase(build,issue=issue)
        return self.finish(build,issue=issue)

    def promote(self, to, mode='now', **kwargs):
        return self.call('promote','--pm','A','--to',to,'--mode',mode,'--authority','PM message',**kwargs)

    def confirm(self, build, to='Prod', **kwargs):
        return self.call('confirm-release','--to',to,'--build',build,'--evidence','observed destination digest',**kwargs)

    def test_beta_wait_auto_freezes_eligible_source_not_new_alpha(self):
        self.one(); self.start(); self.approved('41','old')
        self.start('42'); self.promote('Beta',fail=True)
        self.assertEqual(self.promote('Beta','last')['release']['candidate']['id'], 'old')
        self.confirm('not-old','Beta',fail=True)
        self.confirm('old',fail=True)
        self.confirm('old','Beta')
        self.promote('Prod','wait-auto'); s = self.approved('42','new')
        self.assertEqual(s['release']['candidate']['id'], 'old')
        self.assertEqual(s['heads']['Dev']['candidate']['id'], 'new')
        self.assertEqual(self.confirm('old')['heads']['Prod']['candidate']['id'], 'old')

    def test_direct_stable_wait_modes_and_agent_not_pm(self):
        self.one(remove_beta=True); self.start()
        self.call('promote','--pm','A-agent','--to','Prod','--mode','wait-auto','--authority','agent',fail=True)
        self.promote('Prod','wait-fresh'); self.assertIsNone(self.approved('41','x')['release'])
        self.start('42'); self.promote('Prod','wait-auto'); s = self.approved('42','y')
        self.assertEqual(s['release']['candidate']['id'], 'y')
        self.confirm('y')

    def test_selection_by_starter_only_at_handoff(self):
        self.settings['review'].update(count=2,selection='starting-pm',restart='reselect'); self.save()
        self.start(); self.candidate('x'); self.qa('x'); self.showcase('x')
        choose = ('choose','--issue','41','--reviewer','C','--pm')
        self.call(*choose,'B',fail=True)
        a = self.call(*choose,'A')['active']; self.assertEqual(a['reviewers'], ['A','C'])
        self.call('review','--issue','41','--pm','C'); self.qa('x','C'); self.showcase('x','C',result='feedback')
        a = self.candidate('y','C')['active']; self.assertIsNone(a['reviewers']); self.assertEqual(a['holder'],'A')

    def test_round_robin_subset_persists_and_deferred_policy_is_pinned(self):
        self.settings['review'].update(count=2,selection='round-robin'); self.save()
        a = self.start()['active']; self.assertEqual(a['reviewers'],['A','B'])
        self.one(); self.candidate('x'); self.qa('x'); self.showcase('x')
        self.call('review','--pm','B','--issue','41'); self.qa('x','B'); self.showcase('x','B'); self.finish('x','B')
        self.settings['pairs'] += [dict(pm=p,agent=p+'-agent') for p in ['B','C']]
        self.settings['review']['count'] = 2; self.save()
        a = self.start('42')['active']; self.assertEqual(a['reviewers'], ['A','C'])

    def test_concurrent_starts_never_both_win(self):
        processes = [subprocess.Popen(self.cmd('start','--issue',i,'--pm','A','--phase','Dev'), cwd=ROOT,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) for i in ('1','2')]
        for p in processes:
            p.communicate(timeout=10)
        self.assertEqual(sorted(p.returncode for p in processes), [0,1])
        self.call('--expect','0','block','--pm','A','--issue',self.call('status')['active']['issue'],
                  '--note','stale request',fail=True)
        self.assertEqual(len(self.call('history')), 1)

    def test_random_subset_retained_and_immediate_config_restarts(self):
        self.settings['review'].update(selection='random',count=2)
        self.save(); first = self.start()['active']['reviewers']
        self.assertEqual(first[0],'A'); self.assertIn(first[1], ['B','C'])
        self.candidate('x'); self.qa('x'); self.showcase('x')
        self.call('review','--pm',first[1],'--issue','41')
        a = self.candidate('y',first[1])['active']
        self.assertEqual(a['reviewers'],first)
        self.one()
        a = self.call('configure-active','--pm','A','--issue','41','--note','approved timing')['active']
        self.assertEqual((a['reviewers'],a['scope'],a['candidate']['id']), (['A'],'full-issue','y'))
        self.qa('y'); self.showcase('y'); self.finish('y')

    def test_custom_development_phase_and_target_scope(self):
        self.one(); self.settings['phases'].insert(2,dict(name='Canary',kind='development',purpose='integration'))
        self.save()
        self.call('start','--issue','41','--phase','Beta','--pm','A',fail=True)
        self.call('start','--issue','41','--phase','Dev','--pm','A','--target','ios',fail=True)
        self.call('start','--issue','41','--phase','Dev','--pm','A','--target','linux')
        self.approved('41','x'); self.promote('Beta',fail=True)
        self.assertEqual(self.promote('Canary')['release']['targets'], ['linux'])
        self.call('start','--issue','42','--phase','Canary','--pm','A',fail=True)
        self.confirm('x','Canary')
        self.call('start','--issue','42','--phase','Canary','--pm','A')
        self.promote('Canary','last',fail=True)
        self.approved('42','y')
        self.assertEqual(self.promote('Beta')['release']['candidate']['id'], 'y')

    def test_failed_qa_and_docs_only_still_get_first_full_showcase(self):
        self.one(); self.start(); self.candidate('x')
        self.call('qa','--agent','A-agent','--reviewer','A-agent','--issue','41','--build','x',
                  '--result','approve','--evidence','self review',fail=True)
        self.qa('x',result='feedback'); self.candidate('y')
        self.assertEqual(self.qa('y')['active']['scope'], 'full-issue')
        self.showcase('y', result='feedback')
        self.call('docs-ready','--issue','41','--agent','A-agent','--note','only instructions changed')
        self.assertEqual(self.qa('y')['active']['scope'], 'changes-and-affected-areas')
