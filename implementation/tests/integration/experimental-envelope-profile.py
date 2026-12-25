#!/usr/bin/env python3
"""Own one independent consumer fixture and report the M1 supervisor's actual outcome."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import runpy
import signal
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ENGINE = HERE.parents[2]
ORIGIN = 'https://github.com/tfm-goldenpath/golden-path-lab'
contract = runpy.run_path(str(HERE / 'experimental-envelope-observations.py'))
java_reports = runpy.run_path(str(ENGINE / 'src/java-test-reports.py'))
Observations = contract['Observations']
PROFILES = ('fixed', 'node', 'java', 'pair', 'f13', 'retirement', 'kyverno')
JAVA_SNAPSHOTS = {'apt': 'runnerSnapshotRequest', 'glibc': 'runnerGlibcSnapshotRequest',
                  'shadow': 'runnerShadowSnapshotRequest'}


def git(root, *args):
    return subprocess.check_output(['git', '-c', 'core.hooksPath=/dev/null', '-C', str(root), *args],
                                   text=True).strip()


def prepare(profile, work, sha):
    origin = git(ENGINE, 'config', '--get', 'remote.origin.url')
    if profile == 'fixed' and origin in (ORIGIN, ORIGIN + '.git'):
        return
    if origin != ORIGIN:
        raise ValueError('The engine checkout must have the canonical HTTPS origin used by consumer.mjs')
    pair = profile == 'pair'
    if pair or profile == 'f13':
        profile = 'node'
    consumer = work / 'consumer'
    subprocess.run(['bash', str(ENGINE / 'bin/deliver'), 'init', str(consumer),
                    '--profile', profile + '-http-consumer/v1', '--repository',
                    'https://example.invalid/envelope-probe-' + profile, '--engine-commit', sha], check=True)
    git(consumer, 'init', '--quiet')
    git(consumer, 'add', '--', '.')
    git(consumer, '-c', 'user.name=Local validation fixture', '-c', 'user.email=fixture@example.invalid',
        '-c', 'commit.gpgSign=false', 'commit', '--quiet', '-m', 'Initialize ' + profile + ' validation fixture')

    if pair:
        # Keep I1 intact for its own final source recheck. Both trees have
        # the same initial commit and pinned Dockerfile, configuration and engine.
        replacement = work / 'replacement'
        shutil.copytree(consumer, replacement)
        source = replacement / 'service/src/server.js'
        before = source.read_text()
        if before.count('response.writeHead(') != 1:
            raise ValueError('Unexpected independent Node server')
        source.write_text(before.replace('response.writeHead(', "response.setHeader('X-Content-Type-Options', 'nosniff');\n    response.writeHead("))
        git(replacement, '-c', 'user.name=Local validation fixture', '-c', 'user.email=fixture@example.invalid',
            '-c', 'commit.gpgSign=false', 'commit', '--quiet', '-m', 'Set explicit content sniffing protection', '--', 'service/src/server.js')
        if git(replacement, 'rev-parse', 'HEAD^') != git(consumer, 'rev-parse', 'HEAD'):
            raise ValueError('Expected consecutive consumer revisions')


def check_java_consumer(work, sha):
    # check writes a JSON capture followed by tool diagnostics. Only publish the
    # validated commit after both capture and environment checks have succeeded.
    command = ['bash', str(ENGINE / 'bin/deliver'), 'check', '--consumer', str(work / 'consumer')]
    try:
        result = subprocess.run(command, check=True, timeout=90, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        decoder = json.JSONDecoder(object_pairs_hook=contract['unique_fields'])
        receipt, _ = decoder.raw_decode(result.stdout.decode('utf-8'))
        contract['require'](receipt, 'consumer', schema='java-http-consumer/v1',
                            repository='https://example.invalid/envelope-probe-java')
        contract['require'](receipt.get('binding'), 'engine pin', engineCommit=sha)
        return contract['token'](contract['REVISION'], receipt.get('commit'), 'consumer commit')
    except InterruptedError:
        raise
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        raise ValueError('Public Java consumer check failed') from None


def validate_java_check(report, records):
    contract['require'](report, 'public Java consumer check', consumerCheck='PASS',
                        checkedConsumerCommit=records.one('checks')['source'])


def apk_resolution(code, output):
    """Classify retrieval first. A missing index can also cause solver errors."""
    text = output.lower()
    if code == 81 or 'exec format error' in text or 'no matching manifest' in text:
        return 'architecture'
    if re.search(r'untrusted signature|bad signature|signature verification|invalid (?:index|signature)|'
                 r'checksum (?:error|mismatch|failed)|(?:invalid|bad|missing embedded) checksum|'
                 r'file format|v2 index format error|integrity error|adb (?:header|block|schema|signature block) error', text):
        return 'index-integrity'
    if re.search(r'timed? out|timeout|temporary (?:error|failure)|dns: transient error|'
                 r'connection reset|too many requests|\bhttp(?:/\d(?:\.\d)?)?[\s:]+'
                 r'(?:408|429|500|502|503|504)\b', text):
        return 'transport'
    if code == 82 or re.search(r'warning: (?:fetching|opening)|certificate|permission denied|network unreachable', text):
        return 'repository'
    if code == 0:
        return 'resolved'
    if any('breaks: world[' + name + '=' + version + ']' in text
           for name, version in contract['NODE_APK'].items()):
        return 'pin-unavailable'
    if 'unable to select packages' in text:
        return 'dependency-conflict'
    return 'unattributed'


def check_apk():
    # APK 3 reads fresh signed indexes in memory with --no-cache, even in simulation.
    # The real build still downloads and authenticates the payloads.
    versions = (ENGINE / 'implementation/versions.env').read_text()
    base, = re.findall(r'^SERVICE_NODE_IMAGE=(node:[0-9.]+-alpine3\.23@sha256:[a-f0-9]{64})$', versions, re.M)
    probe = runpy.run_path(str(ENGINE / 'implementation/scripts/dependencies/packages.py'))['apk_resolution_probe']
    try:
        proc = probe(base, *(f'{name}={v}' for name, v in contract['NODE_APK'].items()))
        cause = apk_resolution(proc.returncode, proc.stdout + '\n' + proc.stderr)
        detail = f' exit={proc.returncode}'
    except subprocess.TimeoutExpired:
        cause, detail = 'timeout', ''
    except OSError:
        cause, detail = 'launcher', ''
    except ValueError:
        cause, detail = 'cleanup', ''
    # No raw Docker or APK messages, paths or environment values in logs.
    level = 'notice' if cause == 'resolved' else 'error'
    print(f'::{level} title=Node APK resolution::Alpine 3.23 x86_64 result={cause}{detail}')
    return int(cause != 'resolved')


def java_snapshot(material):
    if material not in JAVA_SNAPSHOTS:
        raise ValueError('Unknown Java material')
    dockerfile = (ENGINE / 'templates/java-http/service/Dockerfile').read_text()
    dates = re.findall(r'^' + re.escape(material) + r'_snapshot=([0-9]{8}T[0-9]{6}Z)$', dockerfile, re.M)
    if len(dates) != 1:
        raise ValueError('Expected one dated Java snapshot per material in the reviewed template')
    return dates[0]


def java_snapshot_status(material):
    # Distinguish runner HTTP reachability from the build's authenticated APT transaction.
    snapshot = java_snapshot(material)
    url = f'https://snapshot.ubuntu.com/ubuntu/{snapshot}/dists/noble-security/InRelease'
    proc = subprocess.run(['curl', '-q', '--silent', '--proto', '=https', '--proto-redir', '=https',
                           '--location', '--max-redirs', '2', '--connect-timeout', '5', '--max-time', '15',
                           '--output', '/dev/null', '--write-out', '%{http_code}', url],
                          capture_output=True, text=True, timeout=20)
    return {'snapshot': snapshot, 'resource': 'noble-security/InRelease', 'curlExit': proc.returncode,
            'httpStatus': proc.stdout if re.fullmatch(r'[0-9]{3}', proc.stdout) else 'unknown'}


def snapshot_projection(material, record):
    if isinstance(record, dict):
        if record.get('diagnostic') in ('OSError', 'TimeoutExpired', 'ValueError', 'SubprocessError'):
            return {'diagnostic': record['diagnostic']}
        if (record.get('snapshot') == java_snapshot(material) and record.get('resource') == 'noble-security/InRelease'
                and type(record.get('curlExit')) is int and 0 <= record['curlExit'] <= 255
                and re.fullmatch('[0-9]{3}|unknown', record.get('httpStatus') or '')):
            return {k:record[k] for k in ('snapshot', 'resource', 'curlExit', 'httpStatus')}
    raise ValueError('Missing or invalid Java snapshot probe')


def java_database(data):
    fields = {}
    for key in ('sha256', 'javaSha256'):
        fields[key] = contract['token']('[a-f0-9]{64}', data.get(key), 'database checksum')
    for key in ('updatedAt', 'downloadedAt', 'javaUpdatedAt'):
        fields[key] = contract['token'](r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|\+00:00)',
                                        data.get(key), 'database time')
        datetime.fromisoformat(fields[key].replace('Z', '+00:00'))
    return fields


def supervise(profile, work, report):
    parent = ENGINE / 'implementation/.tmp/runs'
    if parent.resolve() != parent:
        raise ValueError('Symlinked delivery lifecycle parent')
    parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(ENGINE / 'src/evidence-lifecycle.py'), 'supervise',
               '--parent', str(parent), '--kind', 'delivery', '--mode', 'development',
               '--', 'bash', str(HERE / 'experimental-envelope-admission.sh'), '--delivery-child', profile, str(work)]
    # Keep the independent consumer until M1 has stopped its producer and clients.
    # Accumulate only bounded semantic records. Stream logs even after a
    # malformed record so M1 can report the producer error and finish cleanup.
    records = Observations(profile)
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        def forward(signum, _frame):
            if proc.poll() is None:
                proc.send_signal(signum)
        previous = {sig: signal.signal(sig, forward) for sig in (signal.SIGINT, signal.SIGTERM)}
        try:
            last = b''
            for block in iter(lambda: proc.stdout.readline(65537), b''):
                sys.stdout.buffer.write(block)
                sys.stdout.buffer.flush()
                if block.lstrip().startswith((b'{', b'Development checks ')):
                    records.add(block.lstrip().decode('utf-8', errors='replace'))
                last = block
            code = proc.wait()
            identity = work / 'run-id'
            if identity.is_file() and last.startswith(b'{') and len(last) <= 65536:
                try:
                    receipt = json.loads(last)
                except (ValueError, UnicodeError):
                    receipt = None
                if (isinstance(receipt, dict) and receipt.get('schema') == 'evidence-lifecycle-summary/v1'
                        and receipt.get('runId') == identity.read_text().strip()
                        and receipt.get('mode') == 'development' and receipt.get('operation') == 'run'):
                    report['lifecycle'] = {key: receipt.get(key) for key in contract['LIFECYCLE_FIELDS']}
            report['producerExit'] = code if code >= 0 else 128-code
            if code:
                report['missingObservations'] = records.missing()
                return code
            try:
                run_id = records.validate(report['engineSha'])
                if profile == 'java':
                    validate_java_check(report, records)
                if not report.get('lifecycle') or run_id != report['lifecycle']['runId']:
                    raise ValueError('M1 identity differs from the active producer')
            except ValueError as error:
                report['integrity'] = 'ERROR'
                report['missingObservations'] = records.missing()
                report['integrityReason'] = str(error)
                print('Observation integrity error: ' + str(error), file=sys.stderr)
                return 1
            report['matrixComplete'] = True
            return 0
        finally:
            for sig, old in previous.items():
                signal.signal(sig, old)


# The backend and CI use the same public cause vocabulary. This module has
# no installation or cluster side effects when loaded.
backend = runpy.run_path(str(ENGINE / 'src/envelope-controller.py'))
apt_diagnostic = re.compile(
    r'Java APT diagnostic (?:phase=(?:index|packages|verify-payload|install|installed-version) '
    r'exit=(?:[0-9]|[1-9][0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5]) cause=(?:signature|checksum|tls|'
    r'http-(?:401|403|404|410|408|429|500|502|503|504)|version-unavailable|dependency|missing-method|'
    r'transport|repository-metadata|unattributed|timeout|missing-tool|missing-deb|unexpected-deb|wrong-installed-version) '
    r'attempt=[12]/2(?: material=(?:apt|glibc|shadow))?|phase=preflight exit=127 cause=missing-tool tool=(?:apt-get|timeout|dpkg-query|sha256sum|awk))')
install_operation = re.compile(
    r'prepare-envelopes|render-(?:selected|native)-policy|install-(?:native-policies|selected-policy)|'
    r'selected-policy-dry-run-[1-4]|wait-selected-policy-ready|opt-in-namespace|native-readiness-negative|authorized-readiness-positive|'
    r'(?:wait|inspect|validate)-gp-envelope-(?:pods|deployments|pods-ephemeralcontainers)')


def safe_cause(value):
    if re.fullmatch(r'completed|response exceeds diagnostic limit|unattributed [(](?:empty stderr|stderr fingerprint [a-f0-9]{16})[)]', value):
        return value
    return backend['public_diagnostic'](value)


def install_observation(line):
    try:
        observation = json.loads(line.removeprefix('Experimental admission '))
        if (not install_operation.fullmatch(observation['operation']) or type(observation['exit']) is not int
                or not 0 <= observation['exit'] <= 255 or observation['observed'] not in
                ('ACCEPT', 'POLICY_REJECTED', 'CONFIGURATION_ERROR', 'INTEGRATION_ERROR') or observation['control'] not in
                ('gp-envelope-deployments', 'policy.sigstore.dev', 'apiserver/webhook-call',
                 'restricted-actor/admission', 'admin/CIP-dry-run', 'apiserver/CIP-webhook-socket', 'unattributed')):
            return None
        record = {key: observation[key] for key in ('operation', 'exit', 'observed', 'control')}
        record['diagnostic'] = safe_cause(observation['diagnostic'])
        if record['operation'].startswith('selected-policy-dry-run-'):
            if (observation.get('attempt') != int(record['operation'][-1]) or
                    any(type(observation.get(k)) is not int or not 0 <= observation[k] <= 180000
                        for k in ('durationMs', 'totalMs'))):
                return None
            record.update({k: observation[k] for k in ('attempt', 'durationMs', 'totalMs')})
        return record
    except (ValueError, KeyError, TypeError):
        return None


def java_test_observation(line):
    """Project the Java adapter's classification. Subprocess and Maven text stay private."""
    prefix = re.match(r'^Java test (summary|diagnostic) ', line)
    if not prefix or len(line) > 2048:
        return None
    try:
        data = json.loads(line[prefix.end():], object_pairs_hook=contract['unique_fields'])
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get('phase') not in (
            'tests', 'execution', 'download', 'verification', 'preparation', 'collection', 'cleanup'):
        return None
    if data.get('category') not in (
            'success', 'assertion-failure', 'compilation-failure', 'dependency-resolution', 'jvm-termination',
            'unknown', 'preparation-failure', 'insufficient-capacity', 'capacity-unavailable', 'unsafe-output',
            'out-of-memory', 'process-state-error', 'timeout', 'interrupted', 'missing-report', 'invalid-report',
            'collection-failure', 'verification-failure', 'cleanup-failure'):
        return None
    item = {'phase': data['phase'], 'category': data['category']}
    if prefix[1] == 'summary':
        process_code = data.get('processExitCode')
        if ('processExitCode' not in data or (process_code is not None and
                (type(process_code) is not int or not 0 <= process_code <= 255))
                or type(data.get('commandExitCode')) is not int or data['commandExitCode'] not in (0, 1)
                or data.get('cleanup') not in ('not-required', 'complete', 'pending')
                or data.get('temporaries') not in ('not-created', 'retired', 'recovery-pending')
                or data.get('collection') not in ('not-executed', 'complete', 'failed')):
            return None
        item.update({k: data[k] for k in ('processExitCode', 'commandExitCode', 'collection', 'cleanup', 'temporaries')})
        if data['commandExitCode'] == 1:
            item.update(java_reports['project_container'](data))
    detail = data.get('diagnostic')
    if isinstance(detail, dict):
        signals = {}
        for key, allowed in (('surefire', ('missing', 'invalid', 'verified')), ('log', ('examined', 'unavailable'))):
            if detail.get(key) in allowed:
                signals[key] = detail[key]
        for key in ('tests', 'assertionsFailed'):
            if type(detail.get(key)) is int and 0 <= detail[key] < 10**8:
                signals[key] = detail[key]
        if type(detail.get('truncated')) is bool:
            signals['truncated'] = detail['truncated']
        if item['phase'] == 'download' and item['category'] == 'dependency-resolution':
            signals.update(java_reports['project_resolution'](detail))
        if signals:
            item['diagnostic'] = signals
    return prefix[1], item


