"""Read known Maven, package, image and tool pins as data from two Git snapshots."""
import json
import re
import xml.etree.ElementTree as ET

from inventory import APK, DEB, ENV, FIXED, JAVA, NODE, TOOLCHAIN, image_contract
from updates import paths

POM = 'templates/java-http/service/pom.xml'
LOCK = 'implementation/tools.lock.json'
QUALITY = 'src/java-quality-toolchain.json'
DEV = 'implementation/.devcontainer/Dockerfile'
PROBES = ('.devcontainer/implementation', '.devcontainer/defense', 'implementation/.devcontainer')
PROFILES = {f'{root}/devcontainer.json': f'{root}/devcontainer-lock.json' for root in PROBES}
CONTAINERS = frozenset(PROFILES) | frozenset(PROFILES.values())
STARTERS = ('templates/node-http/.github/workflows/ci.yml', 'templates/java-http/.github/workflows/ci.yml')
CONTROLLER = 'src/envelope-controller.py'
CONFIG_TEST = 'implementation/tests/environment/config.test.mjs'
INSTALL_TEST = 'implementation/tests/unit/tool-installer.test.mjs'
COSIGN = ('src/envelope-authorization.mjs', 'implementation/tests/integration/experimental-envelope-authentication.mjs')
GUARDS = frozenset({CONTROLLER, CONFIG_TEST, INSTALL_TEST, *COSIGN, *STARTERS})
INPUTS = frozenset({POM, LOCK, QUALITY, DEV, ENV, FIXED, JAVA, NODE, TOOLCHAIN}) | CONTAINERS
ADAPTER = 'implementation/scripts/dependencies/maintenance.py'
JAVA_REVIEW = ['src/consumer.mjs', 'src/java-quality-contract.py', 'src/java-quality-runner.py',
               'implementation/tests/policies/test_dependabot_maven.py',
               'implementation/tests/unit/test_java_consumer.py',
               'implementation/tests/integration/java-quality.mjs', 'implementation/tests/unit/java-consumer.test.mjs']
JAVA_CHECKS = ['maven-verify', 'java-assertion-negative', 'java-link-negative', 'java-quality',
               'jacoco-coverage', 'consumer-migration', 'java-delivery']
TOOLS = ['implementation/scripts/install-security-tools.sh', 'src/check-tool-versions.py',
         INSTALL_TEST, 'implementation/tests/policies/test_tool_versions.py']
ENVIRONMENT = ['implementation/.devcontainer/install-tools.sh', CONFIG_TEST, 'src/check-environment.sh']
BUILD_CHECKS = ['dependency-inventory', 'signed-resolution', 'consumer-migration', 'image-build', 'sbom', 'trivy',
                'admission']
TOOL_NAMES = {'cosign', 'trivy', 'kyverno', 'conftest', 'act', 'helm'}
ENV_PINS = {'NODE': None, 'DOCKER': None, 'NPM': 'NPM_INTEGRITY', 'KIND': 'KIND_SHA256',
            'BUILDX': 'BUILDX_SHA256', 'KUBERNETES': 'KUBECTL_SHA256'}
NS = '{http://maven.apache.org/POM/4.0.0}'
VERSION = r'[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}'
SRI = r'sha512-[A-Za-z0-9+/]{85}[AQgw]=='
DIGEST = r'[0-9a-f]{64}'


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('Duplicate dependency declaration')
        result[key] = value
    return result


def _row(ecosystem, name, old, new, changed, canonical, related, checks, consumers, action, *,
         missing=(), reason='Functional compatibility requires verification.', locations=(),
         status='REVIEW_REQUIRED'):
    affected = set(canonical) | set(related)
    return dict(ecosystem=ecosystem, dependency=name, current=old, proposed=new,
                status='INCOMPLETE' if missing else status, changed=sorted(changed & affected),
                canonical=sorted(canonical), related=sorted(related), missing=sorted(missing),
                requiredChecks=checks, consumers=consumers, humanReviewRequired=True, rebuild=True,
                integration=True, reason=reason, recommendation=action, locations=sorted(locations))


def _version(value, name=None):
    pattern = VERSION + (r'\+[0-9]{1,6}' if name == 'jdk' else '')
    if value is not None and (not isinstance(value, str) or not re.fullmatch(pattern, value)):
        raise ValueError('Expected an exact numeric release')
    return value


