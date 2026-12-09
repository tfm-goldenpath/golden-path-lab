#!/usr/bin/env python3
"""Bounded audit custody for a completed, explicitly selected local candidate.

This never runs a delivery, publishes, infers release acceptance or promises replay.
The caller supplies expected identities; hashes supplied by the archive are not trust.
"""
import argparse
import base64
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

from package_evidence import write_package, is_public_key_pem
from verify_package import open_verified_package, sha

_lifecycle_spec = importlib.util.spec_from_file_location('candidate_lifecycle', Path(__file__).with_name('evidence-lifecycle.py'))
_lifecycle = importlib.util.module_from_spec(_lifecycle_spec)
_lifecycle_spec.loader.exec_module(_lifecycle)

MAX_BYTES = 256 * 1024**2
MAX_FILES = 2000
MAX_AGE = 7 * 86400
RESERVE = 3 * 1024**3
SCHEMA = 'candidate-evidence/v1'
STAGES = ['source', 'environment', 'unitTests', 'workflowPolicy', 'versions', 'environmentCreate',
          'buildSource', 'build', 'storageAfterBuild', 'namespaces', 'manifest', 'manifestPolicy',
          'vulnerabilityPolicy', 'sourceRecheck', 'evidence', 'authorization', 'admission',
          'deploy', 'rollout', 'deployedDigest', 'http']
EVIDENCE = {'unitTests': 'unit-tests.log', 'workflowPolicy': 'workflow-policy.json',
            'manifestPolicy': 'manifest-policy.json', 'vulnerabilityPolicy': 'vulnerability-policy.json',
            'signature': 'verified-signature.json', 'sbom': 'verified-sbom.json',
            'provenance': 'verified-provenance.json'}
BUNDLES = [('image', 'signature', 'https://sigstore.dev/cosign/sign/v1'),
           ('sbom', 'sbom', 'https://cyclonedx.org/bom'),
           ('provenance', 'provenance', 'https://slsa.dev/provenance/v1'),
           ('results', 'results', 'https://tfm-goldenpath.dev/attestations/verification-results/v1')]
PUBLIC_FILES = {
    'result.json', 'delivery-steps.json', 'delivery-config.json', 'source-inputs.json',
    'consumer-binding.json', 'consumer-config.json', 'consumer-inputs.json', 'engine-inputs.json',
    'finalization.json', 'lifecycle-summary.json', '.resources-retired', 'run.log', 'versions.txt', 'tools-lock.json',
    'tool-versions.txt', 'unit-tests.log', 'java-tests.json', 'workflow-policy.json',
    'java-build-artifacts.json', 'java-test-exit.txt', 'java-test-errors.json', 'java-test-container.json', 'process-state.json',
    'manifest-policy.json', 'vulnerability-policy.json', 'vulnerability-policy-exit.txt',
    'vulnerability-policy-stderr.log', 'build-inputs.json', 'build-metadata.json', 'builder-bootstrap.log',
    'tfm-golden.json', 'sbom.cdx.json', 'vulnerabilities.json', 'analysis.json',
    'analysis-association.json', 'analysis-authorization.json', 'database-identity.json',
    'database-source-identity.json', 'trivy-db.json', 'trivy-java-db.json', 'trivy-version.txt',
    'sbom-schema-generation.json', 'sbom-schema-presigning.json', 'image.bundle.json',
    'sbom.bundle.json', 'provenance.bundle.json', 'results.bundle.json', 'provenance.json',
    'results-predicate.json', 'verified-signature.json', 'verified-sbom.json',
    'verified-provenance.json', 'verified-results.json', 'verified-image-bundle.txt',
    'verified-sbom-bundle.txt', 'verified-provenance-bundle.txt', 'verified-results-bundle.txt',
    'development-public-key.pem', 'local-trusted-root.json', 'local-signing-config.json', 'evidence-profile.json',
    'bundle-inventory-authorized.json', 'registry-inventory-authorized.json',
    'admission-controller-ready.json', 'admission-failure-endpoints.json', 'admission-failure-pods.json',
    'admission-failure.json', 'admission-policies.json', 'admission-policy-applied.json',
    'admission-policy-loaded-check.json', 'admission-policy-loaded.json', 'admission-readiness-probe.log',
    'admission.log', 'cluster-events.txt', 'cluster-pods.txt', 'registry.log',
    'consumer-response.json', 'deployed-image.json', 'deployment.json', 'pods.json',
    'tfm-golden-health.json', 'tfm-golden-quote.json', 'tfm-golden-version.json', 'tfm-golden-port.log',
    'kind-compatibility.json', 'kyverno-values.json', 'codespaces-network.json',
}
PUBLIC_PATTERNS = [
    r'java-test-reports/TEST-[A-Za-z0-9_.$-]+\.xml',
    r'lifecycle-recovery-[a-f0-9]{32}\.json',
    r'CI-(?:delivery|authorization|authorized|admission)(?:-[0-9]{1,3})?\.(?:result|inventory|bundle|statement|schema|verify|provenance-contract|subject-mismatch)\.(?:json|log)',
    r'(?:image|sbom|provenance|results)\.bundle\.json\.schema\.json',
    r'(?:image|sbom|provenance|results)\.bundle\.json\.signing(?:-attempt-[1-3]\.log|\.json)',
    r'storage-(?:before-infrastructure|after-build|before-analysis|after-cleanup|before-package|after-package)\.log',
    r'(?:database-download|java-database-download|sbom-generation|vulnerability-scan)-(?:request|exit)\.txt',
    r'(?:database-download|java-database-download|sbom-generation|vulnerability-scan)\.log',
    r'admission-controller-(?:[1-9]|[12][0-9]|30)-(?:deployment|replicasets|pods|endpoints|check)\.json',
    r'admission-(?:failure|startup)-kyverno-admission-controller-[a-z0-9-]+\.log',
    r'cleanup-(?:tfm-zot-delivery-|tfm-delivery-|buildx_buildkit_tfm-build-delivery-)[a-f0-9-]+(?:0|control-plane)?\.log',
    r'cleanup-volume-(?:[a-f0-9]{64}|buildx_buildkit_tfm-build-delivery-[a-f0-9]+0_state)\.log',
]