def blocking_analysis(line):
    """Project only Trivy fields used to diagnose this run-owned blocking decision."""
    def field(value, pattern):
        return value if isinstance(value, str) and re.fullmatch(pattern, value) else None

    try:
        data = json.loads(line.removeprefix('Development analysis '))
        if (data.get('scanner') != 'trivy' or data.get('status') != 'BLOCKED' or
                type(data.get('count')) is not int or not 1 <= data['count'] < 10**8 or
                type(data.get('truncated')) is not bool or not isinstance(data.get('findings'), list)):
            return None
        rows = []
        for row in data['findings'][:6]:
            if not isinstance(row, dict) or row.get('severity') not in ('HIGH', 'CRITICAL'):
                continue
            version = r'[0-9][A-Za-z0-9._+~:-]{0,39}(?:, ?[0-9][A-Za-z0-9._+~:-]{0,39})?'
            source = r'[a-z][a-z0-9.-]{0,31}'
            rows.append({'id':field(row.get('id'), r'(?:CVE-[0-9]{4}-[0-9]{4,12}|GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4})'),
                         'package':field(row.get('package'), r'[A-Za-z0-9][A-Za-z0-9_.+-]{0,62}(?::[A-Za-z0-9][A-Za-z0-9_.+-]{0,62})?'),
                         'severity':row['severity'], 'installed':field(row.get('installed'),version),
                         'fixed':field(row.get('fixed'),version), 'ecosystem':field(row.get('ecosystem'),source),
                         'advisorySource':field(row.get('advisorySource'),source),
                         'severitySource':field(row.get('severitySource'),source)})
        return {'scanner':'trivy', 'status':'BLOCKED', 'count':data['count'],
                'truncated':data['truncated'] or len(data['findings']) > 6, 'findings':rows}
    except (ValueError, AttributeError):
        return None


