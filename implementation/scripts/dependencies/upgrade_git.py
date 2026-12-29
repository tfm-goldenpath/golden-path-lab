"""Read bounded objects, index entries and ordinary files from standalone local clones."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import resource
import selectors
import stat
import subprocess
import time

MAX_FILE = 64 * 1024
SHA = re.compile(r'[a-f0-9]{40}')


class Invalid(ValueError):
    """Only fixed identifiers and known relative paths reach the CLI."""

    def __init__(self, reason, path=None):
        self.reason, self.path = reason, path


@dataclass(frozen=True)
class File:
    mode: str
    data: bytes

    def entry(self):
        blob = b'blob %d\0' % len(self.data) + self.data
        return self.mode, hashlib.sha1(blob).hexdigest()


def regular(root, name, limit=MAX_FILE):
    """No link traversal, including intermediate directories. Never open a FIFO for reading."""
    parent = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        parts = (root/name).parts[1:]
        for part in parts[:-1]:
            child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=parent)
            os.close(parent)
            parent = child
        info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise Invalid('unsafe-file')
        fd = os.open(parts[-1], os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, 'rb') as stream:
            if not os.path.samestat(info, os.fstat(fd)):
                raise Invalid('changed-input')
            data = stream.read(limit+1)
            if len(data) != info.st_size:
                raise Invalid('changed-input')
            return File('100755' if info.st_mode & 0o111 else '100644', data)
    except FileNotFoundError:
        return None
    finally:
        os.close(parent)


def child_limits():
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


class Repository:
    def __init__(self, path):
        self.root = Path(path).absolute()
        if '..' in self.root.parts or self.root.resolve(strict=True) != self.root:
            raise Invalid('repository-root')
        self.meta = self.root/'.git'
        self.deadline = time.monotonic() + 8
        # Select the option once from the system Git release before touching
        # any repository. No failure triggers a weaker second attempt.
        version = self.git('--version', config=True)
        match = re.fullmatch(rb'git version (\d+)\.(\d+)\.\d+(?:\.\d+)*\n', version)
        if not match or tuple(map(int, match.groups())) < (2, 39):
            raise Invalid('git-version')
        self.no_lazy_fetch = tuple(map(int, match.groups())) >= (2, 45)
        self.origin, self.head = self.identity()

    def git(self, *args, config=False, reason='git-input'):
        # No discovery from the caller's CWD. Only plumbing which does not
        # materialize files, apply attributes, run filters or update the index.
        env = dict(PATH=os.defpath, LC_ALL='C', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1',
                   GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='', GIT_TERMINAL_PROMPT='0',
                   GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')
        command = ['git', '--no-replace-objects', '--literal-pathspecs']
        if not config:
            if self.no_lazy_fetch:
                command.append('--no-lazy-fetch')
            command.extend(['--git-dir='+str(self.meta), '--work-tree='+str(self.root),
                            '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
                            '-c', 'core.commitGraph=false', '-c', 'core.multiPackIndex=false'])
        with subprocess.Popen(command+list(args), env=env, cwd='/', stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              preexec_fn=child_limits) as child:
            try:
                output = bytearray()
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    while time.monotonic() < self.deadline and selector.select(self.deadline-time.monotonic()):
                        block = os.read(child.stdout.fileno(), 16384)
                        if not block:
                            if child.wait(timeout=1):
                                raise Invalid(reason)
                            return bytes(output)
                        output.extend(block)
                        if len(output) > MAX_FILE:
                            raise Invalid('size-limit')
                raise Invalid('time-limit')
            finally:
                if child.poll() is None:
                    child.kill()

    def check_metadata(self):
        # Git opens refs, pack files and loose objects itself. Check for
        # indirection before handing these directories to plumbing commands.
        pending = [(self.meta, 0)]
        budget = 100000
        while pending:
            parent, depth = pending.pop()
            with os.scandir(parent) as entries:
                for entry in entries:
                    budget -= 1
                    if budget < 0 or depth > 32 or time.monotonic() > self.deadline:
                        raise Invalid('metadata-limit')
                    # Git can touch a shared index on a read, even with
                    # optional locks disabled. Refuse it before opening HEAD.
                    if not depth and entry.name.startswith('sharedindex.'):
                        raise Invalid('split-index')
                    if depth and entry.name.endswith('.promisor'):
                        raise Invalid('partial-clone')
                    if entry.is_dir(follow_symlinks=False):
                        if depth or entry.name in ('objects', 'refs', 'info'):
                            pending.append((entry.path, depth+1))
                    elif not entry.is_file(follow_symlinks=False):
                        raise Invalid('repository-metadata')

    def identity(self):
        for name in ('.', 'objects', 'refs'):
            if not stat.S_ISDIR((self.meta/name).lstat().st_mode):
                raise Invalid('repository-root')
        self.check_metadata()
        for name in ('commondir', 'info/grafts', 'objects/info/alternates', 'objects/info/http-alternates'):
            if os.path.lexists(self.meta/name):
                raise Invalid('indirect-history')
        for name in ('config','HEAD','index'):
            info = (self.meta/name).lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > (8 << 20 if name == 'index' else MAX_FILE):
                raise Invalid('repository-metadata')
        # Inspect the local file alone before opening the repo. Refuse external
        # config, alternate worktrees and any configuration that can lazy fetch.
        origins = []
        raw = self.git('config', '--no-includes', '--file', str(self.meta/'config'), '--null', '--list', config=True)
        for item in raw.split(b'\0')[:-1]:
            key, _, value = item.partition(b'\n')
            if (key.startswith((b'include.', b'includeif.', b'extensions.')) or
                    key.endswith((b'.promisor', b'.partialclonefilter')) or
                    key in (b'core.worktree', b'core.splitindex') or
                    (key == b'core.bare' and value != b'false')):
                raise Invalid('repository-config')
            if key == b'remote.origin.url':
                origins.append(value.decode())
        if len(origins) > 1:
            raise Invalid('ambiguous-origin')
        head = self.git('rev-parse', '--verify', 'HEAD').decode().strip()
        if not SHA.fullmatch(head) or self.git('cat-file', '-t', head) != b'commit\n':
            raise Invalid('head-commit')
        return (origins[0] if origins else None), head

    def history(self, pin):
        if self.git('cat-file', '-t', pin, reason='base-history') != b'commit\n':
            raise Invalid('base-commit')
        if pin != self.head:
            self.git('merge-base', '--is-ancestor', pin, self.head, reason='base-history')

    def files(self, commit, names, prefix=''):
        paths = {prefix+name:name for name in names}
        entries = {}
        raw = self.git('ls-tree', '-z', commit, '--', *paths, reason='base-history' if commit != self.head else 'git-input')
        for item in raw.split(b'\0')[:-1]:
            meta, path = item.split(b'\t', 1)
            mode, kind, oid = meta.decode().split()
            name = paths[path.decode()]
            if name in entries or kind != 'blob' or mode not in ('100644', '100755') or not SHA.fullmatch(oid):
                raise Invalid('unsafe-file', name)
            try:
                data = self.git('cat-file', 'blob', oid, reason='base-history' if commit != self.head else 'git-input')
            except Invalid as exc:
                raise Invalid(exc.reason, name) from None
            file = File(mode, data)
            if file.entry() != (mode, oid):
                raise Invalid('object-mismatch', name)
            entries[name] = file
        return entries

    def verify(self, files, names, prefix=''):
        paths = {prefix+name:name for name in names}
        staged = {}
        for record in self.git('ls-files', '--stage', '-z', '--', *paths).split(b'\0')[:-1]:
            meta, path = record.split(b'\t', 1)
            mode, oid, stage = meta.decode().split()
            name = paths[path.decode()]
            if stage != '0' or name in staged:
                raise Invalid('dirty-index', name)
            staged[name] = (mode, oid)
        for path, name in paths.items():
            entry = files.get(name)
            if staged.get(name) != (entry.entry() if entry else None):
                raise Invalid('dirty-index', name)
            try:
                current = regular(self.root, path)
            except (OSError, Invalid):
                raise Invalid('unsafe-file', name) from None
            if current != entry:
                raise Invalid('dirty-worktree', name)
        if self.identity() != (self.origin, self.head):
            raise Invalid('changed-input')
