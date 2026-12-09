#!/usr/bin/env python3
"""Bounded, task-owned functional evidence; no development archive is created.

The lock is held by the supervisor through process retirement and collection.
Candidate originals survive for explicit finalization. This is a cooperative
runner, not a sandbox for malicious code running as the same operating-system user.
"""
import argparse
import ctypes
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time
import uuid

SCHEMA = 'evidence-lifecycle/v1'
MAX_SECONDS = 3600
MAX_BYTES = 8 * 1024**3
MAX_DATA_BYTES = 12 * 1024**3
MAX_ENTRIES = 100000
MAX_RECOVERY_GROWTH = 64 * 1024**2
MAX_RECOVERY_ENTRIES = 1024
MAX_LOG_BYTES = 16 * 1024**2
MAX_ROOT_ENTRIES = 128
RETIRE_STATE_FILES = frozenset({
    'evidence-lifecycle.json', 'finalization.json', '.resources-retired', '.diagnostics-retained',
    'state.json', 'result.json', 'delivery-steps.json', 'delivery-config.json',
    'lifecycle-summary.json', 'probe.id', 'node.id', 'image.id',
    'java-test-container.id', 'java-test-work.json',
})


class RecoveryInspectionLimit(ValueError):
    """Resources can be retired independently of an incomplete quota census."""


def now():
    return dt.datetime.now(dt.timezone.utc)


def iso(value):
    return value.isoformat().replace('+00:00', 'Z')


def identity(pid):
    fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    return {'pid': pid, 'startTicks': fields[19],
            'bootId': Path('/proc/sys/kernel/random/boot_id').read_text().strip()}


def live(owner):
    try:
        fields = Path(f"/proc/{owner['pid']}/stat").read_text().rsplit(')', 1)[1].split()
        return fields[0] != 'Z' and identity(owner['pid']) == owner
    except (OSError, KeyError, ValueError):
        return False


def canonical(path):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError('Expected an existing canonical absolute path')
    return path


def regular_json(path, limit=1024**2):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > limit:
            raise ValueError('Unsafe or oversized lifecycle JSON')
        return json.load(stream)