def public_name(name):
    return name in PUBLIC_FILES or any(re.fullmatch(pattern, name) for pattern in PUBLIC_PATTERNS)



def fail(message):
    raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(path, directory=False):
    path = Path(path)
    if not path.is_absolute():
        fail('Absolute path required')
    if path.resolve() != path or path.is_symlink():
        fail('Noncanonical or symlinked path')
    mode = path.lstat().st_mode
    if not (stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode)):
        fail('Expected directory' if directory else 'Expected regular file')
    return path


def read(path, maximum=MAX_BYTES):
    path = canonical(path)
    before = path.lstat()
    if before.st_nlink != 1 or before.st_size > maximum:
        fail('Linked or oversized original')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            fail('Original changed while opening')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(maximum + 1)
        after = os.fstat(fd)
        if len(data) > maximum or (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (before.st_size, before.st_mtime_ns, before.st_ctime_ns):
            fail('Original changed or exceeded limit')
        return data
    finally:
        os.close(fd)


def obj(data):
    def pairs(items):
        value = {}
        for key, entry in items:
            if key in value:
                fail('Duplicate JSON field')
            value[key] = entry
        return value
    return json.loads(data, object_pairs_hook=pairs)


def stamp(value):
    parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        fail('Timezone required')
    return parsed.timestamp()


def write(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def identity(source_sha, engine_sha, configuration_sha256):
    if not re.fullmatch('[a-f0-9]{40}', source_sha) or not re.fullmatch('[a-f0-9]{40}', engine_sha) or not re.fullmatch('[a-f0-9]{64}', configuration_sha256):
        fail('Expected full independent source/engine/configuration identities')
    return {'sourceCommit': source_sha, 'engineCommit': engine_sha, 'configurationSha256': configuration_sha256}


def validate_snapshot(value):
    files = value.get('files')
    if not isinstance(files, list) or not files or len(files) > 20000:
        fail('Missing or oversized source input inventory')
    seen = set()
    for entry in files:
        if not isinstance(entry, dict) or set(entry) != {'path', 'mode', 'sha256'}:
            fail('Invalid source input inventory')
        name = entry['path']
        if (not isinstance(name, str) or PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts
                or name in seen or PurePosixPath(name).as_posix() != name
                or not re.fullmatch('[0-7]{3}', entry['mode']) or not re.fullmatch('[a-f0-9]{64}', entry['sha256'])):
            fail('Unsafe or duplicate source input')
        seen.add(name)
    if digest(json.dumps(files, ensure_ascii=False, separators=(',', ':')).encode()) != value.get('sha256'):
        fail('Source input inventory hash mismatch')


def validate_material(files, expected):
    def required(name):
        if name not in files:
            fail('Missing original: ' + name)
        return obj(files[name])
    result = required('result.json')
    if result.get('schema') != 'legitimate-delivery-result/v1' or result.get('profile') not in ('delivery-v1', 'consumer-v1') or result.get('status') not in ('PASS', 'ERROR', 'POLICY_REJECTED'):
        fail('Unsupported delivery result')
    source = result.get('source', {})
    if source.get('commit') != expected['sourceCommit'] or not re.fullmatch('[a-f0-9]{64}', source.get('snapshot', '')):
        fail('Candidate source mismatch')
    config = required('delivery-config.json')
    if digest(files['delivery-config.json']) != expected['configurationSha256'] or result.get('configurationSha256') != expected['configurationSha256']:
        fail('Candidate configuration mismatch')
    inputs = required('source-inputs.json')
    validate_snapshot(inputs)
    if inputs.get('sha256') != source['snapshot']:
        fail('Mixed source snapshot')
    if result['profile'] == 'consumer-v1':
        binding = required('consumer-binding.json')
        capture = required('consumer-inputs.json')
        if capture.get('binding') != binding or capture.get('commit') != expected['sourceCommit'] or capture.get('source') != inputs:
            fail('Mixed consumer source capture')
        if binding != config.get('binding') or binding.get('engineCommit') != expected['engineCommit'] or binding.get('consumerSnapshot') != source['snapshot']:
            fail('Mixed consumer/engine binding')
        engine_inputs = required('engine-inputs.json')
        validate_snapshot(engine_inputs)
        if capture.get('engine') != engine_inputs or engine_inputs.get('sha256') != binding.get('engineSnapshot'):
            fail('Mixed engine snapshot')
        if digest(files.get('consumer-config.json', b'')) != binding.get('configurationSha256'):
            fail('Missing or changed consumer configuration')
    elif expected['engineCommit'] != expected['sourceCommit'] or config.get('source') != source:
        fail('Mixed fixed-profile engine/source')
    lifecycle_outcome(files)
    final = required('finalization.json')
    if final.get('schema') != 'legitimate-delivery-finalization/v1' or final.get('status') not in ('PASS', 'ERROR') or any(type(final.get(k)) is not int for k in ('exitStatus', 'cleanupStatus', 'retentionStatus')):
        fail('Missing completed finalization')
    if files.get('.resources-retired') != b'':
        fail('Missing safe resource-retirement original')
    if final['cleanupStatus'] != 0 or final['retentionStatus'] != 0:
        fail('Collection or resource retirement is incomplete')
    steps = required('delivery-steps.json')
    if list(steps) != STAGES or result.get('stages') != steps:
        fail('Incomplete or mixed stage inventory')
    if any(v.get('status') not in ('PASS', 'ERROR', 'POLICY_REJECTED', 'NOT_REACHED') for v in steps.values()):
        fail('Unfinished stage')
    if result['status'] == 'PASS' and (any(v['status'] != 'PASS' for v in steps.values()) or result.get('exitStatus') != 0):
        fail('False successful candidate')
    if final['status'] == 'PASS':
        if any(final[k] != 0 for k in ('exitStatus', 'cleanupStatus', 'retentionStatus')):
            fail('False successful finalization')
        if result['status'] != 'PASS' and not recovered_cleanup_only(files, result, steps, final):
            fail('False successful finalization')
    rejected = [name for name, step in steps.items() if step['status'] == 'POLICY_REJECTED']
    if rejected or result['status'] == 'POLICY_REJECTED':
        if len(rejected) != 1 or result['status'] != 'POLICY_REJECTED' or result.get('exitStatus') != 1:
            fail('Mixed rejection outcome')
        validate_rejection_original(files, rejected[0], steps[rejected[0]], result)
    originals = dict(EVIDENCE)
    if result['profile'] == 'consumer-v1' and config['binding'].get('profile') == 'java-http-consumer/v1':
        originals['unitTests'] = 'java-tests.json'
        if steps['unitTests']['status'] == 'PASS':
            validate_java_originals(files)
    for name, step in steps.items():
        if step['status'] != 'NOT_REACHED':
            if step.get('sourceCommit') != expected['sourceCommit'] or step.get('sourceSnapshot') != source['snapshot']:
                fail('Mixed stage source: ' + name)
            if step.get('image') is not None and step['image'] != result.get('image'):
                fail('Mixed stage image: ' + name)
        for check, checksum in step.get('evidence', {}).items():
            if check not in originals or originals[check] not in files or digest(files[originals[check]]) != checksum:
                fail('Missing or changed original for stage: ' + check)
        if step['status'] == 'PASS':
            checks = ['signature', 'sbom', 'provenance'] if name == 'evidence' else [name] if name in originals else []
            if any(check not in step.get('evidence', {}) for check in checks):
                fail('Missing stage evidence binding: ' + name)
    if steps['versions']['status'] == 'PASS':
        for name in ('versions.txt', 'tools-lock.json', 'tool-versions.txt'):
            if name not in files: fail('Missing original: ' + name)
    for stage, names in {'build': ['build-inputs.json', 'build-metadata.json'],
                         'manifest': ['tfm-golden.json'],
                         'vulnerabilityPolicy': ['sbom.cdx.json', 'vulnerabilities.json', 'analysis.json', 'database-identity.json'],
                         'evidence': ['image.bundle.json', 'sbom.bundle.json', 'provenance.bundle.json'],
                         'authorization': ['results.bundle.json', 'results-predicate.json', 'verified-results.json'],
                         'deployedDigest': ['deployment.json', 'pods.json', 'deployed-image.json'],
                         'http': ['tfm-golden-health.json', 'tfm-golden-version.json',
                                  'consumer-response.json' if result['profile'] == 'consumer-v1' else 'tfm-golden-quote.json']}.items():
        if steps[stage]['status'] == 'PASS':
            for name in names:
                if name not in files: fail('Missing original: ' + name)
    if 'run.log' not in files:
        fail('Missing original run log')
    return result


def recovered_cleanup_only(files, result, steps, final):
    """A later cleanup can succeed without rewriting the original delivery failure."""
    initial = obj(files['lifecycle-summary.json'])
    recoveries = [obj(data) for name, data in files.items() if re.fullmatch(r'lifecycle-recovery-[a-f0-9]{32}\.json', name)]
    if not recoveries:
        return False
    latest = max(recoveries, key=lambda value: stamp(value['finishedAt']))
    return (result['status'] == 'ERROR' and all(step['status'] == 'PASS' for step in steps.values())
            and type(result.get('cleanupStatus')) is int and result['cleanupStatus'] > 0
            and result.get('exitStatus') == result['cleanupStatus']
            and initial.get('functionalExitStatus') == 0 and initial.get('cleanupStatus') == result['cleanupStatus']
            and initial.get('exitStatus') == result['exitStatus']
            and type(final.get('functionalExitStatus')) is int and final['functionalExitStatus'] == 0
            and all(latest.get(key) == 0 for key in ('exitStatus', 'functionalExitStatus', 'cleanupStatus', 'retentionStatus'))
            and stamp(initial['finishedAt']) <= stamp(final['finishedAt']) <= stamp(latest['finishedAt']))


def validate_rejection_original(files, stage, step, result):
    """Bind existing structured decisions to their stage; do not rerun policy."""
    def required(name):
        if name not in files:
            fail('Missing rejection original: ' + name)
        return obj(files[name])
    def conftest(name, namespace):
        rows = required(name)
        if (not isinstance(rows, list) or not rows or any(
                not isinstance(row, dict) or row.get('namespace') != namespace
                or type(row.get('successes')) is not int or row['successes'] < (0 if namespace == 'trivy' else 1)
                or any(row.get(key, []) != [] for key in ('exceptions', 'errors', 'warnings'))
                or not isinstance(row.get('failures', []), list) for row in rows)
                or not any(isinstance(item, dict) and isinstance(item.get('msg'), str) and item['msg']
                           for row in rows for item in row.get('failures', []))):
            fail('Invalid structured rejection original: ' + name)
        return rows
    if step.get('exitStatus') != 1:
        fail('Mixed rejection stage exit')
    if stage in ('workflowPolicy', 'manifestPolicy'):
        conftest(EVIDENCE[stage], 'workflow' if stage == 'workflowPolicy' else 'manifests')
    elif stage == 'vulnerabilityPolicy':
        analysis = required('analysis.json')
        if (not isinstance(analysis, dict) or analysis.get('status') != 'BLOCKED' or analysis.get('exitCode') != 1
                or analysis.get('image') != result.get('image') or analysis.get('image') != step.get('image')
                or not isinstance(analysis.get('diagnostics'), list) or not analysis['diagnostics']
                or any(not isinstance(value, str) or not value for value in analysis['diagnostics'])):
            fail('Mixed vulnerability rejection original')
        for field, name in (('sbomSha256', 'sbom.cdx.json'), ('reportSha256', 'vulnerabilities.json'), ('policySha256', 'vulnerability-policy.json')):
            if name not in files or digest(files[name]) != analysis.get(field):
                fail('Missing or changed vulnerability rejection original: ' + name)
        if analysis.get('database') != required('database-identity.json'):
            fail('Mixed vulnerability rejection database')
        rows = conftest('vulnerability-policy.json', 'trivy')
        report = required('vulnerabilities.json')
        if len(rows) != 1 or not isinstance(report, dict) or not isinstance(report.get('ArtifactName'), str):
            fail('Invalid vulnerability evaluator originals')
        row = rows[0]
        sbom_path = Path(report['ArtifactName'])
        messages = [item.get('msg') for item in row['failures'] if isinstance(item, dict)]
        if (sbom_path.name != 'sbom.cdx.json' or row.get('filename') != str(sbom_path.with_name('vulnerabilities.json'))
                or row['successes'] != max(0, 4 - len(row['failures'])) or len(messages) != len(row['failures'])
                or any(not isinstance(message, str) for message in messages)
                or sorted(messages) != analysis['diagnostics']):
            fail('Vulnerability decision differs from the original evaluator output')
        if files.get('vulnerability-policy-exit.txt', b'').strip() != b'1' or files.get('vulnerability-policy-stderr.log', b'missing').strip():
            fail('Missing or inconsistent vulnerability rejection evaluator originals')
    elif stage in ('admission', 'deploy'):
        decision = required('admission-failure.json')
        log = 'admission-readiness-probe.log' if stage == 'admission' else 'admission.log'
        if (not isinstance(decision, dict) or decision.get('status') != 'POLICY_REJECTED'
                or decision.get('exitStatus') != step['exitStatus']
                or any(not isinstance(decision.get(key), str) or not decision[key] for key in ('policy', 'rule', 'diagnostic'))
                or not files.get(log, b'').strip() or not admission_original_matches(files[log], decision)):
            fail('Missing or invalid admission rejection original: ' + log)
    else:
        fail('Unsupported rejection stage: ' + stage)


def admission_original_matches(raw, decision):
    """Check the producer's singleton diagnostic fields, without deciding policy."""
    lines = raw.decode('utf-8').splitlines()
    blocks = [i for i, line in enumerate(lines) if re.fullmatch(
        r'resource (?:Deployment|Pod)/tfm-golden/quotes-node was blocked due to the following policies\s*', line)]
    if len(blocks) != 1:
        return False
    lines = lines[blocks[0] + 1:]
    policies = [match.group(1) for line in lines if (match := re.fullmatch(r'([A-Za-z0-9_.-]+):\s*', line))]
    rules = [(i, match.group(1), match.group(2)) for i, line in enumerate(lines)
             if (match := re.match(r'^  ([A-Za-z0-9_.-]+):(.*)$', line))]
    if policies != [decision['policy']] or len(rules) != 1 or rules[0][1] not in (decision['rule'], 'autogen-' + decision['rule']):
        return False
    index, _, first = rules[0]
    reason = ' '.join((' '.join([first, *lines[index + 1:]])).split())
    if len(reason) >= 2 and reason[0] in ('\"', "'") and reason[-1] == reason[0]:
        reason = reason[1:-1]
    return reason == decision['diagnostic']


def validate_java_originals(files):
    """Check retained Java input hashes, without inventing a test replay or timestamps."""
    value = obj(files.get('java-tests.json', b'null'))
    if not isinstance(value, dict) or value.get('schema') != 'java-test-results/v1' or value.get('exitStatus') != 0:
        fail('Missing original Java test receipt')
    reports = value.get('reports')
    if not isinstance(reports, dict) or not reports or files.get('java-test-exit.txt', b'').strip() != b'0':
        fail('Missing original Java reports or exit status')
    expected = {'unit-tests.log': value.get('logSha256'), 'java-build-artifacts.json': value.get('artifactsSha256')}
    for name, checksum in reports.items():
        if not isinstance(name, str) or not re.fullmatch(r'TEST-[A-Za-z0-9_.$-]+\.xml', name):
            fail('Unsafe Java report identity')
        expected['java-test-reports/'+name] = checksum
    for name, checksum in expected.items():
        if name not in files or digest(files[name]) != checksum:
            fail('Missing or changed Java original: ' + name)


def lifecycle_outcome(files, run_id=None):
    if 'lifecycle-summary.json' not in files:
        fail('Missing original supervisor outcome')
    names = ['lifecycle-summary.json'] + sorted(n for n in files if re.fullmatch(r'lifecycle-recovery-[a-f0-9]{32}\.json', n))
    initial = obj(files[names[0]])
    run_id = run_id or initial.get('runId')
    outcome = 'PASS'
    retirement = []
    for name in names:
        value = obj(files[name])
        if (value.get('schema') != 'evidence-lifecycle-summary/v1' or value.get('mode') != 'candidate'
                or value.get('runId') != run_id or value.get('retained') is not True
                or type(value.get('exitStatus')) is not int or type(value.get('retentionStatus')) is not int
                or any(value.get(k) is not None and type(value[k]) is not int for k in ('functionalExitStatus', 'cleanupStatus'))):
            fail('Invalid or mixed supervisor outcome')
        if name != 'lifecycle-summary.json' and (value.get('operation') != 'recovery' or value.get('originalSummary') != 'lifecycle-summary.json'):
            fail('Invalid recovery outcome association')
        if name == 'lifecycle-summary.json' and value.get('operation') == 'recovery':
            fail('Recovery cannot reconstruct the original supervisor outcome')
        finished = stamp(value['finishedAt'])
        if finished > time.time() + 60 or finished < stamp(initial['finishedAt']):
            fail('Invalid supervisor completion time')
        retirement.append((finished, value.get('cleanupStatus') == 0 and value['retentionStatus'] == 0))
        if value['exitStatus'] != 0 or value['retentionStatus'] != 0 or value.get('cleanupStatus') != 0 or value.get('functionalExitStatus') != 0:
            outcome = 'ERROR'
    latest = max(finished for finished, _ in retirement)
    if not all(complete for finished, complete in retirement if finished == latest):
        fail('Incomplete supervisor retirement or collection; recover the candidate first')
    return outcome


def originals(run):
    files = {}
    total = 0
    for count, path in enumerate(run.rglob('*')):
        if count >= MAX_FILES * 2 or len(path.relative_to(run).parts) > 4:
            fail('Candidate tree count/depth limit exceeded')
        rel = path.relative_to(run).as_posix()
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode) or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
            fail('Unsafe original entry: ' + rel)
        if stat.S_ISDIR(st.st_mode):
            continue
        # Unknown files are excluded by default, even with json/log/txt extensions.
        if not public_name(rel):
            continue
        data = read(path)
        if b'PRIVATE KEY-----' in data:
            fail('Private key in candidate material')
        if path.name == 'development-public-key.pem' and not is_public_key_pem(data):
            fail('Invalid public key material')
        total += len(data)
        if total > MAX_BYTES or len(files) >= MAX_FILES:
            fail('Candidate material limit exceeded')
        files[rel] = data
    return files


def receipt(run):
    if not re.fullmatch('delivery-[A-Za-z0-9-]{1,80}', run.name):
        fail('Invalid candidate run identity')
    value = _lifecycle.inspect(run)
    if value != obj(read(run / 'evidence-lifecycle.json', 65536)):
        fail('Lifecycle changed during inspection')
    if value.get('schema') != 'evidence-lifecycle/v1' or value.get('mode') != 'candidate' or value.get('runId') != run.name or value.get('stateDirectory') != str(run):
        fail('Fresh explicit candidate receipt required; development and legacy runs are ineligible')
    started = stamp(value['startedAt'])
    if started > time.time() + 60 or time.time() - started > MAX_AGE:
        fail('Candidate is stale or future-dated; perform a fresh validation')
    owner = value.get('owner', {})
    pid = owner.get('pid')
    if type(pid) is not int or pid < 1 or not str(owner.get('startTicks', '')).isdigit() or not re.fullmatch('[a-f0-9-]{36}', owner.get('bootId', '')):
        fail('Missing lifecycle owner')
    proc = Path('/proc') / str(pid) / 'stat'
    if proc.exists() and Path('/proc/sys/kernel/random/boot_id').read_text().strip() == owner.get('bootId'):
        fields = proc.read_text().rsplit(')', 1)[1].split()
        if fields[0] != 'Z' and str(owner.get('startTicks')) == fields[19]:
            fail('Candidate owner is still active')
    if value.get('producerSupervision') != 'linux-subreaper/v1':
        fail('Missing candidate producer supervision')
    obj(read(Path(value['rootDirectory'])/'producer.json', 65536))
    _lifecycle.inactive_producers(value)
    _lifecycle.retirement_ready(value)
    marker = (run/'.resources-retired').lstat()
    return {'schema': value['schema'], 'mode': 'candidate', 'runId': run.name, 'startedAt': value['startedAt'],
            'retirementMarker': {'device': marker.st_dev, 'inode': marker.st_ino, 'mtimeNs': marker.st_mtime_ns}}


def check_capacity(parent, growth):
    fs = os.statvfs(parent)
    if fs.f_bavail * fs.f_frsize < RESERVE + growth or fs.f_favail < 10000 + MAX_FILES * 3:
        fail('Insufficient capacity; preserve 3 GiB and 10000 inodes plus output growth')


def fresh_output(path, growth=MAX_BYTES * 3):
    path = Path(path)
    if not path.is_absolute():
        fail('Absolute output path required')
    parent = canonical(path.parent, directory=True)
    check_capacity(parent, growth)
    path.mkdir(mode=0o700)
    return path


def authentication(files, public_key=None):
    if public_key is None:
        return {'status': 'NOT_EXECUTED', 'reason': 'No independent local trust anchor supplied; recorded verification is not revalidated.'}
    key = read(public_key, 65536)
    if files.get('development-public-key.pem') != key:
        fail('Independent trust anchor differs from retained key')
    result = obj(files['result.json'])
    if not result.get('image') or not re.search('@sha256:[a-f0-9]{64}$', result['image']):
        fail('Missing image identity for authentication')
    observed = []
    with tempfile.TemporaryDirectory(prefix='gp-candidate-auth-') as name:
        work = Path(name)
        (work/'anchor.pem').write_bytes(key)
        # Explicit empty local trust services, as in the repository's existing offline local verifier.
        trusted = files.get('local-trusted-root.json')
        if trusted is None: fail('Missing local trusted-root original')
        (work/'root.json').write_bytes(trusted)
        for prefix, verified, predicate in BUNDLES:
            bundle = prefix + '.bundle.json'
            if bundle not in files:
                continue
            (work/'bundle.json').write_bytes(files[bundle])
            command = ['cosign', 'verify-blob-attestation', '--key', str(work/'anchor.pem'), '--trusted-root', str(work/'root.json'),
                       '--insecure-ignore-tlog', '--bundle', str(work/'bundle.json'), '--digest', result['image'].split('@sha256:')[1],
                       '--digestAlg', 'sha256', '--type', predicate]
            with (work/'verify.log').open('wb') as log:
                p = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=60)
            if p.returncode != 0 or (work/'verify.log').stat().st_size > 1024**2:
                fail('Local bundle authentication failed: ' + prefix)
            statement = obj(base64.b64decode(obj(files[bundle])['dsseEnvelope']['payload'], validate=True))
            if statement != obj(files.get('verified-' + verified + '.json', b'null')):
                fail('Authenticated bundle differs from recorded statement: ' + prefix)
            observed.append(predicate)
    if not observed:
        fail('No original signed objects to authenticate')
    return {'status': 'VERIFIED_LOCAL_BUNDLES', 'publicKeySha256': digest(key), 'predicates': observed,
            'scope': 'Only retained objects against the independently supplied local key; no registry freshness, hosted identity, admission replay or release acceptance.'}


