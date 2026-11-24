"""Build a reproducible source distribution from the committed Git tree."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'dist')
    args = parser.parse_args()
    commit = git('rev-parse', '--verify', 'HEAD').decode().strip()
    version = git('show', f'{commit}:VERSION').decode().strip()
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
        parser.error('invalid VERSION')
    args.output.mkdir(exist_ok=True, parents=True)
    name = f'pipeliner-{version}'
    archive = args.output / (name+'.zip')
    with ZipFile(archive, 'w') as out:
        for entry in git('ls-tree', '-rz', commit).split(b'\0'):
            if not entry:
                continue
            meta, path = entry.split(b'\t',1)
            mode, kind, blob = meta.decode().split()
            if kind != 'blob' or mode not in ('100644','100755'):
                raise ValueError('only regular files may be packaged')
            info = ZipInfo(name+'/'+path.decode('utf-8'))
            info.create_system = 3
            info.external_attr = int(mode, 8) << 16
            out.writestr(info, git('cat-file', 'blob', blob), compress_type=ZIP_DEFLATED)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.zip.sha256').write_text(f'{digest}  {archive.name}\n', encoding='ascii')
    print(f'{archive}  source={commit}  sha256={digest}')

if __name__ == '__main__':
    main()
