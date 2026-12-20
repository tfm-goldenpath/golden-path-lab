"""Read bounded public metadata. Only signed package indexes may supply candidate versions."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler

from packages import apk_version


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get(url):
    """Fixed public vendor and repository APIs only."""
    try:
        with build_opener(NoRedirect).open(url, timeout=25) as response:
            data = response.read(16 * 1024**2 + 1)
            if len(data) > 16 * 1024**2:
                raise ValueError('metadata too large')
            return data
    except HTTPError as exc:
        raise ValueError(f'metadata HTTP {exc.code}') from None
    except (URLError, OSError):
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


def _noble_notices():
    # Canonical caps /notices.json at twenty notices per response.
    seen = set()
    for offset in range(0, 100, 20):
        url = f'https://ubuntu.com/security/notices.json?release=noble&limit=20&offset={offset}'
        notices = json.loads(get(url)).get('notices')
        if (not isinstance(notices, list) or len(notices) > 20 or
                not any('noble' in n.get('release_packages', {}) for n in notices)):
            raise ValueError('unknown Ubuntu notices feed')
        for notice in notices:
            if notice['id'] in seen:
                raise ValueError('inconsistent Ubuntu notices pages')
            seen.add(notice['id'])
            yield notice
        if len(notices) < 20:
            return


def advisories(ecosystem, families):
    """Index exact vendor fixes separately from the scanner. No inference from counts."""
    result = {}
    if ecosystem == 'apk':
        feed = json.loads(get('https://secdb.alpinelinux.org/v3.23/main.json'))
        if (feed.get('distroversion') != 'v3.23' or feed.get('reponame') != 'main'
                or not feed.get('packages')):
            raise ValueError('unknown Alpine feed')
        seen = set()
        for row in feed['packages']:
            pkg = row['pkg']
            name = pkg['name']
            if name in families:
                if name in seen or not isinstance(pkg.get('secfixes'), dict):
                    raise ValueError('inconsistent Alpine package notices')
                seen.add(name)
                for version, fixes in pkg['secfixes'].items():
                    if not isinstance(fixes, list) or not all(isinstance(item, str) for item in fixes):
                        raise ValueError('invalid Alpine advisory list')
                    ids = sorted(set(re.findall(r'\bCVE-\d{4}-\d{4,}\b', ' '.join(fixes))))
                    result[name, version] = [dict(id=c, url='https://security.alpinelinux.org/vuln/' + c)
                                             for c in ids]
    elif ecosystem == 'deb':
        for notice in _noble_notices():
            usn = notice['id']
            if not re.fullmatch(r'USN-\d+-\d+', usn):
                continue
            for pkg in notice['release_packages'].get('noble', []):
                if pkg['name'] in families and type(pkg.get('is_source')) is not bool:
                    raise ValueError('invalid Ubuntu source identity')
                if pkg['name'] in families and pkg.get('is_source') is True:
                    key = (pkg['name'], pkg['version'])
                    result.setdefault(key, []).append(dict(id=usn, url='https://ubuntu.com/security/notices/' + usn))
    else:
        raise ValueError('unknown ecosystem')
    return result


def _later(ecosystem, version, baseline):
    """Compare only supported package versions. Never guess from string order."""
    if ecosystem == 'apk':
        return apk_version(version) > apk_version(baseline)
    if ecosystem != 'deb' or any(not re.fullmatch(r'(?:[0-9]+:)?[0-9][0-9a-zA-Z.+~-]{0,127}', v)
                                 for v in (version, baseline)):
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