def restore_bytes(archive, target, expected_hash):
    archive = canonical(archive)
    parent = canonical(Path(target).parent, directory=True)
    check_capacity(parent, MAX_BYTES * 2 + 8 * 1024**2 + tarfile.RECORDSIZE)
    with open_verified_package(archive, expected_hash=expected_hash, max_bytes=MAX_BYTES,
                               max_members=MAX_FILES + 3, max_depth=5, scratch_dir=parent) as (package, checked):
        target = fresh_output(target, MAX_BYTES)
        for member in package:
            relative = PurePosixPath(member.name)
            # verify_package rejects aliases, links, duplicate and traversal paths before any writes.
            destination = target.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as source, destination.open('xb') as out:
                shutil.copyfileobj(source, out, length=65536)
    if sha(archive) != expected_hash:
        fail('Archive changed during restore')
    return checked


def inspect_restored(root, expected):
    directories = list(root.iterdir())
    if len(directories) != 1 or not directories[0].is_dir():
        fail('Ambiguous archive root')
    run = directories[0]
    manifest = obj(read(run/'candidate-manifest.json', 1024**2))
    if manifest.get('schema') != SCHEMA or manifest.get('identity') != expected or manifest.get('mode') != 'candidate':
        fail('Candidate manifest identity mismatch')
    files = {}
    declared = manifest.get('originals', {})
    if not isinstance(declared, dict) or not declared or len(declared) > MAX_FILES:
        fail('Missing original inventory')
    actual = {p.relative_to(run).as_posix() for p in run.rglob('*') if p.is_file()}
    if actual != set(declared) | {'candidate-manifest.json', 'execution-summary.json', 'SHA256SUMS.txt'}:
        fail('Unexpected restored originals')
    for name, checksum in declared.items():
        if not isinstance(name, str) or PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts:
            fail('Unsafe original manifest path')
        files[name] = read(run/name)
        if digest(files[name]) != checksum:
            fail('Restored original mismatch')
    result = validate_material(files, expected)
    if manifest.get('candidateOutcome') != result['status']:
        fail('Mixed restored candidate outcome')
    if manifest.get('run', {}).get('runId') != run.name or manifest.get('lifecycleOutcome') != lifecycle_outcome(files, run.name):
        fail('Mixed restored supervisor outcome')
    marker = manifest['run'].get('retirementMarker', {})
    if set(marker) != {'device', 'inode', 'mtimeNs'} or any(type(value) is not int or value < 0 for value in marker.values()):
        fail('Missing original resource-retirement marker identity')
    return manifest


