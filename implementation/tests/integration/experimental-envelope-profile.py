#!/usr/bin/env python3
"""Own one independent consumer fixture and report the M1 supervisor's actual outcome."""
import argparse
import json
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ENGINE = HERE.parents[2]
ORIGIN = 'https://github.com/tfm-goldenpath/golden-path-lab'


def git(root, *args):
    return subprocess.check_output(['git', '-c', 'core.hooksPath=/dev/null', '-C', str(root), *args],
                                   text=True).strip()


def apply_reviewed_alpine_fixes(dockerfile):
    # Reuse the reviewed fixed-service versions. Copy only the allowlisted
    # package/version tokens, never execute a command taken from another file.
    reference = (ENGINE / 'implementation/services/quotes-node/Dockerfile').read_text()
    consumer = dockerfile.read_text()
    base = re.compile(r'^ARG NODE_IMAGE=node:24\.[^\n]+@sha256:[a-f0-9]{64}$', re.M)
    if not base.search(consumer) or not base.search(reference) or base.search(reference)[0] != base.search(consumer)[0]:
        raise ValueError('Reviewed fixes require the identical Alpine base digest')
    packages = []
    for name in ('busybox', 'busybox-binsh', 'ssl_client', 'libcrypto3', 'libssl3'):
        pins = re.findall(r'(?<![A-Za-z0-9_-])' + name + r'=([0-9A-Za-z.+_-]+)', reference)
        if len(pins) != 1:
            raise ValueError('Missing or ambiguous reviewed package pin for ' + name)
        packages.append(name + '=' + pins[0])
    stage = 'FROM ${NODE_IMAGE}\n'
    if consumer.count(stage) != 1 or 'apk add' in consumer:
        raise ValueError('Independent fixture already contains a different Alpine update')
    dockerfile.write_text(consumer.replace(stage, stage + 'RUN apk add --no-cache --upgrade ' + ' '.join(packages) + '\n'))
    return packages


def prepare(profile, work, sha, apply_fixes):
    origin = git(ENGINE, 'config', '--get', 'remote.origin.url')
    if profile == 'fixed' and origin in (ORIGIN, ORIGIN + '.git'):
        return
    if origin != ORIGIN:
        raise ValueError('The engine checkout must have the canonical HTTPS origin used by consumer.mjs')
    consumer = work / 'consumer'
    subprocess.run(['bash', str(ENGINE / 'bin/deliver'), 'init', str(consumer),
                    '--profile', profile + '-http-consumer/v1', '--repository',
                    'https://example.invalid/envelope-probe-' + profile, '--engine-commit', sha], check=True)
    git(consumer, 'init', '--quiet')
    git(consumer, 'add', '--', '.')
    git(consumer, '-c', 'user.name=Local validation fixture', '-c', 'user.email=fixture@example.invalid',
        '-c', 'commit.gpgSign=false', 'commit', '--quiet', '-m', 'Initialize ' + profile + ' validation fixture')
    if apply_fixes:
        pins = apply_reviewed_alpine_fixes(consumer / 'service/Dockerfile')
        git(consumer, 'add', '--', 'service/Dockerfile')
        git(consumer, '-c', 'user.name=Local validation fixture', '-c', 'user.email=fixture@example.invalid',
            '-c', 'commit.gpgSign=false', 'commit', '--quiet', '-m', 'Apply the reviewed fixed-service Alpine pins')
        return pins



def supervise(profile, work, report):
    parent = ENGINE / 'implementation/.tmp/runs'
    if parent.resolve() != parent:
        raise ValueError('Symlinked delivery lifecycle parent')
    parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(ENGINE / 'src/evidence-lifecycle.py'), 'supervise',
               '--parent', str(parent), '--kind', 'delivery', '--mode', 'development',
               '--', 'bash', str(HERE / 'experimental-envelope-admission.sh'), '--delivery-child', profile, str(work)]
    # Keep the independent consumer until M1 has stopped its producer and clients.
    # Only its final bounded receipt is held in memory. All source logs stream.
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
                    report['lifecycle'] = {key: receipt.get(key) for key in
                        ('runId', 'exitStatus', 'functionalExitStatus', 'cleanupStatus', 'retentionStatus', 'retained')}
            return code
        finally:
            for sig, old in previous.items():
                signal.signal(sig, old)


