"""Refresh delivery checksums from tracked and nonignored source files."""
import hashlib
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    names=subprocess.check_output(['git','ls-files','-z','--cached','--others','--exclude-standard'],cwd=ROOT).decode('utf-8').split('\0')
    rows=[]
    for name in sorted(set(names)):
        if not name or name=='SHA256SUMS.txt':
            continue
        path=ROOT/name
        if not path.is_file():
            continue
        if not path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError('Checksum source resolves outside repository')
        with path.open('rb') as source:
            digest=hashlib.file_digest(source,'sha256').hexdigest()
        rows.append(f'{digest}  {name}')
    (ROOT/'SHA256SUMS.txt').write_text('\n'.join(rows)+'\n',encoding='utf-8',newline='\n')
    print(f'Checksums refreshed: {len(rows)} files')


if __name__=='__main__':
    main()
