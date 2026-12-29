#!/usr/bin/env python3
"""Read the pinned O5 source proposal from Git. No network, checkout or grants."""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path(__file__).with_name('distribution-rights.json')
MAINTENANCE = 'docs/EN/maintainers/repository-inventory.json'
BASE = '69720615ed527444c590f96aaef868a89ed31a76'
TREE = '657e6559e073b91f9f13b3f7f22b5cd080bbcbd2'
# Pin the reviewed rules (including prose and reference associations) separately
# from the historical tree. Neither the checker nor its own ID is an input.
RULES_SHA256 = '0d1129d49780fc33653ce53592b51d44e19c203c26a5ab6f09150af4f8ed6212'
CDX = 'implementation/schemas/cyclonedx-1.7/'
L03 = 'implementation/tests/fixtures/l03/'
CACHE = 'implementation/policies/kyverno/__pycache__/render.cpython-310.pyc'
ROLES = {'engine', 'security', 'tooling', 'rights', 'starter', 'service',
         'documentation', 'laboratory', 'custodian'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse(raw):
    def unique(items):
        result = {}
        for key, value in items:
            require(key not in result, f'duplicate JSON key {key!r}')
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f'invalid JSON constant {value}')

    value = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    require(isinstance(value, dict), 'expected a JSON object')
    return value


@dataclass(frozen=True)
class Entry:
    mode: str
    oid: str
    data: bytes


@dataclass(frozen=True)
class Tree:
    commit: str | None
    tree: str
    entries: dict[str, Entry]


def git(root, *args, data=b''):
    # No replacement refs, inherited Git overrides, text conversion or lazy transports.
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', GIT_ALLOW_PROTOCOL='',
               GIT_NO_LAZY_FETCH='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    result = subprocess.run(['git', '--no-replace-objects', '-C', str(root), *args],
                            input=data, capture_output=True, env=env, timeout=30)
    require(result.returncode == 0, 'Git read failed. Use a complete local clone with the requested objects.')
    return result.stdout


def valid_path(path):
    return (isinstance(path, str) and path not in ('', '.') and path.isprintable()
            and '\\' not in path and not path.startswith('/')
            and '..' not in PurePosixPath(path).parts and PurePosixPath(path).as_posix() == path)


def git_digest(kind, data):
    return hashlib.sha1(f'{kind} {len(data)}\0'.encode() + data).digest()


def verify_tree(entries, expected):
    """Reconstruct Git tree IDs from the reviewed rows, including modes and raw link bytes."""
    root = {}
    for path, entry in entries.items():
        parts = path.split('/')
        directory = root
        for part in parts[:-1]:
            directory = directory.setdefault(part, {})
        digest = git_digest('blob', entry.data)
        require(digest.hex() == entry.oid, f'Git blob identity mismatch for {path}')
        directory[parts[-1]] = (entry.mode, digest)

    def digest_directory(directory):
        records = {}
        for name, value in directory.items():
            # In Git sort order a directory name has an implicit trailing slash.
            folder = isinstance(value, dict)
            mode, digest = ('40000', digest_directory(value)) if folder else value
            key = name.encode() + (b'/' if folder else b'')
            records[key] = mode.encode() + b' ' + name.encode() + b'\0' + digest
        return git_digest('tree', b''.join(records[k] for k in sorted(records)))

    require(digest_directory(root).hex() == expected, 'entries do not reconstruct the requested Git tree')


def read_tree(root, revision):
    """Use only the requested commit or tree. No ancestry needed, even in shallow clones."""
    require(re.fullmatch('[0-9a-f]{40}', revision), 'expected a full lowercase commit or tree ID')
    missing = f'Missing Git objects for {revision}. Use a complete local clone containing that revision and all blobs.'
    kind = git(root, 'cat-file', '--batch-check=%(objecttype)', data=(revision + '\n').encode()).strip()
    require(kind in (b'commit', b'tree'), missing + ' Expected a commit or tree.')
    commit = revision if kind == b'commit' else None
    tree = git(root, 'rev-parse', '--verify', revision + '^{tree}').decode().strip()
    raw = git(root, 'ls-tree', '-r', '-z', '--full-tree', tree)
    paths = {}
    for record in raw.split(b'\0')[:-1]:
        fields, path = record.decode().split('\t', 1)
        mode, kind, oid = fields.split()
        require(valid_path(path) and path not in paths, f'invalid or duplicate path {path!r}')
        require(kind == 'blob' and mode in ('100644', '100755', '120000'),
                f'unsupported entry {path!r} ({mode})')
        paths[path] = mode, oid

    # Check sizes before reading contents. Symlinks are blobs, never filesystem paths.
    ids = sorted({oid for mode, oid in paths.values()})
    require(len(paths) <= 10000, 'tree exceeds the local review limit')
    request = ''.join(oid + '\n' for oid in ids).encode()
    headers = git(root, 'cat-file', '--batch-check', data=request).splitlines()
    require(len(headers) == len(ids) and all(b' blob ' in h for h in headers), missing)
    require(sum(int(h.split()[2]) for h in headers) <= 32 * 1024**2, 'blob review limit exceeded')
    raw = git(root, 'cat-file', '--batch', data=request)
    objects = {}
    offset = 0
    for oid, header in zip(ids, headers):
        size = int(header.split()[2])
        require(raw.startswith(header + b'\n', offset), missing)
        offset += len(header) + 1
        objects[oid] = raw[offset:offset + size]
        offset += size + 1
    require(offset == len(raw), missing)
    return Tree(commit, tree, {p: Entry(mode, oid, objects[oid]) for p, (mode, oid) in paths.items()})


