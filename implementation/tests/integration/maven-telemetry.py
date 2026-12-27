"""Private, one-shot Resolver listener channel for CI tests. No Maven log parsing."""
from contextlib import AbstractContextManager
import hmac
import os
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
    for kind in KINDS:
        row, counts = counts[:6], counts[6:]
        n, failed, starts, restarts, size, lost = row
        require(failed <= n and restarts <= starts and n - failed <= starts - restarts <= n)
        require(not restarts or starts > restarts)
        require(not lost or starts - restarts > n - failed)
        require(lost <= size and (not size or starts) and (not lost or failed))
        require(n > failed or lost == size)
        groups[kind] = dict(zip(FIELDS, row))
    totals = {k: sum(g[k] for g in groups.values()) for k in FIELDS}
    require(totals['initiated'] <= LIMIT and totals['starts'] <= LIMIT and totals['progressBytes'] <= 2**34)
    require(peak <= min(128, totals['initiated']) and bool(peak) == bool(totals['initiated']))
    require(peak or not window)
    successes = totals['initiated'] - totals['failed']
    require(totals['restarts'] <= corrupt <= totals['starts'] - successes)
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
