"""Replay the fixed historical DTO verifier without reintroducing retired roots."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = 'a4626b54090dc1a20d3aaf46f063b6da120f7f69'
PROPOSALS = 'modules/RICM/research/proposals/R-RICM-001/v0.1/'
SCRIPT = 'modules/RICM/research/RICM-1/engineering-fixtures/check_fixture.py'
# These are the existing candidate input-lock identities, not revised science.
PINNED = {
    PROPOSALS+'proposal.md': ('7fbbe0d4c9b21c05e877e04efc46d4e859f68b36',
        '28a447727c1a7c9fc2e86eb422c16860e4ddc753585fcae998f5d949e2133f09'),
    PROPOSALS+'baseline-audit.md': ('bae081079b8512c1ad0bdf6e395a0c58de1db36a',
        'e79934b494a10af6cb697449eacb9252fd8c385eb6667b8647416dd0c65539a2'),
    PROPOSALS+'review-brief.md': ('a203fc698d05def0121d9f53e649ca3af2735bb5',
        '3eed6880c6fcaa7826e13a9f167554a5f3ea1158b79010642fa61e43a133c4c2'),
    SCRIPT: ('17b906e1f243a25af4a80f6fe0ded2c76a7ea2fa',
        '7c337c76133251a38556b9d171602b6b118e79f66baecd02f184b55524ebb909'),
}


def git(root, *args):
    return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=root)


def verify(root):
    for path, (blob, digest) in PINNED.items():
        if git(root, 'rev-parse', SOURCE+':'+path).decode('ascii').strip() != blob:
            raise ValueError('historical blob mismatch: '+path)
        if hashlib.sha256(git(root,'cat-file','blob',blob)).hexdigest() != digest:
            raise ValueError('historical bytes mismatch: '+path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=('fixture','core','bridge','docs'))
    ns = parser.parse_args()
    repo = Path(__file__).resolve().parents[4]
    verify(repo)
    print('Verified historical Git objects: 4; source='+SOURCE, flush=True)
    if not ns.suite:
        return
    # An isolated temporary checkout of a fixed historical commit is the
    # replay environment; it never materializes retired paths in this repo.
    with tempfile.TemporaryDirectory(prefix='mria-ricm-historical-') as tmp:
        checkout = Path(tmp)/'repo'
        subprocess.run(['git','clone','--local','--no-hardlinks','--no-checkout','-q',
                        str(repo),str(checkout)],check=True)
        git(checkout,'checkout','--quiet','--detach',SOURCE)
        verify(checkout)
        for path, (_, digest) in PINNED.items():
            if hashlib.sha256((checkout/path).read_bytes()).hexdigest() != digest:
                raise ValueError('historical checkout mismatch: '+path)
        subprocess.run([sys.executable, '-B', SCRIPT, '--suite', ns.suite],
                       cwd=checkout,check=True)


if __name__ == '__main__':
    main()
