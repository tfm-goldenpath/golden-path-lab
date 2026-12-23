#!/usr/bin/env python3
"""Bounded Java test container. Fresh copies, no credentials/socket, exact ownership.

Usage: java-tests.py SERVICE FRESH_EVIDENCE_DIRECTORY | cleanup EVIDENCE_DIRECTORY
       java-tests.py cleanup-work EVIDENCE_DIRECTORY
The coordinator owns delivery cleanup; standalone use also cleans on normal signals.
"""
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


def docker(*args):
    # Daemon/client stderr is untrusted build-adjacent data, not a CLI diagnostic.
    return subprocess.check_output(['docker', *args], text=True, stderr=subprocess.DEVNULL, timeout=60).strip()


def cleanup(output, cid=None, creation_attempted=True):
    output = Path(output).resolve()
    cidfile = output/'java-test-container.id'
    if cidfile.is_symlink():
        raise ValueError('Symlinked Java container receipt')
    if cidfile.exists():
        recorded = cidfile.read_text().strip()
        if cid is not None and recorded != cid:
            raise ValueError('Mismatched Java container receipt')
        cid = recorded
    if cid is None:
        # A create client can fail after the daemon has created the container.
        # A label can establish absence, but cannot authorize deletion by itself.
        if creation_attempted and docker('ps', '-aq', '--no-trunc', '--filter',
                                         'label=goldenpath.java-test='+str(output)):
            raise ValueError('Unresolved Java container identity; retain recovery directory')
        return
    if not re.fullmatch('[a-f0-9]{64}', cid):
        raise ValueError('Invalid Java container identity')
    # Listing failure is not confirmed absence.
    found = docker('ps', '-aq', '--no-trunc', '--filter', 'id='+cid).splitlines()
    if not found:
        return
    if found != [cid]:
        raise ValueError('Ambiguous Java container identity')
    info = json.loads(docker('inspect', cid))[0]
    if (info['Id'] != cid or info['Config']['Labels'].get('goldenpath.java-test') != str(output)
            or info['Config']['Image'] != PIN['builderImage']):
        raise ValueError('Refusing foreign Java test container')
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
    docker_root = docker('info', '--format', '{{.DockerRootDir}}')
    for place, gib in ((docker_root, 10), (output, 3.5), (tempfile.gettempdir(), 5)):
        if shutil.disk_usage(place).free < gib*1024**3:
            raise JavaCapacityError('Insufficient Java test capacity at '+str(place)+': need '+str(gib)+' GiB free')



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
            primary.add_note('Docker client retirement: '+str(error))
        finally:
            try:
                process.stdout.close()
            except BaseException as error:
                if primary is None: raise
                primary.add_note('Docker client pipe cleanup: '+str(error))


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


