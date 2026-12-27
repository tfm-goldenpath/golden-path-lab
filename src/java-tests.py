#!/usr/bin/env python3
"""Bounded Java test container. Fresh copies, no credentials/socket, exact ownership.

Usage: java-tests.py SERVICE FRESH_EVIDENCE_DIRECTORY | cleanup EVIDENCE_DIRECTORY
       java-tests.py cleanup-work EVIDENCE_DIRECTORY
The coordinator owns delivery cleanup; standalone use also cleans on normal signals.
"""
import errno
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
PIN = json.loads((ROOT/'java-toolchain.json').read_text())
# Resolver 2.0.24 ApacheTransporter. Only retry individual transfers inside the
# existing producer deadline. An excessive Retry-After stops that request.
MAVEN_ARGS = ('-B', '-ntp', '--strict-checksums', '-Dmaven.repo.local=/work/repository',
              # Bound parallel transfers per connector and breadth-first descriptor collection separately.
              '-Daether.connector.basic.downstreamThreads=2', '-Daether.dependencyCollector.bf.threads=2',
              '-Daether.transport.http.retryHandler.count=2', '-Daether.transport.http.retryHandler.interval=2000',
              '-Daether.transport.http.retryHandler.intervalMax=10000',
              '-Daether.transport.http.retryHandler.serviceUnavailable=429,502,503,504',
              '-Daether.transport.http.connectTimeout=15000', '-Daether.transport.http.requestTimeout=60000')
spec = importlib.util.spec_from_file_location('reports', ROOT/'java-test-reports.py')
reports = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reports)
spec = importlib.util.spec_from_file_location('java_evidence_lifecycle', ROOT/'evidence-lifecycle.py')
lifecycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lifecycle)


DOCKER_TIMEOUT = 60
STDERR_LIMIT = 16384
STDOUT_LIMIT = 1024**2


class DockerFailure(ValueError):
    """Fixed local vocabulary only. Never retain argv, Docker text or inspect data."""
    def __init__(self, symptom, operation=None, *, receipt_only=False):
        if symptom not in reports.DOCKER_SYMPTOMS or operation not in reports.DOCKER_OPERATIONS:
            operation = None
        if symptom not in reports.DOCKER_SYMPTOMS:
            symptom = 'client-failure'
        super().__init__({'invalid-state': 'Java test process failed state verification',
                          'invalid-identity': 'Refusing foreign or unverified Java test container'}
                         .get(symptom, 'Docker operation failed: ' + symptom))
        self.operation, self.symptom = operation, symptom
        self.receipt_only = receipt_only