def _project(text):
    if '<!DOCTYPE' in text or '<!ENTITY' in text or '\x00' in text:
        raise ValueError('Unsafe Maven document')
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise ValueError('Malformed Maven document') from None
    if root.tag != NS + 'project':
        raise ValueError('Unexpected POM namespace')
    return root


def _pom(text):
    """Keep element order and configuration, masking only supported direct version text."""
    if text is None:
        return {}, None
    root = _project(text)
    pins = {}
    for kind, location in [('dependency', 'dependencies/dependency'), ('plugin', 'build/plugins/plugin')]:
        for node in root.findall(location, {'': NS[1:-1]}):
            fields = unique((c.tag[len(NS):], (c.text or '').strip()) for c in node
                            if c.tag in (NS + 'artifactId', NS + 'groupId', NS + 'version'))
            name, group = fields.get('artifactId'), fields.get('groupId')
            if not ((kind == 'dependency' and (group, name) == ('org.junit.jupiter', 'junit-jupiter'))
                    or (kind == 'plugin' and group == 'org.apache.maven.plugins' and
                        re.fullmatch('maven-(clean|compiler|surefire|resources|jar)-plugin', name or ''))):
                continue
            if name in pins or not fields.get('version') or len(node.find(NS + 'version')):
                raise ValueError('Missing or ambiguous Maven pin')
            pins[name] = _version(fields['version'])
            node.find(NS + 'version').text = None
    # ElementTree already discards comments and normalizes namespace prefixes.
    # Never render this comparison key in a diagnostic.
    for item in root.iter():
        if item.text and item.text.isspace():
            item.text = None
        if item.tail and item.tail.isspace():
            item.tail = None
        item.attrib = dict(sorted(item.attrib.items()))
    return pins, ET.tostring(root, encoding='unicode')


def _maven(before, after, changed):
    old, old_structure = _pom(before.get(POM))
    new, new_structure = _pom(after.get(POM))
    for name in sorted(old.keys() | new.keys()):
        if old.get(name) == new.get(name):
            continue
        location = next((f'{POM}:{n}' for n, line in enumerate(after.get(POM, '').splitlines(), 1)
                         if f'<artifactId>{name}</artifactId>' in line), None)
        yield _row('maven', name, old.get(name), new.get(name), changed, [POM], JAVA_REVIEW,
                   JAVA_CHECKS, ['java-http'], 'Verify Surefire, assertion diagnostics and JaCoCo. '
                   'Migrate the consumer POM with the engine pin.', locations=[location] if location else [],
                   missing=[POM] if name not in new else (),
                   reason='The consumer POM must match the engine template byte for byte.')
    if old_structure != new_structure:
        yield _row('maven', 'POM', None, None, changed, [POM], JAVA_REVIEW, JAVA_CHECKS, ['java-http'],
                   'Review all coordinates, profiles and build controls.', status='UNSUPPORTED',
                   reason='Unrecognized coordinate or build configuration change.')


def _values(snapshot):
    def load(path):
        value = json.loads(snapshot.get(path, '{}'), object_pairs_hook=unique)
        if not isinstance(value, dict):
            raise ValueError('Invalid dependency document')
        return value

    env = unique(line.split('=', 1) for line in snapshot.get(ENV, '').splitlines()
                  if line and not line.startswith('#'))
    return env, load(TOOLCHAIN), load(QUALITY), load(LOCK)


def _tools(values):
    env, java, jacoco, lock = values
    for name, tool in lock.get('tools', {}).items():
        if name in TOOL_NAMES:
            yield LOCK, name, tool.get('version'), tool.get('sha256'), tool
    for key, checksum in ENV_PINS.items():
        yield ENV, key.lower(), env.get(key + '_VERSION'), env.get(checksum), None
    yield TOOLCHAIN, 'jdk', java.get('java'), java.get('jdkSha256'), java.get('jdkUrl')
    yield TOOLCHAIN, 'maven', java.get('maven'), java.get('mavenSha512'), java.get('mavenUrl')
    yield QUALITY, 'jacoco', jacoco.get('version'), jacoco.get('sha256'), jacoco