def public_diagnostic(line):
    """Publish transport status and controlled harness messages, never arbitrary tool output."""
    plain = re.sub(r'^#[0-9]+ [0-9.]+ ', '', line)
    if apt_diagnostic.fullmatch(plain) or re.fullmatch(r'Java APT verified material=(?:apt|glibc|shadow)', plain):
        return plain
    command = re.fullmatch(r'INTEGRATION_ERROR: ((?:docker|kubectl|kind|helm|cosign|curl)-[a-z]{2,12}) exit=(-?[0-9]{1,3}) (.*)', line)
    if command:
        return f'INTEGRATION_ERROR: {command[1]} exit={command[2]} ' + safe_cause(command[3])
    if line.startswith('Development analysis '):
        try:
            result = json.loads(line.removeprefix('Development analysis '))
        except ValueError:
            return 'invalid development analysis summary'
        if isinstance(result, dict) and result.get('status') in ('PASS', 'BLOCKED') and type(result.get('count')) is int and 0 <= result['count'] < 10**8:
            return f"Development analysis {result['status']}, count={result['count']}"
    attempt = re.search(r'Java APT snapshot ([0-9]{8}T[0-9]{6}Z) noble-security/main amd64 acquisition ([12])/2$', line)
    if attempt:
        return f'Java APT snapshot {attempt[1]} noble-security/main amd64 acquisition {attempt[2]}/2'
    if 'snapshot.ubuntu.com' in line:
        source = re.search(r'https://snapshot[.]ubuntu[.]com/ubuntu/([0-9]{8}T[0-9]{6}Z)', line)
        status = re.search(r'\b([45]\d{2})\s+(?:Bad Gateway|Service Unavailable|Internal Server Error|Not Found|Forbidden)', line, re.I)
        if source and status:
            return f'Ubuntu snapshot {source[1]} HTTP {status[1]}'
        if source:
            return f'APT fetching Ubuntu snapshot {source[1]}'
    if re.fullmatch(r'F13 integration error: (preissuance|recovery) [a-zA-Z0-9._: ()/-]{1,140}', line):
        return line
    if line.startswith('Admission matrix integration error: '):
        # The matrix has already projected Kubernetes details onto its allowlist.
        return line[:410]
    category = re.match(r'^(INTEGRATION_ERROR|CONFIGURATION_ERROR|POLICY_REJECTED): ([A-Z][A-Z_]{1,70})$', line)
    if category:
        return line
    return 'unattributed ' + line.partition(':')[0][:52] if line.partition(':')[0] in (
        'Controller retirement drill failed','CI verification failed','Authenticated bundle content failed',
        'ERROR','Error','error','INTEGRATION_ERROR','CONFIGURATION_ERROR','POLICY_REJECTED') else 'unattributed tool error'