def report_ci(note):
    """Keep each native notice below GitHub's 4096-byte check annotation limit."""
    groups = {name: {'profile':name, 'cases':{}, 'capacity':[], 'diagnostics':[]}
              for name in ('fixed', 'node', 'java', 'retirement')}
    for raw in note.read_text().splitlines():
        if raw.startswith('{'):
            observation = json.loads(raw)
            groups[observation['profile']]['capacity'].append(observation)
            continue
        name, _, line = raw.partition(' ')
        if name not in groups:
            raise ValueError('Unknown profile in CI note')
        group = groups[name]
        if not line.startswith('{'):
            if len(group['diagnostics']) < 6:
                group['diagnostics'].append(line[:550])
            continue
        doc = json.loads(line)
        schema = doc.get('schema')
        if schema == 'experimental-envelope-admission-case/v1':
            group['cases'][doc['case']] = [doc['observed'], doc['control']]
            if not doc['matched'] and len(group['diagnostics']) < 6:
                group['diagnostics'].append(doc['case'] + ' ' + doc.get('detail','')[:360])
        elif schema == 'experimental-envelope-admission-summary/v1':
            group['candidate'] = doc['candidate']
            group['matrixStatus'] = doc['integrationStatus']
            group['notExecuted'] = doc['notExecuted']
        elif schema in ('experimental-envelope-profile/v1', 'evidence-lifecycle-summary/v1', 'experimental-envelope-retirement/v1'):
            group[schema.split('/')[0]] = doc
    def notice(name, section, data):
        content = json.dumps({'profile': name, 'section':section, **data},separators=(',',':'),ensure_ascii=True)
        if len(content.encode()) > 3800:
            raise ValueError('Admission observation exceeds the native notice budget')
        print('::notice title=Admission ' + name + '::' + content.replace('%','%25'))

    for name, group in groups.items():
        if not (group['cases'] or group['capacity'] or group['diagnostics'] or len(group) > 4):
            continue
        cases = group.pop('cases')
        diagnostics = group.pop('diagnostics')
        group.pop('profile')
        notice(name, 'outcome', group)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=('fixed', 'node', 'java'))
    parser.add_argument('--apply-reviewed-alpine-fixes', action='store_true')
    options = parser.parse_args()
    profile = options.profile
    if options.apply_reviewed_alpine_fixes and profile != 'node':
        parser.error('Reviewed Alpine fixes are limited to the independent Node fixture')
    report = {'schema': 'experimental-envelope-profile/v1', 'profile': profile,
              'engineSha': None, 'matrixStarted': False, 'lifecycle': None}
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
            pins = prepare(profile, work, sha, options.apply_reviewed_alpine_fixes)
            report['fixture'] = 'independent-node-reviewed-alpine-fixes' if pins else profile
            if pins:
                report['alpinePins'] = pins
            status = supervise(profile, work, report)
            report['matrixStarted'] = (work / 'matrix-started').is_file()
            receipt = report['lifecycle']
            if (not receipt or any(receipt[key] != 0 for key in ('exitStatus', 'functionalExitStatus',
                                                                  'cleanupStatus', 'retentionStatus'))
                    or receipt['retained'] is not False
                    or not report['matrixStarted'] or git(ENGINE, 'rev-parse', 'HEAD') != sha):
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
    if len(sys.argv) == 3 and sys.argv[1] == '--report-ci':
        report_ci(Path(sys.argv[2]))
    else:
        sys.exit(main())
