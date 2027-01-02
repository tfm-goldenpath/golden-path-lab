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
from product_host import review_host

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


# Relevance to use or guidance. Capture includes files outside the active code path.
ALL = scope.PROFILES
IMPACT = {
    'governance': ((), 'custodian', 'Track decisions and historical scope',
                   'Lose review provenance', 'Reconcile both inventories and the two plans'),
    'node-guide': (('node',), 'documentation', 'Explain independent Node setup',
                   'Users may skip the engine pin', 'Replay both languages with a fresh Node starter'),
    'java-guide': (('java',), 'documentation', 'Explain independent Java setup',
                   'Users may miss Docker and Maven requirements', 'Replay both languages with a fresh Java starter'),
    'delivery-guide': (ALL, 'documentation', 'Describe setup, preflight and delivery limits',
                       'A probe can be mistaken for delivery', 'Check examples against the CLI in both languages'),
    'workflow': (('fixed',), 'security', 'Fixed workflow policy input, also hosts internal projection checks',
                 'Changes Conftest coverage and CI', 'Review discovery, triggers and fixed policy together'),
    'doctor': ((), 'tooling', 'Check the full maintainer checkout',
               'Lose repository environment coverage', 'Verify editor and defense inputs stay internal'),
    'projection-test': ((), 'tooling', 'Exercise separated inputs with provided tools',
                        'Checkout dependencies may escape detection', 'Recheck isolation on a clean host'),
    'regression': ((), 'tooling', 'Guard setup, probes, schema and CI selection in the repository',
                   'Lose regression coverage', 'Keep negative fixtures and CI routing under maintenance'),
    'probes': (ALL, 'tooling', 'Separate product probes from doctor',
               'Miss host requirements', 'Recheck tools-only and daemon boundaries'),
    'engine-capture': (ALL, 'engine', 'Check selected inputs against Git including fixed preflight',
                       'Miss absent or substituted files', 'Retest both selection directions and aliases'),
    'fixed-capture': (ALL, 'engine', 'Define fixed capture and generated directories, imported by preflight',
                      'Break module loading even for consumers', 'Check imports and fixed workflow identity'),
    'preflight': (ALL, 'engine', 'Dispatch setup and validate prerequisites',
                  'Block both entry points', 'Test isolated setup and read-only success and failure'),
    'dispatch': (ALL, 'engine', 'Route supported commands without starting delivery for probes',
                 'Lose operation separation', 'Review argument validation and legacy consumer checks'),
    'setup': (ALL, 'tooling', 'Stage only the local schema dependencies',
              'Fresh hosts lack validators', 'Check registry integrity, interruption and clean destination'),
    'schema': (ALL, 'security', 'Project the lock and check local Ajv and original material',
               'Lose schema integrity checks', 'Check all locked bytes, notices and ancestor fallback rejection'),
}
IMPACT_SHA256 = 'ee4d5ab37e6d5cc3d14f3d4662266cc73bc0b8e02d50f95d442b7a3d3fe4f006'


def validate_impact(plans):
    raw = json.dumps(plans, sort_keys=True, separators=(',', ':')).encode()
    require(plans.keys() == set(dict(RULES).values()) and hashlib.sha256(raw).hexdigest() == IMPACT_SHA256,
            'review exposure, omission and follow-up by role')


# Independent path identities (sorted full repository paths, UTF-8, NUL separators).
# Keep multiplicities, scope and bytes separate. A count alone cannot detect swaps.
PATHS = {
    'proposed': 'a168f816ddddb4ed1bedc536ea19c0145c6b4ce939cde86e42b10ddc7eb94220',
    'engine': 'e3a3432413dd720827f1281d6c4ee72da3c3b358fc8c93ca43ebb934989bdf48',
    'fixed': '5c30be14584b18b3046d5476adb09682f7fd0310bccba51cd543c33529315e73',
    'node': 'a78fbd6dab8bc5b48b69de10b48e1ae8a955ecdf605d410fb8fd99b23b6fc76b',
    'java': '0a54c72b08d7424262daeeb32c3c4f855e558bff36d2b979a2c31cb358560896',
}


def check_paths(name, paths):
    require(hashlib.sha256('\0'.join(sorted(paths)).encode()).hexdigest() == PATHS[name],
            f'review {name} path identities')