def project(group, name, line):
    """Project individual diagnostics without changing the validator's input."""
    if line.startswith(('Java test summary ', 'Java test diagnostic ')):
        record = java_test_observation(line) if name == 'java' else None
        if record:
            kind, item = record
            group.setdefault('javaTests', {}).setdefault(kind, item)
        return
    if line.startswith('Producer checkpoint '):
        phase = line.removeprefix('Producer checkpoint ')
        if re.fullmatch(r'(begin|end) [A-Za-z0-9_-]+', phase):
            group['producerCheckpoint'] = phase
        return
    if line.startswith('Development checks '):
        result = json.loads(line.removeprefix('Development checks '))
        # Capture the failing stage before the renderer bounds free-text diagnostics.
        if re.fullmatch(r'sha256:[a-f0-9]{64}', result.get('imageDigest') or ''):
            group['imageDigest'] = result['imageDigest']
        group['checkStatus'] = result['status']
        group['stopped'] = result['stopped']
        group['lastCompleted'] = result['completed'][-1:] if result['completed'] else []
        return
    if line.startswith('Experimental download '):
        item = json.loads(line.removeprefix('Experimental download '))
        components = ('policy-controller-0.10.8.tgz', '300-clusterimagepolicy.yaml', '300-trustroot.yaml',
                      '200-clusterrole.yaml', '200-role.yaml', 'sigstore-trusted-root.json')
        if (item.get('component') in components and item.get('result') in
                ('retry', 'failed', 'verified', 'checksum-mismatch') and item.get('attempt') in (1, 2, 3)
                and type(item.get('exit')) is int and 0 <= item['exit'] <= 255
                and (item.get('http') is None or type(item['http']) is int and 0 <= item['http'] <= 599)
                and 'http' in item):
            records = group.setdefault('downloads', {}).setdefault(item['component'], [])
            if len(records) < 3:
                records.append({k: item[k] for k in ('attempt', 'exit', 'http', 'result')})
        return
    if line.startswith('Experimental admission '):
        record = install_observation(line)
        if record and (record['operation'] in ('native-readiness-negative', 'authorized-readiness-positive')
                       or record['operation'].startswith('selected-policy-dry-run-') or record['exit'] != 0):
            group.setdefault('installation', {})[record['operation']] = record
        return
    if line.startswith('Development analysis '):
        projection = blocking_analysis(line)
        if projection is not None:
            group['blockingAnalysis'] = projection
        if name == 'java':
            analysis = json.loads(line.removeprefix('Development analysis '))
            if analysis.get('scanner') == 'trivy' and 'database' in analysis:
                security = group.setdefault('javaSecurity', {})
                if 'database' in security:
                    raise ValueError('Duplicate scanner database')
                security['database'] = java_database(analysis['database'])
                if (analysis.get('status') == 'PASS' and type(analysis.get('count')) is int
                        and analysis['count'] == 0 and analysis.get('findings') == [] and analysis.get('truncated') is False):
                    security['blockingFindings'] = 0
        if projection is not None:
            return
    if not line.startswith('{'):
        safe = public_diagnostic(line)
        if safe.startswith(('Java APT diagnostic ', 'Java APT verified ')):
            if safe not in group.setdefault('apt', []):
                group['apt'].append(safe)
            return
        if safe not in group['diagnostics'] and len(group['diagnostics']) < 8:
            group['diagnostics'].append(safe)
        return
    doc = json.loads(line)
    schema = doc.get('schema')
    if schema == 'experimental-envelope-f13/v1':
        if doc.get('case') in contract['F13']:
            # Never include unknown discovery strings, predicate URLs or
            # failed input payloads in the public failure diagnostic.
            for field, pattern in (('runId','RUN_ID'),('revision','REVISION'),('digest','DIGEST')):
                contract['token'](contract[pattern], doc.get(field), field)
            contract['validate_f13_case'](doc['case'], doc, doc['revision'], doc['runId'], doc['digest'])
            allowed = {'case', 'runId', 'profile', 'revision', 'digest', 'authenticatedPredicates',
                       'deployedDigest', 'discovery'} | contract['F13'][doc['case']].keys()
            group.setdefault('f13', {}).setdefault(doc['case'], {k:v for k,v in doc.items() if k in allowed})
    elif schema == 'experimental-envelope-pair/v1':
        for field in ('initial', 'replacement'):
            if not re.fullmatch(r'sha256:[0-9a-f]{64}', doc[field]):
                raise ValueError('Invalid pair digest')
        group['preparedImages'] = [doc['initial'], doc['replacement']]
    elif schema == 'experimental-envelope-recovery-attempt/v1':
        group.setdefault('attempts', []).append(doc)
    elif schema == 'experimental-envelope-admission-case/v1':
        if not re.fullmatch(r'[a-z0-9-]{1,80}', doc['case']) or doc['observed'] not in (
                'ACCEPT','NOT_EXECUTED','POLICY_REJECTED','INTEGRATION_ERROR','CONFIGURATION_ERROR'):
            raise ValueError('Unexpected case')
        if not re.fullmatch(r'[a-zA-Z0-9./-]{1,100}', doc['control']):
            raise ValueError('Unexpected control')
        group['cases'].setdefault(doc['case'], [doc['observed'], doc['control']])
        if doc['case'] in ('registry-unavailable', 'deadline-expired', 'registry-webhook-ready', 'deadline-webhook-ready',
                           'admission-client-interrupted'):
            group.setdefault('availability', {})[doc['case']] = doc.get('detail', '')[:280]
        if doc.get('detail', '').startswith('phase=recovery '):
            group.setdefault('recovery', {})[doc['case']] = doc['detail'][:280]
        if doc['matched'] is False and len(group['diagnostics']) < 8:
            group['diagnostics'].append(doc['case'] + ' ' + doc.get('detail','')[:360])
    elif schema == 'experimental-envelope-admission-summary/v1':
        group['candidate'] = doc['candidate']
        if name in ('fixed', 'node') and doc.get('installedApk') == contract['NODE_APK']:
            group['installedApk'] = doc['installedApk']
            group['nodeDatabaseSha256'] = contract['token']('[a-f0-9]{64}', doc.get('nodeDatabaseSha256'), 'Trivy database')
        if name == 'java' and doc.get('javaRuntime') == contract['JAVA_RUNTIME']:
            group.setdefault('javaSecurity', {})['runtime'] = contract['JAVA_RUNTIME']
        group['matrixStatus'] = doc['integrationStatus']
        group['notExecuted'] = {key:reason for key,reason in doc['notExecuted'].items()
                                if contract['UNEXERCISED'].get(key) == reason}
    elif schema in ('experimental-envelope-profile/v1', 'evidence-lifecycle-summary/v1', 'experimental-envelope-retirement/v1'):
        key = schema.split('/')[0]
        if schema == contract['LIFECYCLE']:
            doc = {k:v for k,v in doc.items() if k in (*contract['LIFECYCLE_FIELDS'], 'schema', 'mode', 'operation', 'finishedAt')}
            if doc.get('operation') == 'recovery':
                key = 'recoveredLifecycle'
        elif schema == contract['PROFILE']:
            fields = ('profile','fixture','engineSha','matrixStarted','matrixComplete',
                      'producerExit','exitStatus','integrity','admissionMatrix')
            report = {k:v for k,v in doc.items() if k in fields}
            if name == 'java':
                if doc.get('consumerCheck') in ('PASS', 'ERROR'):
                    report['consumerCheck'] = doc['consumerCheck']
                if doc.get('consumerCheck') == 'PASS' and 'checkedConsumerCommit' in doc:
                    report['checkedConsumerCommit'] = contract['token'](
                        contract['REVISION'], doc['checkedConsumerCommit'], 'consumer commit')
                for material, field in JAVA_SNAPSHOTS.items():
                    if field in doc:
                        report[field] = snapshot_projection(material, doc[field])
            doc = report
        group.setdefault(key, doc)


