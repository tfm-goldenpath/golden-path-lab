"""Read bounded public metadata. Only signed package indexes may supply candidate versions."""
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import json
import os
import re
import resource
import signal
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler

from packages import apk_version


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


MAX_RESPONSE = 16 * 1024**2


def get(url, *, limit=MAX_RESPONSE):
    """Fixed public vendor and repository APIs only."""
    try:
        with build_opener(NoRedirect).open(url, timeout=25) as response:
            headers = response.headers
            lengths = headers.get_all('Content-Length', [])
            encodings = headers.get_all('Transfer-Encoding', [])
            coding = headers.get_all('Content-Encoding', [])
            if (response.status != 200 or 'Content-Range' in headers or headers.defects
                    or (coding and (len(coding) != 1 or coding[0].lower() != 'identity'))
                    or len(lengths) > 1 or len(encodings) > 1
                    or (encodings and (lengths or encodings[0].lower() != 'chunked'))):
                raise HTTPException('unexpected metadata framing')
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError('metadata too large')
            # A bounded HTTPResponse.read can return a short body without raising IncompleteRead.
            if lengths:
                declared = lengths[0].strip(' \t')
                if not re.fullmatch('[0-9]+', declared) or (declared.lstrip('0') or '0') != str(len(data)):
                    raise HTTPException('invalid metadata length')
            return data
    except HTTPError as exc:
        raise ValueError(f'metadata HTTP {exc.code}') from None
    except (URLError, OSError, HTTPException):
        raise ValueError('metadata transport error') from None


def _inspect(pin, *flags):
    """Let Docker handle registry authentication, redirects and blob integrity."""
    env = {k: v for k, v in os.environ.items()
           if k.lower() in ('path', 'http_proxy', 'https_proxy', 'no_proxy', 'ssl_cert_file')}
    try:
        with tempfile.TemporaryDirectory(prefix='gp-oci-') as config:
            env.update(HOME=config, DOCKER_CONFIG=config)
            cmd = ['docker', '--config', config, 'buildx', 'imagetools', 'inspect', *flags, pin]
            result = subprocess.run(cmd, env=env, capture_output=True, timeout=60, check=True)
            if len(result.stdout) > 16 * 1024**2:
                raise ValueError('metadata too large')
            return result.stdout
    except subprocess.TimeoutExpired:
        raise ValueError('OCI inspection timeout') from None
    except (OSError, subprocess.SubprocessError):
        raise ValueError('OCI inspection failed') from None


def manifest(pin):
    """Hash the pinned manifest and check the platform on the exact selected digest."""
    match = re.fullmatch(r'((?:node|maven|eclipse-temurin):[0-9][\w.-]*)@(sha256:[a-f0-9]{64})', pin)
    if not match:
        raise ValueError('unsupported image')
    name, digest = match.groups()
    raw = _inspect(pin, '--raw')
    if 'sha256:' + hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('OCI manifest digest mismatch')
    index = json.loads(raw)
    if index.get('schemaVersion') != 2:
        raise ValueError('unsupported OCI schema')
    if 'manifests' in index:
        targets = [m.get('digest') for m in index['manifests']
                   if m.get('platform', {}).get('architecture') == 'amd64' and m['platform'].get('os') == 'linux']
        if len(targets) != 1 or not re.fullmatch('sha256:[a-f0-9]{64}', targets[0] or ''):
            raise ValueError('expected one Linux AMD64 image')
        digest, = targets
    elif 'layers' not in index or not re.fullmatch('sha256:[a-f0-9]{64}', index['config']['digest']):
        raise ValueError('invalid OCI config digest')
    # Buildx checks the config against its descriptor before decoding .Image.
    # A missing config, digest mismatch or unrecognized output is fatal.
    # Older Buildx interprets templates starting with .Manifest as a request
    # for the human-readable summary.
    fields = '{{.Image.OS}} {{.Image.Architecture}} {{.Manifest.Digest}}'
    result = _inspect(name + '@' + digest, '--format', fields)
    if result.split() != [b'linux', b'amd64', digest.encode()]:
        raise ValueError('expected the pinned Linux AMD64 image')
    return digest


