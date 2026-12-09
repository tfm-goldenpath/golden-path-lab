#!/usr/bin/env python3
"""Prepare inert F01/F02 inputs and compare real decisions with fixed oracles."""
import argparse
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / 'policies/conftest/workflow.rego'
SHA = '3d3c42e5aac5ba805825da76410c181273ba90b1'
F01 = 'PULL_REQUEST_TARGET: this event is excluded from the laboratory'
F02 = 'ACTION_SHA: actions/checkout@v7.0.1 must be pinned to a full 40-character SHA'
spec = importlib.util.spec_from_file_location('workflow_evaluation', ROOT / 'scripts/workflow-evaluation.py')
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)
CASES = [('L01', []), ('F01', [F01]), ('F02', [F02])]
MAX_FILES = 32
MAX_FILE_BYTES = 2 * 1024**2


class WorkflowInterrupted(BaseException):
    def __init__(self, signum):
        self.signum = signum
        super().__init__('Interrupted by signal ' + str(signum))


def original_text():
    return (Path(__file__).parent / 'fixtures/workflows/original.yaml').read_text()


def variants(original):
    if original.count('  workflow_dispatch:') != 1 or original.count(SHA) != 1:
        raise ValueError('Original fixture no longer matches the reviewed alteration')
    return {
        'F01': original.replace('  workflow_dispatch:', '  pull_request_target:').replace(
            'actions/checkout@' + SHA, 'actions/checkout@' + SHA + '\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}'),
        'F02': original.replace(SHA, 'v7.0.1'),
    }


def matches(decision, expected):
    return (decision['classification'] == ('DENY' if expected else 'ACCEPT')
            and decision['diagnostics'] == sorted(expected))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def run(output, *, created=None):
    """Produce explicit functional output; the caller owns its retention policy."""
    output = Path(os.path.abspath(output))
    if output.resolve() != output:
        raise ValueError('Symlinked workflow output path')
    if any(a == '.github' and b == 'workflows' for a, b in zip(output.parts, output.parts[1:])):
        raise ValueError('Workflow fixtures must remain outside .github/workflows')
    output.mkdir(parents=True, exist_ok=False)
    if created is not None:
        created()
    result = {'kind': 'workflow-static', 'scope': 'F01/F02 static workflow evaluation; L01 workflow acceptance only; not campaign measurements',
              'status': 'FAIL', 'cases': []}
    try:
        revision = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
        result['sourceRevision'] = revision
        result['implementationHashes'] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__).resolve(), ROOT / 'scripts/workflow-evaluation.py', ROOT / 'tools.lock.json']}
        result['workingTree'] = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout
        original = original_text()
        inputs = {'L01': original, **variants(original)}
        (output / 'workflow.rego.txt').write_bytes(POLICY.read_bytes())
        for case, content in inputs.items():
            (output / (case + '.yaml')).write_text(content)
            (output / (case + '-diff.txt')).write_text(''.join(difflib.unified_diff(
                original.splitlines(keepends=True), content.splitlines(keepends=True), fromfile='L01.yaml', tofile=case + '.yaml')))
        tools = E.prerequisite()
        write_json(output / 'tool.json', tools)
        if tools['error']:
            result['error'] = tools['error']
            return result
        result['toolSha256'] = hashlib.sha256(Path(tools['executable']).read_bytes()).hexdigest()
        # Evaluate the actual production policy, checking it stayed equal to the retained copy.
        for case, expected in CASES:
            decision = E.evaluate(output / (case + '.yaml'), POLICY, tools['executable'])
            decision.update(case=case, expectedDiagnostics=expected, matched=matches(decision, expected))
            (output / (case + '-stdout.log')).write_text(decision['stdout'])
            (output / (case + '-stderr.log')).write_text(decision['stderr'])
            write_json(output / (case + '-evaluation.json'), decision)
            result['cases'].append(decision)
            result[case] = {'status': ('WORKFLOW_ACCEPTED' if case == 'L01' else 'STATIC_REJECTION_CONFIRMED') if decision['matched'] else 'FAIL'}
            if not decision['matched']:
                result['error'] = 'UNEXPECTED_ACCEPTANCE' if decision['classification'] == 'ACCEPT' else 'UNEXPECTED_DENIAL' if decision['classification'] == 'DENY' else decision['classification']
                return result
        if POLICY.read_bytes() != (output / 'workflow.rego.txt').read_bytes():
            result['error'] = 'POLICY_CHANGED'
            return result
        result['status'] = 'PASS'
        return result
    except WorkflowInterrupted as error:
        result['error'] = 'INTERRUPTED'
        result['detail'] = str(error)
        raise
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result['error'] = 'PREPARATION_FAILURE'
        result['detail'] = str(error)
        return result
    finally:
        write_json(output / 'result.json', result)
        write_json(output / 'hashes.json', {name: hashlib.sha256(value).hexdigest()
                                          for name, value in read_outputs(output).items()})


