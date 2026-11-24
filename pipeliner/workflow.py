"""Transactional local workflow ledger. See docs/workflow.md for the external handoff."""
import argparse
import json
import random
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def names(items, key=None):
    require(isinstance(items, list) and items, 'expected a nonempty list')
    result = [x[key] for x in items] if key else items
    require(all(map(text, result)) and len(set(result)) == len(result), 'empty or duplicate names')
    return result


def read_config(path):
    config = json.loads(Path(path).read_text(encoding='utf-8'))
    pms = names(config['pairs'], 'pm')
    require(all(text(p['agent']) for p in config['pairs']), 'missing agent')
    names(config['targets'])
    names(config['phases'], 'name')
    kinds = [p['kind'] for p in config['phases']]
    require(all(k in {'idea', 'development', 'testing', 'stable'} for k in kinds)
            and 'development' in kinds and kinds[-1] == 'stable'
            and all(text(p['purpose']) for p in config['phases']), 'invalid phase path')
    r = config['review']
    require(type(r['count']) is int and 1 <= r['count'] <= len(pms), 'invalid review count')
    require(r['selection'] in {'all', 'random', 'round-robin', 'starting-pm'} and
            (r['selection'] != 'all' or r['count'] == len(pms)), 'invalid review selection')
    require(r['restart'] in {'retain', 'reselect'}, 'invalid restart policy')
    # Keep only the workflow policy, not unrelated config or integration secrets.
    return dict(pairs=[{k: pair[k] for k in ('pm','agent')} for pair in config['pairs']],
                phases=[{k: phase[k] for k in ('name','kind','purpose')} for phase in config['phases']],
                targets=config['targets'], review={k:r[k] for k in ('count','selection','restart')})


def agent(active):
    return next(p['agent'] for p in active['policy']['pairs'] if p['pm'] == active['holder'])


def reviewers(state, a, choice=None):
    config = a['policy']
    ordered = names(config['pairs'], 'pm')
    start = a['starter']
    offset = ordered.index(start)
    pool = (ordered[offset+1:] + ordered[:offset])
    r = config['review']
    count = r['count'] - 1
    if count == 0:
        selected = []
    elif r['selection'] == 'starting-pm':
        if choice is None:
            return None
        require(len(choice) == count and len(set(choice)) == count and set(choice) <= set(pool),
                'choose the exact number of distinct eligible PMs')
        selected = [pm for pm in pool if pm in choice]
    elif r['selection'] == 'round-robin':
        cursor = state['cursors'].get(start, 0) % len(pool)
        subset = (pool[cursor:] + pool[:cursor])[:count]
        selected = [pm for pm in pool if pm in subset]
        state['cursors'][start] = (cursor + count) % len(pool)
    elif r['selection'] == 'random':
        sample = random.SystemRandom().sample(pool, count)
        selected = [pm for pm in pool if pm in sample]
    else:
        selected = pool
    return [start, *selected]


def stage(a, step, lane):
    a.update(step=step, status=lane)


def handoff(a, pm):
    a['holder'] = pm
    stage(a, 'await-review', 'waiting-for-review')


def reset(state, a):
    a['approvals'] = []
    a['round'] += 1
    if a['policy']['review']['restart'] == 'reselect':
        a['reviewers'] = reviewers(state, a)
    a['scope'] = 'changes-and-affected-areas'
    if a['policy']['review']['count'] > 1:
        handoff(a, a['starter'])
    else:
        stage(a, 'qa', 'in-progress')


def eligible_intent(state, request):
    item = state['heads'].get(request['source'])
    require(item, 'source has no fully approved eligible build')
    return {**request, **item}


def complete(state, a):
    state['heads'][a['phase']] = {k:a[k] for k in ('candidate','issue','targets')}
    stage(a, 'complete', 'done')
    state['completed'][a['issue']] = a
    state['active'] = None
    req = state['pending']
    if req:
        state['pending'] = None
        if req['mode'] == 'wait-auto':
            state['release'] = eligible_intent(state, req)


