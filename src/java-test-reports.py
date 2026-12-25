#!/usr/bin/env python3
"""Strict Surefire result validation. Synthetic fixtures belong only in tests."""
import hashlib
import json
import os
import re
import stat
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


DOCKER_OPERATIONS = ('docker-info', 'capacity', 'create', 'image-acquisition', 'initial-inspect',
                     'prepare-output', 'start', 'state-inspect', 'cleanup')
DOCKER_SYMPTOMS = ('client-failure', 'client-unavailable', 'measurement-unavailable', 'invalid-response',
                   'invalid-identity', 'invalid-state', 'permission-denied', 'denied-or-missing',
                   'http-401', 'http-403', 'http-429', 'rate-limited', 'authentication-required',
                   'image-unavailable', 'registry-unavailable', 'acquisition-failed')


def project_container(value):
    """Optional diagnostic fields. No text from an error receipt is copied."""
    if not isinstance(value, dict) or value.get('operation') not in DOCKER_OPERATIONS:
        return {}
    item = {'operation': value['operation']}
    if 'symptom' in value:
        symptom = value['symptom']
        if symptom not in DOCKER_SYMPTOMS:
            return {}
        if symptom in ('http-401', 'http-403', 'http-429', 'rate-limited', 'image-unavailable',
                       'authentication-required', 'registry-unavailable', 'denied-or-missing',
                       'acquisition-failed') and item['operation'] != 'image-acquisition':
            return {}
        item['symptom'] = symptom
    return item


def create_symptom(sample):
    """Only a complete Docker error with pull context can describe an implicit pull."""
    signals = set()
    for raw in sample.split(b'\n')[:-1]:
        line = raw.removesuffix(b'\r').lower()
        if line.startswith(b'permission denied while trying to connect to the docker daemon socket'):
            signals.add(('create', 'permission-denied'))
            continue
        error = line.removeprefix(b'docker: ').removeprefix(b'error response from daemon: ')
        if error == line:
            continue
        if error.startswith(b'pull access denied for '):
            signals.add(('image-acquisition', 'denied-or-missing'))
            continue
        if not error.startswith((b'failed to resolve reference ', b'failed to authorize:',
                                 b'failed to pull ', b'failed to fetch ', b'manifest for ',
                                 b'manifest unknown', b'no matching manifest ', b'toomanyrequests:',
                                 b'head "https://', b'get "https://', b'failed to copy:')):
            continue
        # Match the transport's status clause, never arbitrary numbers, URLs or response bodies.
        detail = re.sub(rb'^failed to resolve reference "[^"]+": ', b'', error)
        detail = detail.removeprefix(b'failed to authorize: ')
        detail = re.sub(rb'^failed to fetch (?:anonymous |oauth )?token: ', b'', detail)
        status = re.fullmatch(rb'unexpected status(?: code)?'
                           rb'(?: from (?:head|get) request to https://\S+| from https://\S+)?: '
                           rb'(401 unauthorized|403 forbidden|429 too many requests|404 not found|'
                           rb'5[0-9]{2} [a-z ]+)\.?', detail)
        if status:
            code = status[1][:3]
            symptom = {b'401':'http-401', b'403':'http-403', b'429':'http-429',
                       b'404':'image-unavailable'}.get(code, 'registry-unavailable')
        elif error.startswith(b'toomanyrequests:'):
            symptom = 'rate-limited'
        elif re.fullmatch(rb'(?:(?:head|get) "https://[^"\s]+": )?(?:unauthorized: authentication required|'
                          rb'insufficient_scope: authorization failed)', detail):
            symptom = 'authentication-required'
        elif (detail.startswith((b'manifest unknown', b'no matching manifest '))
              or re.fullmatch(rb'(?:manifest for \S+ not found: manifest unknown.*|\S+: not found)', detail)):
            symptom = 'image-unavailable'
        elif re.fullmatch(rb'(?:failed to do request: )?(?:head|get) "https://[^"\s]+": '
                          rb'(?:dial tcp: lookup [^:\n]+: no such host|dial tcp \S+: (?:connect: )?'
                          rb'(?:connection refused|i/o timeout)|net/http: tls handshake timeout|context deadline exceeded)', detail):
            symptom = 'registry-unavailable'
        else:
            symptom = 'acquisition-failed'
        signals.add(('image-acquisition', symptom))
    return signals.pop() if len(signals) == 1 else ('create', 'client-failure')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def suite_counts(data):
    if b'<!DOCTYPE' in data or b'<!ENTITY' in data:
        raise ValueError('DTD/entity declarations are unsupported')
    suite = ET.fromstring(data)
    if suite.tag != 'testsuite':
        raise ValueError('Malformed Surefire suite')
    counts = {}
    for name in ('tests', 'failures', 'errors', 'skipped'):
        value = suite.get(name, '')
        if not re.fullmatch(r'0|[1-9][0-9]*', value):
            raise ValueError('Missing or malformed test count')
        counts[name] = int(value)
    cases = suite.findall('testcase')
    if not cases or len(cases) != counts['tests']:
        raise ValueError('Empty or inconsistent Surefire suite')
    outcomes = {'failure': 0, 'error': 0, 'skipped': 0}
    assertions = 0
    for case in cases:
        if not case.get('name') or not case.get('classname'):
            raise ValueError('Missing Surefire test identity')
        # A flaky result can have zero failures in the final suite totals.
        if any(child.tag in ('flakyFailure', 'flakyError', 'rerunFailure', 'rerunError') for child in case):
            raise ValueError('Surefire reruns cannot establish a single successful attempt')
        observed = [child for child in case if child.tag in outcomes]
        if len(observed) > 1:
            raise ValueError('Ambiguous Surefire testcase outcome')
        if observed:
            child = observed[0]
            outcomes[child.tag] += 1
            if child.tag == 'failure' and child.get('type') in (
                'java.lang.AssertionError', 'org.opentest4j.AssertionFailedError',
                'org.opentest4j.MultipleFailuresError',
            ):
                assertions += 1
    if (outcomes['failure'], outcomes['error'], outcomes['skipped']) != (
        counts['failures'], counts['errors'], counts['skipped']
    ):
        raise ValueError('Inconsistent Surefire outcome counts')
    return counts, assertions


