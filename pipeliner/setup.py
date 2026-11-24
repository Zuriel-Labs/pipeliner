"""Project-local, approval-bound setup. Run: python -B -m pipeliner.setup --help."""
import argparse
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import zipfile
import zlib


class SetupError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise SetupError(message)


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()


def decode(raw):
    def unique(items):
        result = {}
        for k, v in items:
            require(k not in result, f'duplicate JSON key: {k}')
            result[k] = v
        return result
    return json.loads(raw, object_pairs_hook=unique)


def text(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def distinct(values, label):
    require(all(text(x) for x in values), f'{label}: expected nonblank strings without surrounding spaces')
    require(len(set(x.casefold() for x in values)) == len(values), f'duplicate {label}')


def validate_config(config):
    require(isinstance(config, dict), 'config must be an object')
    for key in ('pairs', 'targets', 'phases'):
        require(isinstance(config.get(key), list) and config[key], f'{key}: expected nonempty list')
    pairs = config['pairs']
    require(all(isinstance(p, dict) for p in pairs), 'expected PM/agent objects')
    for role in ('pm', 'agent'):
        distinct([p.get(role) for p in pairs], role)
    distinct(config['targets'], 'target')
    phases = config['phases']
    require(all(isinstance(p, dict) and text(p.get('purpose')) and p.get('kind') in ('idea', 'development', 'testing', 'stable') for p in phases), 'each phase needs kind and purpose')
    distinct([p.get('name') for p in phases], 'phase')
    route = [p['kind'] for p in phases]
    if route[0] == 'idea':
        route = route[1:]
    require(route and route[0] == 'development', 'release path must start with development after optional idea intake')
    require(route[-1] == 'stable' and all(k in ('development', 'testing') for k in route[:-1]),
            'only development or testing can feed another release phase; Stable must be last')
    r = config.get('review')
    require(isinstance(r, dict) and type(r.get('count')) is int and 1 <= r['count'] <= len(pairs), 'review.count must be between one and number of pairs')
    require(r.get('selection') in ('all', 'random', 'round-robin', 'starting-pm') and r.get('restart') in ('retain', 'reselect'), 'invalid review.selection or review.restart')
    require(r['selection'] != 'all' or r['count'] == len(pairs), 'all requires every pair')
    if 'github' in config:
        from .tracker import Project
        try:
            Project(config)  # validates identity, PM login mapping, Status lanes; no network
            require(Path(config['github']['writer_dir']).is_absolute(), 'github.writer_dir must be absolute')
        except (KeyError, TypeError, AttributeError) as exc:
            raise SetupError(f'invalid github settings: {exc}') from exc
    if 'delivery' in config:
        delivery = config['delivery']
        require(isinstance(delivery, dict) and set(delivery) == set(config['targets']), 'delivery must cover every target')
        for target, rules in delivery.items():
            require(isinstance(rules, dict) and text(rules.get('build')) and text(rules.get('verify')), f'{target}: missing build/verify procedure')
            deploy = rules.get('deploy')
            require(isinstance(deploy, dict) and set(deploy) == {p['name'] for p in phases} and all(text(v) for v in deploy.values()), f'{target}: describe deployment or none for each phase')
    if 'feedback' in config:
        f = config['feedback']
        require(isinstance(f, dict) and type(f.get('enabled')) is bool, 'feedback.enabled must be boolean')
        if f['enabled']:
            require(all(text(f.get(k)) for k in ('entry', 'server', 'app', 'attachments')), 'describe feedback entry, server, dedicated app and attachment handling')
            require(isinstance(f.get('phases'), list), 'feedback.phases must be a list')
            distinct(f['phases'], 'feedback phase')
            require(set(f['phases']) <= {p['name'] for p in phases if p['kind'] in ('testing', 'stable')} and phases[-1]['name'] in f['phases'], 'feedback must cover Stable; optionally include testing phases')
    return config


TOP = {'VERSION', 'README.md', 'AGENTS.md'}
TREES = {'templates', 'skills', 'docs', 'examples', 'feedback'}
LIMIT = 64 * 1024 * 1024
MAGIC = b'pipeliner-install/v1\n'
DIGEST = re.compile('[a-f0-9]{64}')
VERSION = re.compile(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')


def digest(data):
    return sha256(data).hexdigest()


def inventory(files):
    return {name: digest(data) for name, data in files.items()}


def identity(files):
    return digest(encode(inventory(files)))


def allowed(name):
    parts = name.split('/')
    if any(not p or p.startswith('.') or p.endswith((' ', '.')) or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', p.split('.')[0].rstrip()) or re.search(r'[\\:\x00-\x1f<>"|?*]', p) for p in parts):
        return False
    return name == 'config.json' or (parts[0] == 'package' and (('/'.join(parts[1:]) in TOP) or (len(parts) >= 3 and parts[1] in TREES) or (len(parts) == 3 and parts[1] == 'pipeliner' and parts[2].endswith('.py'))))


def check(files):
    require(all(allowed(n) for n in files), 'invalid package path')
    names = set()
    for n in files:
        require(n.casefold() not in names, 'case collision in package')
        names.add(n.casefold())
    folders = {}
    for n in files:
        for parent in Path(n).parents:
            spelling = parent.as_posix()
            require(folders.setdefault(spelling.casefold(), spelling) == spelling, 'case collision in package directories')
    for n in names:
        require(n not in folders, 'package directory/file collision')
    require(all('package/' + n in files for n in TOP) and 'package/pipeliner/setup.py' in files and 'config.json' in files, 'incomplete package or missing configuration')
    for tree in TREES:
        require(any(n.startswith('package/' + tree + '/') for n in files), f'missing package tree: {tree}')
    require(VERSION.fullmatch(files['package/VERSION'].decode().strip()), 'VERSION must be MAJOR.MINOR.PATCH')
    validate_config(decode(files['config.json']))
    return files


def regular(path):
    require(not path.is_symlink() and path.is_file(), f'not a regular file: {path}')
    return path


def directory(path):
    require(not path.is_symlink() and path.is_dir(), f'not a plain directory: {path}')
    return path


def target_snapshot(project):
    """Bind approval to the existing directory and exactly which children are absent."""
    require('..' not in project.parts, 'use an unambiguous project path without ..')
    missing = []
    anchor = None
    for part in (*reversed(project.parents), project):
        try:
            entry = part.lstat()
        except FileNotFoundError:
            missing.append(str(part))
        else:
            require(not missing and stat.S_ISDIR(entry.st_mode) and not (getattr(entry, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                    f'not a plain project directory: {part}')
            anchor = [str(part), entry.st_dev, entry.st_ino]
    return {'anchor': anchor, 'create': missing}


def collect(path, source=False):
    files = {}
    total = 0

    def visit(item, name):
        nonlocal total
        require(not item.is_symlink(), f'symlink not permitted: {item}')
        if item.is_dir():
            for child in sorted(item.iterdir()):
                if child.name == '__pycache__' and not source and not child.is_symlink() and child.is_dir():
                    continue  # Python runtime debris; never delete a tree containing such extras.
                if source and (child.name.startswith('.') or child.name == '__pycache__' or child.name.endswith('.pyc')):
                    continue
                visit(child, name + '/' + child.name)
        else:
            regular(item)
            require(allowed(name), f'unmanaged file: {name}')
            total += item.stat().st_size
            require(total <= LIMIT and len(files) < 4096, 'package exceeds size or file limit')
            files[name] = item.read_bytes()

    directory(path)
    if source:
        for n in sorted(TOP | TREES):
            visit(path / n, 'package/' + n)
        for p in sorted(directory(path / 'pipeliner').glob('*.py')):
            visit(p, 'package/pipeliner/' + p.name)
    else:
        for p in path.iterdir():
            visit(p, p.name)
    return files


def generation(root, key):
    require(isinstance(key, str) and DIGEST.fullmatch(key), 'invalid generation identifier')
    return directory(root / 'generations') / key


def load_generation(root, key):
    files = check(collect(generation(root, key)))
    require(identity(files) == key, 'installed generation changed; refusing to overwrite')
    return files


def archive(path):
    regular(path)
    with zipfile.ZipFile(path) as z:
        entries = z.infolist()
        require(len(entries) <= 4096 and sum(e.file_size for e in entries) <= LIMIT, 'oversized ZIP')
        files = {}
        for e in entries:
            require(e.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) and not (e.flag_bits & 1), 'unsupported ZIP encoding')
            require(allowed(e.orig_filename) and e.filename not in files and stat.S_IFMT(e.external_attr >> 16) in (0, stat.S_IFREG), 'unsafe or duplicate ZIP member')
            files[e.filename] = z.read(e)
        envelope = decode(z.comment)
        require(isinstance(envelope, dict) and 'state' in envelope and envelope.get('digest') == digest(encode(envelope['state'])), 'damaged archive metadata')
        state = envelope['state']
    require(isinstance(state, dict) and state.get('format') == 1 and isinstance(state.get('pin'), dict) and len(state['pin']) <= 1, 'unknown archive state')
    require(all(text(k) and len(k) <= 256 for k in state['pin']), 'bad issue pin')
    require(type(state.get('revision', 0)) is int and state.get('revision', 0) >= 0, 'invalid setup revision')
    require(state.get('pending') is None or state['pending'] in state['pin'], 'pending decision without issue pin')
    for key in [state.get('current'), *state['pin'].values()]:
        require(isinstance(key, str) and DIGEST.fullmatch(key), 'bad generation reference')
    require('previous' in state and (identity(check(files)) if files else None) == state['previous'], 'backup verification failed')
    return state, files


def read_state(root):
    if not os.path.lexists(root):
        return None, {}
    directory(root)
    require(regular(root / 'layout').read_bytes() == MAGIC, 'unrecognized installation')
    return archive(root / 'backup.zip')


def effective(project, issue=None):
    """Resolve and verify the package and config before each issue operation."""
    project = Path(project).absolute()
    target_snapshot(project)
    root = directory(project) / '.pipeliner'
    state, _ = read_state(root)
    if state is None:
        raise SetupError('not installed')
    key = state['pin'].get(issue, state['current'])
    files = load_generation(root, key)
    base = generation(root, key)
    return {'package': str(base / 'package'), 'config': str(base / 'config.json'), 'generation': key, 'version': files['package/VERSION'].decode().strip()}


def proposal(root, args):
    target = target_snapshot(root.parent)
    state, backup = read_state(root)
    current = load_generation(root, state['current']) if state else {}
    if state:
        for key in set(state['pin'].values()) - {state['current']}:
            load_generation(root, key)
        require(args.no_active_issue or args.active_issue, 'confirm --active-issue ID or --no-active-issue')
    if args.active_issue is not None:
        require(text(args.active_issue) and len(args.active_issue) <= 256, 'active issue requires an ID')
    if args.revert:
        require(backup and not (args.config or args.source), 'revert requires a backup and accepts no config/source overrides')
        files = backup
    else:
        require(state or (args.source and args.config), 'initial setup needs --source and --config')
        files = collect(Path(args.source).resolve(strict=True), source=True) if args.source else dict(current)
        files['config.json'] = encode(validate_config(decode(regular(Path(args.config)).read_bytes()))) if args.config else current['config.json']
        check(files)
    require(sum(map(len, files.values())) <= LIMIT and len(files) <= 4096, 'package exceeds limits')
    key = identity(files)
    pin = {}
    pending = None
    if state and args.active_issue and (key != state['current'] or args.active_issue in state['pin']):
        pin[args.active_issue] = state['pin'].get(args.active_issue, state['current'])
        pending = args.active_issue if key != state['current'] else state.get('pending')
    new = {'format': 1, 'current': key, 'previous': state['current'] if state else None, 'pin': pin,
           'pending': pending, 'revision': (state or {}).get('revision', 0) + 1, 'decision': None}
    archived = current
    if state and state['current'] == key:  # a pin-only change must not consume undo history
        new['previous'] = state['previous']
        archived = backup
        if pin == state['pin']:
            new = state
    before, after = inventory(current), inventory(files)
    report = {'project': str(root.parent), 'operation': 'revert' if args.revert else ('reconfigure' if state else 'install'), 'prior_state': state, 'proposed_state': new, 'active_issue': args.active_issue, 'target': target, 'version': files['package/VERSION'].decode().strip(), 'previous_version': current['package/VERSION'].decode().strip() if current else None, 'added': sorted(after.keys() - before.keys()), 'removed': sorted(before.keys() - after.keys()), 'changed': sorted(n for n in before.keys() & after.keys() if before[n] != after[n]), 'config': decode(files['config.json']), 'previous_config': decode(current['config.json']) if current else None}
    report['approval'] = digest(encode(report))
    return report, new, files, archived


def sync_file(path):
    with path.open('rb') as f:
        os.fsync(f.fileno())


def sync_dir(path):
    if os.name != 'nt':
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def stage_generation(root, key, files):
    dest = generation(root, key)
    if not os.path.lexists(dest):
        with tempfile.TemporaryDirectory(prefix='stage-', dir=dest.parent) as tmp:
            stage = Path(tmp) / 'content'
            for n, data in files.items():
                p = stage / n
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                sync_file(p)
            require(identity(collect(stage)) == key, 'staged contents changed')
            for folder, _, _ in os.walk(stage, topdown=False):
                sync_dir(folder)
            stage.rename(dest)
            sync_dir(dest.parent)
    load_generation(root, key)


@contextmanager
def writer(root):
    directory(root)
    with regular(root / 'layout').open('r+b') as lock:
        require(lock.read() == MAGIC, 'unrecognized installation')
        if os.name == 'nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield  # Closing releases the process lock, including on interruption.


def publish(root, new, files, old):
    stage_generation(root, new['current'], files)
    fd, name = tempfile.mkstemp(prefix='swap-', dir=root)
    os.close(fd)
    temp = Path(name)
    try:
        with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED) as z:
            for n in sorted(old):
                z.writestr(n, old[n])
            z.comment = encode({'state': new, 'digest': digest(encode(new))})
        require(archive(temp) == (new, old), 'staged backup mismatch')
        sync_file(temp)
        os.replace(temp, root / 'backup.zip')  # single commit point for active pointers AND backup
        sync_dir(root)
        require(archive(root / 'backup.zip') == (new, old), 'published backup mismatch')
        load_generation(root, new['current'])
    finally:
        temp.unlink(missing_ok=True)


def retire(root, old, new):
    for key in ({old['current'], *old['pin'].values()} - {new['current'], *new['pin'].values()}):
        retired = generation(root, key)
        owned = load_generation(root, key)
        expected = {retired / n for n in owned}
        for path in tuple(expected):
            expected.update(p for p in path.parents if p.is_relative_to(retired) and p != retired)
        if set(retired.rglob('*')) == expected:  # preserve runtime caches and unrelated empty folders
            # Remove the hash-addressed name atomically before any recursive
            # cleanup. A crash midway through deletion must not leave a
            # half-generation at the address needed by the next revert.
            with tempfile.TemporaryDirectory(prefix='retire-', dir=retired.parent) as trash:
                retired.rename(Path(trash) / 'content')
                sync_dir(retired.parent)


def status(root):
    state, _ = read_state(root)
    if state is None:
        raise SetupError('not installed')
    for key in {state['current'], *state['pin'].values()}:
        load_generation(root, key)
    return {**state, 'revision': state.get('revision', 0), 'pending': state.get('pending')}


def decide_timing(root, args):
    with writer(root):
        old, backup = read_state(root)
        if old is None:
            raise SetupError('not installed')
        require(old.get('pending') == args.issue and old.get('revision') == args.expect,
                'no matching pending timing decision; inspect status')
        current = load_generation(root, old['current'])
        load_generation(root, old['pin'][args.issue])
        require(args.pm in [p['pm'] for p in decode(current['config.json'])['pairs']], 'unknown deciding PM')
        require(text(args.note) and len(args.note) <= 1024, 'supply a brief verified PM decision reference')
        decision = {'issue': args.issue, 'timing': args.timing, 'pm': args.pm, 'note': args.note}
        new = {**old, 'revision': args.expect + 1, 'pending': None, 'decision': decision,
               'pin': old['pin'] if args.timing == 'defer' else {}}
        publish(root, new, current, backup)
        retire(root, old, new)
        return status(root)


def apply(root, args):
    exists = os.path.lexists(root)
    with writer(root) if exists else nullcontext():
        report, new, files, current = proposal(root, args)
        require(args.approve == report['approval'], 'approval does not match this proposal; inspect a fresh plan')
        if not exists:
            require(target_snapshot(root.parent) == report['target'], 'project path changed since approval')
            for missing in report['target']['create']:
                Path(missing).mkdir(mode=0o700)  # exclusive; never adopt an intervening path
                sync_dir(Path(missing).parent)
            root.mkdir(mode=0o700)  # exclusive: never adopt an unrelated directory
            (root / 'generations').mkdir()
            (root / 'layout').write_bytes(MAGIC)
            sync_file(root / 'layout')
            with writer(root):
                publish(root, new, files, current)
            sync_dir(root.parent)
        else:
            old = report['prior_state']
            if old == new:
                return effective(root.parent, args.active_issue)
            publish(root, new, files, current)
            retire(root, old, new)
        return effective(root.parent, args.active_issue)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='command', required=True)
    for name in ('plan', 'apply', 'effective', 'status', 'decide-timing', 'validate'):
        p = cmds.add_parser(name)
        if name == 'validate':
            p.add_argument('--config', required=True)
            continue
        p.add_argument('--project', required=True, help='explicitly confirmed project directory')
        if name == 'status':
            continue
        if name == 'decide-timing':
            p.add_argument('--issue', required=True)
            p.add_argument('--expect', type=int, required=True, help='installed revision from status')
            p.add_argument('--pm', required=True)
            p.add_argument('--note', required=True, help='verified PM decision reference')
            p.add_argument('--timing', choices=['immediate', 'defer'], required=True)
            continue
        if name == 'effective':
            p.add_argument('--issue')
            continue
        p.add_argument('--source', help='trusted, retrieved release directory; omit to keep installed package')
        p.add_argument('--config', help='proposed project JSON; omit to retain current config')
        p.add_argument('--revert', action='store_true')
        group = p.add_mutually_exclusive_group()
        group.add_argument('--active-issue', help='canonical issue identifier confirmed against project status')
        group.add_argument('--no-active-issue', action='store_true')
        if name == 'apply':
            p.add_argument('--approve', required=True, help='exact PM-reviewed plan digest')
    args = parser.parse_args(argv)
    try:
        if args.command == 'validate':
            result = validate_config(decode(regular(Path(args.config)).read_bytes()))
        else:
            project = Path(args.project).absolute()
            target_snapshot(project)
            root = project / '.pipeliner'
            if args.command == 'effective':
                result = effective(root.parent, args.issue)
            elif args.command == 'status':
                result = status(root)
            elif args.command == 'decide-timing':
                result = decide_timing(root, args)
            elif args.command == 'plan':
                result = proposal(root, args)[0]
            else:
                result = apply(root, args)
        print(encode(result).decode(), end='')
    except (OSError, ValueError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        parser.exit(2, f'setup: {exc}\n')


if __name__ == '__main__':
    main()