def development(state, args, config):
    op = args.command
    a = state['active']
    if op == 'start':
        require(not a, f"active slot occupied: {a and a['issue']}")
        require(args.issue not in state['completed'], 'issue already completed')
        require(not state['release'] or state['release']['to'] != args.phase,
                'resolve incoming release before developing in its destination')
        require(args.pm in names(config['pairs'], 'pm'), 'unknown starting PM')
        require(any(p['name'] == args.phase and p['kind'] == 'development' for p in config['phases']),
                'work must start in a development phase')
        targets = names(args.target or config['targets'])
        require(set(targets) <= set(config['targets']), 'unknown issue target')
        a = dict(issue=args.issue, phase=args.phase, starter=args.pm, holder=args.pm, targets=targets,
                 policy=config, approvals=[], shown=[], round=1, scope='full-issue', blocked=None, candidate=None)
        a['reviewers'] = reviewers(state, a)
        stage(a, 'implement', 'in-progress')
        state['active'] = a
        return
    require(a and a['issue'] == args.issue, 'not the active issue')
    if op == 'configure-active':
        require(not a['blocked'], 'resume blocked issue before changing its review policy')
        require(args.pm == a['starter'] and args.pm in names(config['pairs'], 'pm'), 'starting PM required')
        require(a['phase'] in [p['name'] for p in config['phases'] if p['kind'] == 'development'] and
                set(a['targets']) <= set(config['targets']), 'active phase or targets removed; defer configuration')
        require(not state['pending'], 'resolve pending promotion before changing active policy')
        a.update(policy=config, reviewers=reviewers(state, {**a, 'policy': config}), approvals=[],
                 holder=a['starter'], round=a['round']+1, scope='full-issue', blocked=None)
        stage(a, 'qa' if a['candidate'] else 'implement', 'in-progress')
        return
    if hasattr(args, 'pm'):
        require(args.pm == a['holder'], 'only the current PM holder may act')
    if hasattr(args, 'agent'):
        require(args.agent == agent(a), 'wrong partnered agent')
    if op in {'block', 'resume'}:
        require(bool(a['blocked']) == (op == 'resume'), 'invalid blocked state')
        a['blocked'] = args.note if op == 'block' else None
        return
    require(not a['blocked'], 'holder is blocked')
    if op == 'note':
        return
    if op == 'review':
        require(a['step'] == 'await-review', 'no handoff waiting')
        stage(a, 'qa', 'in-review')
    elif op == 'candidate':
        require(a['step'] in {'implement','qa','showcase','choose','verify-done'}, 'not working on candidate')
        candidate = dict(id=args.build, version=args.version, environment=args.environment)
        old = a['candidate']
        require(candidate != old, 'candidate has not changed; use note for documentation-only edits')
        require(args.build not in state['builds'], 'build identity already used; supply a new immutable identity')
        state['builds'][args.build] = candidate
        a['candidate'] = candidate
        if old:
            reset(state, a)
        else:
            stage(a, 'qa', 'in-progress')
    elif op in {'qa', 'showcase'}:
        require(a['step'] == op and a['candidate'] and a['candidate']['id'] == args.build,
                'wrong stage or stale build identity')
        if op == 'qa':
            require(args.reviewer != args.agent, 'QA must be performed by a separate reviewer')
        elif a['holder'] not in a['shown']:
            a['shown'].append(a['holder'])
        if args.result == 'feedback':
            a['scope'] = 'changes-and-affected-areas'
            stage(a, 'implement', a['status'])
        elif op == 'qa':
            if a['holder'] not in a['shown']:
                a['scope'] = 'full-issue'
            stage(a, 'showcase', 'in-review')
        else:
            a['approvals'].append({'pm': args.pm, 'build': args.build, 'evidence': args.evidence})
            advance(state, a)
    elif op == 'docs-ready':
        require(a['step'] == 'implement' and a['candidate'], 'no documentation-only remediation in progress')
        stage(a, 'qa', a['status'])
    elif op == 'choose':
        require(a['step'] == 'choose' and a['holder'] == a['starter'], 'not awaiting starting PM selection')
        a['reviewers'] = reviewers(state, a, args.reviewer)
        advance(state, a)
    elif op == 'finish':
        require(a['step'] == 'verify-done' and args.build == a['candidate']['id'], 'issue or build not approved')
        complete(state, a)


def advance(state, a):
    if a['reviewers'] is None:
        stage(a, 'choose', 'in-review')
    elif len(a['approvals']) == len(a['reviewers']):
        stage(a, 'verify-done', 'in-review')
    else:
        a['scope'] = 'full-issue'
        handoff(a, a['reviewers'][len(a['approvals'])])