# Maven/VM text is producer-controlled. Match only known messages and publish
# engine-owned descriptions. Names, coordinates, paths and source lines stay private.
LOG_TAIL_BYTES = 4096
LOG_TAIL_LINES = 40
LOG_SIGNALS = (
    (re.compile(r'^\[ERROR\] (?:COMPILATION ERROR\s*:|Failed to execute goal '
                r'org\.apache\.maven\.plugins:maven-compiler-plugin:[^ ]+ .*?: Compilation failure)'),
     'execution', 'compilation-failure', 'Maven reported a compilation failure.'),
    (re.compile(r'^\[(?:ERROR|FATAL)\]\s+(?:Failed to execute goal [^\r\n]+?: Could not resolve dependencies for project |'
                r'Plugin \S+ or one of its dependencies could not be resolved|'
                r'Non-resolvable (?:parent POM|import POM)|The following artifacts could not be resolved:|'
                r'Could not (?:resolve|transfer|find) (?:artifact|metadata) |Could not parse metadata )'),
     'download', 'dependency-resolution', 'Maven reported a dependency or plugin resolution failure.'),
    (re.compile(r'^(?:# A fatal error has been detected by the Java Runtime Environment:|'
                r'\[ERROR\] The forked VM terminated without properly saying goodbye\.)'),
     'execution', 'jvm-termination', 'The JVM or Surefire reported abnormal VM termination.'),
)


# Reviewed group and artifact pairs from the fixed starter POM. Never reflect
# coordinates, classifier, repository, version, or a Maven reason phrase.
COMPONENTS = {'org.junit.jupiter:junit-jupiter': 'junit-jupiter'}
for plugin in ('clean', 'resources', 'compiler', 'surefire', 'jar'):
    COMPONENTS[f'org.apache.maven.plugins:maven-{plugin}-plugin'] = f'maven-{plugin}-plugin'
HTTP_FAILURES = {401: 'http-access-denied', 403: 'http-access-denied', 404: 'http-not-found',
                 429: 'http-rate-limit', **dict.fromkeys(range(500, 600), 'http-server-error')}
TRANSFER_SYMPTOMS = {
    'dns-resolution': r'UnknownHostException|Temporary failure in name resolution|Name or service not known',
    'connection-timeout': r'Connect(?:ion)? (?:timed out|timeout)|ConnectTimeoutException',
    'read-timeout': r'Read timed out',
    'connection-refused': r'Connection refused',
    'connection-reset': r'Connection reset',
    'tls-validation': r'PKIX path building failed|unable to find valid certification path|CertificateExpiredException',
    'checksum-mismatch': r'Checksum validation failed, expected |Checksum mismatch',
    'missing-checksum': r'no checksums available|missing checksum',
}
FAILURE_KINDS = tuple(TRANSFER_SYMPTOMS) + tuple(sorted(set(HTTP_FAILURES.values()))) + (
    'invalid-metadata', 'unresolved-artifact', 'unknown')