def _profile(text):
    try:
        data = json.loads(text, object_pairs_hook=unique)
        features = data.pop('features', {})
        return features if isinstance(features, dict) else {}, data
    except (ValueError, AttributeError, TypeError):
        return {}, {}


def _docker_missing(before, files, engine):
    """The feature package is locked separately from its Docker Engine option."""
    family = 'ghcr.io/devcontainers/features/docker-in-docker'
    missing, configs, locks, keys = set(), {}, {}, set()
    for config, lock in PROFILES.items():
        features, _ = _profile(files.get(config, ''))
        key, options = next(iter(features.items()), ('', {}))
        if key:
            keys.add(key)
        if (len(features) != 1 or not re.fullmatch(re.escape(family) + ':' + VERSION, key)
                or not isinstance(options, dict) or options.get('version') != engine
                or options.get('installDockerBuildx') is not False or options.get('dockerDashComposeVersion') != 'none'):
            missing.add(config)
        else:
            configs[config] = features
        pins, _ = _profile(files.get(lock, ''))
        if not pins:
            missing.add(lock)
            continue
        value = pins.get(key, {})
        if config in missing and not features:
            continue
        if (set(pins) != {key} or not isinstance(value, dict) or value.get('version') != key.partition(':')[2]
                or not re.fullmatch('sha256:' + DIGEST, value.get('integrity') or '')
                or value.get('resolved') != family + '@' + value['integrity']):
            missing.add(lock)
        else:
            locks[lock] = pins
            previous, _ = _profile(before.get(lock, ''))
            if key not in previous and any(isinstance(pin, dict) and pin.get('integrity') == value['integrity']
                                           for pin in previous.values()):
                missing.add(lock)
    if len(keys) == 1 and (CONFIG_TEST in before or CONFIG_TEST in files):
        # Both independent assertions pin the Feature, regardless of the Engine option.
        key, = keys
        for field, expected in (('feature', key), ('lock.features[feature].version', key.partition(':')[2])):
            pattern = rf"^  assert\.equal\({re.escape(field)}, '([^'\n]+)'\);$"
            if re.findall(pattern, files.get(CONFIG_TEST, ''), re.M) != [expected]:
                missing.add(CONFIG_TEST)
    for group in (configs, locks):
        if group and any(item != next(iter(group.values())) for item in group.values()):
            missing.update(group)
    return missing


def _release_missing(before, files, name, pin, old, lock):
    """Identify stale release metadata. Bytes and signatures still require verification."""
    version = pin.get('version')
    path = QUALITY if name == 'jacoco' else LOCK
    missing = set()
    def versions(value):
        return set(re.findall(r'(?<![0-9.])' + VERSION + r'(?![0-9]|\.[0-9])', value))

    for field in ('url', 'release') if path == QUALITY else ('url', 'release', 'checksumSource'):
        if versions(pin.get(field, '')) != {version}:
            missing.add(path)
    for field in ('bundle', 'signature', 'keySource', 'identity'):
        if (old.get('version') in versions(old.get('verification', {}).get(field, ''))
                and versions(pin.get('verification', {}).get(field, '')) != {version}):
            missing.add(path)
    if name == 'jacoco':
        for jar in ('jacocoagent.jar', 'jacococli.jar'):
            item = pin.get('artifacts', {}).get(jar, {})
            digest = item.get('sha256')
            if (item.get('member') != 'lib/' + jar or not re.fullmatch(DIGEST, digest or '')
                    or (version != old.get('version') and digest == old.get('artifacts', {}).get(jar, {}).get('sha256'))):
                missing.add(path)
    if name == 'kyverno':
        if (lock.get('charts', {}).get(name, {}).get('appVersion') != version or any(
                lock.get('images', {}).get(name, {}).get(label, {}).get('version') != 'v' + version
                for label in ('admission', 'init', 'readiness'))):
            missing.add(path)
    if name in ('cosign', 'helm') and (INSTALL_TEST in before or INSTALL_TEST in files):
        for field in ('version', 'url', 'sha256'):
            if f"assert.equal({name}.{field},'{pin.get(field)}')" not in files.get(INSTALL_TEST, ''):
                missing.add(INSTALL_TEST)
    if name == 'cosign':
        for guard in COSIGN:
            if (guard in before or guard in files) and f"'v{version}'" not in files.get(guard, ''):
                missing.add(guard)
    return missing


