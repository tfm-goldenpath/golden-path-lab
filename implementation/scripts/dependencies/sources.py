"""Read bounded public metadata. Only signed package indexes may supply candidate versions."""
import hashlib
import json
import re
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, Request


class SecureRedirect(HTTPRedirectHandler):
    # Exact Docker distribution endpoints, including the anonymous blob store.
    hosts = {'production.cloudfront.docker.com', 'production.cloudflare.docker.com',
             'docker-images-prod.6aa30f8b08e16409b46e0173d6de2f56.r2.cloudflarestorage.com'}

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destination = urlsplit(newurl)
        if (re.fullmatch(r'https://registry-1\.docker\.io/v2/library/[\w-]+/blobs/sha256:[0-9a-f]{64}', req.full_url)
                and destination.scheme == 'https' and destination.netloc in self.hosts):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        return None


def get(url, headers=None):
    """Fixed HTTPS endpoints only. Never forward a registry bearer token."""
    try:
        req = Request(url)
        for key, value in (headers or {}).items():
            req.add_unredirected_header(key, value)
        with build_opener(SecureRedirect).open(req, timeout=25) as response:
            data = response.read(16 * 1024**2 + 1)
            if len(data) > 16 * 1024**2:
                raise ValueError('metadata too large')
            return data
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            category = 'registry' if url.startswith('https://registry-1.docker.io/') else 'source'
            host = urlsplit(exc.headers.get('Location', '')).hostname or ''
            if category != 'registry' or not re.fullmatch(
                    r'[a-z0-9.-]{1,48}\.(?:docker\.com|docker\.io|cloudfront\.net|cloudflarestorage\.com)', host):
                host = 'other'
            raise ValueError(f'{category} unexpected redirect HTTP {exc.code} {host}') from None
        raise ValueError(f'metadata HTTP {exc.code}') from None
    except (URLError, OSError):
        raise ValueError('metadata transport error') from None


def manifest(pin):
    """Authenticate the index by content, then select the Linux AMD64 descriptor."""
    match = re.fullmatch(r'(node|maven|eclipse-temurin):[0-9][\w.-]*@sha256:([a-f0-9]{64})', pin)
    if not match:
        raise ValueError('unsupported image')
    name, digest = match.groups()
    path = 'library/' + name
    token = json.loads(get('https://auth.docker.io/token?service=registry.docker.io&scope=repository:' +
                           path + ':pull')).get('token')
    if not token or not isinstance(token, str):
        raise ValueError('registry authorization unavailable')
    raw = get('https://registry-1.docker.io/v2/' + path + '/manifests/sha256:' + digest, {
        'Authorization': 'Bearer ' + token,
        'Accept': 'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, '
                  'application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'})
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('OCI index digest mismatch')
    index = json.loads(raw)
    if index.get('schemaVersion') == 2 and 'config' in index and 'layers' in index:
        config_digest = index['config']['digest']
        if not re.fullmatch('sha256:[a-f0-9]{64}', config_digest):
            raise ValueError('invalid OCI config digest')
        config = get('https://registry-1.docker.io/v2/' + path + '/blobs/' + config_digest,
                     {'Authorization': 'Bearer ' + token})
        if 'sha256:' + hashlib.sha256(config).hexdigest() != config_digest:
            raise ValueError('OCI config digest mismatch')
        platform = json.loads(config)
        if platform.get('architecture') != 'amd64' or platform.get('os') != 'linux':
            raise ValueError('expected a Linux AMD64 image')
        return 'sha256:' + digest
    targets = [m.get('digest') for m in index.get('manifests', [])
               if m.get('platform', {}).get('architecture') == 'amd64' and m['platform'].get('os') == 'linux']
    if (index.get('schemaVersion') != 2 or len(targets) != 1
            or not re.fullmatch('sha256:[a-f0-9]{64}', targets[0] or '')):
        raise ValueError('expected one Linux AMD64 image')
    return targets[0]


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
                if pkg['name'] in families and pkg.get('is_source') is True:
                    key = (pkg['name'], pkg['version'])
                    result.setdefault(key, []).append(dict(id=usn, url='https://ubuntu.com/security/notices/' + usn))
    else:
        raise ValueError('unknown ecosystem')
    return result


def assess(family, current, observed, notices):
    """Keep availability and advisory matches independent, including for withdrawn pins."""
    if type(observed.get('available')) is not bool or observed.get('packages') != current['packages']:
        raise ValueError('incomplete package group')
    version = observed['version']
    matches = notices.get((family, version), [])
    if current['ecosystem'] == 'apk':
        source = 'https://dl-cdn.alpinelinux.org/alpine/v3.23/main/x86_64/'
    else:
        source = f"https://snapshot.ubuntu.com/ubuntu/{observed['snapshot']}/"
        if current['version'] == version and current['hashes'] != observed['hashes']:
            raise ValueError('conflicting hashes for unchanged versions')
    if not observed['available']:
        kind = 'withdrawn'
    elif version == current['version']:
        kind = 'current'
    elif matches:
        kind = 'security'
    elif current['ecosystem'] == 'deb' or (family, version) in notices:
        # A security entry without an attributable advisory needs manual review.
        kind = 'unclassified'
    else:
        kind = 'functional'
    return dict(classification=kind, source=source, advisories=matches)