HTTP_STATUS = re.compile(
    r'(?:HTTP Status|status code): ([0-9]{3})'
    r'(?:, reason phrase: [A-Za-z0-9 .()-]{1,80})?'
    r"(?: and 'parent\.relativePath' points at (?:no|wrong) local POM @ line [0-9]+, column [0-9]+)?"
    r'(?: -> \[Help [0-9]+\])?', re.I)


def project_resolution(detail):
    """Revalidate the public fields when projecting an untrusted summary."""
    scope, component, kind = (detail.get(k) for k in ('resolutionScope', 'component', 'failureKind'))
    if (scope not in ('plugin', 'dependency', 'transitive-dependency', 'parent-pom', 'imported-pom', 'metadata', 'unknown')
            or component not in (*COMPONENTS.values(), 'unknown')
            or kind not in FAILURE_KINDS):
        return {}
    if component != 'unknown' and scope != ('plugin' if component.endswith('-plugin') else 'dependency'):
        return {}
    fields = dict(resolutionScope=scope, component=component, failureKind=kind)
    if 'httpStatus' in detail or kind.startswith('http-'):
        status = detail.get('httpStatus')
        if type(status) is not int or HTTP_FAILURES.get(status) != kind:
            return {}
        fields['httpStatus'] = status
    return fields


def resolution_detail(lines):
    """Report one coherent symptom, never infer an HTTP code from an absent artifact."""
    unknown = dict(resolutionScope='unknown', component='unknown', failureKind='unknown')
    scopes, targets, symptoms = set(), set(), set()
    for line in lines:
        if (any(ord(c) < 32 and c != '\t' for c in line) or '\ufffd' in line
                or line.count('Could not transfer ') > 1):
            return unknown
        if 'Non-resolvable parent POM' in line:
            scopes.add('parent-pom')
        elif 'Non-resolvable import POM' in line:
            scopes.add('imported-pom')
        elif re.search(r'Could not (?:parse|transfer|resolve|find) metadata ', line):
            scopes.add('metadata')
        elif re.search(r'Plugin \S+ or one of its dependencies', line):
            scopes.add('plugin')
        elif 'Could not resolve dependencies for project ' in line:
            scopes.add('dependency')
        if 'Could not parse metadata ' in line:
            symptoms.add(('invalid-metadata', None))
        if 'Could not find artifact ' in line:
            symptoms.add(('unresolved-artifact', None))
        target = re.search(r'Could not (?:find|transfer|resolve) artifact ([\w.-]+:[\w.-]+):\S+', line)
        if target:
            targets.add(target[1])
        # Ignore numbers, status-like text in URLs, headers, and unrelated log
        # lines. Resolver emits the transfer failure after the repository URL.
        transfer = re.search(r'Could not transfer (?:artifact|metadata) \S+ from/to \S+ \([^()\s]+\): (.+)$', line)
        if 'Could not transfer ' in line and (not transfer or ('Could not transfer artifact ' in line and not target)):
            return unknown
        if not transfer:
            continue
        reason = transfer[1]
        http = HTTP_STATUS.fullmatch(reason)
        kinds = [k for k, pattern in TRANSFER_SYMPTOMS.items() if re.search(pattern, reason, re.I)]
        if re.search(r'(?:HTTP Status|status code):', reason, re.I):
            if not http or int(http[1]) not in HTTP_FAILURES or kinds:
                return unknown
            status = int(http[1])
            symptoms.add((HTTP_FAILURES[status], status))
        else:
            symptoms.add((kinds[0] if len(kinds) == 1 else 'unknown', None))
    if len(scopes) > 1 or len(targets) > 1 or len(symptoms) > 1:
        return unknown
    scope = next(iter(scopes), 'unknown')
    component = COMPONENTS.get(next(iter(targets), ''), 'unknown')
    if scope == 'unknown' and component != 'unknown':
        scope = 'plugin' if component.endswith('-plugin') else 'dependency'
    if scope in ('plugin', 'dependency') and targets and component == 'unknown':
        scope = 'transitive-dependency'
    kind, status = next(iter(symptoms), ('unknown', None))
    fields = dict(resolutionScope=scope, component=component, failureKind=kind)
    if status is not None:
        fields['httpStatus'] = status
    return project_resolution(fields) or unknown


