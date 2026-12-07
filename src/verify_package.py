"""Delivery/laboratory archive integrity verification, with optional caller bounds."""
from contextlib import contextmanager, ExitStack
import gzip
import hashlib
import io
import re
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def regular(path, *, single_link=False):
    path = Path(path).absolute()
    if path.is_symlink() or path.resolve() != path or not path.is_file() or (single_link and path.stat().st_nlink != 1):
        raise ValueError('Expected an unlinked regular file without symlink parents: ' + str(path))
    return path


class LimitedTarReader:
    """Tar extension headers use single reads. Payload readers stream in chunks."""
    def __init__(self, stream):
        self.stream = stream

    def read(self, size):
        if not 0 <= size <= 1024**2:
            raise ValueError('Package metadata read size limit')
        return self.stream.read(size)

    def seek(self, offset, whence=0):
        return self.stream.seek(offset, whence)

    def tell(self):
        return self.stream.tell()


def check_members(archive, max_bytes, max_members, max_depth):
    members = {}
    size = 0
    for member in archive:
        name = member.name
        pure = PurePosixPath(name)
        if (not member.isfile() or pure.is_absolute() or '..' in pure.parts or pure.as_posix() != name
                or len(pure.parts) < 2 or (max_depth is not None and len(pure.parts) > max_depth)
                or '\\' in name or '\n' in name or '\r' in name
                or name in members or (max_members is not None and len(members) >= max_members)):
            raise ValueError('Unsafe package members')
        size += member.size
        if member.size < 0 or (max_bytes is not None and size > max_bytes):
            raise ValueError('Expanded package size limit')
        members[name] = member
    sums = [n for n in members if n.endswith('/SHA256SUMS.txt')]
    if len(sums) != 1 or (max_bytes is not None and members[sums[0]].size > min(max_bytes, 1024**2)):
        raise ValueError('Missing or oversized package manifest')
    prefix = sums[0].rsplit('/', 1)[0] + '/'
    if any(not n.startswith(prefix) for n in members):
        raise ValueError('Multiple package roots')
    listed = []
    for line in archive.extractfile(members[sums[0]]).read().decode().splitlines():
        expected, name = line.split('  ', 1)
        full = prefix + name
        if not re.fullmatch('[a-f0-9]{64}', expected) or full not in members or full in listed or full == sums[0]:
            raise ValueError('Missing or duplicated hash member')
        listed.append(full)
        digest = hashlib.sha256()
        with archive.extractfile(members[full]) as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError('Internal checksum mismatch: ' + name)
    if set(listed) != set(members) - set(sums):
        raise ValueError('Package contains files outside hash manifest')
    return len(listed)


@contextmanager
def open_verified_package(path, *, expected_hash=None, max_bytes=None, max_members=None, max_depth=None, scratch_dir=None):
    """Yield the same verified members for extraction. Candidate bounds include tar metadata."""
    strict = expected_hash is not None
    path = regular(path, single_link=strict)
    if any(v is not None and (type(v) is not int or v < 1) for v in (max_bytes, max_members, max_depth)):
        raise ValueError('Invalid package limits')
    sidecar = regular(str(path) + '.sha256', single_link=strict)
    if (max_bytes is not None and path.stat().st_size > max_bytes) or (strict and sidecar.stat().st_size > 4096):
        raise ValueError('Package size limit')
    with sidecar.open('rb') as stream:
        # Legacy manifests may label the digest with their original file path.
        checksum = (stream.read(4096) if strict else stream.read(65)).split()
    with ExitStack() as stack:
        if max_bytes is None:
            archive_hash = sha(path)
        else:
            with path.open('rb') as source:
                frozen = source.read(max_bytes + 1)
            if len(frozen) > max_bytes:
                raise ValueError('Package size limit')
            archive_hash = hashlib.sha256(frozen).hexdigest()
        if expected_hash is not None and archive_hash != expected_hash:
            raise ValueError('Independent package hash mismatch')
        expected_fields = [archive_hash.encode()]
        if strict:
            expected_fields.append(path.name.encode())
        if checksum[:len(expected_fields)] != expected_fields or (strict and len(checksum) != 2):
            raise ValueError('Package checksum mismatch')
        if max_bytes is None:
            archive = stack.enter_context(tarfile.open(path))
        else:
            # Account for block padding, file headers and PAX records before the
            # tar parser interprets them. Bound individual metadata reads too.
            overhead = tarfile.RECORDSIZE + min(8 * 1024**2, 4096 * (max_members or 2000))
            remaining = max_bytes + overhead
            expanded = stack.enter_context(tempfile.TemporaryFile(dir=scratch_dir))
            with gzip.GzipFile(fileobj=io.BytesIO(frozen)) as source:
                while chunk := source.read(min(65536, remaining + 1)):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ValueError('Expanded package size limit including metadata')
                    expanded.write(chunk)
            expanded.seek(0)
            archive = stack.enter_context(tarfile.open(fileobj=LimitedTarReader(expanded), mode='r:'))
        try:
            count = check_members(archive, max_bytes, max_members, max_depth)
        except RecursionError as error:
            raise ValueError('Excessively nested tar metadata') from error
        yield archive, {'archive': path.name, 'sha256': archive_hash, 'internalHashes': count}


def verify_package(path, *, max_bytes=None, max_members=None, max_depth=None):
    """Check outer and internal hashes without extracting."""
    with open_verified_package(path, max_bytes=max_bytes, max_members=max_members, max_depth=max_depth) as (_, report):
        return report


if __name__ == '__main__':
    import json, sys
    print(json.dumps(verify_package(sys.argv[1]), indent=2))