def drift(before, after):
    changes = {}
    for path in sorted(before.entries.keys() | after.entries.keys()):
        old, new = before.entries.get(path), after.entries.get(path)
        if old is None:
            changes[path] = 'ADDED'
        elif new is None:
            changes[path] = 'REMOVED'
        else:
            flags = [label for label, changed in [('MODE', old.mode != new.mode),
                                                  ('CONTENT', old.oid != new.oid)] if changed]
            if flags:
                changes[path] = '+'.join(flags)
    return changes


def maintenance(entries):
    inventory = parse(entries[MAINTENANCE].data)
    require(inventory['format'] == 'repository-ownership-inventory/v1', 'invalid maintenance inventory')
    records = inventory['entries']
    require(Counter(e['path'] for e in records) == Counter(entries.keys()),
            'duplicate, missing or stale maintenance path')
    aliases = {}
    for record in records:
        path = record['path']
        entry = entries[path]
        require(record['profile'] in inventory['profiles'], f'unknown maintenance profile for {path}')
        if entry.mode == '120000':
            target = path.replace('implementacion', 'implementation', 1)
            relative = posixpath.relpath(target, posixpath.dirname(path))
            require(record.get('compatibility_target') == target and target != path
                    and entry.data == relative.encode()
                    and (target in entries or any(p.startswith(target + '/') for p in entries)),
                    f'inconsistent compatibility alias {path}')
            aliases[path] = target
        else:
            require('compatibility_target' not in record, f'missing link mode {path}')
            require(entry.mode in ('100644', '100755'), f'unsupported mode for {path}')
    require(len(aliases) == 243, 'compatibility link count changed')
    return aliases


def select(entries, paths):
    require(isinstance(paths, list) and paths, 'missing path selection')
    selected = set()
    for path in paths:
        require(isinstance(path, str) and valid_path(path.removesuffix('/')), f'invalid selector {path!r}')
        subset = ({p for p in entries if p.startswith(path)} if path.endswith('/')
                  else {path} & entries.keys())
        require(subset and not selected.intersection(subset), f'empty or overlapping selector {path}')
        selected.update(subset)
    return selected


def capture(entries, path, symbol, root=''):
    # Parse only the two literal string arrays, never import or evaluate JavaScript.
    text = entries[path].data.decode()
    match = re.search(r'export const ' + symbol + r'\s*=\s*\[([^\]]+)\];', text)
    require(match and re.fullmatch(r"(?:\s*'[^']+'\s*,?)+\s*", match[1]), f'review {symbol} syntax')
    paths = []
    for value in re.findall(r"'([^']+)'", match[1]):
        name = posixpath.normpath(posixpath.join(root, value))
        paths.append(name if name in entries else name + '/')
    return select(entries, paths)


def check_bundle(entries, lock_path, folder, expected, files):
    lock = parse(entries[lock_path].data)
    require({k: v for k, v in lock.items() if k != 'files'} == expected,
            f'wrong version or origin in {lock_path}')
    require(set(lock['files']) == files, f'wrong file set in {lock_path}')
    for name in files:
        path = folder + name
        require(hashlib.sha256(entries[path].data).hexdigest() == lock['files'][name],
                f'notice or material hash mismatch in {path}')


