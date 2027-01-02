#!/usr/bin/env python3
"""Compare reviewed product boundaries offline. Historical proposals grant no rights."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_distribution_scope as scope

rights = scope.rights
require = rights.require
PINS = {
    '199': (rights.BASE, rights.TREE),
    '203': (scope.BASE, scope.TREE),
    '207': ('22b671edb2bc7ccf3cb1ed14a36c90412a8e192f', '3afdeea3b4d0d3c21453537d311525e04bb436f6'),
    '211': ('7fe5810c0bcb25ccbb27b148976386fa519da681', '3c0b13ffaf3a7250d668d0082dbbcdeb81dd6ef1'),
}
INTERVALS = ('203-207', '207-211', '203-211')
SPEC = 'docs/EN/maintainers/distribution-scope.json'
# Exact coverage by role. No globs, filesystem resolution or default interpretation.
RULES = (
    *((f'docs/EN/maintainers/{name}', 'governance') for name in
      ('check_distribution_scope.py', 'distribution-scope.json', 'test_distribution_scope.py',
       'repository-map.md', 'repository-inventory.json')),
    ('implementation/TODO.md', 'governance'),
    *((f'docs/{lang}/{name}.md', role) for lang in ('EN', 'ES') for name, role in (
        ('maintainers/cloud-execution-plan', 'governance'), ('consumer-quickstart', 'node-guide'),
        ('java-consumer-quickstart', 'java-guide'), ('legitimate-delivery', 'delivery-guide'))),
    ('.github/workflows/experimental-envelope.yml', 'workflow'),
    ('implementation/Makefile', 'doctor'),
    ('implementation/scripts/check-environment.sh', 'doctor'),
    ('implementation/tests/integration/product-preflight.py', 'projection-test'),
    *((f'implementation/tests/unit/{name}', 'regression') for name in
      ('preflight-schema.test.mjs', 'product-preflight.test.mjs', 'product-setup.test.mjs',
       'test_ci_scope.py', 'test_product_tools.py')),
    ('src/check-environment.sh', 'probes'),
    ('src/consumer.mjs', 'engine-capture'),
    ('src/delivery-source.mjs', 'fixed-capture'),
    ('src/preflight.mjs', 'preflight'),
    ('src/run-delivery.sh', 'dispatch'),
    ('src/setup.mjs', 'setup'),
    ('src/validate-sbom-schema.mjs', 'schema'),
)
RULES_SHA256 = 'ab469c89ddf92760156bf75f59355ae9b19390fb47de42238b359d19e67fe1e8'


def classify(paths, rules):
    roles = dict(rules)
    require(len(roles) == len(rules) and roles.keys() == paths.keys(), 'duplicate, missing or extra rule')
    raw = json.dumps(roles, sort_keys=True, separators=(',', ':')).encode()
    require(hashlib.sha256(raw).hexdigest() == RULES_SHA256, 'review changed product rules')
    return roles


def objects(root, ids, kinds, budget):
    """Authenticate raw objects, including the requested ID, before interpreting them."""
    ids = sorted(set(ids))
    request = ''.join(oid + '\n' for oid in ids).encode()
    headers = rights.git(root, 'cat-file', '--batch-check', data=request).splitlines()
    require(len(headers) == len(ids), 'missing Git objects')
    for oid, header in zip(ids, headers):
        fields = header.decode().split()
        require(len(fields) == 3 and fields[0] == oid and fields[1] in kinds,
                f'missing or unexpected Git object {oid}. Supply complete local history.')
        budget -= int(fields[2])
    require(budget >= 0, 'local object budget exceeded')
    raw = rights.git(root, 'cat-file', '--batch', data=request)
    offset = 0
    result = {}
    for oid, header in zip(ids, headers):
        _, kind, size = header.decode().split()
        require(raw.startswith(header + b'\n', offset), 'Git object header changed')
        start = offset + len(header) + 1
        end = start + int(size)
        body = raw[start:end]
        require(raw[end:end+1] == b'\n' and rights.git_digest(kind, body).hex() == oid,
                f'Git {kind} identity mismatch for {oid}')
        result[oid] = kind, body
        offset = end + 1
    require(offset == len(raw), 'unexpected Git object data')
    return result


def children(data):
    names = set()
    offset = 0
    previous = b''
    while offset < len(data):
        end = data.index(b'\0', offset)
        mode, name = data[offset:end].split(b' ', 1)
        key = name + (b'/' if mode == b'40000' else b'')
        require(name not in names and name not in (b'', b'.', b'..') and b'/' not in name
                and previous < key and end + 21 <= len(data), 'invalid or duplicate Git entry')
        names.add(name)
        previous = key
        yield mode.decode(), name.decode(errors='surrogateescape'), data[end+1:end+21].hex()
        offset = end + 21


def load(root, revision):
    # Walk raw trees in bounded batches. Links stay opaque, including broken aliases.
    require(re.fullmatch('[0-9a-f]{40}', revision) and
            rights.git(root, 'rev-parse', '--show-object-format=storage') == b'sha1\n',
            'expected a full lowercase SHA-1 commit or tree ID')
    kind, body = objects(root, [revision], {'commit', 'tree'}, 1024**2)[revision]
    commit = revision if kind == 'commit' else None
    tree = revision
    if commit:
        # Validate structure only. Never report identities or traverse parents.
        header, separator, _ = body.partition(b'\n\n')
        lines = header.split(b'\n')
        require(separator and b'\0' not in header and re.fullmatch(rb'tree [0-9a-f]{40}', lines[0]),
                'invalid Git commit')
        tree = lines[0][5:].decode()
        index = 1
        while index < len(lines) and re.fullmatch(rb'parent [0-9a-f]{40}', lines[index]):
            index += 1
        for role in (b'author', b'committer'):
            require(index < len(lines) and re.fullmatch(role + rb' [^<>]* <[^<>]*> \d+ [+-]\d{4}', lines[index]),
                    'invalid Git commit headers')
            index += 1
        for line in lines[index:]:
            require(b' ' in line and line.split(b' ', 1)[0] not in (b'tree', b'parent', b'author', b'committer'),
                    'invalid extra commit header')
    folders = {'': tree}
    paths = {}
    count = expanded = 0
    for _ in range(64):
        batch = objects(root, folders.values(), {'tree'}, 1024**2)
        nested = {}
        for prefix, oid in folders.items():
            raw = batch[oid][1]
            require(raw or not prefix, 'empty nested tree cannot be represented as file drift')
            for mode, name, child in children(raw):
                count += 1
                require(count <= 10000, 'too many Git entries')
                expanded += len(prefix) + len(name)
                require(expanded <= 8 * 1024**2, 'expanded Git paths exceed the local review limit')
                path = prefix + name
                if mode == '40000':
                    nested[path + '/'] = child
                else:
                    require(mode in ('100644', '100755', '120000'), f'unsupported mode at {path!r}')
                    paths[path] = mode, child
        if not nested:
            break
        folders = nested
    else:
        raise ValueError('tree too deep')
    blobs = objects(root, [oid for _, oid in paths.values()], {'blob'}, 32 * 1024**2)
    entries = {p: rights.Entry(mode, oid, blobs[oid][1]) for p, (mode, oid) in paths.items()}
    return rights.Tree(commit, tree, entries)


def verify(key, cut):
    require((cut.commit, cut.tree) == PINS[key], f'wrong revision at #{key}')
    rights.verify_tree(cut.entries, cut.tree)


def history(root=rights.ROOT):
    return {key: load(root, commit) for key, (commit, _) in PINS.items()}


def identity(entry):
    return dict(type='blob', **scope.identity(entry)) if entry else None


def delta(before, after):
    return {p: dict(change=kind, before=identity(before.entries.get(p)), after=identity(after.entries.get(p)),
                    authorization='PENDING', status='UNREVIEWED')
            for p, kind in rights.drift(before, after).items()}


def review(cuts):
    for key in PINS:
        verify(key, cuts[key])
    for key in ('207', '211'):
        rights.maintenance(cuts[key].entries)
    original, first = cuts['199'], cuts['203']
    spec = rights.parse(scope.reference(cuts['207'].entries, SPEC).data)
    proposals, _, coverage = scope.build(original, first, spec)
    deltas = {key: delta(*(cuts[k] for k in key.split('-'))) for key in INTERVALS}
    roles = classify(deltas['203-211'], RULES)
    overlap = sorted(deltas['203-207'].keys() & deltas['207-211'].keys())
    affected = {p: proposals[p]['proposal'] for p in sorted(proposals.keys() & deltas['207-211'].keys())}
    for rows in deltas.values():
        for path, row in rows.items():
            row.update(role=roles[path], historicalProposal=affected.get(path))
    return dict(historical=coverage['treatments'], deltas=deltas, overlap=overlap, affectedEscalations=affected)


def query(args, cuts, report):
    current = cuts['211']
    result = dict(distribution='BLOCKED', authorization='PENDING',
                  cuts={k: dict(commit=c.commit, tree=c.tree) for k, c in cuts.items()})
    if args.compare:
        target = load(rights.ROOT, args.compare)
        changed = target.tree != current.tree
        result.update(status='UNREVIEWED' if changed else 'SAME_TREE', baseline='211',
                      target=dict(commit=target.commit, tree=target.tree), paths=delta(current, target))
        return result, int(changed)
    deltas = report['deltas']
    if args.delta:
        result.update(interval=args.delta, paths=deltas[args.delta])
    elif args.path:
        path = args.path
        require(path in current.entries, 'unknown exact #211 path')
        row = deltas['203-211'].get(path, dict(change='UNCHANGED', authorization='PENDING',
                                               after=identity(current.entries[path])))
        result.update(interval='203-211', paths={path: row})
    else:
        result.update(historical=report['historical'], affectedEscalations=report['affectedEscalations'],
                      overlap=report['overlap'], roles=Counter(r['role'] for r in deltas['203-211'].values()),
                      changes={k: Counter(r['change'] for r in rows.values()) for k, rows in deltas.items()})
    return result, 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--path', help='exact repository path at #211')
    options.add_argument('--delta', choices=INTERVALS)
    options.add_argument('--compare', help='full local commit or tree ID relative to #211')
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    if len(argv) > 2 or any(value == '' for value in vars(args).values()) or sum(
            arg.startswith('--') for arg in argv) > 1:
        parser.error('expected one nonempty query at most')
    try:
        cuts = history()
        result, code = query(args, cuts, review(cuts))
        print(json.dumps(result, indent=2, sort_keys=True))
        return code
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f'Product review failed: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
