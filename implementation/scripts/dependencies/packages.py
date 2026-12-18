"""Authenticated, read-only package discovery for the two Linux amd64 runtimes."""

from datetime import datetime
import json
import re
import secrets
import subprocess
import time


_ALPINE = 'https://dl-cdn.alpinelinux.org/alpine/v3.23'
_APK = f'''[ "$(apk --print-arch)" = x86_64 ] || exit 81
[ "$(cat /etc/apk/repositories)" = "{_ALPINE}/main
{_ALPINE}/community" ] || exit 82
'''
_QUERY = _APK + '''exec apk query --quiet --timeout 20 --no-cache --from repositories --available \
    --match name --all-matches --fields name,version,origin,arch,download-url --format json "$@"'''
_SOLVE = _APK + '''exec apk add --timeout 20 --no-cache --simulate --upgrade "$@"'''

# Keep installed packages out of the signed metadata query. Use the actual
# installed database for the simulated upgrade, with no external APT sources.
_APT = r'''export LC_ALL=C APT_CONFIG=/tmp/apt.conf
[ "$(dpkg --print-architecture)" = amd64 ] || exit 81
mkdir /tmp/empty /tmp/lists /tmp/lists/partial /tmp/cache /tmp/log
: > /tmp/status
cat > "$APT_CONFIG" <<'END'
Dir::Etc::parts "/tmp/empty";
Dir::Etc::sourceparts "/tmp/empty";
Dir::Etc::sourcelist "/tmp/sources.list";
Dir::State::lists "/tmp/lists";
Dir::Cache "/tmp/cache";
Dir::Cache::pkgcache "";
Dir::Cache::srcpkgcache "";
Dir::Log "/tmp/log";
Acquire::Languages "none";
Acquire::Retries "0";
Acquire::https::Timeout "15";
END
printf 'deb [arch=amd64 target=Packages signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/%s/ noble-security main\n' "$1" > /tmp/sources.list
shift
apt-get --error-on=any update >&2
for pin do
    name=${pin%%=*}
    # --only-upgrade can silently skip a target missing from the base image.
    [ "$(dpkg-query -W -f='${Status}' "$name")" = 'install ok installed' ] || exit 84
    apt-cache -o Dir::State::status=/tmp/status --no-all-versions show "$name" > /tmp/record
    version=$(awk '/^Version: / {print $2}' /tmp/record)
    dpkg --compare-versions "$version" ge "${pin#*=}" || exit 83
    awk '/^(Package|Version|Source|Architecture|SHA256): /' /tmp/record
    printf '\n'
    shift
    set -- "$@" "$name=$version"
done
exec apt-get --simulate --no-install-recommends --no-remove --reinstall --only-upgrade install "$@" >&2'''


class _Transient(ValueError):
    """Network fault eligible for one clean APT acquisition."""


def _retire(owner):
    """The CLI can time out before --rm runs. Select only our random label."""
    listing = ['docker', 'ps', '-aq', '--no-trunc', '--filter', 'label=' + owner]

    def docker(command):
        return subprocess.run(command, capture_output=True, text=True, timeout=15, check=True).stdout.strip()

    try:
        cid = docker(listing)
        if cid:
            if not re.fullmatch('[a-f0-9]{64}', cid):
                raise ValueError('package check: ambiguous ownership')
            docker(['docker', 'rm', '--force', cid])
            if docker(listing):
                raise ValueError('package check: cleanup failed')
    except (OSError, subprocess.SubprocessError):
        raise ValueError('package check: cleanup failed') from None