def _create_locked(run, output, expected, public_key=None):
    run = canonical(run, directory=True)
    target = Path(output)
    if not target.is_absolute():
        fail('Absolute output path required')
    owned_root = Path(_lifecycle.inspect(run)['rootDirectory'])
    if target.is_relative_to(owned_root) or owned_root.is_relative_to(target):
        fail('Output must be separate from the entire candidate-owned tree')
    origin = receipt(run)
    lifecycle_bytes = read(run/'evidence-lifecycle.json', 65536)
    files = originals(run)
    result = validate_material(files, expected)
    lifecycle_status = lifecycle_outcome(files, run.name)
    finished = stamp(obj(files['finalization.json'])['finishedAt'])
    if finished > time.time() + 60:
        fail('Future-dated finalization')
    if finished < stamp(origin['startedAt']):
        fail('Finalization predates candidate selection')
    if public_key is not None and canonical(public_key).is_relative_to(owned_root):
        fail('Trust anchor must be supplied independently of the entire candidate-owned tree')
    auth = authentication(files, public_key)
    output = fresh_output(output)
    with tempfile.TemporaryDirectory(prefix='.candidate-', dir=output) as temporary:
        staging = Path(temporary)/run.name
        staging.mkdir()
        names = {}
        for name, data in files.items():
            dest = staging/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            names[dest] = name
        manifest = {'schema': SCHEMA, 'mode': 'candidate', 'identity': expected, 'run': origin,
                    'candidateOutcome': result['status'], 'lifecycleOutcome': lifecycle_status, 'originals': {n:digest(b) for n,b in files.items()},
                    'authenticity': auth, 'audit': 'Restored original records and verified integrity/identity; delivery claims retain their original scope.',
                    'reexecution': 'NOT_SUPPORTED: source snapshots, images and scanner databases are not archived.',
                    'releaseReadiness': 'NOT_EVALUATED', 'publication': 'NOT_EXECUTED'}
        write(staging/'candidate-manifest.json', manifest)
        names[staging/'candidate-manifest.json'] = 'candidate-manifest.json'
        summary = {'schema': SCHEMA, 'run': run.name, 'status': result['status'], 'lifecycleOutcome': lifecycle_status, 'identity': expected,
                   'authenticity': auth, 'publication': 'NOT_EXECUTED', 'releaseReadiness': 'NOT_EVALUATED'}
        write_package(staging, output, result['status'], 'delivery-v1', names, summary)
        archive = output/(run.name+'.tar.gz')
        package_hash = sha(archive)
        restored = Path(temporary)/'restored'
        verification = restore_bytes(archive, restored, package_hash)
        inspect_restored(restored, expected)
        if receipt(run) != origin or read(run/'evidence-lifecycle.json', 65536) != lifecycle_bytes or originals(run) != files:
            fail('Originals changed during finalization')
    report = {'schema': 'candidate-custody-verification/v1', 'status': 'VERIFIED', 'identity': expected,
              'archiveSha256': package_hash, 'restoration': 'VERIFIED', 'authenticity': auth,
              'candidateOutcome': result['status'], 'lifecycleOutcome': lifecycle_status, 'releaseReadiness': 'NOT_EVALUATED', 'publication': 'NOT_EXECUTED'}
    write(output/'verification.json', report)
    return report


