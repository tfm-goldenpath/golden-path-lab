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
    (re.compile(r'^\[ERROR\] (?:Failed to execute goal [^\r\n]+?: Could not resolve dependencies for project |'
                r'Plugin \S+ or one of its dependencies could not be resolved|'
                r'Non-resolvable (?:parent POM|import POM)|Could not (?:resolve|transfer|find) artifact )'),
     'download', 'dependency-resolution', 'Maven reported a dependency or plugin resolution failure.'),
    (re.compile(r'^(?:# A fatal error has been detected by the Java Runtime Environment:|'
                r'\[ERROR\] The forked VM terminated without properly saying goodbye\.)'),
     'execution', 'jvm-termination', 'The JVM or Surefire reported abnormal VM termination.'),
)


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
    lines = sample.splitlines()
    result['diagnostic'].update(log='examined', truncated=bool(offset or len(lines) > LOG_TAIL_LINES))
    signals = set()
    for raw in lines[-LOG_TAIL_LINES:]:
        line = re.sub(rb'\x1b\[[0-9;]*m', b'', raw).decode('utf-8', 'replace')
        for pattern, phase, category, reason in LOG_SIGNALS:
            if pattern.match(line):
                signals.add((phase, category, reason))
    if len(signals) == 1:
        result['phase'], result['category'], result['reason'] = signals.pop()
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