def read_note(note, selected):
    groups = {name: {'cases':{}, 'capacity':[], 'diagnostics':[]} for name in selected}
    records = {name: Observations(name) for name in selected}
    with note.open() as stream:
        for raw in stream:
            raw = raw.rstrip('\n')
            if raw.startswith('{'):
                try:
                    capacity = json.loads(raw)
                    if capacity['profile'] in groups:
                        groups[capacity['profile']]['capacity'].append(capacity)
                except (KeyError, ValueError, TypeError):
                    for data in records.values():
                        data.problem = 'Malformed capacity record'
                continue
            name, _, line = raw.partition(' ')
            if name not in groups:
                if name not in PROFILES:
                    for data in records.values():
                        data.problem = 'Unknown profile in CI note'
                continue
            group, rows = groups[name], records[name]
            if line.startswith('Producer exit '):
                if 'producerExit' in group or not re.fullmatch(r'Producer exit [0-9]{1,3}', line):
                    rows.problem = 'Invalid producer status'
                else:
                    group['producerExit'] = int(line.split()[-1])
                continue
            line = line.lstrip()
            rows.add(line)
            try:
                project(group, name, line)
            except (KeyError, ValueError, TypeError, RecursionError, AttributeError, IndexError):
                rows.problem = 'Malformed or truncated observation'
    return groups, records