def write_new(path, value):
    with open(path, 'x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def inspect(state):
    state = canonical(state)
    receipt = regular_json(state / 'evidence-lifecycle.json')
    if receipt.get('schema') != SCHEMA or receipt.get('mode') not in ('development', 'candidate'):
        raise ValueError('Not a new owned evidence lifecycle')
    root = canonical(receipt['rootDirectory'])
    run_id = receipt['runId']
    if not re.fullmatch(r'(delivery|run|lab|smoke)-[a-f0-9]{32}', run_id) or root.name != run_id:
        raise ValueError('Invalid lifecycle identity')
    if state != root / 'evidence/raw' / run_id or str(state) != receipt['stateDirectory']:
        raise ValueError('Lifecycle state path mismatch')
    private = canonical(receipt['privateDirectory'])
    if private != root / 'private' / ('private-' + run_id.split('-', 1)[1]):
        raise ValueError('Lifecycle private path mismatch')
    if root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError('Lifecycle root is not private and owned')
    if receipt.get('rootIdentity') != {'device': root.stat().st_dev, 'inode': root.stat().st_ino}:
        raise ValueError('Lifecycle root identity changed')
    return receipt


def create(parent, kind, mode):
    parent = canonical(parent)
    prefix = 'run' if kind == 'lab' else kind
    run_id = prefix + '-' + uuid.uuid4().hex
    root = parent / run_id
    root.mkdir(mode=0o700)
    state = root / 'evidence/raw' / run_id
    private = root / 'private' / ('private-' + run_id.split('-', 1)[1])
    state.mkdir(parents=True, mode=0o700)
    private.mkdir(parents=True, mode=0o700)
    (root / 'data').mkdir(mode=0o700)
    started = now()
    receipt = {'schema': SCHEMA, 'mode': mode, 'runId': run_id,
               'rootDirectory': str(root), 'stateDirectory': str(state),
               'privateDirectory': str(private), 'startedAt': iso(started),
               'diagnosticExpiresAt': iso(started + dt.timedelta(hours=24)),
               'owner': identity(os.getpid()),
               'producerSupervision': 'linux-subreaper/v1',
               'rootIdentity': {'device': root.stat().st_dev, 'inode': root.stat().st_ino},
               'maxSeconds': MAX_SECONDS, 'maxBytes': MAX_BYTES,
               'maxDataBytes': MAX_DATA_BYTES, 'maxEntries': MAX_ENTRIES}
    write_new(state / 'evidence-lifecycle.json', receipt)
    return receipt


def tree_entries(root):
    """Stream entries without materializing an arbitrarily large directory."""
    frames = []
    def enter(path, descriptor):
        try:
            frames.append((path, descriptor, os.scandir(descriptor)))
        except BaseException:
            os.close(descriptor)
            raise
    enter(root, os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW))
    try:
        while frames:
            current, descriptor, entries = frames[-1]
            try:
                entry = next(entries)
            except StopIteration:
                entries.close(); os.close(descriptor); frames.pop()
                continue
            try:
                info = os.stat(entry.name, dir_fd=descriptor, follow_symlinks=False)
            except FileNotFoundError:
                continue
            path = current / entry.name
            yield path, info
            if stat.S_ISDIR(info.st_mode):
                if len(frames) >= 128:
                    raise ValueError('Lifecycle directory depth limit exceeded')
                try:
                    child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
                except FileNotFoundError:
                    continue
                enter(path, child)
    finally:
        for _, descriptor, entries in reversed(frames):
            entries.close(); os.close(descriptor)


def sizes(root, *, log_baseline=None, capture_logs=None, census=None):
    """Never traverse directory links or special files; disappearing children are normal."""
    root = canonical(root)
    scratch = data = entries = 0
    limit = MAX_ENTRIES if census is None else MAX_ENTRIES + MAX_RECOVERY_ENTRIES
    stream = tree_entries(root)
    try:
        for path, info in stream:
            entries += 1
            if entries > limit:
                if census is None:
                    raise ValueError('Lifecycle entry limit exceeded')
                census['complete'] = False
                break
            if stat.S_ISREG(info.st_mode):
                if path.suffix == '.log':
                    relative = str(path.relative_to(root))
                    if capture_logs is not None:
                        capture_logs[relative] = info.st_size
                    else:
                        allowed = MAX_LOG_BYTES
                        if log_baseline is not None:
                            allowed = max(allowed, log_baseline.get(relative, 0) + MAX_LOG_BYTES)
                        if info.st_size > allowed:
                            raise ValueError('Lifecycle log byte limit exceeded')
                if path.is_relative_to(root / 'data'):
                    data += info.st_size
                else:
                    scratch += info.st_size
            elif not (stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)):
                raise ValueError('Special file in lifecycle output')
        else:
            if census is not None:
                census['complete'] = True
    finally:
        stream.close()
    if census is not None:
        census['entries'] = entries
    return scratch, data