def create(run, output, expected, public_key=None):
    run = canonical(run, directory=True)
    current = _lifecycle.inspect(run)
    descriptor = _lifecycle.lock(current['rootDirectory'])
    try:
        if _lifecycle.inspect(run) != current:
            fail('Lifecycle changed while acquiring ownership')
        return _create_locked(run, output, expected, public_key)
    finally:
        os.close(descriptor)


def restore_candidate(archive, output, expected_hash, expected):
    target = fresh_output(output, MAX_BYTES * 2)
    original = target.stat()
    try:
        with tempfile.TemporaryDirectory(prefix='.restore-', dir=target) as temporary:
            restored = Path(temporary)/'restored'
            restore_bytes(archive, restored, expected_hash)
            manifest = inspect_restored(restored, expected)
            for path in restored.iterdir():
                path.rename(target/path.name)
        return manifest
    except BaseException:
        current = target.lstat()
        if stat.S_ISDIR(current.st_mode) and (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino) and shutil.rmtree.avoids_symlink_attacks:
            parent = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                shutil.rmtree(target.name, dir_fd=parent)
            finally:
                os.close(parent)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['create', 'verify', 'restore'])
    parser.add_argument('--run')
    parser.add_argument('--archive')
    parser.add_argument('--archive-sha256')
    parser.add_argument('--output')
    parser.add_argument('--source-sha', required=True)
    parser.add_argument('--engine-sha', required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--public-key')
    args = parser.parse_args()
    expected = identity(args.source_sha, args.engine_sha, args.configuration_sha256)
    if args.command == 'create':
        if not args.run or not args.output or args.archive or args.archive_sha256:
            parser.error('create requires --run and fresh --output')
        result = create(args.run, args.output, expected, args.public_key)
    else:
        if not args.archive or not re.fullmatch('[a-f0-9]{64}', args.archive_sha256 or '') or args.run or args.public_key:
            parser.error('verify/restore requires archive and independent --archive-sha256')
        if args.command == 'restore':
            if not args.output: parser.error('restore requires fresh --output')
            result = restore_candidate(args.archive, args.output, args.archive_sha256, expected)
        else:
            if args.output: parser.error('verify has no output directory')
            with tempfile.TemporaryDirectory(prefix='gp-candidate-verify-') as temporary:
                destination = Path(temporary)/'restored'
                restore_bytes(args.archive, destination, args.archive_sha256)
                result = inspect_restored(destination, expected)
        result = {'status': 'VERIFIED', 'identity': expected, 'restoration': 'VERIFIED',
                  'candidateOutcome': result['candidateOutcome'], 'lifecycleOutcome': result['lifecycleOutcome'],
                  'recordedAuthenticity': result['authenticity'], 'authenticity': 'NOT_EXECUTED',
                  'releaseReadiness': 'NOT_EVALUATED', 'publication': 'NOT_EXECUTED'}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, tarfile.TarError) as error:
        raise SystemExit('ERROR: '+str(error))