# Presence has been checked for these origins in Alpine 3.23 main. New
# inventory entries need a separate coverage decision before classification.
SECDB_ORIGINS = frozenset({'busybox', 'openssl'})
NOBLE_ORIGINS = frozenset({'apt', 'glibc', 'shadow'})
NOBLE_URL = 'https://ubuntu.com/security/notices.json'
NOBLE_PAGE = 20
NOBLE_MAX_PAGES = 256
NOBLE_MAX_BYTES = 128 * 1024**2
# The hosted simulation took 315 s. Keep headroom within the 20-minute job.
NOBLE_SECONDS = 480
NOBLE_ADDRESS_SPACE = 512 * 1024**2
NOBLE_MAX_FIXES = 256
DEB_VERSION = r'(?:[0-9]+:)?[0-9][0-9a-zA-Z.+~-]{0,127}'


def _feed(data):
    def unique(pairs):
        record = dict(pairs)
        if len(record) != len(pairs):
            raise ValueError('duplicate field in advisory metadata')
        return record

    def reject_constant(_):
        raise ValueError('invalid advisory JSON')

    try:
        feed = json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise ValueError('invalid advisory JSON') from None
    if not isinstance(feed, dict):
        raise ValueError('invalid advisory metadata')
    return feed


def _package_name(name):
    # Validate before filtering. Broken identities could hide a matching fix.
    return isinstance(name, str) and re.fullmatch(r'[!-~]+', name) is not None


@contextmanager
def _history_limits():
    """Bound DNS, trickling responses and JSON expansion in the single-threaded Linux CLI."""
    class Deadline(Exception):
        pass

    def expired(*_):
        raise Deadline

    if signal.getitimer(signal.ITIMER_REAL)[0]:
        raise ValueError('Ubuntu notices timer unavailable')
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    limit = NOBLE_ADDRESS_SPACE if soft == resource.RLIM_INFINITY else min(soft, NOBLE_ADDRESS_SPACE)
    previous = signal.signal(signal.SIGALRM, expired)
    try:
        if limit != soft:
            resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
        signal.setitimer(signal.ITIMER_REAL, NOBLE_SECONDS)
        yield limit
    except Deadline:
        raise ValueError('Ubuntu notices time limit') from None
    except MemoryError:
        raise ValueError('Ubuntu notices memory limit') from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if limit != soft:
            resource.setrlimit(resource.RLIMIT_AS, (soft, hard))


def _noble_row(notice, origins):
    """Project only the public Noble source fixes, never release text or binary names."""
    code = notice.get('id') if isinstance(notice, dict) else None
    if (not isinstance(code, str) or not re.fullmatch(r'(?:USN|LSN|SSN)-[0-9]{1,5}-[0-9]{1,2}', code)
            or notice.get('is_hidden', False) is not False):
        raise ValueError('invalid Ubuntu notice ID')
    releases = notice.get('release_packages')
    packages = releases.get('noble') if isinstance(releases, dict) else None
    if not isinstance(packages, list) or not packages:
        raise ValueError('missing Noble notice packages')
    fixes = {}
    for pkg in packages:
        if (not isinstance(pkg, dict) or type(pkg.get('is_source')) is not bool
                or not _package_name(pkg.get('name'))
                or not isinstance(pkg.get('version'), str) or not pkg['version'].strip()):
            raise ValueError('invalid Ubuntu notice package')
        name = pkg['name']
        if name not in origins or not pkg['is_source']:
            continue
        if (not code.startswith('USN-') or pkg.get('package_type', 'deb') != 'deb'
                or len(pkg['version']) > 128 or not re.fullmatch(DEB_VERSION, pkg['version'])):
            raise ValueError('unsupported Ubuntu source advisory')
        if name in fixes:
            raise ValueError('ambiguous Ubuntu source advisory')
        fixes[name] = pkg['version']
    return code, tuple(sorted(fixes.items()))


