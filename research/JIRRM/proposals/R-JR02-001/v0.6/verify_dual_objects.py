"""Replay exact historical Git objects and their accepted live-path equivalents.

Engineering preflight only; the result cannot adopt a proposal, authorize a
dispatch, issue a receipt, consume budget or declare scientific acceptance.
"""
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LOCK_SHA = 'a1e66fe156221fc50b2d6084627fef74062aae233fa174ac45b88d690befbfed'
COUNT = 65
PREVIOUS = 'v0.5'
CURRENT = 'v0.6'
MODULE = 'JIRRM'
EXPECTED_SOURCE = '610536d8578036145b2a926a2188e5eca8797b2b'
EXPECTED_ANCHOR = '0612dd7b8b3f820ead9b2db212092ed297c755eb'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_pairs(items):
    values = {}
    for key, value in items:
        require(key not in values, 'duplicate JSON key')
        values[key] = value
    return values


def decode(raw):
    def reject(_):
        raise ValueError('nonfinite JSON')
    return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=reject)


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args])


def safe_path(path):
    p = PurePosixPath(path)
    require(str(p) == path and not p.is_absolute() and '..' not in p.parts
            and '\\' not in path and '\x00' not in path and ':' not in path,
            'unsafe path')
    return path


def read_git_object(root, expected):
    path = safe_path(expected['path'])
    commit = expected['commit']
    require(re.fullmatch('[a-f0-9]{40}', commit) is not None, 'non-exact commit')
    lines = git(root, 'ls-tree', '-z', commit, '--', path).split(b'\0')
    require(len(lines) == 2 and lines[-1] == b'', 'missing/ambiguous Git path')
    meta, actual = lines[0].split(b'\t', 1)
    mode, kind, oid = meta.decode('ascii').split()
    require(actual.decode('utf-8') == path and kind == 'blob'
            and mode in ('100644', '100755') and mode == expected['mode']
            and oid == expected['blob'], 'Git path/mode/blob mismatch')
    data = git(root, 'cat-file', 'blob', oid)
    require(len(data) == expected['size_bytes'] and sha(data) == expected['sha256'],
            'Git content/size mismatch')
    return data


def check_live(root, expected, data):
    item = root / safe_path(expected['path'])
    # Neither a symlink leaf nor symlink parent may substitute an accepted path.
    require(item.resolve() == item and item.is_file()
            and not item.is_symlink(), 'live path missing or indirect')
    require(item.read_bytes() == data, 'live bytes differ from locked Git object')


def read_map(root, item):
    data = read_git_object(root, item)
    check_live(root, item, data)
    if item['path'].endswith('.csv'):
        return [(r['source_path'], r['target_path'], r['source_git_blob'], r['target_git_blob'],
                 r['source_mode'], r['target_mode'])
                for r in csv.DictReader(data.decode('utf-8').splitlines())]
    return [(r['old_path'], r['new_path'], r['source_git_blob'], r['target_git_blob'],
             r['source_mode'], r['target_mode'])
            for r in decode(data)['entries']]


def read_lock(raw):
    require(sha(raw) == LOCK_SHA, 'dual lock digest mismatch')
    result = decode(raw)
    require(result['schema'] == 'dual-object-candidate-v1'
            and result['module'] == MODULE
            and result['historical_source_commit'] == EXPECTED_SOURCE
            and result['active_anchor'] == EXPECTED_ANCHOR, 'wrong lock identity')
    return result


def verify(root, raw=None):
    root = Path(root).resolve()
    lock = read_lock((HERE / 'dual-object-lock.json').read_bytes() if raw is None else raw)
    git(root, 'merge-base', '--is-ancestor', EXPECTED_ANCHOR, 'HEAD')
    git(root, 'merge-base', '--is-ancestor', EXPECTED_SOURCE, EXPECTED_ANCHOR)
    old_manifest = read_git_object(root, lock['historical_manifest'])
    check_live(root, lock['historical_manifest'], old_manifest)
    old_proposal = read_git_object(root, lock['historical_proposal'])
    check_live(root, lock['historical_proposal'], old_proposal)
    gov = read_git_object(root, lock['active_governance'])
    check_live(root, lock['active_governance'], gov)
    maps = {r['path']: read_map(root, r) for r in lock['migration_registers']}
    old = decode(old_manifest)
    entries = lock['entries']
    require(old['source_commit'] == EXPECTED_SOURCE
            and old['input_count'] == COUNT and len(old['inputs']) == COUNT
            and len(entries) == COUNT, 'input denominator mismatch')
    require(len({r['historical']['path'] for r in entries}) == COUNT
            and len({r['current']['path'] for r in entries}) == COUNT,
            'ambiguous or duplicate input path')
    link_diffs = 0
    for row, entry in zip(old['inputs'], entries):
        h, c = entry['historical'], entry['current']
        require(h['commit'] == EXPECTED_SOURCE and c['commit'] == EXPECTED_ANCHOR
                and all(h[k] == row[k] for k in ('path', 'sha256', 'size_bytes')),
                'historical manifest mismatch')
        hb, cb = read_git_object(root, h), read_git_object(root, c)
        check_live(root, c, cb)
        if h['path'] == c['path']:
            require(entry['registration'] is None, 'unexpected relocation')
        else:
            exact = (h['path'], c['path'], h['blob'], c['blob'], h['mode'], c['mode'])
            require(entry['registration'] in maps and exact in maps[entry['registration']],
                    'unregistered source/target path/object/mode')
        if entry['transition'] == 'exact_bytes':
            require(hb == cb and h['blob'] == c['blob'] and h['mode'] == c['mode'],
                    'exact object transition mismatch')
        elif entry['transition'] == 'registered_link_only':
            # Only the exact two locked object digests can get here.  This
            # normalization diagnoses those differences, not arbitrary paths.
            norm = lambda data: re.sub(rb'(?<=\])\([^\r\n]*?\)', b'(<link>)', data)
            require(h['path'].endswith('.md') and h['mode'] == c['mode']
                    and hb != cb and norm(hb) == norm(cb), 'non-link content change')
            link_diffs += 1
        else:
            raise ValueError('unknown transition')
    require(link_diffs == 4, 'link-only difference count')
    for item in lock['shared_sources']:
        source = read_git_object(root, item)
        if item['commit'] == EXPECTED_ANCHOR:
            check_live(root, item, source)
    return {'module': MODULE, 'candidate_version': CURRENT,
            'previous_version': PREVIOUS, 'fixed_originals_verified': COUNT,
            'active_equivalent_paths_verified': COUNT,
            'exact_objects': COUNT-link_diffs, 'pinned_link_only_objects': link_diffs,
            'status': 'ENGINEERING_INPUT_EQUIVALENCE_VERIFIED',
            'protocol_effective': False, 'dispatch_authorized': False,
            'actual_resource_lock': False, 'actual_usage': None, 'science_started': False}


if __name__ == '__main__':
    print(json.dumps(verify(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[4]),
                     ensure_ascii=False, sort_keys=True))