def _failure(code, text):
    if code == 84:
        return 'missing-base-package'
    if code == 81 or re.search('exec format error|no matching manifest', text):
        return 'architecture'
    if re.search('signature|no_pubkey|badsig|hash sum mismatch|checksum mismatch|'
                 'integrity error|index format error|invalid index', text):
        return 'index-integrity'
    if re.search(r'timeout|timed out|temporary (error|failure)|connection reset|dns: transient|'
                 r'\bhttp(?:/\d(?:\.\d)?)?\s+(?:408|429|500|502|503|504)\b|'
                 r'\b(408 Request Timeout|429 Too Many Requests|500 Internal Server Error|502 Bad Gateway|'
                 r'503 Service Unavailable|504 Gateway Timeout)\b', text, re.I):
        return 'transport'
    if 'not signed' in text:
        return 'index-integrity'
    if code == 83:
        return 'downgrade'
    if re.search('unable to select packages|unmet dependencies|held broken packages', text):
        return 'dependency-conflict'
    return 'repository'


def _launch(image, script, *args):
    owner = 'gp.dependency-check=' + secrets.token_hex(16)
    command = ['docker', 'run', '--rm', '--quiet', '--label', owner, '--platform', 'linux/amd64',
               '--read-only', '--user', '65534:65534', '--cap-drop=ALL', '--security-opt=no-new-privileges',
               '--memory=512m', '--cpus=1', '--pids-limit=64', '--tmpfs', '/tmp:rw,noexec,nosuid,nodev,size=160m,mode=1777',
               '--entrypoint', '/bin/sh', image, '-ec', script, 'package-check', *args]
    try:
        return subprocess.run(command, capture_output=True, text=True, errors='replace', timeout=150)
    finally:
        _retire(owner)


def apk_resolution_probe(image, *pins):
    """Reuse the solver and cleanup while preserving the producer's diagnostics."""
    return _launch(image, _SOLVE, *pins)


def _run(image, script, *args):
    try:
        proc = _launch(image, script, *args)
        # APK may return success on a partial fetch. Never infer absence then.
        if proc.returncode or re.search(r'^WARNING: (?:fetching|opening)', proc.stderr, re.M | re.I):
            reason = _failure(proc.returncode, proc.stderr.lower())
            error = _Transient if reason == 'transport' else ValueError
            raise error('package check: ' + reason)
        return proc.stdout
    except subprocess.TimeoutExpired:
        raise ValueError('package check: timeout') from None
    except OSError:
        raise ValueError('package check: launcher') from None


def _apk_version(value):
    match = re.fullmatch(r'([0-9]+)\.([0-9]+)\.([0-9]+)-r([0-9]+)', value)
    if not match:
        raise ValueError('apk: unsupported version')
    return tuple(map(int, match.groups()))


def _alpine(image, groups):
    names = {name: origin for origin, family in groups.items() for name in family['packages']}
    try:
        rows = json.loads(_run(image, _QUERY, *names))
    except json.JSONDecodeError:
        raise ValueError('apk: invalid query output') from None
    except ValueError as exc:
        raise ValueError(f'apk query: {exc}') from None
    if not isinstance(rows, list):
        raise ValueError('apk: invalid index')
    versions = {name: set() for name in names}
    for row in rows:
        if not isinstance(row, dict) or not {'name', 'version', 'origin', 'arch', 'download-url'} <= row.keys():
            raise ValueError('apk: incomplete index fields')
        name, version = row['name'], row['version']
        if name not in names or row['origin'] != names[name]:
            raise ValueError('apk: wrong origin')
        # The binsh symlink can be indexed for the target or as portable data.
        if row['arch'] != 'x86_64' and not (name == 'busybox-binsh' and row['arch'] == 'noarch'):
            raise ValueError(f'apk: architecture mismatch for {name}')
        url = f'{_ALPINE}/main/x86_64/{name}-{version}.apk'
        if row['download-url'] != url or version in versions[name]:
            raise ValueError('apk: unexpected repository or duplicate')
        versions[name].add(version)

    results, constraints, pinned = {}, [], []
    for origin, family in groups.items():
        members = family['packages']
        candidates = [versions[name] for name in members]
        if not candidates[0] or any(v != candidates[0] for v in candidates):
            raise ValueError('apk: incomplete source family')
        version = max(candidates[0], key=_apk_version)
        if _apk_version(version) < _apk_version(family['version']):
            raise ValueError('apk: downgrade')
        results[origin] = dict(available=family['version'] in candidates[0], version=version, packages=members)
        constraints.extend(f'{name}={version}' for name in members)
        pinned.extend(f"{name}={family['version']}" for name in members)
    if constraints != pinned and all(info['available'] for info in results.values()):
        _run(image, _SOLVE, *pinned)
    try:
        _run(image, _SOLVE, *constraints)
    except ValueError as exc:
        raise ValueError(f'apk solve: {exc}') from None
    return results


