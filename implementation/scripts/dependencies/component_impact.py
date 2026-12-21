"""Read known Maven, package, image and tool pins as data from two Git snapshots."""
import json
import re
import xml.etree.ElementTree as ET

from inventory import APK, DEB, ENV, FIXED, JAVA, NODE, TOOLCHAIN
from updates import paths

POM = 'templates/java-http/service/pom.xml'
LOCK = 'implementation/tools.lock.json'
QUALITY = 'src/java-quality-toolchain.json'
DEV = 'implementation/.devcontainer/Dockerfile'
INPUTS = frozenset({POM, LOCK, QUALITY, DEV, ENV, FIXED, JAVA, NODE, TOOLCHAIN})
ADAPTER = 'implementation/scripts/dependencies/maintenance.py'
JAVA_REVIEW = ['src/consumer.mjs', 'src/java-quality-contract.py', 'src/java-quality-runner.py',
               'implementation/tests/policies/test_dependabot_maven.py',
               'implementation/tests/unit/test_java_consumer.py',
               'implementation/tests/integration/java-quality.mjs', 'implementation/tests/unit/java-consumer.test.mjs']
JAVA_CHECKS = ['maven-verify', 'java-assertion-negative', 'java-link-negative', 'java-quality',
               'jacoco-coverage', 'consumer-migration', 'java-delivery']
TOOLS = ['implementation/scripts/install-security-tools.sh', 'src/check-tool-versions.py',
         'implementation/tests/unit/tool-installer.test.mjs', 'implementation/tests/policies/test_tool_versions.py']
ENVIRONMENT = ['implementation/.devcontainer/install-tools.sh', 'implementation/tests/environment/config.test.mjs',
               'src/check-environment.sh']
BUILD_CHECKS = ['dependency-inventory', 'signed-resolution', 'consumer-migration', 'image-build', 'sbom', 'trivy',
                'admission']
TOOL_NAMES = {'cosign', 'trivy', 'kyverno', 'conftest', 'act', 'helm'}
NS = '{http://maven.apache.org/POM/4.0.0}'
VERSION = r'[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:\+[0-9]{1,6})?'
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


def _version(value):
    if value is not None and (not isinstance(value, str) or not re.fullmatch(VERSION, value)):
        raise ValueError('Expected an exact numeric release')
    return value


def _pom(text):
    if text is None:
        return {}, False
    if '<!DOCTYPE' in text or '<!ENTITY' in text or '\x00' in text:
        raise ValueError('Unsafe Maven document')
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise ValueError('Malformed Maven document') from None
    if root.tag != NS + 'project':
        raise ValueError('Unexpected POM namespace')
    pins, unknown = {}, False
    for kind in ('dependency', 'plugin'):
        for node in root.iter(NS + kind):
            fields = unique((c.tag.removeprefix(NS), c.text) for c in node)
            name, group = fields.get('artifactId'), fields.get('groupId')
            if not ((kind == 'dependency' and (group, name) == ('org.junit.jupiter', 'junit-jupiter'))
                    or (kind == 'plugin' and group == 'org.apache.maven.plugins' and
                        re.fullmatch('maven-(clean|compiler|surefire|resources|jar)-plugin', name or ''))):
                unknown = True
                continue
            if name in pins or not fields.get('version'):
                raise ValueError('Missing or ambiguous Maven pin')
            pins[name] = _version(fields['version'])
    return pins, unknown


def _maven(before, after, changed):
    old, old_unknown = _pom(before.get(POM))
    new, new_unknown = _pom(after.get(POM))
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
    if old_unknown or new_unknown or old == new:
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
    for key in ('NODE', 'DOCKER', 'NPM', 'BUILDX', 'KIND', 'KUBERNETES'):
        checksum = {'NPM': 'NPM_INTEGRITY', 'KUBERNETES': 'KUBECTL_SHA256'}.get(key, key + '_SHA256')
        yield ENV, key.lower(), env.get(key + '_VERSION'), env.get(checksum), None
    yield TOOLCHAIN, 'jdk', java.get('java'), java.get('jdkSha256'), java.get('jdkUrl')
    yield TOOLCHAIN, 'maven', java.get('maven'), java.get('mavenSha512'), java.get('mavenUrl')
    yield QUALITY, 'jacoco', jacoco.get('version'), jacoco.get('sha256'), jacoco


def _tool_rows(old, new, changed):
    pins = [{(path, name): (version, checksum, meta) for path, name, version, checksum, meta in _tools(v)}
            for v in (old, new)]
    for path, name in sorted(pins[0].keys() | pins[1].keys()):
        key = path, name
        if pins[0].get(key) == pins[1].get(key):
            continue
        previous, digest, _ = pins[0].get(key, (None, None, None))
        candidate, checksum, _ = pins[1].get(key, (None, None, None))
        shape = {'npm': r'sha512-[A-Za-z0-9+/]{86}==', 'maven': '[a-f0-9]{128}'}.get(name, DIGEST)
        stale = name not in {'docker', 'node'} and (not re.fullmatch(shape, checksum or '') or
                                                  (previous != candidate and checksum == digest))
        java = path in (TOOLCHAIN, QUALITY)
        yield _row('toolchain', name, _version(previous), _version(candidate), changed, [path],
                   JAVA_REVIEW if java else TOOLS if path == LOCK else ENVIRONMENT,
                   JAVA_CHECKS if java else ['source-integrity', 'installed-version', 'development-delivery'],
                   ['java-http'] if java else ['development', 'delivery'],
                   'Review upstream bytes, release metadata, installer and independent guards.',
                   missing=[path] if not candidate or stale else (),
                   reason='Missing pin or stale checksum.' if not candidate or stale else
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
    for name, refs in _images(after, new).items():
        edits = [p for p in refs if old_refs[name][p] != refs[p]]
        if not edits:
            continue
        values = {refs[p] for p in edits}
        if len(values) != 1:
            raise ValueError('Conflicting image candidates')
        candidate = values.pop()
        missing = [p for p in refs if not safe(refs[p]) or refs[p] != candidate]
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
    if not touched:
        return []
    rows = list(_maven(before, after, changed)) if POM in touched else []
    if touched - {POM}:
        try:
            old, new = _values(before), _values(after)
            rows.extend(_tool_rows(old, new, changed))
            rows.extend(_image_rows(before, after, old, new, changed))
            rows.extend(_packages(before, after, changed))
        except (ValueError, AttributeError, TypeError, RecursionError):
            raise ValueError('Malformed or ambiguous component input') from None
    unsupported = touched - {p for row in rows for p in row['canonical']}
    if LOCK in touched and other_entries(old[3]) != other_entries(new[3]):
        unsupported |= {LOCK}
    for path in sorted(unsupported):
        rows.append(_row('manual', 'build inputs', None, None, changed, [path], [], ['full-validation'],
                         ['development', 'delivery'], 'Review all declarations in this file.',
                         status='UNSUPPORTED', reason='Some declarations lack a supported version delta.'))
    return rows