TOOL_IMAGES = {'node': ('service-node', 'development-node'), 'kubernetes': ('kindest/node',),
               'jdk': ('java-builder', 'java-runtime'), 'maven': ('java-builder',)}


def _expected_images(values):
    env, toolchain, _, _ = values
    node, kube = env.get('NODE_VERSION'), env.get('KUBERNETES_VERSION')
    java, maven = toolchain.get('java'), toolchain.get('maven')
    tags, urls = image_contract(node or '', java or '', maven or '')
    return {'service-node': node and tags['node'], 'development-node': node and f'node:{node}-bookworm',
            'kindest/node': kube and f'kindest/node:v{kube}', 'java-builder': java and maven and tags['builder'],
            'java-runtime': java and tags['runtime']}, urls


def _tool_rows(before, after, old, new, changed):
    tags, urls = _expected_images(new)
    images = _images(after, new)
    consumers = {'node': [*STARTERS, 'src/quality-gate.mjs'], 'kubernetes': [CONTROLLER],
                 'docker': sorted(CONTAINERS), 'maven': [POM], 'jdk': [POM], 'cosign': list(COSIGN)}
    pins = [{(path, name): (version, checksum, meta) for path, name, version, checksum, meta in _tools(v)}
            for v in (old, new)]
    for path, name in sorted(pins[0].keys() | pins[1].keys()):
        key = path, name
        previous, digest, old_meta = pins[0].get(key, (None, None, None))
        candidate, checksum, meta = pins[1].get(key, (None, None, None))
        edited = pins[0].get(key) != pins[1].get(key)
        if not edited and not candidate:
            continue
        _version(candidate, name)
        missing, issues = set(), []
        java = path in (TOOLCHAIN, QUALITY)
        related = set(JAVA_REVIEW if java else TOOLS if path == LOCK else ENVIRONMENT)
        related.update(consumers.get(name, []))
        for image in TOOL_IMAGES.get(name, ()):
            tag, refs = tags[image], images[image]
            related.update(refs.keys() - {path})
            if not edited:
                continue
            stale = {p for p, ref in refs.items()
                     if not tag or not re.fullmatch(re.escape(tag) + '@sha256:' + DIGEST, ref or '')}
            if not stale and len(set(refs.values())) > 1:
                stale = {p for p, ref in refs.items() if ref != refs[path]}
            if stale:
                missing.update(stale)
                issues.append(image + ' image')
        if name == 'node':
            for starter in STARTERS:
                if starter in before or starter in after:
                    versions = re.findall(r'''^ +node-version: ['"]?([0-9.]+)['"]?$''', after.get(starter, ''), re.M)
                    if versions != [candidate] and (edited or starter in changed):
                        missing.add(starter)
                        issues.append('starter Node pin')
        if name == 'docker' and (edited or changed & CONTAINERS or CONFIG_TEST in changed):
            stale = _docker_missing(before, after, candidate)
            if stale or any(_profile(before.get(p, ''))[0] != _profile(after.get(p, ''))[0] for p in changed & CONTAINERS):
                edited = True
            if stale:
                missing.update(stale)
                issues.append('Docker Engine option, Feature lock or environment pin')
        if name == 'kubernetes' and (CONTROLLER in before or CONTROLLER in after):
            checks = re.findall(r"""(?:\['(?:kubeletVersion|gitVersion)'\] == |'kubernetes': )'v([0-9.]+)'""",
                                after.get(CONTROLLER, ''))
            if checks != [candidate] * 3 and (edited or CONTROLLER in changed):
                missing.add(CONTROLLER)
                issues.append('experimental cluster pin')
        if name == 'jdk' and candidate and POM in after and (edited or POM in changed):
            release = _project(after[POM]).findtext(f'{NS}properties/{NS}maven.compiler.release')
            if release and re.fullmatch(r'[0-9]{1,6}', release) and int(release) > int(candidate.split('.')[0]):
                missing.add(POM)
                issues.append('compiler release above JDK major')
        if path == TOOLCHAIN and meta != urls[name]:
            missing.add(path)
            issues.append('archive URL')
        if path in (LOCK, QUALITY) and candidate and (edited or changed.intersection(related | {path})):
            stale = _release_missing(before, after, name, meta, old_meta or {}, new[3])
            if stale:
                missing.update(stale)
                issues.append('release metadata or independent pins')
        if not edited and not missing:
            continue
        shape = {'npm': SRI, 'maven': '[a-f0-9]{128}'}.get(name, DIGEST)
        if not candidate or (name not in {'docker', 'node'} and
                             (not re.fullmatch(shape, checksum or '') or (previous != candidate and checksum == digest))):
            missing.add(path)
            issues.append('version or checksum')
        checks = ['source-integrity', 'installed-version', 'development-delivery']
        if path == ENV:
            checks.extend(['test-env', 'lane-a-development'])
        if name in ('node', 'kubernetes'):
            checks.append('experimental-envelope')
        targets = ['development', 'delivery']
        if name == 'node':
            targets.extend(['quotes-node', 'node-http', 'java-http'])
        yield _row('toolchain', name, _version(previous, name), candidate, changed, [path], related,
                   JAVA_CHECKS if java else checks, ['java-http'] if java else targets,
                   'Review upstream bytes, release metadata, installer and independent guards.',
                   missing=missing,
                   reason='Missing or conflicting ' + ', '.join(dict.fromkeys(issues)) + '.' if missing else
                   'The source and checksum require independent verification.')