def process_diagnostic(reports, started_ns, log_fd):
    """Diagnose a nonzero process after retirement, from safely collected originals."""
    failures = tests = assertions = other = 0
    report_state = 'missing'
    if reports:
        try:
            for mtime_ns, data in reports:
                if mtime_ns < started_ns or b'\0' in data:
                    raise ValueError('Stale report or unsupported diagnostic encoding')
                counts, known = suite_counts(data)
                failures += counts['failures']
                tests += counts['tests']
                assertions += known
                other += counts['errors'] + counts['skipped']
            report_state = 'verified'
        except (ValueError, ET.ParseError, LookupError):
            report_state = 'invalid'
        if report_state == 'verified' and failures and failures == assertions and not other:
            return dict(phase='tests', category='assertion-failure',
                        reason='Surefire recorded assertion failures.',
                        diagnostic={'tests': tests, 'assertionsFailed': failures})

    result = dict(phase='execution', category='unknown',
                  reason='Java process exited unsuccessfully. Cause unavailable.',
                  diagnostic={'surefire': report_state, 'log': 'unavailable'})
    if log_fd is None:
        return result
    try:
        info = os.fstat(log_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            return result
        offset = max(0, info.st_size - LOG_TAIL_BYTES)
        sample = os.pread(log_fd, LOG_TAIL_BYTES, offset)
        after = os.fstat(log_fd)
        if (info.st_size, info.st_ctime_ns) != (after.st_size, after.st_ctime_ns):
            return result
    except OSError:
        return result
    if offset:  # The first partial line cannot establish a structured Maven message.
        sample = sample.partition(b'\n')[2]
    lines = sample.split(b'\n')[:-1]  # Never classify a partial final line.
    result['diagnostic'].update(log='examined', truncated=bool(offset or len(lines) > LOG_TAIL_LINES))
    signals = set()
    resolution = []
    for raw in lines[-LOG_TAIL_LINES:]:
        line = re.sub(rb'\x1b\[[0-9;]*m', b'', raw.removesuffix(b'\r')).decode('utf-8', 'replace')
        for pattern, phase, category, reason in LOG_SIGNALS:
            if pattern.match(line):
                signals.add((phase, category, reason))
                if category == 'dependency-resolution':
                    resolution.append(line)
    if len(signals) == 1:
        result['phase'], result['category'], result['reason'] = signals.pop()
        if resolution:
            result['diagnostic'].update(resolution_detail(resolution))
            if result['diagnostic'].get('failureKind') == 'http-rate-limit':
                result['reason'] = 'Maven reported rate limiting. Observe the server delay and check availability before retrying.'
    return result


def validate(directory, started_ns, exit_status):
    if exit_status != 0:
        raise ValueError('Java test process failed: ' + str(exit_status))
    root = Path(directory)
    reports = sorted(root.glob('TEST-*.xml'))
    if not reports:
        raise ValueError('Missing Surefire reports')
    total = 0
    hashes = {}
    for file in reports:
        if file.is_symlink() or not file.is_file() or file.stat().st_mtime_ns < started_ns:
            raise ValueError('Stale or nonregular Surefire report')
        data = file.read_bytes()
        counts, _ = suite_counts(data)
        if any(counts[k] for k in ('failures', 'errors', 'skipped')):
            raise ValueError('Java tests must all execute and pass')
        total += counts['tests']
        hashes[file.name] = hashlib.sha256(data).hexdigest()
    return {'schema': 'java-test-results/v1', 'tests': total, 'exitStatus': exit_status,
            'startedNs': started_ns, 'reports': hashes}


if __name__ == '__main__':
    if sys.argv[1] == 'check':
        root = Path(sys.argv[2])
        # Check the bytes already read and matched to the delivery receipt by contracts.mjs.
        saved = json.loads(sys.stdin.buffer.read().decode('utf-8'))
        observed = validate(root/'java-test-reports', saved['startedNs'],
                            int((root/'java-test-exit.txt').read_text()))
        if (any(saved[k] != v for k, v in observed.items())
                or saved['logSha256'] != digest(root/'unit-tests.log')
                or saved['artifactsSha256'] != digest(root/'java-build-artifacts.json')
                or saved['toolchain'] != json.loads((Path(__file__).parent/'java-toolchain.json').read_text())):
            raise ValueError('Java test evidence changed')
    else:
        print(json.dumps(validate(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])), indent=2))