def client_output(args):
    """Drain both metadata pipes until EOF under the same deadline, including wait."""
    deadline = time.monotonic() + DOCKER_TIMEOUT
    stdout, tail = bytearray(), bytearray()
    truncated = False
    process = subprocess.Popen(['docker', *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with selectors.DefaultSelector() as selector:
            for stream in (process.stdout, process.stderr):
                selector.register(stream, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired('docker', DOCKER_TIMEOUT)
                for key, _ in selector.select(remaining):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                    elif key.fileobj is process.stdout:
                        if len(stdout) <= STDOUT_LIMIT:
                            stdout.extend(chunk[:STDOUT_LIMIT + 1 - len(stdout)])
                    else:
                        tail.extend(chunk)
                        if len(tail) > STDERR_LIMIT:
                            truncated = True
                            del tail[:-STDERR_LIMIT]
        code = process.wait(timeout=max(0, deadline - time.monotonic()))
    finally:
        primary = sys.exception()
        try:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        except BaseException:
            if primary is None:
                raise
            primary.add_note('Docker metadata client retirement failure')
        finally:
            process.stdout.close()
            process.stderr.close()
    if code:
        if code < 0:
            raise InterruptedError('Docker client interrupted')
        if args[0] == 'create' and '--pull=never' not in args:
            sample = bytes(tail).partition(b'\n')[2] if truncated else bytes(tail)
            try:
                operation, symptom = reports.create_symptom(sample)
            except Exception:
                operation, symptom = 'create', 'client-failure'
            # A failed client has no usable stdout contract. If it also
            # returned data, a CID file alone cannot resolve the conflict.
            raise DockerFailure(symptom, operation, receipt_only=not stdout)
        raise DockerFailure('client-failure')
    if len(stdout) > STDOUT_LIMIT:
        raise DockerFailure('invalid-response')
    return stdout.decode('utf-8').strip()


def docker(*args):
    try:
        return client_output(args)
    except DockerFailure:
        raise
    except subprocess.TimeoutExpired:
        failure = subprocess.TimeoutExpired('docker', DOCKER_TIMEOUT)
    except (InterruptedError, KeyboardInterrupt):
        failure = InterruptedError('Docker client interrupted')
    except PermissionError:
        failure = DockerFailure('permission-denied')
    except (OSError, ValueError, subprocess.SubprocessError):
        failure = DockerFailure('client-unavailable')
    raise failure


def inspect_json(*args):
    def unique(pairs):
        value = dict(pairs)
        if len(pairs) != len(value):
            raise ValueError
        return value

    def reject(_):
        raise ValueError

    raw = docker('inspect', *args)
    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=reject)
    except (ValueError, RecursionError):
        pass
    raise DockerFailure('invalid-response')


def read_cid(path):
    if path.is_symlink():
        raise ValueError('Symlinked Java container receipt')
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise DockerFailure('invalid-identity')
        raw = stream.read(66)
    if not raw:
        raise ValueError('Unconfirmed Java container creation')
    if not re.fullmatch(rb'[a-f0-9]{64}\n?', raw):
        raise DockerFailure('invalid-identity')
    return raw.decode().strip()


def container_id(output, cid=None):
    recorded = read_cid(output/'java-test-container.id')
    if cid is not None and recorded is not None and recorded != cid:
        raise DockerFailure('invalid-identity')
    # This private guard can only veto. Never use it to identify a deletion
    # target. Empty, missing or conflicting receipts cannot close recovery.
    guard = output/'.java-create-pending'
    expected = read_cid(guard)
    if expected is not None and expected != recorded:
        raise DockerFailure('invalid-identity')
    return recorded or cid


def owned_container(output, cid):
    rows = inspect_json(cid)
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise DockerFailure('invalid-response')
    info = rows[0]
    config = info.get('Config')
    if (info.get('Id') != cid or not isinstance(info.get('Image'), str)
            or not re.fullmatch('sha256:[0-9a-f]{64}', info['Image']) or not isinstance(config, dict)
            or not isinstance(config.get('Labels'), dict)
            or config['Labels'].get('goldenpath.java-test') != str(output)
            or config.get('Image') != PIN['builderImage']):
        raise DockerFailure('invalid-identity')
    return info


def cleanup(output, cid=None, creation_attempted=True):
    if not creation_attempted:
        return
    output = Path(output).resolve()
    cid = container_id(output, cid)
    if cid is None:
        if docker('ps', '-aq', '--no-trunc', '--filter', 'label=goldenpath.java-test='+str(output)):
            raise ValueError('Unresolved Java container identity; retain recovery directory')
        return
    if not re.fullmatch('[a-f0-9]{64}', cid):
        raise ValueError('Invalid Java container identity')
    found = docker('ps', '-aq', '--no-trunc', '--filter', 'id='+cid).splitlines()
    if not found:
        return
    if found != [cid]:
        raise ValueError('Ambiguous Java container identity')
    owned_container(output, cid)
    docker('rm', '-f', cid)
    if docker('ps', '-aq', '--no-trunc', '--filter', 'id='+cid):
        raise ValueError('Java producer retirement not confirmed')


def work_parent(output):
    receipt = Path(output)/'evidence-lifecycle.json'
    if receipt.exists() or receipt.is_symlink():
        return Path(lifecycle.inspect(output)['privateDirectory'])
    return Path(tempfile.gettempdir()).resolve(strict=True)


def cleanup_work(output):
    """Explicit delivery recovery; the internal container cleanup precedes collection."""
    output = Path(output).resolve(strict=True)
    cleanup(output)
    receipt = output/'java-test-work.json'
    if not receipt.exists() and not receipt.is_symlink():
        return
    recorded = lifecycle.regular_json(receipt)
    work = Path(recorded['path'])
    allowed = {work_parent(output), Path(tempfile.gettempdir()).resolve(strict=True)}
    retire_work(work, recorded, allowed)


def retire_work(work, recorded, allowed):
    """Retire the known work inode; never recurse into a replacement pathname."""
    if work.parent not in allowed or not re.fullmatch(r'gp-java-test-[a-zA-Z0-9_-]+', work.name):
        raise ValueError('Unowned Java test working directory')
    # Existing /tmp receipts remain recoverable, but names alone never authorize
    # removal. Directory identity, owner and canonical parent must all agree.
    parent = lifecycle.canonical(work.parent)
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            info = os.stat(work.name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return  # A previous successful retirement is idempotent.
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or (info.st_dev, info.st_ino) != (recorded['device'], recorded['inode'])):
            raise ValueError('Java test working directory identity changed')
        root = os.open(work.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        try:
            if not os.path.samestat(info, os.fstat(root)):
                raise ValueError('Java test working directory identity changed')
            if not shutil.rmtree.avoids_symlink_attacks:
                raise ValueError('Safe Java test work retirement is unavailable')
            with os.scandir(root) as entries:
                for entry in entries:
                    if not os.path.samestat(info, os.stat(work.name, dir_fd=fd, follow_symlinks=False)):
                        raise ValueError('Java test working directory identity changed')
                    if entry.is_dir(follow_symlinks=False):
                        shutil.rmtree(entry.name, dir_fd=root)
                    else:
                        os.unlink(entry.name, dir_fd=root)
            if not os.path.samestat(info, os.stat(work.name, dir_fd=fd, follow_symlinks=False)):
                raise ValueError('Java test working directory identity changed')
            os.rmdir(work.name, dir_fd=fd)
        finally:os.close(root)
    finally:
        os.close(fd)


class JavaCapacityError(ValueError):
    """The existing free-space reserve was measured and is insufficient."""


def capacity(output):
    try:
        docker_root = docker('info', '--format', '{{.DockerRootDir}}')
        if not os.path.isabs(docker_root) or any(c in docker_root for c in '\0\r\n'):
            raise DockerFailure('invalid-response')
    except BaseException as error:
        error.operation = 'docker-info'
        raise
    try:
        for place, gib in ((docker_root, 10), (output, 3.5), (tempfile.gettempdir(), 5)):
            if shutil.disk_usage(place).free < gib*1024**3:
                raise JavaCapacityError('Insufficient Java test capacity')
    except InterruptedError:
        raise
    except OSError:
        pass
    else:
        return
    raise DockerFailure('measurement-unavailable', 'capacity')



# Bounds for this single-module starter, including Maven's resolved artifacts.
MAX_ENTRIES = 10000
MAX_DEPTH = 32
MAX_FILE_BYTES = 64 * 1024**2
MAX_ARTIFACT_BYTES = 512 * 1024**2
MAX_REPORT_FILE_BYTES = 4 * 1024**2
MAX_REPORT_BYTES = 16 * 1024**2


class UnsafeJavaOutput(ValueError):
    """The owned output identity or type is unsuitable for reading/writing."""


class RejectedQualityEntry(UnsafeJavaOutput):
    """One rejected entry in an otherwise complete, retired quality scan."""
    def __init__(self, kind, path):
        super().__init__('Rejected Java quality output: ' + kind)
        self.observation = {'kind': kind, 'pathSha256': hashlib.sha256(os.fsencode(path)).hexdigest()}


def collect(work, output, quality_limit=None, diagnostic_reports=None):
    """Read only retired producer output, using descriptor-relative no-follow IO.

    Every generated entry is checked, including unselected files. Opened objects
    must match the checked inode/type; nonblocking opens cannot hang on a FIFO
    swapped into a regular file's place. No path resolution followed by open.
    """
    artifacts = []
    totals = {'entries': 0, 'artifacts': 0, 'reports': 0, 'quality': 0, 'work': 0}
    quality_files = []
    rejected = []
    destination = output/'java-test-reports'
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def checked_open(parent, name, before, flags):
        fd = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_mode) != (after.st_dev, after.st_ino, after.st_mode):
            os.close(fd)
            raise UnsafeJavaOutput('Generated entry changed during open: '+name)
        return fd

    def walk(fd, relative, depth):
        if depth > MAX_DEPTH:
            raise ValueError('Java generated directory depth limit exceeded')
        with os.scandir(fd) as entries:
            for entry in entries:
                totals['entries'] += 1
                if totals['entries'] > MAX_ENTRIES:
                    raise ValueError('Java generated entry count limit exceeded')
                name = entry.name
                path = relative/name
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    child = checked_open(fd, name, info, directory_flags)
                    try:
                        if quality_limit is not None and str(path) == 'service/target/jacoco.exec':
                            rejected.append(RejectedQualityEntry('execution-data-directory', path))
                        walk(child, path, depth+1)
                    finally:
                        os.close(child)
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    report = path.is_relative_to('service/target/surefire-reports')
                    artifact = path.suffix in ('.jar', '.pom')
                    quality = quality_limit is not None and (
                        path.is_relative_to('service/src') or
                        str(path) in ('service/pom.xml', 'service/Dockerfile', 'service/.dockerignore',
                                      'service/quality-gate.json', 'service/target/jacoco.exec') or
                        path.is_relative_to('service/target/classes') or
                        path.is_relative_to('service/target/test-classes') or
                        path.is_relative_to('report-input') or path.is_relative_to('report'))
                    if quality_limit is not None:
                        totals['work'] += info.st_size
                        if info.st_size > MAX_FILE_BYTES or totals['work'] > MAX_ARTIFACT_BYTES:
                            raise ValueError('Java quality working output byte limit exceeded')
                    if not (report or artifact or quality):
                        continue
                    limit = MAX_REPORT_FILE_BYTES if report else min(MAX_FILE_BYTES, quality_limit) if quality else MAX_FILE_BYTES
                    if info.st_size > limit:
                        raise ValueError('Java generated file size limit exceeded: '+str(path))
                    source = checked_open(fd, name, info, os.O_RDONLY)
                    try:
                        # Validate the opened object, never infer its type from a suffix.
                        opened = os.fstat(source)
                        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
                            raise UnsafeJavaOutput('Nonregular Java generated file: '+str(path))
                        hasher, chunks, size = hashlib.sha256(), [], 0
                        while chunk := os.read(source, 1024*1024):
                            size += len(chunk)
                            if size > limit:
                                raise ValueError('Java generated file size limit exceeded: '+str(path))
                            for selected, key, maximum in ((report, 'reports', MAX_REPORT_BYTES),
                                                          (artifact, 'artifacts', MAX_ARTIFACT_BYTES),
                                                          (quality, 'quality', quality_limit)):
                                if selected:
                                    totals[key] += len(chunk)
                                    if totals[key] > maximum:
                                        raise ValueError('Java generated '+key+' byte limit exceeded')
                            hasher.update(chunk)
                            if report or quality:
                                chunks.append(chunk)
                        final = os.fstat(source)
                        if (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns) != (final.st_size, final.st_mtime_ns, final.st_ctime_ns):
                            raise UnsafeJavaOutput('Java generated file changed while reading: '+str(path))
                    finally:
                        os.close(source)
                    if report:
                        if (diagnostic_reports is not None
                                and path.parent == Path('service/target/surefire-reports')
                                and path.name.startswith('TEST-') and path.suffix == '.xml'):
                            diagnostic_reports.append((info.st_mtime_ns, b''.join(chunks)))
                        target = destination/path.relative_to('service/target/surefire-reports')
                        target.parent.mkdir(parents=True, exist_ok=True)
                        # Evidence is outside the producer mount, initially absent.
                        with target.open('xb') as retained:
                            for chunk in chunks:
                                retained.write(chunk)
                            retained.flush()
                            os.utime(retained.fileno(), ns=(info.st_atime_ns, info.st_mtime_ns))
                    if artifact:
                        artifacts.append({'path': str(path), 'sha256': hasher.hexdigest()})
                    if quality:
                        target = output/'java-quality-files'/path
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with target.open('xb') as retained:
                            for chunk in chunks:
                                retained.write(chunk)
                            retained.flush()
                            os.utime(retained.fileno(), ns=(info.st_atime_ns, info.st_mtime_ns))
                        quality_files.append({'path':str(path), 'sha256':hasher.hexdigest(),
                                              'bytes':size, 'mode':oct(info.st_mode & 0o777)[2:],
                                              'mtimeNs':info.st_mtime_ns})
                elif (quality_limit is not None and stat.S_ISLNK(info.st_mode)
                      and path.parent == Path('service/target/surefire-reports')):
                    # Never open a link. Finish checking the other entries so the
                    # original Surefire reports are available in any walk order.
                    rejected.append(RejectedQualityEntry('report-symlink', path))
                else:
                    raise UnsafeJavaOutput('Unsafe Java generated entry (link or nonregular): '+str(path))
                if len(rejected) > 1:
                    raise UnsafeJavaOutput('Multiple rejected Java quality entries')

    root = os.open(work, directory_flags)
    try:
        for parts in (((),) if quality_limit is not None else (('repository',), ('service', 'target'))):
            fd = os.dup(root)
            try:
                for part in parts:
                    try:
                        info = os.stat(part, dir_fd=fd, follow_symlinks=False)
                    except FileNotFoundError:
                        break
                    if not stat.S_ISDIR(info.st_mode):
                        raise UnsafeJavaOutput('Unsafe Java generated directory: '+part)
                    child = checked_open(fd, part, info, directory_flags)
                    os.close(fd)
                    fd = child
                else:
                    walk(fd, Path(*parts), 0)
            finally:
                os.close(fd)
    finally:
        os.close(root)
    (output/'java-build-artifacts.json').write_text(json.dumps(sorted(artifacts, key=lambda x: x['path']), indent=2)+'\n')
    if quality_limit is not None:
        (output/'java-quality-files.json').write_text(json.dumps(sorted(quality_files, key=lambda x: x['path']), indent=2)+'\n')
    if rejected:
        raise rejected[0]
    return quality_files


def bounded_client(cid, log, work, output, limits):
    """Bound the Docker client; execute() independently retires its producer."""
    spec = importlib.util.spec_from_file_location('quality_monitor', ROOT/'quality-runner.py')
    monitor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(monitor)
    identity, start, size = work.lstat(), time.monotonic(), 0
    process = subprocess.Popen(['docker', 'start', '-a', cid], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, start_new_session=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                if time.monotonic()-start > limits['timeoutSeconds']:
                    raise TimeoutError('Java quality producer timeout')
                monitor.monitor(work, output, MAX_ARTIFACT_BYTES, identity, entry_limit=MAX_ENTRIES)
                for key, _ in selector.select(.1):
                    chunk = os.read(key.fileobj.fileno(), 65536)
                    if not chunk:
                        selector.unregister(key.fileobj); continue
                    size += len(chunk)
                    if size > limits['maxOutputBytes']:
                        raise ValueError('Java quality process output byte limit exceeded')
                    log.write(chunk); log.flush()
            return process.wait(timeout=max(.1, limits['timeoutSeconds']-(time.monotonic()-start)))
    finally:
        primary = sys.exception()
        # Do not leave an attached Docker client behind when monitoring fails.
        try:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
        except BaseException as error:
            if primary is None: raise
            primary.add_note('Docker client retirement failure')
        finally:
            try:
                process.stdout.close()
            except BaseException as error:
                if primary is None: raise
                primary.add_note('Docker client pipe cleanup failure')


def checked_log(output, observation):
    descriptor = observation.get('logFd')
    if descriptor is None:
        return None
    opened = os.fstat(descriptor)
    named = (output/'unit-tests.log').lstat()
    if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or opened.st_uid != os.getuid()
            or not stat.S_ISREG(named.st_mode) or named.st_nlink != 1
            or (opened.st_dev, opened.st_ino) != (named.st_dev, named.st_ino)):
        raise UnsafeJavaOutput('Unsafe Java process log identity')
    return descriptor


def log_digest(descriptor):
    before = os.fstat(descriptor)
    digest, position = hashlib.sha256(), 0
    while chunk := os.pread(descriptor, 1024*1024, position):
        digest.update(chunk); position += len(chunk)
    after = os.fstat(descriptor)
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise UnsafeJavaOutput('Java process log changed during verification')
    return digest.hexdigest()


def process_state(cid):
    state = inspect_json('--format', '{{json .State}}', cid)
    if (not isinstance(state, dict) or type(state.get('ExitCode')) is not int
            or not 0 <= state['ExitCode'] <= 255 or type(state.get('OOMKilled')) is not bool
            or state.get('Running') is not False or state.get('Error') != ''
            or state.get('Status') != 'exited' or not isinstance(state.get('StartedAt'), str)
            or not re.fullmatch(r'[1-9][0-9]{3}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z', state['StartedAt'])):
        raise DockerFailure('invalid-state')
    try:
        datetime.fromisoformat(state['StartedAt'])
    except ValueError:
        pass
    else:
        return {key: state[key] for key in ('ExitCode', 'Running', 'OOMKilled', 'Error')}
    raise DockerFailure('invalid-state')


def observe_process(cid, client_status, output, limits, observed, errors):
    """Keep the attached client, process and state receipt outcomes separate."""
    observed.update(operation='state-inspect', category='process-state-error',
                    reason='Java process exit could not be verified')
    try:
        state = process_state(cid)
    except BaseException as error:
        if not client_status:
            raise
        # The attach client failed first. A failed state lookup cannot
        # turn its code into a process result or replace the first error.
        observed.update(operation='start', symptom='client-failure',
                        reason='Docker client failed and process exit could not be verified')
        errors.append(('execution', ValueError('Docker client failed with exit status '+str(client_status))))
        errors.append(('state inspection', error))
        return client_status
    observed.update(processExitCode=state['ExitCode'], operation='start', category='unknown')
    status = state['ExitCode'] or client_status or int(state['OOMKilled'])
    if state['OOMKilled']:
        observed.update(category='out-of-memory', reason='Docker reported the Java producer was OOM-killed')
    elif state['ExitCode']:
        observed.update(reason='Java process exited unsuccessfully', allowProcessDiagnostic=True)
    elif client_status:
        observed.update(symptom='client-failure', reason='Attached Docker client failed')
    if status:
        if state['ExitCode']:
            failure = 'Java test process failed with exit status ' + str(state['ExitCode'])
        elif state['OOMKilled']:
            failure = 'Java test process failed after OOM kill'
        else:
            failure = 'Docker client failed with exit status ' + str(client_status)
        errors.append(('execution', ValueError(failure)))
    if limits:
        try:
            (output/'process-state.json').write_text(json.dumps(state, indent=2)+'\n')
        except BaseException as error:
            errors.append(('exit receipt', error))
    return status


def execute(work, output, argv, limits=None, mounts=(), workdir='/work/service', observation=None):
    """One pinned Java producer, always retired before callers inspect outputs.

    argv/mounts come only from the two fixed engine adapters, never consumer hooks.
    Ordinary test behavior is unchanged when limits is None.
    """
    status, cid, retired, errors = 1, None, False, []
    marker = None
    started = time.time_ns()
    observed = observation if observation is not None else {}
    observed.update(processExitCode=None, phase='preparation', category='preparation-failure',
                    reason='Java producer preparation did not complete', operation='create')
    try:
        extra = [arg for source, destination in mounts
                 for arg in ('--mount', 'type=bind,src='+str(source)+',dst='+destination+',readonly')]
        pending = output/'.java-create-pending'
        # A late daemon response without a CID must also block the wrapper's
        # separate recovery pass. A marker never authorizes removal.
        marker = os.open(pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        observed['creationAttempted'] = True
        cid = docker('create', '--cidfile', str(output/'java-test-container.id'),
                     '--label', 'goldenpath.java-test='+str(output), '--platform', 'linux/amd64',
                     '--cpus', '2', '--memory', '1g', '--memory-swap', '1g', '--pids-limit', '128',
                     '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--read-only',
                     '--user', str(os.getuid())+':'+str(os.getgid()),
                     '--tmpfs', '/tmp:rw,nosuid,nodev,size=128m',
                     '--mount', 'type=bind,src='+str(work)+',dst=/work', '--workdir', workdir,
                     '--env', 'MAVEN_OPTS=-Xmx256m -XX:ActiveProcessorCount=2 -Duser.home=/work',
                     *extra, '--entrypoint', argv[0], PIN['builderImage'], *argv[1:])
        if not re.fullmatch('[a-f0-9]{64}', cid):
            raise DockerFailure('invalid-identity')
        os.write(marker, cid.encode('ascii'))
        if container_id(output) != cid:
            raise DockerFailure('invalid-identity')
        observed.update(operation='initial-inspect', reason='Java container identity could not be verified')
        info = owned_container(output, cid)
        observed.update(operation='prepare-output', reason='Java producer output could not be prepared')
        (output/'java-test-container.json').write_text(json.dumps({
            'id':cid, 'image':info['Image'], 'reference':PIN['builderImage'],
            'cpus':2, 'memoryBytes':1073741824, 'owner':str(output)}, indent=2)+'\n')
        descriptor = os.open(output/'unit-tests.log', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(descriptor, 'wb') as log:
            if observation is not None:
                observation['logFd'] = os.dup(descriptor)
                checked_log(output, observation)
            observed.update(phase='execution', operation='start', category='unknown',
                            reason='Java process execution did not complete')
            if limits:
                client_status = bounded_client(cid, log, work, output, limits)
            else:
                client_status = subprocess.run(['docker', 'start', '-a', cid], stdout=log,
                                               stderr=subprocess.STDOUT, timeout=900).returncode
        status = observe_process(cid, client_status, output, limits, observed, errors)
    except BaseException as error:
        if isinstance(error, DockerFailure):
            operation = error.operation or observed['operation']
            observed.update(operation=operation)
            if operation == 'image-acquisition':
                observed.update(reason='Docker reported a failure acquiring the Java builder during create')
            elif operation == 'create':
                observed.update(reason='Docker could not create the Java container')
        if isinstance(error, subprocess.TimeoutExpired):
            error.cmd, error.output, error.stderr = 'docker', None, None
            error.args = ('docker', error.timeout)
        if isinstance(error, (UnsafeJavaOutput, FileExistsError)):
            observed.update(category='unsafe-output', reason='Java process output could not be opened safely')
        elif observed['operation'] == 'start' and not isinstance(error, (
                subprocess.TimeoutExpired, TimeoutError, InterruptedError, KeyboardInterrupt)):
            observed.update(symptom='client-failure')
        errors.append(('execution', error))
    finally:
        try:
            if marker is not None:
                # A failed create can still leave a real, verifiable receipt.
                # An exit code or empty listing never proves daemon completion.
                if cid is None and isinstance(errors[0][1], DockerFailure) and errors[0][1].receipt_only:
                    recorded = read_cid(output/'java-test-container.id')
                    if recorded:
                        os.write(marker, recorded.encode('ascii'))
                if not os.path.samestat(os.fstat(marker), pending.lstat()):
                    raise ValueError('Java creation marker identity changed')
                cleanup(output, cid=cid, creation_attempted=True)
                if not os.path.samestat(os.fstat(marker), pending.lstat()):
                    raise ValueError('Java creation marker identity changed')
                pending.unlink()
                retired = True
        except BaseException as error:
            errors.append(('cleanup', error))
        finally:
            if marker is not None:
                try:
                    os.close(marker)
                except OSError as error:
                    errors.append(('cleanup', error))
    return status, started, time.time_ns(), retired, errors


def failure_diagnostic(stage, error, observed):
    if isinstance(error, (subprocess.TimeoutExpired, TimeoutError, InterruptedError, KeyboardInterrupt)):
        interrupted = isinstance(error, (InterruptedError, KeyboardInterrupt))
        phase = {'execution': observed.get('phase', 'execution'), 'validation/receipt':'verification',
                 'exit receipt':'collection', 'working directory cleanup':'cleanup'}.get(stage, stage)
        return dict(phase=phase,
                    category='interrupted' if interrupted else 'timeout',
                    reason='Java producer operation was interrupted' if interrupted else 'Java producer operation timed out')
    if stage == 'execution':
        return {key: observed.get(key, fallback) for key, fallback in (
            ('phase', 'execution'), ('category', 'unknown'),
            ('reason', 'Java execution failed; diagnostic evidence unavailable'))}
    if isinstance(error, UnsafeJavaOutput):
        return {'phase': stage if stage in ('preparation', 'collection') else 'verification',
                'category': 'unsafe-output', 'reason': 'Java output identity or type was unsafe'}
    if stage == 'preparation' and isinstance(error, JavaCapacityError):
        return {'phase': 'preparation', 'category': 'insufficient-capacity',
                'reason': 'Java test free-space reserve was measured and is insufficient'}
    if stage == 'preparation' and observed.get('operation') in ('docker-info', 'capacity'):
        return {'phase': 'preparation', 'category': 'capacity-unavailable',
                'reason': 'Java test free-space reserve could not be measured'}
    if stage == 'validation/receipt':
        if type(error) is ValueError and error.args == ('Missing Surefire reports',):
            return {'phase': 'verification', 'category': 'missing-report', 'reason': 'No Surefire XML report was collected'}
        if isinstance(error, reports.ET.ParseError):
            return {'phase': 'verification', 'category': 'invalid-report', 'reason': 'Surefire XML was malformed or truncated'}
        if type(error) is ValueError:
            return {'phase': 'verification', 'category': 'invalid-report', 'reason': 'Java report structure, freshness or results were invalid'}
    phase, category, reason = {
        'preparation': ('preparation', 'preparation-failure', 'Java test preparation did not complete'),
        'collection': ('collection', 'collection-failure', 'Java output collection did not complete safely'),
        'exit receipt': ('collection', 'collection-failure', 'Java process exit receipt could not be recorded'),
        'validation/receipt': ('verification', 'verification-failure', 'Java reports or result receipt could not be verified'),
        'cleanup': ('cleanup', 'cleanup-failure', 'Java producer retirement could not be confirmed'),
        'working directory cleanup': ('cleanup', 'cleanup-failure', 'Java working directory retirement did not complete'),
    }.get(stage, ('execution', 'unknown', 'Java execution failed; diagnostic evidence unavailable'))
    return {'phase': phase, 'category': category, 'reason': reason}


def emit_summary(summary, *, annotation=False):
    # JSON keeps embedded line breaks inert. The optional Actions annotation
    # deliberately excludes report/log excerpts and any arbitrary exception text.
    print('Java test summary '+json.dumps(summary, ensure_ascii=True), file=sys.stderr)
    if annotation and summary['commandExitCode'] and os.environ.get('GITHUB_ACTIONS') == 'true':
        allowed = ('phase', 'category', 'operation', 'symptom', 'reason', 'processExitCode', 'commandExitCode',
                   'cleanup', 'temporaries', 'collection', 'diagnostic', 'executionId', 'revision', 'ciRunId', 'ciRunAttempt')
        message = json.dumps({key: summary[key] for key in allowed if key in summary}, ensure_ascii=True)
        escaped = message.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print('::error title=Java test summary::'+escaped)


def safe_failure_diagnostic(stage, error, observed):
    try:
        value = failure_diagnostic(stage, error, observed)
        if not isinstance(value, dict) or not all(isinstance(value.get(key), str) for key in ('phase', 'category', 'reason')):
            raise ValueError('Invalid Java failure diagnostic')
        return value, True
    except BaseException:
        return {'phase': 'execution', 'category': 'unknown',
                'reason': 'Java command failed; diagnostic evidence unavailable'}, False


def error_message(stage, error):
    """Error receipts and notes must not echo command lines, paths or arbitrary text."""
    if isinstance(error, DockerFailure):
        return str(error)
    if isinstance(error, UnsafeJavaOutput):
        return 'Unsafe Java generated entry or output'
    if isinstance(error, subprocess.TimeoutExpired):
        return 'Docker client timed out'
    if isinstance(error, TimeoutError):
        return 'Java producer primary timeout'
    if isinstance(error, InterruptedError):
        return 'Java producer interrupted'
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return 'ENOSPC'
    if (type(error) is ValueError and error.args and isinstance(error.args[0], str)
            and re.fullmatch(r'(?:Java test process|Docker client) failed with exit status -?[0-9]{1,3}', error.args[0])):
        return error.args[0]
    if stage == 'collection':
        return 'Java collection or artifact hash failure'
    return 'Java producer retirement failure' if 'cleanup' in stage else 'Java producer operation failed'


def container_fields(stage, error, observed):
    if 'cleanup' in stage:
        fields = {'operation':'cleanup'}
    elif stage in ('execution', 'preparation'):
        fields = {k:observed[k] for k in ('operation', 'symptom') if k in observed}
    else:
        return {}
    if isinstance(error, DockerFailure):
        fields['symptom'] = error.symptom
    try:
        return reports.project_container(fields)
    except BaseException:
        return {}


def run(service, output, *, actions_annotation=False, meter=None):
    errors, observed, diagnostic_reports = [], {}, []
    work, started, work_record = None, None, None
    status, retired, collected, work_removed, receipt_ready = 1, False, False, False, False
    try:
        service, output = Path(service).resolve(), Path(output).resolve()
        # The parent delivery may already have other evidence; never overwrite tests.
        output.mkdir(parents=True, exist_ok=True)
        for file in [service, *service.rglob('*')]:
            if file.is_symlink():
                raise UnsafeJavaOutput('Symlink in Java test input')
        if (service/'pom.xml').read_bytes() != (ROOT.parent/'templates/java-http/service/pom.xml').read_bytes():
            raise ValueError('Unsupported Java POM')
        if any((output/n).exists() or (output/n).is_symlink() for n in (
                'java-test-container.id', '.java-create-pending', 'java-tests.json', 'java-tests.json.partial',
                'java-test-reports', 'java-build-artifacts.json', 'java-test-work.json', 'unit-tests.log')):
            raise UnsafeJavaOutput('Fresh Java test evidence required')
        try:capacity(output)  # Before the builder image can be pulled.
        except BaseException as error:
            observed['operation'] = 'docker-info' if getattr(error, 'operation', None) == 'docker-info' else 'capacity'
            raise
        work = Path(tempfile.mkdtemp(prefix='gp-java-test-', dir=work_parent(output)))
        work_record = {'path': str(work), 'device': work.stat().st_dev, 'inode': work.stat().st_ino}
        if work.is_relative_to(output) or output.is_relative_to(work):
            work.rmdir(); work_removed = True
            raise ValueError('Java working and evidence directories must be separate')
    except BaseException as error:
        errors.append(('preparation', error))
    if not errors:
        try:
            (output/'java-test-work.json').write_text(json.dumps(work_record)+'\n')
            app = work/'service'
            app.mkdir()
            shutil.copy2(service/'pom.xml', app/'pom.xml')
            shutil.copytree(service/'src', app/'src', symlinks=False)
            (work/'.started').touch()
            started = (work/'.started').stat().st_mtime_ns
            argv = ['mvn', *MAVEN_ARGS, 'verify']
            if meter is not None:
                # The trusted CI adapter can prefix this one invocation. No consumer hook.
                try:
                    argv = [*meter.prepare(work), *argv]
                except Exception:
                    pass  # Observation setup cannot prevent the original command.
            status, _, _, retired, execution_errors = execute(work, output, argv, observation=observed)
            errors.extend(execution_errors)
        except BaseException as error:
            errors.append(('preparation' if not observed else 'execution', error))
            # Preparation may fail before execute() owns retirement.
            try:
                cleanup(output, cid=None, creation_attempted=bool(observed))
                retired = True
            except BaseException as cleanup_error:
                errors.append(('cleanup', cleanup_error))
    if meter is not None:
        try:
            meter.capture(retired)
        except KeyboardInterrupt as error:
            errors.append(('execution', error))
        except Exception:
            pass  # Failed observations are reported separately after work retirement.
    if retired:
        try:
            (output/'java-test-exit.txt').write_text(str(status)+'\n')
        except BaseException as error:
            errors.append(('exit receipt', error))
        try:
            if any(stage == 'execution' for stage, _ in errors):
                collect(work, output, diagnostic_reports=diagnostic_reports)
            else:
                collect(work, output)
            collected = True
        except BaseException as error:
            errors.append(('collection', error))
    log_fd = None
    if retired and collected and observed.get('logFd') is not None:
        try:
            log_fd = checked_log(output, observed)
        except BaseException as error:
            errors.append(('validation/receipt', error))
    if not errors:
        try:
            receipt = reports.validate(output/'java-test-reports', started, status)
            if log_fd is None:raise UnsafeJavaOutput('Missing owned Java process log')
            receipt.update(logSha256=log_digest(log_fd),
                           artifactsSha256=reports.digest(output/'java-build-artifacts.json'),
                           toolchain=PIN)
            partial = output/'java-tests.json.partial'
            partial.write_text(json.dumps(receipt, indent=2)+'\n')
            receipt_ready = True
        except BaseException as error:
            errors.append(('validation/receipt', error))
    diagnostic = None
    if errors:
        diagnostic, diagnostic_available = safe_failure_diagnostic(*errors[0], observed)
        if (diagnostic_available and errors[0][0] == 'execution' and diagnostic['category'] == 'unknown' and observed.get('allowProcessDiagnostic')
                and retired and collected):
            try:
                diagnostic = reports.process_diagnostic(diagnostic_reports, started, log_fd)
                if (not isinstance(diagnostic, dict) or not all(isinstance(diagnostic.get(k), str)
                        for k in ('phase', 'category', 'reason'))):
                    raise ValueError('Invalid diagnostic result')
                diagnostic = {key: diagnostic[key] for key in ('phase', 'category', 'reason', 'diagnostic', 'truncated') if key in diagnostic}
            except BaseException:
                diagnostic = {'phase': 'execution', 'category': 'unknown',
                              'reason': 'Java execution failed; diagnostic evidence unavailable'}
    # Emit the bounded diagnosis while originals still exist. The final summary
    # follows retirement and reports its actual outcome without predicting it.
    if diagnostic is not None and retired and collected:
        try:
            print('Java test diagnostic '+json.dumps(diagnostic, ensure_ascii=True), file=sys.stderr)
        except BaseException:pass
    if retired and collected:
        try:
            retire_work(work, work_record, {work.parent})
            work_removed = True
        except BaseException as error:
            errors.append(('working directory cleanup', error))
            if diagnostic is None:diagnostic, _ = safe_failure_diagnostic(*errors[0], observed)
    if receipt_ready and not errors:
        try:partial.replace(output/'java-tests.json')
        except BaseException as error:
            errors.append(('validation/receipt', error))
            diagnostic, _ = safe_failure_diagnostic(*errors[0], observed)
    if observed.get('logFd') is not None:
        try:os.close(observed['logFd'])
        except OSError:pass
    if errors:
        if work is not None:
            try:
                # Preserve the existing receipt's public ValueError type; the
                # new summary carries the more specific safe classification.
                diagnostics = [{'stage': stage, 'type': 'ValueError' if isinstance(error, (UnsafeJavaOutput, JavaCapacityError)) else type(error).__name__, 'message': error_message(stage, error)}
                               for stage, error in errors]
                descriptor = os.open(output/'java-test-errors.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
                with os.fdopen(descriptor, 'w') as stream:
                    json.dump(diagnostics, stream, indent=2); stream.write('\n')
            except BaseException:
                pass  # ENOSPC must not replace the original failure.
    summary = diagnostic or {'phase': 'tests', 'category': 'success', 'reason': 'Java tests passed'}
    if errors:
        summary.update(container_fields(*errors[0], observed))
    if work is None:
        temporaries = 'not-created'
    elif work_removed:
        temporaries = 'retired'
    else:
        temporaries = 'recovery-pending'
    if work is None or (work_removed and not observed.get('creationAttempted')):
        cleanup_status = 'not-required'
    elif not retired or any(stage in ('cleanup', 'working directory cleanup') for stage, _ in errors):
        cleanup_status = 'pending'
    else:
        cleanup_status = 'complete'
    if collected:
        collection_status = 'complete'
    elif any(stage == 'collection' for stage, _ in errors):
        collection_status = 'failed'
    else:
        collection_status = 'not-executed'
    summary.update(processExitCode=observed.get('processExitCode'), commandExitCode=1 if errors else 0,
                   cleanup=cleanup_status, temporaries=temporaries, collection=collection_status)
    if work is not None:summary['executionId'] = work.name
    revision = os.environ.get('GITHUB_SHA', '')
    if re.fullmatch(r'[a-fA-F0-9]{40}', revision):summary['revision'] = revision.lower()
    for key, name in (('ciRunId', 'GITHUB_RUN_ID'), ('ciRunAttempt', 'GITHUB_RUN_ATTEMPT')):
        value = os.environ.get(name, '')
        if re.fullmatch(r'[1-9][0-9]{0,19}', value):summary[key] = value
    try:emit_summary(summary, annotation=actions_annotation)
    except BaseException:pass  # Diagnostic output never suppresses cleanup or the primary failure.
    if meter is not None:
        try:
            meter.publish(summary)
        except KeyboardInterrupt:
            if not errors:
                raise
        except Exception:
            pass  # Do not replace the first failure or change the exit status.
    if errors:
        primary = errors[0][1]
        for stage, error in errors[1:]:
            try:primary.add_note(stage+': '+error_message(stage, error))
            except BaseException:pass
        raise primary


def main(argv=None, *, meter=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] not in ('cleanup', 'cleanup-work'):
        try:
            run(*argv, actions_annotation=True, meter=meter)
            return 0
        except BaseException:
            return 1  # run preserves the primary for API callers; the CLI prints no traceback.
    try:
        if len(argv) != 2 or argv[0] not in ('cleanup', 'cleanup-work'):
            raise ValueError('Invalid Java test invocation')
        (cleanup_work if argv[0] == 'cleanup-work' else cleanup)(argv[1])
        return 0
    except BaseException:
        summary = {'phase': 'cleanup' if argv[:1] in (['cleanup'], ['cleanup-work']) else 'preparation',
                   'category': 'cleanup-failure' if argv[:1] in (['cleanup'], ['cleanup-work']) else 'preparation-failure',
                   'reason': 'Java command could not complete safely', 'processExitCode': None, 'commandExitCode': 1,
                   'cleanup': 'pending', 'temporaries': 'recovery-pending', 'collection': 'not-executed'}
        if summary['phase'] == 'cleanup':
            summary['operation'] = 'cleanup'
        try:emit_summary(summary, annotation=True)
        except BaseException:pass
        return 1


if __name__ == '__main__':
    # Selectors treat InterruptedError as an empty poll. KeyboardInterrupt
    # crosses that boundary and is handled by the normal retirement path.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    signal.signal(signal.SIGINT, signal.default_int_handler)
    sys.exit(main())