def _images(snapshot, values):
    env, java, _, _ = values

    def get(path, prefix):
        matches = [line[len(prefix):] for line in snapshot.get(path, '').splitlines() if line.startswith(prefix)]
        if len(matches) > 1:
            raise ValueError('Ambiguous image declarations')
        return matches[0] if matches else None

    return {'service-node': {ENV: env.get('SERVICE_NODE_IMAGE'), NODE: get(NODE, 'ARG NODE_IMAGE='),
                             FIXED: get(FIXED, 'ARG NODE_IMAGE=')},
            'java-builder': {TOOLCHAIN: java.get('builderImage'), JAVA: get(JAVA, 'ARG JAVA_BUILDER_IMAGE=')},
            'java-runtime': {TOOLCHAIN: java.get('runtimeImage'), JAVA: get(JAVA, 'ARG JAVA_RUNTIME_IMAGE=')},
            'development-node': {ENV: env.get('NODE_IMAGE'), DEV: get(DEV, 'FROM ')},
            'kindest/node': {ENV: env.get('KIND_NODE_IMAGE')}}


def _image_rows(before, after, old, new, changed):
    def safe(value):
        tag = (r'(?:node:[0-9.]+-(?:alpine[0-9.]+|bookworm)|kindest/node:v[0-9.]+|'
               r'maven:[0-9.]+-eclipse-temurin-[0-9]+-noble|eclipse-temurin:[0-9._]+-jre-noble)')
        if value and len(value) <= 165 and re.fullmatch(tag + '@sha256:' + DIGEST, value):
            return value

    old_refs = _images(before, old)
    expected, _ = _expected_images(new)
    for name, refs in _images(after, new).items():
        edits = [p for p in refs if old_refs[name][p] != refs[p]]
        if not edits:
            continue
        values = {refs[p] for p in edits}
        if len(values) != 1:
            raise ValueError('Conflicting image candidates')
        candidate = values.pop()
        missing = [p for p in refs if not safe(refs[p]) or refs[p] != candidate
                   or (expected[name] and not refs[p].startswith(expected[name] + '@'))]
        platform = DEV in refs or name == 'kindest/node'
        profiles = ['java-http'] if JAVA in refs else ['quotes-node', 'node-http']
        yield _row('docker', name, safe(old_refs[name][edits[0]]), safe(candidate), changed, refs,
                   ENVIRONMENT if platform else [ADAPTER],
                   ['test-env', 'lane-a-development'] if platform else BUILD_CHECKS,
                   ['development', 'delivery'] if platform else profiles,
                   'Coordinate image references and verify the tag, linux/amd64 digest and build.',
                   missing=missing, reason='Missing or conflicting digests.' if missing else
                   'The tag and digest require registry verification.')