def lock(root):
    fd = os.open(Path(root) / '.run.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    if not stat.S_ISREG(os.fstat(fd).st_mode) or os.fstat(fd).st_nlink != 1:
        os.close(fd)
        raise ValueError('Unsafe lifecycle lock')
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        os.close(fd)
        raise ValueError('Run is active or cleanup already owns its lock')
    return fd


def retirement_ready(receipt):
    if inspect(receipt['stateDirectory']) != receipt:
        raise ValueError('Lifecycle changed before resource-retirement verification')
    state = Path(receipt['stateDirectory'])
    marker_path = state / '.resources-retired'
    marker = marker_path.lstat()
    with os.fdopen(os.open(marker_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or opened.st_uid != os.getuid()
                or (opened.st_dev, opened.st_ino) != (marker.st_dev, marker.st_ino)
                or opened.st_size != 0):
            raise ValueError('Missing safe resource-retirement receipt')
    final = regular_json(state / 'finalization.json')
    if any(type(final.get(key)) is not int or final[key] != 0 for key in ('cleanupStatus', 'retentionStatus')):
        raise ValueError('Collection or resource retirement is incomplete')
    return final


def same_entry(parent, name, expected):
    current = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if (current.st_dev, current.st_ino, stat.S_IFMT(current.st_mode)) != (
            expected.st_dev, expected.st_ino, stat.S_IFMT(expected.st_mode)):
        raise ValueError('Lifecycle entry identity changed during retirement')


def restore_controls(root_fd, directories, controls, deleted, removed_dirs):
    """Restore retained original bytes after an ordinary final-removal error.

    This is not a crash journal. Persistent IO failure or host loss during the
    last unlink/rmdir window still requires inspection; never invent receipts.
    """
    restored = {Path('.'): root_fd}
    opened = []
    try:
        for path in sorted(directories, key=lambda p: len(p.parts)):
            if path == Path('.'):continue
            parent = restored[path.parent]
            if path in removed_dirs:
                os.mkdir(path.name, mode=0o700, dir_fd=parent)
            else:
                same_entry(parent, path.name, os.fstat(directories[path]))
            descriptor = os.open(path.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            opened.append(descriptor); restored[path] = descriptor
        # Restore the lock before making the original state readable again.
        for path in sorted(deleted, key=lambda p: (p != Path('.run.lock'), str(p))):
            original, info = controls[path]
            descriptor = os.open(path.name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                 stat.S_IMODE(info.st_mode), dir_fd=restored[path.parent])
            opened.append(descriptor)
            if path == Path('.run.lock'):
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            position = 0
            while position < info.st_size:
                data = os.pread(original, min(65536, info.st_size-position), position)
                if not data:raise OSError('Original recovery record could not be restored')
                written = os.write(descriptor, data)
                if not written:raise OSError('Recovery record restoration made no progress')
                position += written
            os.fsync(descriptor)
    finally:
        for descriptor in reversed(opened):os.close(descriptor)


def retire(receipt):
    # Pin the validated inode, not merely its pathname. All removal below is
    # relative to this descriptor and never recurses into a replacement root.
    checked = inspect(receipt['stateDirectory'])
    if checked != receipt:
        raise ValueError('Lifecycle changed before retirement')
    root = Path(checked['rootDirectory'])
    parent = os.open(root.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    root_fd = None
    directories, controls, frames = {}, {}, []
    try:
        root_fd = os.open(root.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        root_info = os.fstat(root_fd)
        if checked['rootIdentity'] != {'device': root_info.st_dev, 'inode': root_info.st_ino}:
            raise ValueError('Lifecycle root identity changed before retirement')
        def root_bound():
            same_entry(parent, root.name, root_info)
        root_bound()
        retirement_ready(checked)
        state = Path('evidence/raw') / checked['runId']
        private = Path('private') / Path(checked['privateDirectory']).name
        reserved_dirs = {Path('.'), Path('evidence'), Path('evidence/raw'), state, Path('private'), private}
        directories[Path('.')] = root_fd
        control_bytes = 0
        def reserve_file(path, descriptor, info):
            nonlocal control_bytes
            reserved = (path.parent == Path('.') and (path.name in ('.run.lock', 'producer.json', 'producers-retired.json')
                        or re.fullmatch(r'recovery-producer-[a-f0-9]{32}\.json', path.name))) or (
                        path.parent == state and (path.name in RETIRE_STATE_FILES
                        or re.fullmatch(r'lifecycle-recovery-[a-f0-9]{32}\.json', path.name)))
            if not reserved:return False
            if len(controls) >= 96 or control_bytes + info.st_size > 16*1024**2:
                raise ValueError('Recovery record retention limit exceeded')
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
            opened = os.fstat(fd)
            if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or opened.st_uid != os.getuid()
                    or opened.st_size > 1024**2 or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)):
                os.close(fd)
                raise ValueError('Unsafe recovery record during retirement')
            controls[path] = (fd, opened)
            control_bytes += opened.st_size
            return True
        def enter(path, descriptor, owner, name, info):
            try:entries = os.scandir(descriptor)
            except BaseException:
                os.close(descriptor); raise
            frames.append((path, descriptor, owner, name, info, entries))
            if path in reserved_dirs and path != Path('.'):
                directories[path] = os.dup(descriptor)
        enter(Path('.'), os.dup(root_fd), parent, root.name, root_info)
        # Each directory is streamed. Keep only the bounded ancestor stack and
        # small recovery records; no list proportional to directory size.
        while frames:
            path, descriptor, owner, name, info, entries = frames[-1]
            root_bound(); same_entry(owner, name, info)
            try:entry = next(entries)
            except StopIteration:
                entries.close(); os.close(descriptor); frames.pop()
                if path not in reserved_dirs:
                    root_bound(); same_entry(owner, name, info)
                    os.rmdir(name, dir_fd=owner)
                continue
            item = path / entry.name
            child_info = os.stat(entry.name, dir_fd=descriptor, follow_symlinks=False)
            if stat.S_ISDIR(child_info.st_mode):
                if len(frames) >= 128:
                    raise ValueError('Lifecycle directory depth limit exceeded during retirement')
                child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
                if not os.path.samestat(child_info, os.fstat(child)):
                    os.close(child)
                    raise ValueError('Lifecycle directory identity changed during retirement')
                enter(item, child, descriptor, entry.name, child_info)
            elif not reserve_file(item, descriptor, child_info):
                root_bound(); same_entry(descriptor, entry.name, child_info)
                os.unlink(entry.name, dir_fd=descriptor)
        root_bound()
        retirement_ready(checked)
        if set(directories) != reserved_dirs or not all(state/name in controls for name in (
                'evidence-lifecycle.json', 'finalization.json', '.resources-retired')):
            raise ValueError('Recovery record layout changed during retirement')
        deleted, removed_dirs = set(), set()
        try:
            # Originals and coordinator state survive all payload failures.
            # Keep the existing lock inode through the final directory removal.
            for path, (_, info) in sorted(controls.items(), key=lambda item: (item[0].name == 'evidence-lifecycle.json', str(item[0]))):
                if path == Path('.run.lock'):continue
                root_bound(); same_entry(directories[path.parent], path.name, info)
                os.unlink(path.name, dir_fd=directories[path.parent]); deleted.add(path)
            for path in sorted(directories, key=lambda p: len(p.parts), reverse=True):
                if path == Path('.'):continue
                root_bound(); same_entry(directories[path.parent], path.name, os.fstat(directories[path]))
                os.rmdir(path.name, dir_fd=directories[path.parent]); removed_dirs.add(path)
            if Path('.run.lock') in controls:
                root_bound(); same_entry(root_fd, '.run.lock', controls[Path('.run.lock')][1])
                os.unlink('.run.lock', dir_fd=root_fd); deleted.add(Path('.run.lock'))
            root_bound()
            os.rmdir(root.name, dir_fd=parent)
        except (OSError, ValueError) as original_error:
            try:restore_controls(root_fd, directories, controls, deleted, removed_dirs)
            except (OSError, ValueError) as error:
                raise OSError('Retirement failed (' + str(original_error)
                              + '); exact recovery-record restoration failed; inspect owned root: ' + str(error))
            raise
    finally:
        for _, descriptor, _, _, _, entries in reversed(frames):
            entries.close(); os.close(descriptor)
        for descriptor, _ in controls.values():os.close(descriptor)
        for path, descriptor in directories.items():
            if path != Path('.'):os.close(descriptor)
        if root_fd is not None:os.close(root_fd)
        os.close(parent)


def group_signal(process, signum):
    try:
        os.killpg(process.pid, signum)
    except ProcessLookupError:
        pass


def group_members(group):
    # A listed /proc process can vanish during read with ENOENT or ESRCH.
    # Other errors cannot prove absence and must still block retirement.
    members = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / 'stat').read_text().rsplit(')', 1)[1].split()
            if int(fields[2]) == group and fields[0] != 'Z':
                members.append(identity(int(entry.name)))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return members


def retire_group(producer):
    # Once the original leader exits, signal only individually revalidated members.
    # A reused numeric group identifier is never sufficient ownership evidence.
    group = producer['pid']
    try:
        if identity(group) != producer:
            raise ValueError('Producer process identity was reused; retirement refused')
    except (FileNotFoundError, ProcessLookupError):
        pass
    members = group_members(group)
    for owner in members:
        if live(owner):
            try:
                os.kill(owner['pid'], signal.SIGKILL)
            except ProcessLookupError:
                pass
    until = time.monotonic() + 5
    while group_members(group):
        if time.monotonic() >= until:
            raise ValueError('Owned producer group retirement could not be confirmed')
        time.sleep(0.05)


def retire_adopted():
    """The subreaper owns orphaned descendants, including detached sessions."""
    until = time.monotonic() + 5
    while True:
        children = []
        for entry in Path('/proc').iterdir():
            if not entry.name.isdigit():
                continue
            try:
                fields = (entry / 'stat').read_text().rsplit(')', 1)[1].split()
                if int(fields[1]) == os.getpid():
                    children.append(identity(int(entry.name)))
            except (FileNotFoundError, ProcessLookupError):
                continue
        for owner in children:
            if live(owner):
                try:os.kill(owner['pid'], signal.SIGKILL)
                except ProcessLookupError:pass
        while True:
            try:
                pid, _ = os.waitpid(-1, os.WNOHANG)
                if pid == 0:break
            except ChildProcessError:
                return
        if time.monotonic() >= until:
            raise ValueError('Adopted descendant retirement could not be confirmed')
        time.sleep(0.05)


def recovery_baseline(receipt):
    # Called under the exclusive run lock, after dead-producer verification.
    # A previous quota failure must not make its own cleanup impossible.
    if inspect(receipt['stateDirectory']) != receipt:
        raise ValueError('Lifecycle changed before recovery')
    logs, census = {}, {}
    scratch, data = sizes(receipt['rootDirectory'], capture_logs=logs, census=census)
    baseline = {'scratch': scratch, 'data': data, 'logs': logs, **census,
                'exceeded': scratch > receipt['maxBytes'] or data > receipt['maxDataBytes']
                            or census['entries'] > MAX_ENTRIES or any(size > MAX_LOG_BYTES for size in logs.values())}
    if not census['complete']:
        # A saturated prefix cannot account for new files elsewhere in the tree.
        # Bound net filesystem pressure too; other processes may contribute, so
        # this is a conservative interruption, never attribution or quota proof.
        baseline['filesystem'] = available_capacity(receipt['rootDirectory'])
    return baseline


def available_capacity(root):
    capacity = os.statvfs(root)
    return {'bytes': capacity.f_bavail * capacity.f_frsize, 'entries': capacity.f_favail}


def check_limits(receipt, baseline=None, *, final=False):
    if inspect(receipt['stateDirectory']) != receipt:
        raise ValueError('Lifecycle receipt changed during execution')
    if baseline is not None and not baseline['complete']:
        capacity = available_capacity(receipt['rootDirectory'])
        for key, limit in (('bytes', MAX_RECOVERY_GROWTH), ('entries', MAX_RECOVERY_ENTRIES)):
            if baseline['filesystem'][key] - capacity[key] > limit:
                raise ValueError('Filesystem recovery pressure limit exceeded (' + key
                                 + '); external activity may contribute')
    census = {} if baseline is not None else None
    scratch, data = sizes(receipt['rootDirectory'], log_baseline=baseline['logs'] if baseline else None, census=census)
    if baseline is not None:
        if max(0, scratch-baseline['scratch']) + max(0, data-baseline['data']) > MAX_RECOVERY_GROWTH:
            raise ValueError('Lifecycle recovery growth limit exceeded')
        if not census['complete']:
            if final or baseline['complete']:
                raise RecoveryInspectionLimit('Lifecycle recovery entry inspection limit exceeded; quota compliance is unconfirmed')
            # A pre-existing saturated prefix must not prevent the owned cleanup
            # command from running. It never establishes quota compliance.
            return
        if census['entries'] - baseline['entries'] > MAX_RECOVERY_ENTRIES:
            raise ValueError('Lifecycle recovery entry growth limit exceeded')
    elif scratch > receipt['maxBytes'] or data > receipt['maxDataBytes']:
        raise ValueError('Lifecycle byte limit exceeded')


def inactive_producers(receipt):
    if live(receipt['owner']):
        raise ValueError('The original run is still active; cleanup refused')
    root = Path(receipt['rootDirectory'])
    records = [root / 'producer.json']
    # Only supervisor metadata belongs at this level. islice(glob(...)) bounds
    # matches, not a huge directory of nonmatches before the first receipt.
    with os.scandir(root) as entries:
        for index, entry in enumerate(entries):
            if index >= MAX_ROOT_ENTRIES:
                raise ValueError('Lifecycle metadata root inspection limit exceeded')
            if entry.name.startswith('recovery-producer-') and entry.name.endswith('.json'):
                records.append(root / entry.name)
                if len(records) > 65:
                    raise ValueError('Recovery receipt inspection limit exceeded')
    for record in records:
        if record.exists() or record.is_symlink():
            producer = regular_json(record)
            if live(producer['owner']) or group_members(producer['processGroup']):
                raise ValueError('An owned producer remains live; cleanup refused')
    if receipt.get('producerSupervision') == 'linux-subreaper/v1' and (root / 'producer.json').exists() and receipt['owner']['bootId'] == identity(os.getpid())['bootId']:
        try:
            retired = regular_json(root / 'producers-retired.json')
            if retired.get('schema') != 'evidence-producers-retired/v1':
                raise ValueError('Invalid producer retirement receipt')
        except FileNotFoundError:
            raise ValueError('Producer retirement is unconfirmed after abrupt supervisor loss; retain recovery and investigate or recover after an instance restart')


def sweep(parent, kind, current=None, limit=64):
    """Opportunistic bounded expiry, never a timer deleting unresolved resources."""
    parent = canonical(parent)
    current = current or now()
    outcomes = []
    count = 0
    with os.scandir(parent) as entries:
        for entry in entries:
            count += 1
            if count > limit:
                outcomes.append({'status': 'bounded', 'reason': 'Inspection limit reached; remaining entries were not inspected'})
                break
            prefix = '(?:run|lab)' if kind == 'lab' else re.escape(kind)
            if not re.fullmatch(prefix + r'-[a-f0-9]{32}', entry.name) or not entry.is_dir(follow_symlinks=False):
                continue
            state = Path(entry.path) / 'evidence/raw' / entry.name
            try:
                receipt = inspect(state)
                if receipt['mode'] != 'development':
                    continue
                expires = dt.datetime.fromisoformat(receipt['diagnosticExpiresAt'].replace('Z', '+00:00'))
                if expires > current:
                    continue
                fd = lock(receipt['rootDirectory'])
                try:
                    inactive_producers(receipt)
                    retirement_ready(receipt)
                    retire(receipt)
                finally:
                    os.close(fd)
                outcomes.append({'runId': entry.name, 'status': 'retired'})
            except (OSError, ValueError, KeyError) as error:
                # Unknown/unsafe directories are never adopted or deleted.
                outcomes.append({'runId': entry.name, 'status': 'blocked', 'reason': str(error),
                                 'recoveryDirectory': str(state)})
    return outcomes


def run(receipt, command, lock_fd, recovery=False):
    root = Path(receipt['rootDirectory'])
    baseline = recovery_baseline(receipt) if recovery else None
    def publish(summary):
        summary['finishedAt'] = iso(now())
        summary['operation'] = 'recovery' if recovery else 'run'
        if receipt['mode'] == 'candidate':
            name = 'lifecycle-recovery-' + uuid.uuid4().hex + '.json' if recovery else 'lifecycle-summary.json'
            if recovery:
                summary['originalSummary'] = 'lifecycle-summary.json'
            write_new(Path(receipt['stateDirectory']) / name, summary)
        print(json.dumps(summary), flush=True)
    env = dict(os.environ, GP_RUN_STATE=receipt['stateDirectory'],
               GP_RUN_PRIVATE=receipt['privateDirectory'], GP_RUN_ROOT=str(root),
               GP_RUN_MODE=receipt['mode'], GP_RUN_SUPERVISOR_PID=str(os.getpid()),
               GP_RUN_RECOVERY='1' if recovery else '0')
    interrupted = []
    def interrupt(signum, _frame):
        interrupted.append(signum)
    old_handlers = {sig: signal.signal(sig, interrupt) for sig in (signal.SIGTERM, signal.SIGINT)}
    # The child retains this lock if the supervisor crashes or is killed.
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'Cannot establish owned descendant supervision')
    process = subprocess.Popen(command, env=env, start_new_session=True, pass_fds=(lock_fd,))
    try:
        try:
            producer = identity(process.pid)
        except (FileNotFoundError, ProcessLookupError):
            # A command which already exited has no live identity to authorize signals.
            producer = {'pid': process.pid, 'startTicks': None,
                        'bootId': Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
        write_new(root / ('recovery-producer-' + uuid.uuid4().hex + '.json' if recovery else 'producer.json'),
                  {'owner': producer, 'processGroup': process.pid})
    except BaseException:
        group_signal(process, signal.SIGKILL)
        process.wait()
        for sig, previous in old_handlers.items():
            signal.signal(sig, previous)
        raise
    started = time.monotonic()
    failure = None
    try:
        while process.poll() is None:
            try:
                check_limits(receipt, baseline)
                if time.monotonic() - started > receipt['maxSeconds']:
                    raise ValueError('Lifecycle time limit exceeded')
                if interrupted:
                    raise ValueError('Lifecycle interrupted by signal ' + str(interrupted[0]))
            except (OSError, ValueError) as error:
                failure = str(error)
                group_signal(process, interrupted[0] if interrupted else signal.SIGTERM)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    group_signal(process, signal.SIGKILL)
                    process.wait()
                break
            time.sleep(0.25)
        code = process.wait()
        code = code if code >= 0 else 128 - code
        retire_group(producer)
        retire_adopted()
        retired = root / 'producers-retired.json'
        if not retired.exists():
            write_new(retired, {'schema': 'evidence-producers-retired/v1', 'finishedAt': iso(now())})
        # A short producer may finish between monitoring samples. Its final bytes
        # and root identity must satisfy the same limits before any retirement.
        check_limits(receipt, baseline, final=True)
        if failure:
            print('ERROR: ' + failure, file=sys.stderr)
            code = code or (128 + interrupted[0] if interrupted else 1)
        final = retirement_ready(receipt)
        if recovery:
            # Cleanup success never turns the original functional/quota failure
            # into success. Resource retirement remains independently reported.
            code = code or final.get('functionalExitStatus', final.get('exitStatus', 0)) or (1 if baseline['exceeded'] else 0)
        summary = {'schema': 'evidence-lifecycle-summary/v1', 'runId': receipt['runId'],
                   'mode': receipt['mode'], 'exitStatus': code,
                   'functionalExitStatus': final.get('functionalExitStatus', final.get('exitStatus')),
                   'cleanupStatus': final['cleanupStatus'], 'retentionStatus': 0,
                   'finishedAt': iso(now())}
        if receipt['mode'] == 'development' and not failure:
            retire(receipt)
            summary['retained'] = False
        else:
            summary.update(retained=True, recoveryDirectory=receipt['stateDirectory'])
        publish(summary)
        return code
    except (OSError, ValueError, KeyError) as error:
        try:
            final = regular_json(Path(receipt['stateDirectory']) / 'finalization.json')
        except (OSError, ValueError):
            final = {}
        code = process.returncode or 1
        if code < 0:code = 128 - code
        error_text = str(error)
        if failure and failure not in error_text:
            error_text = failure + '; ' + error_text
        summary = {'schema': 'evidence-lifecycle-summary/v1', 'runId': receipt['runId'],
                          'mode': receipt['mode'], 'exitStatus': code,
                          'functionalExitStatus': final.get('functionalExitStatus', final.get('exitStatus')),
                          'cleanupStatus': final.get('cleanupStatus'),
                          'retentionStatus': 1, 'retained': True,
                          'recoveryDirectory': receipt['stateDirectory'], 'error': error_text,
                          'diagnosticExpiresAt': receipt['diagnosticExpiresAt']}
        if (recovery and isinstance(error, RecoveryInspectionLimit) and not baseline['complete']
                and receipt['mode'] == 'development'):
            # Collection/quota failure is not permission to keep safe, owned
            # garbage forever. After the child and descendants are closed, the
            # shared retirement proof permits fd-based removal without an
            # unbounded pre-deletion inventory. Preserve ERROR in the summary.
            try:
                inactive_producers(receipt)
                retire(receipt)
                summary['retained'] = False
                summary.pop('recoveryDirectory', None)
            except (OSError, ValueError, KeyError) as retirement_error:
                summary['error'] += '; retirement blocked: ' + str(retirement_error)
        try:
            publish(summary)
        except (OSError, ValueError) as publication_error:
            print('ERROR: lifecycle outcome could not be preserved: ' + str(publication_error), file=sys.stderr)
            print(json.dumps(summary), flush=True)
        return code
    finally:
        for sig, previous in old_handlers.items():
            signal.signal(sig, previous)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    p = commands.add_parser('supervise')
    p.add_argument('--parent', required=True)
    p.add_argument('--kind', choices=('delivery', 'lab', 'smoke'), required=True)
    p.add_argument('--mode', choices=('development', 'candidate'), required=True)
    p.add_argument('command', nargs=argparse.REMAINDER)
    p = commands.add_parser('recover')
    p.add_argument('state')
    p.add_argument('command', nargs=argparse.REMAINDER)
    p = commands.add_parser('inspect')
    p.add_argument('state')
    args = parser.parse_args(argv)
    if args.operation == 'inspect':
        print(json.dumps(inspect(args.state)))
        return 0
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        parser.error('A child command is required')
    if args.operation == 'supervise':
        expired = sweep(args.parent, args.kind)
        if expired:
            print(json.dumps({'schema': 'evidence-lifecycle-sweep/v1', 'outcomes': expired}), flush=True)
        receipt = create(args.parent, args.kind, args.mode)
    else:
        receipt = inspect(args.state)
        if live(receipt['owner']):
            raise ValueError('The original run is still active; cleanup refused')
    fd = lock(receipt['rootDirectory'])
    try:
        if args.operation == 'recover':
            inactive_producers(receipt)
        return run(receipt, command, fd, args.operation == 'recover')
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError) as error:
        sys.exit('Lifecycle ERROR: ' + str(error))