def selections(key, entries, original):
    """Expand literal selectors only after authenticating the entire source, including comments."""
    rights.verify_tree(entries, PINS[key][1])
    engine = rights.capture(entries, 'src/consumer.mjs', 'engineSources')
    fixed = rights.capture(entries, 'src/delivery-source.mjs', 'deliverySources', 'implementation')
    for paths in (engine, fixed):
        generated = {p for p in paths if {'__pycache__', 'node_modules', '.tools'} & set(p.split('/'))}
        require(generated == {rights.CACHE}, 'review generated directories')
        paths.remove(rights.CACHE)
        for path in paths:
            scope.reference(entries, path)
    added = {'src/preflight.mjs', 'src/setup.mjs'} if key == '211' else set()
    require(added <= engine, 'missing preflight modules')
    check_paths('engine', engine - added)
    check_paths('fixed', fixed - added)
    for profile in ALL:
        expected = {p for p, r in original.items() if profile in r['profiles']} | added
        require(expected == (fixed if profile == 'fixed' else engine), f'review {profile} inputs at #{key}')
    service = rights.select(entries, ['implementation/services/quotes-node/'])
    workflows = rights.select(entries, ['.github/workflows/'])
    require(len(service) == 11 and len(workflows) == 7
            and all(re.fullmatch(r'\.github/workflows/[^/]+\.ya?ml', p) for p in workflows)
            and fixed - engine == service | workflows | {'implementation/scripts/deliver.sh'},
            'review fixed policy, service and wrapper')
    proposed = {p for p, r in original.items() if r['treatment'] == 'PROPOSE'}
    escalated = {p for p, r in original.items() if r['treatment'] == 'ESCALATE'}
    check_paths('proposed', proposed)
    require(proposed | (escalated & fixed) | added == fixed and
            proposed - engine == service | {'implementation/scripts/deliver.sh'}, 'review O5 intersection')
    starters = scope.starters(entries, original)
    for profile, starter in starters.items():
        prefix = f'templates/{profile}-http/'
        check_paths(profile, {p for p in engine if p.startswith(prefix)})
        copied = {p.removeprefix(prefix) for p in engine if p.startswith(prefix)}
        require({'.gitignore', 'README.md', 'service/.dockerignore', '.github/workflows/ci.yml'} <= copied,
                'incomplete starter')
        starter['consumerInputs'] = sorted({p for p in copied if p.startswith(('service/', '.github/workflows/'))}
                                           | {starter['generated']})
    counts = dict(engine=len(engine), fixed=len(fixed), proposedEngine=len(proposed & engine),
                  proposedFixedOnly=len(proposed - engine), escalatedEngine=len(escalated & engine),
                  newEngine=sorted(added))
    return counts, engine, service, workflows, starters


def profiles(cuts, original):
    current = cuts['211'].entries
    snapshots = {k: selections(k, cuts[k].entries, original) for k in PINS}
    capture = {k: selection[0] for k, selection in snapshots.items()}
    _, engine, service, workflows, starters = snapshots['211']
    # Only #211 has this entry graph. No inference about invocation from strings alone.
    imports = scope.importers(current)
    for module in ('consumer', 'delivery-source', 'validate-sbom-schema'):
        require('src/preflight.mjs' in imports[f'src/{module}.mjs'], 'review preflight imports')
    scope.reference(current, 'src/preflight.mjs', "await import('./setup.mjs')", 'if (toolsOnly) {')
    scope.reference(current, 'src/consumer-profiles.mjs', "template:'node-http'", "template:'java-http'")
    scope.reference(current, 'src/lib/delivery.sh', 'delivery_workflow_policy()', '--namespace workflow')
    rights.check_notices(current)
    originals = sorted(p for p, r in original.items() if r['origin'] == 'cyclonedx')
    require(len(originals) == 5 and all(cuts['199'].entries[p] == current[p] and p in engine for p in originals),
            'review CycloneDX lock and notice identities')
    inputs = {}
    for path in sorted(engine | service | workflows | {'implementation/scripts/deliver.sh'}):
        old = original.get(path, {})
        init = old.get('init')
        source = ('starter' if init else 'schema-original' if path in originals else
                  'workflow-policy' if path in workflows else 'service' if path in service else
                  'policy' if path.startswith('implementation/policies/') and not path.endswith('.md') else
                  'engine' if path in engine else 'wrapper')
        inputs[path] = dict(source=source, capture=list(ALL) if path in engine else ['fixed'], init=init,
                            staticImporters=imports.get(path, []), historicalTreatment=old.get('treatment'),
                            sameAsO5=cuts['199'].entries.get(path) == current[path])
    details = {}
    for profile in ALL:
        java = profile == 'java'
        growth = dict(workspace=0.5, docker=7 if java else 5, snapshot=4 if java else 2, trivy=4 if java else 2)
        row = dict(growthGiB=growth, singleDeviceGiB=3 + sum(growth.values()),
                   serviceTests='Node on host' if not java else 'Maven and JDK in pinned builder container')
        if profile == 'fixed':
            row.update(policy=sorted(workflows), service=sorted(service), wrapper='implementation/scripts/deliver.sh')
        else:
            row.update(starter=starters[profile], policy='Consumer repository root workflows',
                       binding='Separate consumer Git repository with committed configuration and service. '
                               'Exact local engine origin and commit. Remote ownership unverified.',
                       serviceConstraints='Template Dockerfile and .dockerignore plus ' +
                                          ('template pom.xml and restricted sources' if java else
                                           'dependency-free package and v3 lock'))
        if java:
            row.update(testFreeGiB=dict(docker=10, output=3.5, temp=5),
                       planner='Optional planning shares consumer-quickstart.md#plan-consumer with Node.',
                       testHost='Separate free-space probes before pull. Local bind mount visible under caller UID/GID. '
                                'Maven resolves project dependencies inside Docker.')
        details[profile] = row
    return dict(capture=capture, profiles=details, inputs=inputs, schemaOriginals=originals)


