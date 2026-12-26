"""Opt-in Linux AMD64 trial. Never install Trivy or change the delivery lock."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import runpy
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
LOCK = ROOT/'implementation/tools.lock.json'
REPO = 'https://github.com/aquasecurity/trivy'
ISSUER = 'https://token.actions.githubusercontent.com'
PATCH = '0.76.2'
PATCH_SHA = 'bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf'
MIB = 1024**2


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def release(version, digest):
    tag = 'v' + version
    base = f'{REPO}/releases/download/{tag}/trivy_{version}'
    url = base + '_Linux-64bit.tar.gz'
    return dict(version=version, url=url, sha256=digest, archive='tar.gz', member='trivy',
                release=f'{REPO}/releases/tag/{tag}', checksumSource=base+'_checksums.txt',
                verification=dict(method='cosign verify-blob', bundle=url+'.sigstore.json', issuer=ISSUER,
                                  identity=f'{REPO}/.github/workflows/reusable-release.yaml@refs/tags/{tag}'))


def pins():
    lock = json.loads(LOCK.read_bytes())
    current = lock['tools']['trivy']
    version = current['version']
    major, minor, patch = map(int, version.split('.'))
    require(lock['schemaVersion'] == 1 and lock['platform'] == 'linux/amd64'
            and f'{major}.{minor}.{patch+1}' == PATCH
            and re.fullmatch('[a-f0-9]{64}', current['sha256'])
            and current == release(version, current['sha256']), 'unexpected control lock or identity')
    return current, release(PATCH, PATCH_SHA)


@contextmanager
def scratch():
    path = Path(tempfile.mkdtemp(prefix='gp-trivy-')).resolve(strict=True)
    identity = path.stat()
    try:
        yield path
    finally:
        if not (os.path.samestat(identity, path.lstat()) and shutil.rmtree.avoids_symlink_attacks):
            raise RuntimeError('scratch identity changed, recovery required')
        shutil.rmtree(path)


def capacity(directory):
    fs = os.statvfs(directory)
    require(fs.f_bavail * fs.f_frsize >= 12*1024**3 and fs.f_favail >= 50000,
            'insufficient private workspace reserve')
    available = next(line for line in Path('/proc/meminfo').read_text().splitlines()
                     if line.startswith('MemAvailable:'))
    require(int(available.split()[1]) >= 4*1024**2, 'insufficient host memory')
    cgroup = Path('/sys/fs/cgroup')
    if (cgroup/'memory.max').exists():
        limit = (cgroup/'memory.max').read_text().strip()
        require(limit == 'max' or int(limit)-int((cgroup/'memory.current').read_text()) >= 4*1024**3,
                'insufficient available memory')


def command(args, directory, stage, *, seconds=120, limit=256*MIB, env=None):
    """Bound child writes, including diagnostics. Keep tool caches and configuration private."""
    capacity(directory)
    base = {k: v for k, v in os.environ.items() if k.lower() in (
        'path', 'https_proxy', 'http_proxy', 'no_proxy', 'ssl_cert_file', 'ssl_cert_dir')}
    base.update(HOME=str(directory), TMPDIR=str(directory), GOMAXPROCS='2', GOMEMLIMIT='2GiB',
                GOTOOLCHAIN='local', LC_ALL='C')

    def restrict():
        for kind, bound in ((resource.RLIMIT_FSIZE, limit), (resource.RLIMIT_AS, 8*1024**3)):
            current, hard = resource.getrlimit(kind)
            resource.setrlimit(kind, (bound if current < 0 else min(current, bound), hard))

    with tempfile.TemporaryFile(dir=directory) as output:
        child = subprocess.Popen(args, cwd=directory, env=base | (env or {}), stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=subprocess.DEVNULL, preexec_fn=restrict,
                                 start_new_session=True)
        try:
            status = child.wait(timeout=seconds)
        except BaseException:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            raise
        require(status == 0, f'{stage} failed (exit {status})')
        output.seek(0)
        data = output.read(MIB+1)
        require(len(data) <= MIB, f'{stage} output limit')
        return data.decode('utf-8')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_file(path, digest, size):
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1
            and 0 < path.stat().st_size == size and sha(path) == digest, 'size or digest mismatch')


def fetch(url, destination, maximum):
    require(not destination.exists() and not destination.is_symlink(), 'fresh download required')
    result = command(['curl', '-q', '--silent', '--fail', '--location', '--no-netrc',
                      '--proto', '=https', '--proto-redir', '=https', '--max-redirs', '5',
                      '--connect-timeout', '10', '--max-time', '90', '--max-filesize', str(maximum),
                      '--output', destination, '--write-out', '%{http_code}', url],
                     destination.parent, 'download '+destination.name, limit=maximum)
    require(result == '200' and 0 < destination.stat().st_size <= maximum, 'incomplete download')


def verifier(directory, compare=False):
    # Reuse the locked bootstrap and the reviewed production Sigstore target.
    lock = json.loads(LOCK.read_bytes())
    tools = lock['tools']
    lock['tools'] = {'cosign': tools['cosign']}
    if compare:
        lock['tools']['conftest'] = tools['conftest']
    selection = directory/'selection.json'
    selection.write_text(json.dumps(lock))
    command(['bash', ROOT/'implementation/scripts/install-security-tools.sh'], directory,
            'locked verifier installation', seconds=180,
            env={'PREFIX': str(directory), 'TOOLS_LOCK_FILE': str(selection)})
    cosign = directory/'bin/cosign'
    check_file(cosign, tools['cosign']['sha256'], cosign.stat().st_size)
    if compare:
        version = command([directory/'bin/conftest', '--version'], directory, 'policy evaluator version')
        require(version.splitlines()[0] == 'Conftest: '+tools['conftest']['version'], 'wrong Conftest version')
    config = runpy.run_path(str(ROOT/'src/envelope-controller.py'))
    root = directory/'trusted_root.json'
    fetch(config['ROOT_URL'], root, MIB)
    check_file(root, config['ROOT_SHA'], root.stat().st_size)
    return cosign, root


def assets(metadata, pin):
    require(metadata['draft'] is False and metadata['prerelease'] is False
            and metadata['html_url'] == pin['release'] and metadata['tag_name'] == 'v'+pin['version'],
            'unexpected release')
    selected = {}
    for url, maximum in ((pin['url'], 80*MIB), (pin['verification']['bundle'], MIB),
                         (pin['checksumSource'], MIB)):
        name = url.split('/')[-1]
        matches = [a for a in metadata['assets'] if a['name'] == name]
        require(len(matches) == 1, 'missing or duplicate release asset')
        asset = matches[0]
        require(asset['state'] == 'uploaded' and asset['browser_download_url'] == url
                and type(asset['size']) is int and 0 < asset['size'] <= maximum
                and re.fullmatch('sha256:[a-f0-9]{64}', asset['digest']), 'invalid release asset')
        selected[url] = asset
    require(selected[pin['url']]['digest'] == 'sha256:'+pin['sha256'], 'release digest mismatch')
    return selected


def checksum(text, pin):
    name = pin['url'].split('/')[-1]
    matches = [line for line in text.splitlines() if line.split() and line.split()[-1].lstrip('*') == name]
    require(matches == [pin['sha256']+'  '+name], 'missing, ambiguous or mismatched checksum')


def unique(pairs):
    value = dict(pairs)
    require(len(value) == len(pairs), 'duplicate publisher field')
    return value


def acquire(pin, directory):
    metadata = directory/'release.json'
    fetch('https://api.github.com/repos/aquasecurity/trivy/releases/tags/v'+pin['version'], metadata, MIB)
    selected = assets(json.loads(metadata.read_bytes(), object_pairs_hook=unique), pin)

    def download(url):
        asset = selected[url]
        path = directory/asset['name']
        fetch(url, path, asset['size'])
        check_file(path, asset['digest'][7:], asset['size'])
        return path

    checksum(download(pin['checksumSource']).read_text('ascii'), pin)
    bundle = download(pin['verification']['bundle'])
    proof = json.loads(bundle.read_bytes(), object_pairs_hook=unique)
    entries = proof['verificationMaterial']['tlogEntries']
    require(proof.get('mediaType') == 'application/vnd.dev.sigstore.bundle.v0.3+json'
            and proof['messageSignature'] and len(entries) == 1 and entries[0]['inclusionProof'],
            'expected a signed release with transparency proof')
    return download(pin['url']), bundle


def extract(archive, target):
    """Validate all paths and cap expansion before streaming only the regular executable."""
    capacity(target.parent)
    with gzip.open(archive, 'rb') as stream:
        for _ in range(257):
            if not stream.read(MIB):
                break
        else:
            raise ValueError('archive expansion limit')
    with tarfile.open(archive, 'r:gz') as package:
        members = {}
        for item in package:
            require(len(members) < 128 and item.name not in members and (item.isreg() or item.isdir())
                    and not item.issparse() and 0 <= item.size <= 240*MIB
                    and all(part not in ('', '.', '..') for part in item.name.split('/'))
                    and '\\' not in item.name, 'unsafe archive entry')
            members[item.name] = item
        member = members.get('trivy')
        require(member and member.isreg() and member.size > 0, 'missing executable')
        with package.extractfile(member) as source, target.open('xb') as dest:
            shutil.copyfileobj(source, dest, MIB)
    with target.open('rb') as binary:
        header = binary.read(20)
    require(target.resolve() == target and target.stat().st_size == member.size
            and header.startswith(b'\x7fELF\x02\x01') and header[18:20] == b'\x3e\x00',
            'expected an AMD64 ELF executable')
    target.chmod(0o500)


def verify(pin, directory, cosign, root):
    archive, bundle = acquire(pin, directory)
    proof = pin['verification']
    command([cosign, 'verify-blob', '--trusted-root', root, '--bundle', bundle,
             '--certificate-identity', proof['identity'], '--certificate-oidc-issuer', proof['issuer'],
             archive], directory, 'Sigstore verification')
    binary = directory/'trivy'
    extract(archive, binary)
    require(binary.is_file() and binary.resolve() == binary and binary.stat().st_nlink == 1,
            'unexpected executable path')
    version = command([binary, '--version'], directory, 'version check').strip()
    require(version == 'Version: '+pin['version'], 'unexpected effective version')
    print('Verified Linux AMD64', pin['version'], archive.stat().st_size, 'bytes', pin['sha256'])
    return binary


def subject():
    # The pinned service base includes npm. The delivery image removes it.
    sys.path.insert(0, str(ROOT/'implementation/scripts/dependencies'))
    try:
        from inventory import inventory
        from sources import manifest
        pin = inventory(ROOT)['images']['node']
        digest = manifest(pin)
    finally:
        sys.path.pop(0)
    require(pin.startswith('node:') and pin.endswith('@'+digest), 'expected pinned AMD64 manifest')
    return 'registry-1.docker.io/library/node@'+digest


def snapshot(cache):
    for name in ('trivy.db', 'metadata.json'):
        path = cache/'db'/name
        maximum = 3*1024**3 if name == 'trivy.db' else MIB
        require(path.resolve() == path and path.is_file() and path.stat().st_nlink == 1
                and 0 < path.stat().st_size <= maximum, 'invalid database snapshot')
    identity = runpy.run_path(str(ROOT/'src/vulnerability-database.py'))['identity'](cache)
    meta = identity['metadata']
    updated, downloaded, due = (datetime.fromisoformat(meta[k]) for k in ('UpdatedAt', 'DownloadedAt', 'NextUpdate'))
    require(updated <= downloaded <= datetime.now(timezone.utc) < due, 'database outside update window')
    return identity


def scan(check, binary, digest, image, cache, database):
    # Trivy fingerprints include Target, which for OS packages contains the
    # absolute SBOM path. Use the same path sequentially, keeping both originals.
    reports = cache.parent/'reports'
    reports.mkdir()
    sbom = reports/'sbom.cdx.json'
    flags = ['--timeout', '15m', '--cache-dir', cache, '--skip-db-update', '--skip-java-db-update',
             '--offline-scan', '--disable-telemetry', '--skip-version-check', '--cache-backend', 'memory']

    def run(operation, args):
        require(snapshot(cache) == database, 'database changed before '+operation)
        check_file(binary, digest, binary.stat().st_size)
        command([binary, operation, *flags, *args], reports, operation, seconds=910)
        require(snapshot(cache) == database, 'database changed during '+operation)

    run('image', ['--image-src', 'remote', '--platform', 'linux/amd64',
                  '--format', 'cyclonedx', '--output', sbom, image])
    version = binary.parent.name
    _, original = check['validate_inventory'](sbom, image, version)
    print('Validated original CycloneDX 1.7 inventory', version, image, flush=True)
    run('sbom', ['--scanners', 'vuln', '--ignore-unfixed=false', '--severity', 'UNKNOWN,LOW,MEDIUM,HIGH,CRITICAL',
                 '--pkg-types', 'os,library', '--ignorefile', '/dev/null', '--format', 'json',
                 '--output', reports/'vulnerabilities.json', sbom])
    require(sha(sbom) == original, 'original inventory changed')
    profile = check['validate'](reports, image, version, database)
    run('fs', ['--scanners', 'vuln', '--pkg-types', 'library', '--ignorefile', '/dev/null',
               '--list-all-pkgs', '--format', 'json', '--output', reports/'fixtures.json',
               ROOT/'implementation/tests/fixtures/vulnerabilities'])
    profile['fixtures'] = check['fixture_findings'](reports/'fixtures.json', version)
    reports.rename(binary.parent/'reports')
    return profile


def compare_scans(directory, binaries):
    check = runpy.run_path(str(Path(__file__).with_name('trivy_compatibility.py')))
    capacity(directory)
    image = subject()
    cache = directory/'cache'
    cache.mkdir()
    control, digest = binaries[0]
    check_file(control, digest, control.stat().st_size)
    command([control, 'image', '--cache-dir', cache, '--db-repository', 'ghcr.io/aquasecurity/trivy-db:2',
             '--download-db-only', '--disable-telemetry', '--skip-version-check'], directory,
            'database acquisition', limit=3*1024**3, seconds=600)
    database = snapshot(cache)
    print('DB schema 2', database['sha256']['trivy.db'], database['metadata']['UpdatedAt'], flush=True)
    previous = os.environ['PATH']
    try:
        os.environ['PATH'] = str(directory/'bin')+os.pathsep+previous
        profiles = [scan(check, binary, digest, image, cache, database) for binary, digest in binaries]
        return check['compare'](*profiles)
    finally:
        os.environ['PATH'] = previous


def assess(directory, compare=False):
    control, candidate = pins()
    cosign, root = verifier(directory, compare)
    binaries = []
    for pin in (control, candidate):
        arm = directory/pin['version']
        arm.mkdir()
        binary = verify(pin, arm, cosign, root)
        binaries.append((binary, sha(binary)))
    if compare:
        return compare_scans(directory, binaries)


def interrupt(*_):
    raise KeyboardInterrupt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', action='store_true', help='also assess the pinned Node base with one fresh DB')
    options = parser.parse_args()
    signal.signal(signal.SIGTERM, interrupt)
    try:
        require(platform.system() == 'Linux' and platform.machine() == 'x86_64', 'Linux AMD64 required')
        with scratch() as work:
            result = assess(work, options.compare)
    except (Exception, KeyboardInterrupt) as error:
        print('Assessment stopped:', str(error) if type(error) in (ValueError, RuntimeError)
              else type(error).__name__, file=sys.stderr)
        sys.exit(1)
    if result:
        print('Matched assessment', json.dumps(result))
    print('Private workspace retired. Adoption requires separate review.')
