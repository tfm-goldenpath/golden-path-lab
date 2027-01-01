#!/usr/bin/env python3
"""Check proposed scope against O5 and the post-merge baseline using local Git only."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


# The two maintainers' tools are trusted code. Never import from the examined trees.
HERE = Path(__file__).resolve().parent
if __name__ == '__main__':  # Support isolated python -I -S from any directory.
    sys.path.append(str(HERE))
import check_distribution_rights as rights


BASE = '0ec8b4971c233b80233a9e8459f939b58318d43a'
TREE = '123e4858794222a5ba2058754d9783f3b3b21183'
RULES = 'docs/EN/maintainers/distribution-rights.json'
SOURCE = HERE / 'distribution-scope.json'
# Independent of both trees. A semantic reassignment can preserve counts and all links.
SCOPE_SHA256 = '17232a161d1f1a03efb0ac5601fb887bf48001c53663f9925b419a4bf9a746b9'
PROFILES = ('fixed', 'node', 'java')
require = rights.require


def identity(entry):
    return dict(mode=entry.mode, blob=entry.oid) if entry else None


def reference(entries, path, *anchors):
    entry = entries.get(path)
    require(entry and entry.mode in ('100644', '100755'), f'missing or unsafe reference {path!r}')
    for anchor in anchors:
        rights.text(anchor)
        require(anchor.encode() in entry.data, f'missing literal {anchor!r} in {path}')
    return entry


def reconcile(before, baseline, notes):
    changes = rights.drift(before, baseline)
    require(changes.keys() == notes.keys() and Counter(changes.values()) == Counter(ADDED=3, CONTENT=5),
            'unexpected O5 governance delta')
    result = {}
    for path, kind in changes.items():
        rights.text(notes[path])
        require(notes[path].startswith(kind + ' · '), f'incorrect change at {path}')
        result[path] = dict(path=path, change=kind, before=identity(before.entries.get(path)),
                            after=identity(reference(baseline.entries, path)), action=notes[path],
                            scope='internal', authorization='PENDING')
    return result


def importers(entries):
    """Literal sibling imports in the pinned src modules, not a JS execution model."""
    result = defaultdict(list)
    for path in sorted(entries):
        if re.fullmatch(r'src/[^/]+\.mjs', path):
            source = reference(entries, path).data.decode()
            for name in re.findall(r"^import [^\n]+ from '\./([^/']+\.mjs)';", source, re.M):
                reference(entries, 'src/' + name)
                result['src/' + name].append(path)
    gate = 'src/ci-verification-gate.mjs'
    for name in ('bundle-envelope', 'github-attestation'):
        require(gate in result[f'src/{name}.mjs'], f'check local gate dependency on {name}')
    return result


def starters(entries, rows):
    reference(entries, 'src/consumer.mjs', 'fs.readdirSync(template)', 'fs.cpSync(',
              "fs.writeFileSync(path.join(destination,'golden-path.json')",
              "['service','.github/workflows','golden-path.json']", 'Consumer workflow input required')
    result = {}
    for profile, count in (('node', 10), ('java', 9)):
        prefix = f'templates/{profile}-http/'
        paths = {p for p, r in rows.items() if r['init'] == profile}
        require(len(paths) == count and paths == {p for p in entries if p.startswith(prefix)},
                f'incomplete {profile} starter')
        workflow = prefix + '.github/workflows/ci.yml'
        reference(entries, workflow, 'on: [push, pull_request]', 'contents: read')
        require(prefix + 'golden-path.json' not in paths, 'generated configuration in source')
        result[profile] = dict(copied=count, generated='golden-path.json', workflow=workflow,
                               activation='push and pull_request in a consumer repository')
    return result


def primary(entries, path, record, sources):
    """Check the recorded upstream object IDs offline. Do not fetch any documents."""
    lock = rights.parse(entries[rights.CDX + 'lock.json'].data)
    name = path.removeprefix(rights.CDX)
    require(name in lock['files'] and record.get('upstreamBlob') == entries[path].oid,
            f'wrong upstream blob for {path}')
    upstream = name if name == 'LICENSE' else 'schema/' + name
    root = lock['repository'] + '/blob/' + lock['revision'] + '/'
    info = dict(url=root + upstream, blob=record['upstreamBlob'], sha256=lock['files'][name])
    if name == 'spdx.schema.json':
        ids = rights.parse(entries[path].data)['enum']
        require(sum(sources['identifiers'].values()) == len(set(ids)) == len(ids),
                'SPDX review count mismatch')
        info['generator'] = root + sources['generator']
        info['identifiers'] = {'https://github.com/spdx/license-list-data/blob/' + sources['spdx'] + '/' + p: n
                               for p, n in sources['identifiers'].items()}
    return info


def expand(plan):
    for pattern, record in plan['files'].items():
        if '{lang}' in pattern:
            require(pattern.startswith('docs/{lang}/'), 'language expansion outside the guides')
            for language in ('EN', 'ES'):
                yield pattern.replace('{lang}', language), record
        else:
            yield pattern, record


def decisions(entries, original, spec):
    required = {p for p, row in original.items() if row['treatment'] == 'ESCALATE'}
    imports = importers(entries)
    result = {}
    for name, plan in spec['plans'].items():
        rights.fields(plan, ('proposal', 'profiles', 'operation', 'condition', 'files'), ('trace', 'outside'))
        for key in ('operation', 'condition'):
            rights.text(plan[key])
        require(plan['proposal'] in ('KEEP', 'ISOLATE', 'RELOCATE', 'ADAPT', 'OMIT'),
                f'unknown proposal in {name}')
        profiles = plan['profiles']
        require(profiles == [p for p in PROFILES if p in profiles], f'invalid profiles for {name}')
        trace = plan.get('trace', {})
        for path, anchors in trace.items():
            require(isinstance(anchors, list) and anchors, f'empty trace at {path}')
            reference(entries, path, *anchors)
        outside = plan.get('outside', [])
        for path in outside:
            reference(entries, path)
            require(original[path]['treatment'] == 'EXCLUDE', f'unexpected exclusion {path}')
        for path, record in expand(plan):
            require(path in required and path not in result, f'unexpected or repeated decision {path}')
            old = original[path]
            schema = old['origin'] == 'cyclonedx'
            rights.fields(record, ('match', 'need', 'loss', 'check'), ('at', 'upstreamBlob') if schema else ('at',))
            for key in ('need', 'loss', 'check'):
                rights.text(record[key])
            at = record.get('at', path)
            proof = reference(entries, at, record['match'])
            require(old['role'] in rights.ROLES and old['authorization'] == 'PENDING', f'invalid O5 role or grant {path}')
            require(identity(reference(entries, path)) == dict(mode=old['mode'], blob=old['blob']),
                    f'changed O5 escalation {path}')
            row = {k: old[k] for k in ('path', 'mode', 'blob', 'group', 'origin', 'role',
                                      'treatment', 'authorization', 'notices', 'action')}
            row.update(plan=name, proposal=plan['proposal'], profiles=profiles, capture=old['profiles'],
                       operation=plan['operation'], condition=plan['condition'], need=record['need'],
                       loss=record['loss'], check=record['check'], originAtO5=old['basis'],
                       reference=dict(path=at, blob=proof.oid, match=record['match']),
                       trace=trace, outside=outside)
            if path.startswith('src/'):
                row['importedBy'] = imports.get(path, [])
            if old['group'] == 'guides':
                index = path.rsplit('/', 1)[0] + '/README.md'
                reference(entries, index, '(' + path.split('/')[-1] + ')')
                row['index'] = index
            if schema:
                row['primary'] = primary(entries, path, record, spec['primary'])
            result[path] = row
    require(result.keys() == required and len(required) == 58, 'missing O5 escalation')
    return dict(sorted(result.items()))


def build(before, baseline, spec):
    require(before.commit == rights.BASE and before.tree == rights.TREE, 'wrong O5 revision')
    require(baseline.commit == spec.get('commit') == BASE and baseline.tree == spec.get('tree') == TREE,
            'wrong post-merge revision')
    require(spec.get('format') == 'distribution-scope/v1' and spec.get('distribution') == 'BLOCKED'
            and spec.get('authorization') == 'PENDING', 'invalid scope or grant')
    require(len(baseline.entries) == 998, 'wrong post-merge path count')
    rights.verify_tree(baseline.entries, TREE)
    rights.maintenance(baseline.entries)
    # O5 rules were introduced by #203. Read them from that immutable revision.
    original = rights.review(before, rights.parse(reference(baseline.entries, RULES).data))
    delta = reconcile(before, baseline, spec['delta'])
    rows = decisions(baseline.entries, original, spec)
    require(rows.keys().isdisjoint(delta), 'governance changed an escalated input')
    coverage = dict(treatments=Counter(r['treatment'] for r in original.values()),
                    capture=Counter(p for r in original.values() for p in r['profiles']),
                    init=starters(baseline.entries, original))
    canonical = json.dumps(spec, sort_keys=True, separators=(',', ':')).encode()
    require(hashlib.sha256(canonical).hexdigest() == SCOPE_SHA256,
            'scope changed. Reconcile proposals, references and wording before updating the scope pin.')
    return rows, delta, coverage


def compare(baseline, revision):
    other = rights.read_tree(rights.ROOT, revision)
    rights.verify_tree(other.entries, other.tree)
    return dict(commit=other.commit, tree=other.tree, changes=rights.drift(baseline, other),
                status='SAME_TREE' if other.tree == TREE else 'UNREVIEWED')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    query = parser.add_mutually_exclusive_group()
    query.add_argument('--path', help='exact O5 escalation or governance delta path')
    query.add_argument('--profile', choices=PROFILES, help='proposed relevance, including optional operations')
    query.add_argument('--compare', metavar='ID', help='local full commit or tree ID against the post-merge baseline')
    args = parser.parse_args(argv)
    try:
        require(not SOURCE.is_symlink() and SOURCE.is_file(), 'expected a regular scope file')
        spec = rights.parse(SOURCE.read_bytes())
        baseline = rights.read_tree(rights.ROOT, BASE)
        rows, delta, coverage = build(rights.read_tree(rights.ROOT, rights.BASE), baseline, spec)
        result = dict(inventory='CONSISTENT', distribution='BLOCKED', authorization='PENDING',
                      commit=BASE, tree=TREE, o5=dict(commit=rights.BASE, tree=rights.TREE),
                      audience=spec['audience'], boundary=spec['boundary'])
        status = 0
        if args.compare is not None:
            result['comparison'] = compare(baseline, args.compare)
            status = int(result['comparison']['status'] == 'UNREVIEWED')
        elif args.path is not None:
            require(args.path in rows or args.path in delta, f'outside escalation and delta: {args.path!r}')
            result['row'] = rows.get(args.path) or delta[args.path]
        elif args.profile:
            selected = [r for r in rows.values() if args.profile in r['profiles']]
            result.update(profile=args.profile, rows=selected, proposals=Counter(r['proposal'] for r in selected))
        else:
            result.update(paths=len(rows), coverage=coverage, delta=delta,
                          proposals=Counter(r['proposal'] for r in rows.values()),
                          relevance=Counter(p for r in rows.values() for p in r['profiles']),
                          primary=spec['primary']['observation'])
        print(json.dumps(result, indent=2, sort_keys=True))
        return status
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError, subprocess.SubprocessError) as error:
        print(f'ERROR: {error}. Distribution BLOCKED.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
