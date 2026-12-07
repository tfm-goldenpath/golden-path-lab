"""Delivery/laboratory archive integrity verification, with optional caller bounds."""
import hashlib
import re
import tarfile
from pathlib import Path, PurePosixPath

def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def regular(path):
    path = Path(path).absolute()
    if path.is_symlink() or path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError('Expected an unlinked regular file without symlink parents: ' + str(path))
    return path


def verify_package(path, *, max_bytes=None, max_members=None, max_depth=None):
    """Check outer sidecar and exact internal hashes, never authenticity."""
    path = regular(path)
    if any(v is not None and (type(v) is not int or v < 1) for v in (max_bytes, max_members, max_depth)):
        raise ValueError('Invalid package limits')
    sidecar = regular(str(path) + '.sha256')
    if (max_bytes is not None and path.stat().st_size > max_bytes) or sidecar.stat().st_size > 4096:
        raise ValueError('Package size limit')
    checksum = sidecar.read_text().split()
    if len(checksum) != 2 or not re.fullmatch('[a-f0-9]{64}', checksum[0]) or checksum[1] != path.name or sha(path) != checksum[0]:
        raise ValueError('Package checksum mismatch')
    with tarfile.open(path) as archive:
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
    return {'archive': path.name, 'sha256': sha(path), 'internalHashes': len(listed)}


if __name__ == '__main__':
    import json, sys
    print(json.dumps(verify_package(sys.argv[1]), indent=2))