def report_ci(note, selected=None):
    """Verify original observations before reporting success in bounded native notices."""
    selected = selected or PROFILES
    if not set(selected) <= set(PROFILES):
        raise ValueError('Unknown profile selection')
    groups, records = read_note(note, selected)
    revision = git(ENGINE, 'rev-parse', '--verify', 'HEAD^{commit}')
    status = 0

    def notice(name, section, data):
        content = json.dumps({'profile': name, 'section':section, **data},separators=(',',':'),ensure_ascii=True)
        if len(content.encode()) > 3800:
            content = json.dumps({'profile': name, 'section':section, 'diagnostic':'Section exceeds notice budget'})
        print('::notice title=Admission ' + name + '::' + content.replace('%','%25'))

    for name, group in groups.items():
        rows = records[name]
        missing = rows.missing()
        failed = group.get('producerExit')
        if failed is None:
            failed = group.get('experimental-envelope-profile', {}).get('exitStatus')
        if type(failed) is int and 0 < failed <= 255:
            # The producer's functional failure takes priority over truncated
            # output or a failed recovery. Never claim a complete profile here.
            status = status or failed
            inner = group.get('experimental-envelope-profile', {})
            group['integrity'] = 'INCOMPLETE'
            if inner.get('integrity') == 'ERROR' and inner.get('producerExit') == 0:
                group['integrity'] = 'ERROR'
                try:
                    rows.validate(revision)
                except ValueError as error:
                    group['reason'] = str(error)
        else:
            try:
                if os.environ.get('GITHUB_ACTIONS') == 'true' and revision != os.environ.get('GITHUB_SHA'):
                    raise ValueError('Checkout differs from the Actions revision')
                rows.validate(revision, supervisor=True)
                if name == 'java':
                    report = group.get('experimental-envelope-profile', {})
                    validate_java_check(report, rows)
                    for material, field in JAVA_SNAPSHOTS.items():
                        if field not in report or 'Java APT verified material=' + material not in group.get('apt', []):
                            raise ValueError('Missing Java APT observation for ' + material)
                    if group.get('javaSecurity', {}).get('blockingFindings') != 0:
                        raise ValueError('Missing Java scanner observation')
                if group.get('producerExit') != 0:
                    raise ValueError('Missing successful producer exit')
                group.update(integrity='PASS', engineSha=revision)
            except ValueError as error:
                status = status or 1
                group.update(integrity='ERROR', reason=str(error))
                print('Observation integrity error for ' + name + ': ' + str(error), file=sys.stderr)
        cases = group.pop('cases')
        diagnostics = group.pop('diagnostics')
        recovery = group.pop('recovery', {})
        if len(missing) > 10:
            notice(name, 'unreached', {'missingObservations':missing})
        else:
            group['missingObservations'] = missing
        if len(json.dumps(group.get('capacity'))) > 1200:
            notice(name, 'capacity', {'measurements':group.pop('capacity')})
        if 'blockingAnalysis' in group:
            notice(name, 'blockingAnalysis', group.pop('blockingAnalysis'))
        for section in ('f13', 'installation', 'javaTests', 'apt', 'javaSecurity', 'attempts', 'downloads', 'availability'):
            if section in group:
                notice(name, section, {'observations': group.pop(section)})
        notice(name, 'outcome', group)
        if recovery:
            notice(name, 'recovery', {'cases': recovery})
        if diagnostics:
            notice(name, 'diagnostics', {'messages':[msg[:430] for msg in diagnostics]})
        batch = {}
        for case, observation in cases.items():
            batch[case] = observation
            if len(json.dumps(batch)) > 3000:
                batch.pop(case)
                notice(name, 'cases', {'cases': batch})
                batch = {case:observation}
        if batch:
            notice(name, 'cases', {'cases':batch})

    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=('fixed', 'node', 'java', 'pair', 'f13'))
    profile = parser.parse_args().profile
    report = {'schema': 'experimental-envelope-profile/v1', 'profile': profile,
              'engineSha': None, 'matrixStarted': False, 'matrixComplete': False, 'lifecycle': None}
    status = 1
    def interrupt(signum, _frame):
        raise InterruptedError(signum, 'Profile preparation interrupted')
    previous = {sig: signal.signal(sig, interrupt) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='gp-envelope-profile.') as scratch:
            work = Path(scratch)
            sha = git(ENGINE, 'rev-parse', '--verify', 'HEAD^{commit}')
            if not re.fullmatch('[a-f0-9]{40}', sha):
                raise ValueError('A full engine commit is required')
            report['engineSha'] = sha
            prepare(profile, work, sha)
            report['fixture'] = profile
            if profile == 'java':
                # Check the initialized consumer and installed tools before its only delivery.
                report['consumerCheck'] = 'ERROR'
                report['checkedConsumerCommit'] = check_java_consumer(work, sha)
                report['consumerCheck'] = 'PASS'
                for material, key in JAVA_SNAPSHOTS.items():
                    try:
                        report[key] = java_snapshot_status(material)
                    except (OSError, ValueError, subprocess.SubprocessError) as error:
                        report[key] = {'diagnostic': 'OSError' if isinstance(error, OSError) else type(error).__name__}
            status = supervise(profile, work, report)
            report['matrixStarted'] = (work / 'matrix-started').is_file()
            if not report['matrixStarted'] or not report['matrixComplete'] or git(ENGINE, 'rev-parse', 'HEAD') != sha:
                status = status or 1
    except InterruptedError as error:
        status = 128 + error.errno
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        status = status or 1
    finally:
        for sig, old in previous.items():
            signal.signal(sig, old)
    if not report['matrixStarted']:
        report['admissionMatrix'] = 'NOT_EXECUTED'
    report['exitStatus'] = status if status >= 0 else 128 - status
    print(json.dumps(report, separators=(',', ':')), flush=True)
    return report['exitStatus']


if __name__ == '__main__':
    if sys.argv[1:] == ['--check-apk']:
        sys.exit(check_apk())
    if len(sys.argv) >= 3 and sys.argv[1] == '--report-ci':
        sys.exit(report_ci(Path(sys.argv[2]), sys.argv[3:]))
    else:
        sys.exit(main())