def promote(state, args, config):
    require(not state['release'] and not state['pending'], 'another promotion is unresolved')
    require(args.pm in names(config['pairs'], 'pm'), 'unknown requesting PM')
    phases = config['phases']
    idx = next((i for i,p in enumerate(phases) if p['name'] == args.to), 0)
    require(idx > 0 and phases[idx-1]['kind'] in {'development','testing'} and
            phases[idx]['kind'] in {'development','testing','stable'}, 'no adjacent eligible release path')
    request = {'pm': args.pm, 'source': phases[idx-1]['name'], 'to': args.to, 'mode': args.mode,
               'authority':args.authority}
    if state['active']:
        require(state['active']['phase'] != args.to, 'active development at destination; resolve before promotion')
        require(args.mode in {'last','wait-auto','wait-fresh'}, 'active issue: PM must choose last or wait-auto/wait-fresh')
        if args.mode != 'last':
            if args.mode == 'wait-auto' and request['source'] != state['active']['phase']:
                eligible_intent(state, request)  # completion cannot produce this source
            state['pending'] = {**request, 'waiting_for': state['active']['issue']}
            return
    else:
        require(args.mode == 'now', 'no active issue; use now')
    state['release'] = eligible_intent(state, request)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', type=Path, help='approved project or issue-effective configuration (JSON)')
    p.add_argument('--db', type=Path, required=True, help='absolute ledger path outside the managed installation')
    p.add_argument('--expect', type=int, help='reject if status revision changed')
    subs = p.add_subparsers(dest='command', required=True)
    def command(name, required='', **options):
        parser = subs.add_parser(name)
        for field in required.split():
            parser.add_argument('--'+field, required=True)
        for key, opts in options.items():
            parser.add_argument('--'+key, **opts)
    command('status'); command('history')
    command('start', 'pm issue phase', target={'action': 'append'})
    command('configure-active', 'pm issue note')
    command('block','pm issue note'); command('resume','pm issue note')
    command('review','pm issue'); command('note','agent issue note')
    command('candidate','agent issue build version environment note')
    command('docs-ready','agent issue note')
    result = {'required': True, 'choices': ['approve','feedback']}
    command('qa','agent issue build reviewer evidence', result=result)
    command('showcase','pm issue build evidence', result=result)
    command('finish','agent issue build evidence')
    command('choose','pm issue', reviewer={'action':'append','required':True})
    command('promote','pm to authority', mode={'choices':['now','last','wait-auto','wait-fresh'], 'default':'now'})
    command('confirm-release','to build evidence')
    command('cancel-release','pm note')
    return p.parse_args()


def run(args):
    require(all(not isinstance(v, str) or text(v) for v in vars(args).values()), 'empty argument')
    op = args.command
    require(args.db.is_absolute(), '--db must be an absolute path')
    ledger = args.db.resolve()
    package = Path(__file__).resolve().parents[1]
    require('.pipeliner' not in ledger.parts and not ledger.is_relative_to(package),
            '--db must be outside the package and managed .pipeliner directory')
    config = None
    if op in {'start','configure-active','promote'}:
        require(args.config is not None, 'provide --config with the effective configuration')
        config = read_config(args.config)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(ledger, timeout=10)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS ledger (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS history (revision INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
        row = db.execute('SELECT payload FROM ledger WHERE id=1').fetchone()
        s: dict[str, Any] = json.loads(row[0]) if row else dict(revision=0, active=None, completed={}, heads={}, builds={},
                                              pending=None, release=None, cursors={})
        if op == 'status':
            return s
        if op == 'history':
            return [json.loads(row[0]) for row in db.execute('SELECT payload FROM history ORDER BY revision')]
        require(args.expect in (None, s['revision']), 'stale revision; read status')
        if op == 'promote':
            promote(s, args, config)
        elif op == 'confirm-release':
            release = s['release']
            require(release and release['to'] == args.to and release['candidate']['id'] == args.build,
                    'wrong build, destination or unrequested release')
            s['heads'][release['to']] = {k:release[k] for k in ('candidate','issue','targets')}
            s['release'] = None
        elif op == 'cancel-release':
            req = s['pending'] or s['release']
            require(req and args.pm == req['pm'], 'requesting PM required')
            s['pending'] = s['release'] = None
        else:
            development(s, args, config)
        s['revision'] += 1
        active = s['active'] or s['completed'].get(getattr(args,'issue',None)) or {}
        event = {k:v for k,v in vars(args).items() if k not in {'db','config','expect'}}
        event.update(revision=s['revision'], utc=datetime.now(timezone.utc).isoformat(),
                     after={k:active.get(k) for k in ('issue','phase','candidate','holder','status','step','scope',
                                                       'round','reviewers','approvals','blocked')},
                     pending=s['pending'], release=s['release'])
        db.execute('INSERT INTO history VALUES (?,?)', (s['revision'], json.dumps(event)))
        db.execute('INSERT OR REPLACE INTO ledger VALUES (1,?)', (json.dumps(s),))
        return s


def main():
    try:
        print(json.dumps(run(arguments()), indent=2))
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as err:
        print(f'workflow: {err}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