def check_notices(entries):
    check_bundle(entries, CDX + 'lock.json', CDX, {
        'repository': 'https://github.com/CycloneDX/specification',
        'revision': '4b3f59453366e27c8073fd24e98bf21ef8892c8e',
        'tag': '1.7', 'license': 'Apache-2.0',
    }, {'LICENSE', 'bom-1.7.schema.json', 'cryptography-defs.schema.json',
        'jsf-0.82.schema.json', 'spdx.schema.json'})
    require(b'Copyright OWASP Foundation' in entries[CDX + 'LICENSE'].data, 'missing OWASP credit')
    card = parse(entries[CDX + 'bom-1.7.schema.json'].data)['definitions']['modelCard']['$comment']
    require(all(s in card for s in ('TensorFlow Model Card Toolkit', 'v0.0.2', 'VerifyML', 'v0.0.4')),
            'missing model card credits')
    jsf = parse(entries[CDX + 'jsf-0.82.schema.json'].data)['$comment']
    require('OpenKeyStore' in jsf and 'Apache License 2.0' in jsf, 'missing JSF credit')
    spdx = parse(entries[CDX + 'spdx.schema.json'].data)
    require(spdx['$comment'] == 'v1.0-3.27.0' and len(set(spdx['enum'])) == 778,
            'SPDX enumeration requires separate review')
    check_bundle(entries, L03 + 'component-lock.json', L03 + 'is-number/', {
        'name': 'is-number', 'version': '7.0.0', 'license': 'MIT',
        'source': 'https://registry.npmjs.org/is-number/-/is-number-7.0.0.tgz',
        'tarballSha256': '7b75c1057198cf97696909a9bee176c9c5e9bcb5b03bf3ecef2f484defadd51e',
    }, {'LICENSE', 'index.js', 'package.json'})
    pkg = parse(entries[L03 + 'is-number/package.json'].data)
    require(pkg['name'] == 'is-number' and pkg['version'] == '7.0.0'
            and b'Permission is hereby granted' in entries[L03 + 'is-number/LICENSE'].data,
            'inconsistent L03 package or notice')


def fields(obj, required, optional=()):
    require(isinstance(obj, dict) and set(required) <= obj.keys() <= set(required) | set(optional),
            f'expected only {required} and optional {optional}')


def text(value):
    require(isinstance(value, str) and value.strip() and value.isprintable(), 'missing review text')


def validate_policy(policy, entries):
    fields(policy, ('format', 'commit', 'tree', 'distribution', 'audience', 'boundary',
                    'matching', 'groups', 'origins', 'external', 'outputs'))
    require(policy['format'] == 'distribution-rights/v1' and policy['distribution'] == 'BLOCKED',
            'unsupported format or permission change')
    for key in ('audience', 'boundary', 'matching'):
        text(policy[key])
    fields(policy['outputs'], ('init', 'generated'))
    for note in policy['outputs'].values():
        text(note)
    refs = {
        'cyclonedx': {CDX + n for n in ('lock.json', 'LICENSE', 'bom-1.7.schema.json',
                                        'jsf-0.82.schema.json', 'spdx.schema.json')},
        'is-number': {L03 + 'component-lock.json', L03 + 'is-number/LICENSE'}
    }
    fields(policy['origins'], ('repository', 'derived', 'alias', 'cyclonedx', 'is-number'))
    for name, info in policy['origins'].items():
        fields(info, ('basis', 'notices'), ('references',) if name in refs else ())
        text(info['basis'])
        text(info['notices'])
        if name in refs:
            require(Counter(info.get('references', [])) == Counter(refs[name]),
                    f'wrong notice references for {name}')
    fields(policy['external'], ('node-image', 'npm', 'java-image', 'maven', 'coverage', 'platform', 'actions'))
    pointers = {}
    for name, info in policy['external'].items():
        fields(info, ('paths', 'review'))
        text(info['review'])
        for path in select(entries, info['paths']):
            require(entries[path].mode != '120000', f'pointer cannot be a link {path}')
            pointers.setdefault(path, {})[name] = info['review']
    return pointers


def classify(entries, groups):
    result = {}
    require(isinstance(groups, dict), 'missing groups')
    for name, group in groups.items():
        require(re.fullmatch('[a-z][a-z-]+', name), 'invalid group name')
        fields(group, ('paths', 'role', 'count', 'treatment', 'origin', 'action', 'scope'), ('except',))
        text(group['action'])
        require(isinstance(group['role'], str) and group['role'] in ROLES, f'unknown review role in {name}')
        paths = select(entries, group['paths'])
        if 'except' in group:
            omit = select(entries, group['except'])
            require(omit < paths, f'invalid exceptions in {name}')
            paths -= omit
        require(type(group['count']) is int and len(paths) == group['count'],
                f'wrong path count in {name}')
        for path in paths:
            require(path not in result, f'ambiguous group for {path}')
            result[path] = name
    require(result.keys() == entries.keys(), 'unclassified paths in the pinned tree')
    return result