def _packages(before, after, changed):
    for family, members in (APK | DEB).items():
        alpine = family in APK
        recipes = [NODE, FIXED] if alpine else [JAVA]
        if changed.isdisjoint(recipes):
            continue
        names = '|'.join(map(re.escape, members))
        # Only identify the candidate and the files that must change together.
        # The signed package adapter owns version ordering, snapshots and hashes.
        def pins(files):
            values = {}
            for path in recipes:
                text = files.get(path, '')
                values[path] = unique(re.findall(rf'(?:^|\s)({names})=(\S+)', text))
            payloads = [line for line in files.get(JAVA, '').splitlines()
                        if line.startswith(family + '_snapshot=') or re.match(rf'[a-f0-9]{{64}} +(?:{names})_', line)]
            return values, [] if alpine else payloads

        old, old_payloads = pins(before)
        new, new_payloads = pins(after)
        if old == new and old_payloads == new_payloads:
            continue

        def version(items):
            values = set(items)
            if len(values) == 1:
                value = values.pop()
                pattern = r'[0-9.]+-r[0-9]+' if alpine else r'(?:1:)?[0-9][0-9a-z+.-]*ubuntu[0-9]+\.[0-9]+'
                if len(value) <= 64 and re.fullmatch(pattern, value):
                    return value

        current = version(v for declaration in old.values() for v in declaration.values())
        proposed = version(v for p in recipes if new[p] != old[p] for v in new[p].values())
        if old == new:
            proposed = current
        required = paths(family)
        stale = {p for p in recipes if not proposed or new[p] != dict.fromkeys(members, proposed)}
        missing = (required - changed) | stale
        yield _row('apk' if alpine else 'apt', family, current, proposed, changed, recipes,
                   (required - set(recipes)) | {ADAPTER}, BUILD_CHECKS,
                   ['quotes-node', 'node-http'] if alpine else ['java-http'],
                   'Use M2.7.1 to check signed indexes, package pins, hashes and migration together.',
                   missing=missing, reason='Review the complete signed package transaction.')


def analyze(before, after, changed):
    def other_entries(lock):
        return ({key: value for key, value in lock.items() if key not in ('tools', 'verifiedAt')},
                {key: value for key, value in lock.get('tools', {}).items() if key not in TOOL_NAMES})

    touched = INPUTS & changed
    if not touched and changed.isdisjoint(GUARDS):
        return []
    rows = list(_maven(before, after, changed)) if POM in touched else []
    if touched - {POM} or changed & GUARDS or (POM in touched and TOOLCHAIN in after):
        try:
            old, new = _values(before), _values(after)
            rows.extend(_tool_rows(before, after, old, new, changed))
            rows.extend(_image_rows(before, after, old, new, changed))
            rows.extend(_packages(before, after, changed))
        except (ValueError, AttributeError, TypeError, RecursionError):
            raise ValueError('Malformed or ambiguous component input') from None
    unsupported = touched - {POM} - {p for row in rows for p in row['canonical']}
    if any(row['dependency'] == 'docker' for row in rows):
        unsupported -= {p for p in touched & CONTAINERS if not before.get(p) or not after.get(p)
                        or _profile(before[p])[1] == _profile(after[p])[1]}
    for path, index, fields in [
            (ENV, 0, {key + '_VERSION' for key in ENV_PINS} | set(ENV_PINS.values()) |
             {'NODE_IMAGE', 'SERVICE_NODE_IMAGE', 'KIND_NODE_IMAGE'}),
            (TOOLCHAIN, 1, {'verifiedAt', 'java', 'maven', 'jdkUrl', 'mavenUrl', 'jdkSha256',
                            'mavenSha512', 'builderImage', 'runtimeImage'})]:
        if path in touched and any(old[index].get(k) != new[index].get(k)
                                   for k in (old[index].keys() | new[index].keys()) - fields):
            unsupported |= {path}
    if LOCK in touched and other_entries(old[3]) != other_entries(new[3]):
        unsupported |= {LOCK}
    for path in sorted(unsupported):
        rows.append(_row('manual', 'build inputs', None, None, changed, [path], [], ['full-validation'],
                         ['development', 'delivery'], 'Review all declarations in this file.',
                         status='UNSUPPORTED', reason='Some declarations lack a supported version delta.'))
    return rows
