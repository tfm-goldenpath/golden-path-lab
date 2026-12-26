"""Compare two privately staged Trivy arms. Never execute a scanner here."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[3]
LIMIT = 16 * 1024**2


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), 'Duplicate JSON key')
        return result

    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= LIMIT,
                'Invalid Trivy assessment input')
        data = stream.read(info.st_size + 1)
        require(len(data) == info.st_size, 'Trivy assessment input changed')
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique), hashlib.sha256(data).hexdigest()


def run(args, directory, output=None, errors=None):
    def limit():
        ceiling = resource.getrlimit(resource.RLIMIT_FSIZE)[0]
        size = LIMIT if ceiling == resource.RLIM_INFINITY else min(ceiling, LIMIT)
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))

    env = dict(HOME=str(directory), TMPDIR=str(directory), PATH=os.environ['PATH'], GOMAXPROCS='2')
    status = subprocess.run(args, cwd=directory, env=env,
                            stdin=subprocess.DEVNULL, stdout=output or subprocess.DEVNULL,
                            stderr=errors or subprocess.DEVNULL, timeout=30, preexec_fn=limit).returncode
    # Only Conftest may return 1, subject to attribution by the production receipt.
    require(status == 0 or (args[0] == 'conftest' and status == 1), 'Trivy assessment validator failed')
    return status


def validate_inventory(sbom_path, image, version):
    """Check the untouched inventory before it is read by the separate scanner."""
    path = Path(sbom_path).absolute()
    sbom, digest = read(path)
    require(sbom.get('specVersion') == '1.7', 'Expected CycloneDX 1.7')
    require(re.fullmatch(r'[a-z0-9][a-z0-9._:/-]*@sha256:[0-9a-f]{64}', image) and
            ':' not in image.split('@')[0].split('/')[-1], 'Expected untagged immutable image')
    component = sbom['metadata']['component']
    tools = sbom['metadata']['tools']['components']
    require([t['version'] for t in tools if t['name'] == 'trivy'] == [version],
            'Wrong inventory generator')
    require(component['type'] == 'container' and component['name'] == image and
            [p['value'] for p in component['properties'] if p['name'] == 'aquasecurity:trivy:RepoDigest'] == [image],
            'Wrong inventory subject')
    run(['node', ROOT / 'src/contracts.mjs', 'sbom', path], path.parent)
    return sbom, digest


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))


def locked_packages(target):
    """Trivy reports installed dependencies, excluding the npm project at the empty key."""
    lock, _ = read(ROOT/'implementation/tests/fixtures/vulnerabilities'/target)
    entries = lock['packages']
    require(lock['lockfileVersion'] == 3 and entries['']['name'] == lock['name']
            and entries['']['version'] == lock['version'], 'Invalid npm project root')
    packages = Counter()
    for location, item in entries.items():
        if location == '':
            continue
        _, separator, name = location.rpartition('node_modules/')
        require(separator and name and not item.get('link'), 'Unsupported package location')
        packages[item.get('name', name), item['version']] += 1
    return packages


def fixture_findings(path, version):
    """Supplementary npm observations only. No image, authorization or scenario claim."""
    data, _ = read(path)
    require(data.get('ArtifactName') == str(ROOT/'implementation/tests/fixtures/vulnerabilities')
            and data['Trivy'] == {'Version': version} and data['SchemaVersion'] == 2
            and data['ArtifactType'] == 'filesystem', 'Wrong fixture scanner or input type')
    cases = read(ROOT/'implementation/docs/EN/cases/F03-F04-L02/oracles.json')[0]['cases']
    targets = {name.lower()+'/package-lock.json': name for name in ('F03-vulnerable', 'F03-repaired', 'F04', 'L02')}
    require(Counter((r['Target'], r['Class'], r['Type']) for r in data['Results'])
            == Counter((target, 'lang-pkgs', 'npm') for target in targets), 'Unexpected npm scan targets')
    outcomes = {}
    for row in data['Results']:
        name = targets[row['Target']]
        expected = cases[name]
        packages = Counter((p['Name'], p['Version']) for p in row['Packages'])
        require(packages == locked_packages(row['Target'])
                and packages[expected['package'], expected['version']] == 1, 'Wrong npm package inventory')
        findings = row.get('Vulnerabilities', [])
        require(isinstance(findings, list) and all(
            v['Severity'] in ('UNKNOWN', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL')
            and all(isinstance(v[k], str) and v[k] for k in ('VulnerabilityID', 'PkgName', 'InstalledVersion'))
            and isinstance(v.get('FixedVersion', ''), str) for v in findings), 'Invalid npm finding')
        target = [f for f in findings if f['VulnerabilityID'] == expected['target']
                  and f['PkgName'] == expected['package']]
        require(bool(target) == (name != 'F03-repaired') and all(
            v['InstalledVersion'] == expected['version'] and v['Severity'] == expected['severity'] for v in target),
            'Unexpected fixture target or severity')
        if name == 'F03-vulnerable':
            require(all(expected['fixedVersion'] in v['FixedVersion'].split(', ') for v in target),
                    'F03 correction missing')
        if name == 'F04':
            require(not any(v.get('FixedVersion') for v in target), 'Review F04 correction availability')
        if name in ('F03-repaired', 'L02'):
            require(not any(v['Severity'] in ('HIGH', 'CRITICAL') for v in findings), 'Unexpected blocking finding')
        outcomes[name] = {'packages': packages, 'findings': Counter(map(canonical, findings))}
    return outcomes


def profile(sbom, report, version, database, policy):
    """Preserve duplicate components, graph edges, targets and individual findings."""
    root = sbom['metadata']['component']
    image = root['name']
    meta = report['Metadata']
    ids = [p['value'] for p in root['properties'] if p['name'] == 'aquasecurity:trivy:ImageID']
    require(meta['Reference'] == image and meta['RepoDigests'] == [image] and ids == [meta['ImageID']]
            and re.fullmatch(r'sha256:[a-f0-9]{64}', ids[0]), 'Ambiguous scan image')
    require(report.get('Trivy') == {'Version': version}, 'Wrong scanner version or remote server')
    os_info = meta['OS']
    require(os_info.get('Family') == 'alpine' and os_info.get('Name'), 'Expected Alpine inventory')
    require(type(os_info.get('EOSL', False)) is bool, 'Invalid EOL status')
    components = sbom['components']
    require([(c['name'], c['version']) for c in components if c['type'] == 'operating-system']
            == [(os_info['Family'], os_info['Name'])], 'OS identity mismatch')
    purls = [c.get('purl', '') for c in components]
    require(any(p.startswith('pkg:apk/') for p in purls) and any(p.startswith('pkg:npm/') for p in purls),
            'Missing Alpine or npm inventory')
    # bom-ref can be a new UUID. Resolve edges against the actual components.
    identities = {}
    for c in [root, *components]:
        ref = c['bom-ref']
        require(ref and ref not in identities, 'Ambiguous component reference')
        identities[ref] = canonical({k: v for k, v in c.items() if k != 'bom-ref'})
    multiplicity = Counter(identities.values())

    def endpoint(ref):
        require(ref in identities and multiplicity[identities[ref]] == 1, 'Ambiguous graph endpoint')
        return identities[ref]

    graph = Counter()
    for row in sbom.get('dependencies', []):
        relations = [tuple(sorted(endpoint(r) for r in row.get(field, [])))
                     for field in ('dependsOn', 'provides')]
        # Isolated identical components can still be counted. An incident
        # edge needs an unambiguous source and destination on both arms.
        source = endpoint(row['ref']) if any(relations) else identities[row['ref']]
        graph[source, *relations] += 1
    targets, findings = Counter(), Counter()
    for result in report['Results']:
        key = result['Class'], result['Type'], result['Target']
        targets[key] += 1
        for finding in result.get('Vulnerabilities') or []:
            require(isinstance(finding.get('InstalledVersion'), str) and finding['InstalledVersion'],
                    'Missing affected version')
            findings[key, canonical(finding)] += 1
    require(any(c == 'os-pkgs' and t == os_info['Family'] for c, t, _ in targets)
            and any(c == 'lang-pkgs' and t in ('npm', 'node-pkg') for c, t, _ in targets),
            'Missing OS or npm scan coverage')
    return {'version': version, 'image': image, 'database': canonical(database),
            'components': multiplicity, 'dependencies': graph,
            'os': os_info, 'targets': targets, 'findings': findings, 'policy': policy}


def validate(directory, image, version, database, case=None):
    """Called only after both scanner commands exited zero in an exclusive scratch directory."""
    path = Path(directory).absolute()
    bom, bom_hash = validate_inventory(path / 'sbom.cdx.json', image, version)
    report_path = path / 'vulnerabilities.json'
    report, report_hash = read(report_path)
    with (path / 'database-identity.json').open('x') as out:
        json.dump(database, out)
    with (path / 'vulnerability-policy.json').open('xb') as out, \
            (path / 'vulnerability-policy-stderr.log').open('xb') as err:
        code = run(['conftest', 'test', '--policy', ROOT / 'implementation/policies/conftest',
                    '--namespace', 'trivy', '--output', 'json', report_path], path, out, err)
    with (path / 'analysis.json').open('xb') as out:
        run(['node', ROOT / 'src/vulnerability-evidence.mjs', 'receipt', path, image, str(code)], path, out)
    receipt, _ = read(path / 'analysis.json')
    require(receipt['sbomSha256'] == bom_hash and receipt['reportSha256'] == report_hash
            and receipt['database'] == database, 'Analysis inputs changed')
    if case is not None:
        run(['node', ROOT / 'implementation/tests/scenarios/vulnerability-evidence.mjs',
             'target', path, case], path)
    return profile(bom, report, version, database, receipt['status'])


def compare(control, candidate):
    require(control['version'] != candidate['version'], 'Same scanner in both arms')
    changed = [key for key in control if key != 'version' and control[key] != candidate[key]]
    require(not changed, 'Trivy comparison changed: ' + ', '.join(changed))
    targets = control['targets']
    severity = Counter()
    for (_, finding), count in control['findings'].items():
        severity[json.loads(finding)['Severity']] += count
    return {'components': control['components'].total() - 1,
            'osTargets': sum(n for (c, _, _), n in targets.items() if c == 'os-pkgs'),
            'libraryTargets': sum(n for (c, _, _), n in targets.items() if c == 'lang-pkgs'),
            'eosl': 'REPORTED' if control['os'].get('EOSL') else 'NOT_REPORTED',
            'findings': control['findings'].total(), 'severity': dict(severity), 'policy': control['policy'],
            'npmLockfiles': {name: case['findings'].total() for name, case in control['fixtures'].items()}}