def review(source, policy):
    require(source.commit == policy.get('commit') == BASE and source.tree == policy.get('tree') == TREE,
            'wrong review commit or tree. Use --compare for unreviewed changes.')
    entries = source.entries
    require(len(entries) == 995 and MAINTENANCE in entries, 'pinned inventory size or source changed')
    aliases = maintenance(entries)
    check_notices(entries)
    pointers = validate_policy(policy, entries)
    groups = classify(entries, policy['groups'])
    engine = capture(entries, 'src/consumer.mjs', 'engineSources')
    fixed = capture(entries, 'src/delivery-source.mjs', 'deliverySources', 'implementation')
    require(len(engine) == 85 and len(fixed) == 104 and CACHE in engine <= fixed,
            'unexpected source selection')
    engine.remove(CACHE)
    fixed.remove(CACHE)
    extra = select(entries, ['implementation/services/quotes-node/', '.github/workflows/',
                             'implementation/scripts/deliver.sh'])
    require(fixed - engine == extra and len(extra) == 19, 'unexpected additional fixed inputs')
    rows = {}
    for path, entry in sorted(entries.items()):
        name = groups[path]
        group = policy['groups'][name]
        init = next((p for p in ('node', 'java') if path.startswith(f'templates/{p}-http/')), None)
        if path in engine:
            scope = f'{init}-init' if init else 'engine'
        elif path in extra:
            scope = 'fixed'
        else:
            scope = 'support' if name in ('guides', 'setup') else 'outside'
        origin = 'repository'
        if path in aliases:
            origin = 'alias'
        elif path == CACHE:
            origin = 'derived'
        elif path.startswith(L03 + 'is-number/'):
            origin = 'is-number'
        elif path.startswith(CDX) and path not in (CDX + 'README.md', CDX + 'lock.json'):
            origin = 'cyclonedx'
        escalate = (origin == 'cyclonedx' or scope == 'support' or name == 'experimental'
                    or path.startswith('.github/workflows/'))
        treatment = 'EXCLUDE' if scope == 'outside' else 'ESCALATE' if escalate else 'PROPOSE'
        require((scope, origin, treatment) == (group['scope'], group['origin'], group['treatment']),
                f'conflicting scope, origin or treatment for {path}')
        info = policy['origins'][origin]
        profiles = ['fixed', 'node', 'java'] if path in engine else ['fixed'] if path in fixed else []
        rows[path] = dict(path=path, commit=BASE, tree=TREE, mode=entry.mode, blob=entry.oid,
                          group=name, scope=scope, profiles=profiles, init=init,
                          treatment=treatment, origin=origin, **info, role=group['role'],
                          action=group['action'], external=pointers.get(path, {}),
                          alias_for=aliases.get(path), authorization='PENDING')
    verify_tree(entries, TREE)
    # A plausible reassignment can preserve counts and all structural checks.
    canonical = json.dumps(policy, sort_keys=True, separators=(',', ':')).encode()
    require(hashlib.sha256(canonical).hexdigest() == RULES_SHA256,
            'review source changed. Reconcile groups, references and wording before updating the rules pin.')
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    query = parser.add_mutually_exclusive_group()
    query.add_argument('--path', help='exact pinned Git path, including excluded paths')
    query.add_argument('--group', help='group ID from the summary')
    query.add_argument('--compare', metavar='ID', help='local full commit or tree ID, exit 1 on tree drift')
    args = parser.parse_args(argv)
    try:
        require(not SOURCE.is_symlink() and SOURCE.is_file(), 'expected a regular review source')
        policy = parse(SOURCE.read_bytes())
        source = read_tree(ROOT, BASE)
        rows = review(source, policy)
        result = dict(inventory='CONSISTENT', distribution='BLOCKED', commit=BASE, tree=TREE)
        status = 0
        if args.compare is not None:
            other = read_tree(ROOT, args.compare)
            verify_tree(other.entries, other.tree)
            changed = other.tree != TREE
            result['comparison'] = dict(commit=other.commit, tree=other.tree,
                                        status='UNREVIEWED' if changed else 'SAME_TREE',
                                        changes=drift(source, other))
            status = int(changed)
        elif args.path is not None:
            require(args.path in rows, f'path outside pinned inventory: {args.path!r}')
            result['row'] = rows[args.path]
        elif args.group is not None:
            require(args.group in policy['groups'], f'unknown group: {args.group!r}')
            result['rows'] = [r for r in rows.values() if r['group'] == args.group]
        else:
            result.update(paths=len(rows), groups=Counter(r['group'] for r in rows.values()),
                          treatments=Counter(r['treatment'] for r in rows.values()),
                          snapshots=Counter(p for r in rows.values() for p in r['profiles']),
                          outputs=policy['outputs'], audience=policy['audience'], boundary=policy['boundary'])
        print(json.dumps(result, indent=2, sort_keys=True))
        return status
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError, subprocess.SubprocessError) as error:
        print(f'ERROR: {error}. Distribution BLOCKED.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
