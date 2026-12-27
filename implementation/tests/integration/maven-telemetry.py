"""Private, one-shot Resolver listener channel for CI tests. No Maven log parsing."""
from contextlib import AbstractContextManager
import hmac
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import signal
import sys
import stat
import struct

# Compile outside the project class path using only libraries in the Maven distribution.
# exec keeps the compiler inside the caller's timeout and interruption boundary.
COMPILE = r'''
set -eu
cd "$1"
mkdir -p META-INF/sisu
printf '%s\n' lab.telemetry.ResolverMeter > META-INF/sisu/javax.inject.Named
classpath=
for lib in "$2"/*.jar; do classpath="${classpath:+$classpath:}$lib"; done
exec java -XX:ActiveProcessorCount=2 -Xmx128m -m jdk.compiler/com.sun.tools.javac.Main \
    -proc:none -classpath "$classpath" -d . "$3"
'''

NAME = '.gp-resolver-v1'
KINDS = ('pom', 'jar', 'metadata', 'other')
FIELDS = ('initiated', 'failed', 'starts', 'restarts', 'progressBytes', 'failedBytes')
# GPM1, elapsed ns, peak, corruptions, typed terminal 429/5xx/other, four fixed rows.
FRAME = struct.Struct('>4s30Q')
LIMIT = 65536


def require(ok):
    if not ok:
        raise ValueError('Invalid Resolver observation')


def decode(raw, key):
    """Project only fixed dimensions. A partial write is never a zero sample."""
    require(len(raw) == FRAME.size + 32 and len(key) == 32)
    require(hmac.compare_digest(raw[-32:], hmac.digest(key, raw[:-32], 'sha256')))
    magic, window, peak, corrupt, rate, server, other, *counts = FRAME.unpack(raw[:-32])
    require(magic == b'GPM1' and window <= 900_000_000_000)
    groups = {}
    max_corruptions = 0
    for kind in KINDS:
        row, counts = counts[:6], counts[6:]
        n, failed, starts, restarts, size, lost = row
        first_reads = starts - restarts
        successes = n - failed
        require(0 <= successes <= first_reads <= n)
        # BasicRepositoryConnector 2.0.24 allows one checksum reread. With strict
        # checksums a final mismatch fails before another CORRUPTED callback.
        require(restarts <= first_reads)
        max_corruptions += min(first_reads, starts - successes)
        require(not lost or first_reads > successes)
        require(lost <= size and (not size or starts) and (not lost or failed))
        require(n > failed or lost == size)
        groups[kind] = dict(zip(FIELDS, row))
    totals = {k: sum(g[k] for g in groups.values()) for k in FIELDS}
    require(totals['initiated'] <= LIMIT and totals['starts'] <= LIMIT and totals['progressBytes'] <= 2**34)
    require(peak <= min(128, totals['initiated']) and bool(peak) == bool(totals['initiated']))
    require(peak or not window)
    require(totals['restarts'] <= corrupt <= max_corruptions)
    require(rate + server + other <= totals['failed'])
    return dict(schema='maven-resolver-transfers/v1', **totals, peak=peak,
                windowNs=window if peak else None, corruptions=corrupt,
                terminalHttp={'429': rate, '5xx': server, 'other': other},
                byKind=dict(**groups, checksum=None),
                http=dict(requests=None, retries=None, responses=None, noResponse=None,
                          bodyBytes=None, reason='resolver-events-only'))


class Channel(AbstractContextManager):
    """Keep the original inode open until the producer is retired. The work owner removes it."""
    def __init__(self, root):
        self.root, self.directory = root, root.lstat()
        self.path = root / NAME
        self.key = os.urandom(32)
        self.used = False
        self.fd = None
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            require(os.write(self.fd, self.key) == 32)
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.fd is not None:
            fd, self.fd = self.fd, None
            os.close(fd)

    def __exit__(self, *exc):
        self.close()

    def identity(self):
        info = os.fstat(self.fd)
        try:
            require(os.path.samestat(self.directory, self.root.lstat()))
            require(os.path.samestat(info, self.path.lstat()))
        except OSError:
            raise ValueError('Missing Resolver channel') from None
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid())
        return info.st_size, info.st_mtime_ns, info.st_ctime_ns

    def read(self):
        require(not self.used and self.fd is not None)
        self.used = True
        before = self.identity()
        raw = os.pread(self.fd, FRAME.size + 33, 0)
        require(self.identity() == before and before[0] == len(raw))
        if raw in (b'', self.key):
            return None
        return decode(raw, self.key)