def read_regular(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE_BYTES:
            raise ValueError('Unsafe or oversized workflow report: ' + path.name)
        value = stream.read(MAX_FILE_BYTES + 1)
        if len(value) > MAX_FILE_BYTES:
            raise ValueError('Workflow report grew during verification')
        return value


def read_outputs(output):
    files = {}
    with os.scandir(output) as entries:
        for entry in entries:
            if len(files) >= MAX_FILES:
                raise ValueError('Workflow report entry limit exceeded')
            files[entry.name] = read_regular(output / entry.name)
    return files


def verify(output):
    """Re-read original bytes, hashes and attributed decisions before retirement."""
    output = Path(output)
    if output.resolve(strict=True) != output or not output.is_dir():
        raise ValueError('Unsafe workflow report directory')
    files = read_outputs(output)
    hashes = json.loads(files.pop('hashes.json'))
    if hashes != {name: hashlib.sha256(value).hexdigest() for name, value in files.items()}:
        raise ValueError('Workflow report inventory or hash mismatch')
    result = json.loads(files['result.json'])
    if not isinstance(result, dict) or result.get('kind') != 'workflow-static' or result.get('status') not in ('PASS', 'FAIL'):
        raise ValueError('Invalid workflow result')
    if (not isinstance(result.get('cases'), list) or len(result['cases']) > len(CASES)
            or any(not isinstance(case, dict) for case in result['cases'])):
        raise ValueError('Invalid workflow case inventory')
    if result['status'] == 'PASS' and (result.get('error') or len(result['cases']) != len(CASES)):
        raise ValueError('Incomplete successful workflow result')
    if result['status'] == 'FAIL' and not result.get('error'):
        raise ValueError('Missing workflow failure diagnosis')
    allowed = {'result.json', 'tool.json', 'workflow.rego.txt'}
    for case, _ in CASES:
        allowed.update(case + suffix for suffix in ('.yaml', '-diff.txt', '-stdout.log', '-stderr.log', '-evaluation.json'))
    if set(files) - allowed:
        raise ValueError('Unexpected workflow output')
    if result['cases']:
        tools = json.loads(files['tool.json'])
        if tools['error'] or result.get('toolSha256') != hashlib.sha256(Path(tools['executable']).read_bytes()).hexdigest():
            raise ValueError('Workflow evaluator identity changed')
        original = original_text()
        for case, content in {'L01': original, **variants(original)}.items():
            if files[case + '.yaml'] != content.encode():
                raise ValueError('Workflow input changed: ' + case)
        if files['workflow.rego.txt'] != POLICY.read_bytes():
            raise ValueError('Workflow policy changed before verification')
    for (case, expected), decision in zip(CASES, result['cases']):
        saved = json.loads(files[case + '-evaluation.json'])
        if saved != decision or decision.get('case') != case:
            raise ValueError('Workflow case result mismatch')
        stdout, stderr = files[case + '-stdout.log'].decode(), files[case + '-stderr.log'].decode()
        if stdout != decision['stdout'] or stderr != decision['stderr']:
            raise ValueError('Workflow original output mismatch')
        classified = ({'classification': decision['processError'], 'diagnostics': []}
                      if decision.get('processError') else
                      E.classify(decision['exitStatus'], stdout, stderr, output / (case + '.yaml')))
        if any(decision.get(key) != value for key, value in classified.items()):
            raise ValueError('Workflow decision differs from original evaluator output')
        matched = matches(classified, expected)
        status = ('WORKFLOW_ACCEPTED' if case == 'L01' else 'STATIC_REJECTION_CONFIRMED') if matched else 'FAIL'
        if (decision.get('expectedDiagnostics') != expected or decision.get('matched') != matched
                or result.get(case) != {'status': status} or (result['status'] == 'PASS' and not matched)):
            raise ValueError('Workflow result differs from the reviewed oracle')
    return result


def retire(directory, identity, directory_fd=None):
    """Only remove the exact directory allocated by this invocation."""
    def check(info):
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or (info.st_dev, info.st_ino) != identity or not shutil.rmtree.avoids_symlink_attacks):
            raise ValueError('Temporary workflow directory identity changed; retirement refused')
    check(directory.lstat())
    close_directory = directory_fd is None
    if close_directory:
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check(os.fstat(directory_fd))
        parent = os.open(directory.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            # Traverse the pinned owned inode, never a later occupant of its name.
            with os.scandir(directory_fd) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        shutil.rmtree(entry.name, dir_fd=directory_fd)
                    else:
                        os.unlink(entry.name, dir_fd=directory_fd)
            check(os.stat(directory.name, dir_fd=parent, follow_symlinks=False))
            # Only the empty entry remains; no recursive operation resolves it again.
            os.rmdir(directory.name, dir_fd=parent)
        finally:
            os.close(parent)
    finally:
        if close_directory:
            os.close(directory_fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Retain a fresh output directory; the caller owns its retirement')
    args = parser.parse_args(argv)
    temporary = output = identity = result = directory_fd = None
    owned_output = False
    summary = {'kind': 'workflow-static-summary', 'status': 'FAIL', 'functionalExitStatus': 1,
               'verificationStatus': 'NOT_EXECUTED', 'retentionStatus': 'NOT_CREATED'}
    code = 1
    def interrupted(signum, _frame):
        # subprocess.run kills and waits for its direct Conftest process when this
        # exception unwinds. It does not get classified as a policy rejection.
        raise WorkflowInterrupted(signum)
    handlers = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGINT, signal.SIGTERM)}
    def created():
        nonlocal owned_output
        owned_output = True
    try:
        if args.output:
            output = Path(os.path.abspath(args.output))
            if output.exists() or output.is_symlink():
                raise FileExistsError('Workflow output already exists: ' + str(output))
        else:
            # Defer handled signals until path, identity and fd ownership are
            # assigned; otherwise a signal between mkdtemp and assignment leaks it.
            blocked = signal.pthread_sigmask(signal.SIG_BLOCK, handlers)
            try:
                temporary = Path(tempfile.mkdtemp(prefix='gp-workflows-'))
                temporary = temporary.resolve(strict=True)
                directory_fd = os.open(temporary, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                info = os.fstat(directory_fd)
                identity = (info.st_dev, info.st_ino)
                output = temporary / 'trial'
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, blocked)
        result = run(output, created=created)
        code = 0 if result['status'] == 'PASS' else 1
        summary['functionalExitStatus'] = code
        if result.get('error'):
            summary['error'] = result['error']
    except WorkflowInterrupted as error:
        code = summary['functionalExitStatus'] = 128 + error.signum
        summary['error'] = str(error)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        summary['error'] = str(error)
    finally:
        # Finish verification/retirement once producers have unwound; a second
        # handled signal must not interrupt removal halfway through.
        for sig in handlers:
            signal.signal(sig, signal.SIG_IGN)
        try:
            if owned_output:
                try:
                    verified = verify(output)
                    if result is not None and verified != result:
                        raise ValueError('Persisted workflow result differs from the observed result')
                    result = verified
                    code = code or (0 if result['status'] == 'PASS' else 1)
                    summary['verificationStatus'] = 'PASS'
                    summary['status'] = result['status']
                    summary['sourceRevision'] = result.get('sourceRevision')
                    summary['workingTreeDirty'] = bool(result.get('workingTree'))
                    summary['implementationHashes'] = result.get('implementationHashes', {})
                    summary['cases'] = {case: result.get(case, {}).get('status', 'NOT_EXECUTED') for case, _ in CASES}
                    if result.get('error'):
                        summary['error'] = result['error']
                except Exception as error:
                    # Verification failure must not bypass owned cleanup, including
                    # malformed reports or an unexpected verifier implementation error.
                    summary['verificationStatus'] = 'ERROR'
                    summary['verificationError'] = str(error)
                    summary.setdefault('error', 'RESULT_VERIFICATION_FAILED')
                    code = code or 1
            if temporary is not None:
                try:
                    retire(temporary, identity, directory_fd=directory_fd)
                    summary['retentionStatus'] = 'RETIRED'
                except (OSError, ValueError) as error:
                    summary.update(retentionStatus='ERROR', recoveryDirectory=str(temporary), cleanupError=str(error))
                    code = code or 1
            elif owned_output:
                summary.update(retentionStatus='RETAINED', output=str(output))
            if code:
                summary['status'] = 'FAIL'
            summary['exitStatus'] = code
            print(json.dumps(summary), flush=True)
        finally:
            if directory_fd is not None:
                os.close(directory_fd)
            for sig, previous in handlers.items():
                signal.signal(sig, previous)
    return code

if __name__ == '__main__':
    raise SystemExit(main())