def _ubuntu(image, origin, family, snapshot):
    members = family['packages']
    args = [f"{name}={family['version']}" for name in members]
    # As in the Dockerfile, do not resume partial content using the base APT.
    try:
        data = _run(image, _APT, snapshot, *args)
    except _Transient:
        time.sleep(3)
        data = _run(image, _APT, snapshot, *args)
    hashes, versions = {}, set()
    for entry in re.split(r'\n\n+', data.strip()):
        fields = {}
        for key, value in re.findall(r'^(Package|Version|Source|Architecture|SHA256): (.+)$', entry, re.M):
            if key in fields:
                raise ValueError('deb: duplicate index field')
            fields[key] = value
        name, version = fields['Package'], fields['Version']
        if name not in members or name in hashes or fields.get('Source', name).split(' ')[0] != origin:
            raise ValueError('deb: wrong origin or duplicate')
        if fields['Architecture'] != ('all' if name == 'locales' else 'amd64'):
            raise ValueError('deb: architecture')
        if not re.fullmatch('[0-9a-f]{64}', fields['SHA256']) or not re.fullmatch(r'[0-9][0-9a-zA-Z.+:~-]*', version):
            raise ValueError('deb: invalid signed metadata')
        hashes[name] = fields['SHA256']
        versions.add(version)
    if len(versions) != 1 or set(hashes) != set(members):
        raise ValueError('deb: incomplete source family')
    version = versions.pop()
    available = family['version'] == version
    if available and family['hashes'] != hashes:
        raise ValueError('deb: checksum mismatch')
    return dict(available=available, version=version, packages=members, hashes=hashes, snapshot=snapshot)


def _check_date(value):
    try:
        if not re.fullmatch(r'[0-9]{8}T[0-9]{6}Z', value):
            raise ValueError
        datetime.strptime(value, '%Y%m%dT%H%M%SZ')
    except (TypeError, ValueError):
        raise ValueError('deb: invalid snapshot') from None


def discover(inv, ecosystem, *, snapshot=None):
    """Check current pins first. Only propose updates from authenticated indexes."""
    if ecosystem not in ('apk', 'deb'):
        raise ValueError('unknown package ecosystem')
    if snapshot is not None:
        _check_date(snapshot)
    try:
        apk = ecosystem == 'apk'
        image = inv['images']['node' if apk else 'runtime']
        base = r'node:[0-9.]+-alpine3\.23' if apk else r'eclipse-temurin:[0-9._]+-jre-noble'
        if not re.fullmatch(base + '@sha256:[0-9a-f]{64}', image):
            raise ValueError('unsupported image')
        groups = {k: v for k, v in inv['families'].items() if v['ecosystem'] == ecosystem}
        if not groups or any(not re.fullmatch('[a-z][a-z0-9_.-]+', name)
                             for v in groups.values() for name in v['packages']):
            raise ValueError('invalid package selection')
        if apk:
            return _alpine(image, groups)
        results = {}
        for origin, family in groups.items():
            _check_date(family['snapshot'])
            current = _ubuntu(image, origin, family, family['snapshot'])
            if snapshot and snapshot > family['snapshot']:
                candidate = _ubuntu(image, origin, family, snapshot)
                if candidate['version'] != current['version']:
                    candidate['available'] = current['available']
                    current = candidate
            results[origin] = current
        return results
    except _Transient:
        raise ValueError('package check: transport') from None
    except (KeyError, TypeError, IndexError, json.JSONDecodeError):
        raise ValueError('invalid package metadata') from None