# Only the trusted CI adapter uses this prefix. The original Maven argv follows
# the shell's $0 verbatim. No service content is compiled into the observer.
PREFIX = ('/bin/sh', '-c', r'''
if (mkdir /tmp/gp-meter && timeout -k 2 25 /bin/sh -c ''' + shlex.quote(COMPILE) + r''' compile \
    /tmp/gp-meter /usr/share/maven/lib /work/ResolverMeter.java) >/dev/null 2>&1; then
    export MAVEN_OPTS="$MAVEN_OPTS -Dmaven.ext.class.path=/tmp/gp-meter"
else
    ( : > /work/.gp-resolver-v1 ) 2>/dev/null || true
fi
exec "$@"
''', 'measure')


def identity(env):
    event, job = env.get('GITHUB_EVENT_NAME'), env.get('GITHUB_JOB')
    run, attempt = env.get('GITHUB_RUN_ID', ''), env.get('GITHUB_RUN_ATTEMPT', '')
    revision, pr = env.get('GITHUB_SHA', ''), env.get('GP_PR_HEAD', '')
    if (env.get('GITHUB_ACTIONS') != 'true' or job != 'tests' or event not in ('push', 'pull_request')
            or not all(re.fullmatch('[1-9][0-9]{0,19}', v) for v in (run, attempt))
            or '0'*40 in (revision, pr) or not re.fullmatch('[a-f0-9]{40}', revision)
            or (event == 'push' and pr)
            or (event == 'pull_request' and (not re.fullmatch('[a-f0-9]{40}', pr) or pr == revision))):
        return None
    return dict(schema='maven-resolution-telemetry/v1', profile='java-service-cold', event=event,
                job=job, revision=revision, head=pr or revision, ciRunId=run, ciRunAttempt=attempt)


class Meter:
    """One ordinary invocation. Never read a live producer or project its text."""
    def __init__(self, env):
        self.identity = identity(env)
        self.published = False
        self.channel = self.transfers = None
        self.status, self.reason = 'UNAVAILABLE', 'before-maven'

    def prepare(self, work):
        require(self.identity and not self.channel and not self.published)
        self.reason = 'setup'
        source = Path(__file__).with_name('ResolverMeter.java')
        with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as src:
            require(stat.S_ISREG(os.fstat(src.fileno()).st_mode))
            code = src.read(32769)
            require(0 < len(code) <= 32768)
        with (work / source.name).open('xb') as copy:
            copy.write(code)
        self.channel = Channel(work)
        self.reason = 'before-maven'
        return PREFIX

    def capture(self, retired):
        if self.channel is None:
            return
        with self.channel as channel:
            if not retired:
                self.reason = 'retirement-unconfirmed'
                return
            self.status, self.reason = 'ERROR', 'invalid-frame'
            self.transfers = channel.read()
        if self.transfers is None:
            self.status, self.reason = 'UNAVAILABLE', 'missing-frame'
        else:
            self.status, self.reason = 'COMPLETE', None

    def publish(self, summary):
        if not self.identity or self.published:
            return
        self.published = True
        status, reason = self.status, self.reason
        if summary['category'] == 'interrupted':
            status, reason = 'CANCELLED', 'interrupted'
        elif status == 'COMPLETE':
            if (summary['cleanup'] != 'complete' or summary['collection'] != 'complete'
                    or summary['temporaries'] != 'retired' or summary['processExitCode'] is None):
                status, reason = 'ERROR', 'unconfirmed-execution'
            elif summary['commandExitCode'] or summary['processExitCode']:
                status, reason = 'PARTIAL', 'failed-invocation'
        elif reason == 'missing-frame' and summary['processExitCode'] is None:
            reason = 'no-verified-process'
        record = dict(self.identity, status=status, reason=reason,
                      transfers=self.transfers if status in ('COMPLETE', 'PARTIAL') else None)
        message = json.dumps(record, separators=(',', ':'), allow_nan=False)
        require(len(message) <= 3072 and not any(c in message for c in '%\r\n'))
        print('::notice title=Maven Resolver telemetry::' + message)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    signal.signal(signal.SIGINT, signal.default_int_handler)
    root = Path(__file__).resolve().parents[3]
    runner = runpy.run_path(str(root / 'src/java-tests.py'))
    if len(sys.argv) != 2:
        raise SystemExit(1)
    sys.exit(runner['main']([str(root / 'templates/java-http/service'), sys.argv[1]], meter=Meter(os.environ)))