def execute(work, output, argv, limits=None, mounts=(), workdir='/work/service', observation=None):
    """One pinned Java producer, always retired before callers inspect outputs.

    argv/mounts come only from the two fixed engine adapters, never consumer hooks.
    Ordinary test behavior is unchanged when limits is None.
    """
    status, cid, retired, errors = 1, None, False, []
    started = time.time_ns()
    observed = observation if observation is not None else {}
    observed.update(processExitCode=None, phase='preparation', category='preparation-failure',
                    reason='Java producer preparation did not complete', creationAttempted=True)
    try:
        extra = [arg for source, destination in mounts
                 for arg in ('--mount', 'type=bind,src='+str(source)+',dst='+destination+',readonly')]
        cid = docker('create', '--cidfile', str(output/'java-test-container.id'),
                     '--label', 'goldenpath.java-test='+str(output), '--platform', 'linux/amd64',
                     '--cpus', '2', '--memory', '1g', '--memory-swap', '1g', '--pids-limit', '128',
                     '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--read-only',
                     '--user', str(os.getuid())+':'+str(os.getgid()),
                     '--tmpfs', '/tmp:rw,nosuid,nodev,size=128m',
                     '--mount', 'type=bind,src='+str(work)+',dst=/work', '--workdir', workdir,
                     '--env', 'MAVEN_OPTS=-Xmx256m -XX:ActiveProcessorCount=2 -Duser.home=/work',
                     *extra, '--entrypoint', argv[0], PIN['builderImage'], *argv[1:])
        info = json.loads(docker('inspect', cid))[0]
        (output/'java-test-container.json').write_text(json.dumps({
            'id':cid, 'image':info['Image'], 'reference':PIN['builderImage'],
            'cpus':2, 'memoryBytes':1073741824, 'owner':str(output)}, indent=2)+'\n')
        descriptor = os.open(output/'unit-tests.log', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(descriptor, 'wb') as log:
            if observation is not None:
                observation['logFd'] = os.dup(descriptor)
                checked_log(output, observation)
            observed.update(phase='execution', category='unknown', reason='Java process execution did not complete')
            if limits:
                client_status = bounded_client(cid, log, work, output, limits)
            else:
                client_status = subprocess.run(['docker', 'start', '-a', cid], stdout=log,
                                               stderr=subprocess.STDOUT, timeout=900).returncode
        state = json.loads(docker('inspect', '--format', '{{json .State}}', cid))
        if type(state.get('ExitCode')) is int and not state['Running'] and not state['Error']:
            observed['processExitCode'] = state['ExitCode']
        status = client_status or state['ExitCode'] or (1 if state['OOMKilled'] or state['Running'] or state['Error'] else 0)
        if state['OOMKilled']:
            observed.update(category='out-of-memory', reason='Docker reported the Java producer was OOM-killed')
        elif state['Running'] or state['Error']:
            observed.update(category='process-state-error', reason='Docker reported an incomplete or erroneous Java process state')
        elif status:
            observed.update(reason='Java process or attached client exited unsuccessfully')
        observed['allowProcessDiagnostic'] = observed['processExitCode'] is not None and observed['processExitCode'] != 0
        if limits:
            (output/'process-state.json').write_text(json.dumps(state, indent=2)+'\n')
        if status:
            raise ValueError('Java test process failed with exit status '+str(status))
    except BaseException as error:
        if isinstance(error, (subprocess.TimeoutExpired, TimeoutError)):
            observed.update(category='timeout', reason='Java producer operation exceeded its timeout')
        elif isinstance(error, (InterruptedError, KeyboardInterrupt)):
            observed.update(category='interrupted', reason='Java producer operation was interrupted')
        elif isinstance(error, (UnsafeJavaOutput, FileExistsError)):
            observed.update(category='unsafe-output', reason='Java process output could not be opened safely')
        errors.append(('execution', error))
    finally:
        try:
            cleanup(output, cid=cid, creation_attempted=True)
            retired = True
        except BaseException as error:
            errors.append(('cleanup', error))
    return status, started, time.time_ns(), retired, errors


def failure_diagnostic(stage, error, observed):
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
    if stage == 'preparation' and observed.get('capacityMeasurementFailed'):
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
        allowed = ('phase', 'category', 'reason', 'processExitCode', 'commandExitCode',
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


def run(service, output, *, actions_annotation=False):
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
                'java-test-container.id', 'java-tests.json', 'java-tests.json.partial',
                'java-test-reports', 'java-build-artifacts.json', 'java-test-work.json', 'unit-tests.log')):
            raise UnsafeJavaOutput('Fresh Java test evidence required')
        try:capacity(output)  # Before the builder image can be pulled.
        except PermissionError:
            observed['capacityMeasurementFailed'] = True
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
            status, _, _, retired, execution_errors = execute(work, output,
                ['mvn', *MAVEN_ARGS, 'verify'],
                observation=observed)
            errors.extend(execution_errors)
        except BaseException as error:
            errors.append(('preparation' if not observed else 'execution', error))
            # Preparation may fail before execute() owns retirement.
            try:
                cleanup(output, cid=None, creation_attempted=bool(observed))
                retired = True
            except BaseException as cleanup_error:
                errors.append(('cleanup', cleanup_error))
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
                diagnostics = [{'stage': stage, 'type': 'ValueError' if isinstance(error, (UnsafeJavaOutput, JavaCapacityError)) else type(error).__name__, 'message': str(error)}
                               for stage, error in errors]
                descriptor = os.open(output/'java-test-errors.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
                with os.fdopen(descriptor, 'w') as stream:
                    json.dump(diagnostics, stream, indent=2); stream.write('\n')
            except BaseException:
                pass  # ENOSPC must not replace the original failure.
    summary = diagnostic or {'phase': 'tests', 'category': 'success', 'reason': 'Java tests passed'}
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
    if errors:
        primary = errors[0][1]
        for stage, error in errors[1:]:
            try:primary.add_note(stage+': '+type(error).__name__+': '+str(error))
            except BaseException:pass
        raise primary


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] not in ('cleanup', 'cleanup-work'):
        try:
            run(*argv, actions_annotation=True)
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
        try:emit_summary(summary, annotation=True)
        except BaseException:pass
        return 1


if __name__ == '__main__':
    def interrupted(signum, frame):
        raise InterruptedError('Java tests interrupted by signal '+str(signum))
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    sys.exit(main())