def _noble_history(origins):
    """Check page boundaries and revisit the head. This API has no snapshot token."""
    if not origins or not origins <= NOBLE_ORIGINS:
        raise ValueError('unknown Ubuntu package coverage')
    started = time.monotonic()
    size = largest = requests = 0
    total = None

    def read(offset, *, revisit=False):
        nonlocal size, largest, requests
        remaining = NOBLE_MAX_BYTES - size
        if remaining <= 0:
            raise ValueError('Ubuntu notices byte limit')
        # Explicit and default newest order use different cache keys for the final check.
        url = f'{NOBLE_URL}?release=noble&limit={NOBLE_PAGE}&offset={offset}'
        data = get(url if revisit else url + '&order=newest', limit=min(MAX_RESPONSE, remaining))
        requests += 1
        size += len(data)
        largest = max(largest, len(data))
        page = _feed(data)
        if (any(type(page.get(k)) is not int for k in ('offset', 'limit', 'total_results'))
                or page['offset'] != offset or page['limit'] != NOBLE_PAGE or page['total_results'] <= 0
                or (total is not None and total != page['total_results'])):
            raise ValueError('inconsistent Ubuntu notices pagination')
        count = page['total_results']
        if count > 1 + NOBLE_MAX_PAGES * (NOBLE_PAGE - 1):
            raise ValueError('Ubuntu notices page limit')
        rows = page.get('notices')
        if not isinstance(rows, list) or len(rows) != min(NOBLE_PAGE, count - offset):
            raise ValueError('incomplete Ubuntu notices page')
        return count, [_noble_row(row, origins) for row in rows]

    result, seen = {}, set()
    counts = dict.fromkeys(origins, 0)
    older = dict.fromkeys(origins, 0)
    with _history_limits() as address_space:
        total, first = read(0)
        rows = first
        while True:
            for code, fixes in rows:
                if code in seen:
                    raise ValueError('duplicate Ubuntu notice ID')
                seen.add(code)
                for name, version in fixes:
                    counts[name] += 1
                    if len(seen) > 100:
                        older[name] += 1
                    result.setdefault((name, version), []).append(
                        dict(id=code, url='https://ubuntu.com/security/notices/' + code))
                    if len(result) > NOBLE_MAX_FIXES:
                        raise ValueError('Ubuntu notices fix limit')
            if len(seen) == total:
                break
            # One shared record catches a shifted boundary even at a constant total.
            _, following = read(len(seen) - 1)
            if following[0] != rows[-1]:
                raise ValueError('inconsistent Ubuntu notices boundary')
            rows = following[1:]
        pages = requests
        if pages > 1 and read(0, revisit=True)[1] != first:
            raise ValueError('changed Ubuntu notices head')
        if not all(counts.values()):
            raise ValueError('incomplete Ubuntu origin coverage')
    elapsed = time.monotonic() - started
    if elapsed >= NOBLE_SECONDS:
        raise ValueError('Ubuntu notices time limit')
    return result, dict(total=total, pages=pages, requests=requests, bytes=size, largestPageBytes=largest,
                        addressSpaceBytes=address_space, processPeakKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        elapsedMs=round(elapsed * 1000), matches=counts, beyond100=older)


def _alpine_advisories(families):
    expected = set(families)
    if not expected or not expected <= SECDB_ORIGINS:
        raise ValueError('unknown Alpine package coverage')
    feed = _feed(get('https://secdb.alpinelinux.org/v3.23/main.json'))
    if (feed.get('distroversion') != 'v3.23' or feed.get('reponame') != 'main'
            or not isinstance(feed.get('packages'), list)):
        raise ValueError('unknown Alpine feed')
    result, seen = {}, set()
    for row in feed['packages']:
        pkg = row.get('pkg') if isinstance(row, dict) else None
        name = pkg.get('name') if isinstance(pkg, dict) else None
        if not _package_name(name):
            raise ValueError('invalid Alpine package identity')
        if name not in expected:
            continue
        if name in seen or not isinstance(pkg.get('secfixes'), dict):
            raise ValueError('inconsistent Alpine package notices')
        seen.add(name)
        for version, fixes in pkg['secfixes'].items():
            if (not version.strip() or not isinstance(fixes, list)
                    or not all(isinstance(item, str) and item.strip() for item in fixes)):
                raise ValueError('invalid Alpine advisory list')
            ids = sorted(set(re.findall(r'\bCVE-\d{4}-\d{4,}\b', ' '.join(fixes))))
            result[name, version] = [dict(id=c, url='https://security.alpinelinux.org/vuln/' + c) for c in ids]
    if seen != expected:
        raise ValueError('incomplete Alpine package coverage')
    return result