def review(cuts):
    for key in PINS:
        verify(key, cuts[key])
    for key in ('207', '211'):
        rights.maintenance(cuts[key].entries)
    original, first = cuts['199'], cuts['203']
    spec = rights.parse(scope.reference(cuts['207'].entries, SPEC).data)
    proposals, _, coverage = scope.build(original, first, spec)
    o5 = rights.review(original, rights.parse(scope.reference(first.entries, scope.RULES).data))
    analysis = profiles(cuts, o5)
    host = review_host(lambda p: scope.reference(cuts['211'].entries, p).data)
    validate_impact(IMPACT)
    deltas = {key: delta(*(cuts[k] for k in key.split('-'))) for key in INTERVALS}
    roles = classify(deltas['203-211'], RULES)
    overlap = sorted(deltas['203-207'].keys() & deltas['207-211'].keys())
    affected = {p: proposals[p]['proposal'] for p in sorted(proposals.keys() & deltas['207-211'].keys())}
    for rows in deltas.values():
        for path, row in rows.items():
            role = roles[path]
            relevant, owner, reason, loss, check = IMPACT[role]
            row.update(role=role, historicalProposal=affected.get(path), profiles=list(relevant), owner=owner,
                       reason=reason, loss=loss, check=check)
    return dict(historical=coverage['treatments'], deltas=deltas, overlap=overlap, affectedEscalations=affected,
                host=host, **analysis)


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
    if args.profile:
        result.update(interval='203-211', profile=args.profile, requirements=report['profiles'][args.profile],
                      limits='Static review of #211. Paths indicate relevance to use or guidance. '
                             'Both starters remain in all engine captures. No provisioning tested here.',
                      paths={p: r for p, r in deltas['203-211'].items() if args.profile in r['profiles']},
                      host=report['host'], capture=report['capture']['211'], schemaOriginals=report['schemaOriginals'])
    elif args.delta:
        result.update(interval=args.delta, paths=deltas[args.delta])
    elif args.path:
        path = args.path
        require(path in current.entries, 'unknown exact #211 path')
        row = deltas['203-211'].get(path, dict(change='UNCHANGED', authorization='PENDING',
                                               after=identity(current.entries[path])))
        result.update(interval='203-211', paths={path: row})
        if path in report['inputs']:
            result['inputAt211'] = report['inputs'][path]
            result['limits'] = 'Capture and literal sibling imports do not establish execution or rights.'
        if path in report['host']['setup']['committed']:
            result['setup'] = report['host']['setup']
    else:
        result.update(capture=report['capture'], historical=report['historical'],
                      affectedEscalations=report['affectedEscalations'],
                      overlap=report['overlap'], roles=Counter(r['role'] for r in deltas['203-211'].values()),
                      changes={k: Counter(r['change'] for r in rows.values()) for k, rows in deltas.items()})
    return result, 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--profile', choices=ALL, help='relevant changes, shared host and profile needs')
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