def advisories(ecosystem, families, *, coverage=None):
    """Return a vendor index only after the entire bounded scan succeeds."""
    if ecosystem == 'apk':
        return _alpine_advisories(families)
    if ecosystem != 'deb':
        raise ValueError('unknown ecosystem')
    fixes, metrics = _noble_history(set(families))
    if coverage is not None:
        coverage['deb'] = dict(source=NOBLE_URL, release='noble', scope='public-source-USN',
                               status='complete', transactional=False, distinctFixes=len(fixes), **metrics,
                               limits=dict(pageSize=NOBLE_PAGE, pages=NOBLE_MAX_PAGES,
                                           requests=NOBLE_MAX_PAGES + 1, bytes=NOBLE_MAX_BYTES,
                                           responseBytes=MAX_RESPONSE, seconds=NOBLE_SECONDS,
                                           distinctFixes=NOBLE_MAX_FIXES))
    return fixes


def _later(ecosystem, version, baseline):
    """Compare only supported package versions. Never guess from string order."""
    if ecosystem == 'apk':
        return apk_version(version) > apk_version(baseline)
    if ecosystem != 'deb' or any(not re.fullmatch(DEB_VERSION, v) for v in (version, baseline)):
        raise ValueError('unsupported advisory version')
    try:
        result = subprocess.run(['dpkg', '--compare-versions', version, 'gt', baseline],
                                capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        raise ValueError('Debian version comparison unavailable') from None
    if result.returncode not in (0, 1) or result.stderr:
        raise ValueError('invalid Debian version comparison')
    return result.returncode == 0


def _window(family, current, target, notices):
    """Partition fixes since the pin into covered, unattributed and still pending."""
    ecosystem, pin = current['ecosystem'], current['version']
    if target != pin and not _later(ecosystem, target, pin):
        raise ValueError('non-increasing package version')
    covered, pending, unknown = {}, {}, []
    for (origin, fixed), entries in notices.items():
        if family != origin:
            continue
        # Alpine secdb also retains the zero marker and old OpenSSL 1.1.1
        # letter releases. Exclude only known history below the numeric pin.
        if ecosystem == 'apk' and (fixed == '0' or (
                family == 'openssl' and re.fullmatch(r'1\.1\.1[a-z]-r[0-9]+', fixed)
                and apk_version(pin)[:3] > (1, 1, 1))):
            continue
        if not _later(ecosystem, fixed, pin):
            continue
        ahead = _later(ecosystem, fixed, target)
        if not entries:
            if ahead:
                pending['', fixed] = dict(fixedVersion=fixed)
            else:
                unknown.append(fixed)
        for item in entries:
            bucket = pending if ahead else covered
            bucket[item['id'], fixed] = dict(item, fixedVersion=fixed)
    return ([covered[k] for k in sorted(covered)], [pending[k] for k in sorted(pending)], sorted(unknown))


def assess(family, current, observed, notices):
    """Keep availability and advisory matches independent, including for withdrawn pins."""
    if type(observed.get('available')) is not bool or observed.get('packages') != current['packages']:
        raise ValueError('incomplete package group')
    version = observed['version']
    matches, pending, unknown = _window(family, current, version, notices)
    if current['ecosystem'] == 'apk':
        source = 'https://dl-cdn.alpinelinux.org/alpine/v3.23/main/x86_64/'
    else:
        source = f"https://snapshot.ubuntu.com/ubuntu/{observed['snapshot']}/"
        if current['version'] == version and current['hashes'] != observed['hashes']:
            raise ValueError('conflicting hashes for unchanged versions')
    if not observed['available']:
        kind = 'withdrawn'
    elif version == current['version']:
        kind = 'pending' if pending else 'current'
    elif unknown:
        kind = 'unclassified'
    elif matches:
        kind = 'security'
    elif current['ecosystem'] == 'deb':
        # A security entry without an attributable advisory needs manual review.
        kind = 'unclassified'
    else:
        kind = 'functional'
    return dict(classification=kind, source=source, advisories=matches,
                pendingAdvisories=pending, unattributedFixes=unknown)
