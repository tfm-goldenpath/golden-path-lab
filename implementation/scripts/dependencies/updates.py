"""Render coordinated package changes without writing the checkout."""
from datetime import datetime
from pathlib import Path
import re
from urllib.parse import quote

from inventory import APK, DEB, FIXED, JAVA, NODE, OBS, inventory, read_source

NODE_TEST = 'implementation/tests/unit/consumer-template.test.mjs'
JAVA_TEST = 'implementation/tests/unit/java-consumer.test.mjs'
PROBE_TEST = 'implementation/tests/policies/test_experimental_envelope_observations.py'
MATRIX_TEST = 'implementation/tests/policies/test_experimental_envelope_matrix.py'
GUIDES = ('docs/EN/java-consumer-quickstart.md', 'docs/ES/java-consumer-quickstart.md')


def paths(family: str) -> frozenset[str]:
    """The entire allowed and required set of files per proposal."""
    if not isinstance(family, str):
        raise ValueError('Unknown dependency family')
    if family in APK:
        targets = (FIXED, NODE, NODE_TEST)
    elif family in DEB:
        targets = (JAVA, JAVA_TEST, *GUIDES)
    else:
        raise ValueError('Unknown dependency family')
    return frozenset((*targets, OBS, PROBE_TEST, MATRIX_TEST))


def _validate_values(values):
    if not isinstance(values, dict) or values.get('ecosystem') not in ('apk', 'deb'):
        raise ValueError('Unknown package ecosystem')
    apk = values['ecosystem'] == 'apk'
    required = {'packages', 'version', 'ecosystem'}
    if not apk:
        required.update(('snapshot', 'hashes'))
    if (values.keys() != required or values['packages'] not in (APK if apk else DEB).values()
            or not isinstance(values['version'], str) or len(values['version']) > 96):
        raise ValueError('Unexpected package declaration')
    if apk:
        if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-r[0-9]+', values['version']):
            raise ValueError('Unsupported Alpine release')
        return
    version = values['version']
    if (not re.fullmatch(r'(?:1:)?[0-9][0-9a-z+.-]*ubuntu[0-9]+\.[0-9]+', version)
            or version.startswith('1:') != (values['packages'] == DEB['shadow'])):
        raise ValueError('Unsupported Ubuntu series or epoch')
    snapshot = values['snapshot']
    if not isinstance(snapshot, str) or not re.fullmatch('[0-9]{8}T[0-9]{6}Z', snapshot):
        raise ValueError('Invalid Ubuntu snapshot')
    datetime.strptime(snapshot, '%Y%m%dT%H%M%SZ')
    hashes = values['hashes']
    if (not isinstance(hashes, dict) or hashes.keys() != set(values['packages'])
            or any(not isinstance(h, str) or not re.fullmatch('[a-f0-9]{64}', h) for h in hashes.values())
            or len(set(hashes.values())) != len(hashes)):
        raise ValueError('Invalid package checksums')


def validate_update(old: dict, new: dict):
    """Allow only forward updates in supported version schemes, with no membership changes."""
    for values in (old, new):
        _validate_values(values)
    if new['packages'] != old['packages'] or new['ecosystem'] != old['ecosystem']:
        raise ValueError('Cannot change package group')
    if old['ecosystem'] == 'apk':
        def release(text):
            return tuple(map(int, re.findall('[0-9]+', text)))
        if release(new['version']) <= release(old['version']):
            raise ValueError('Expected an Alpine upgrade')
        return
    # Retain the Ubuntu series and epoch. Do not guess ordering for arbitrary Debian versions.
    series, _, revision = old['version'].rpartition('.')
    target, _, upgrade = new['version'].rpartition('.')
    if series != target or int(upgrade) <= int(revision) or new['snapshot'] <= old['snapshot']:
        raise ValueError('Expected a later Ubuntu patch and snapshot in the same series')
    if set(new['hashes'].values()).intersection(old['hashes'].values()):
        raise ValueError('Stale package checksum')


def _declarations(family, values):
    """Describe the exact reviewed fragments. Bare versions and dates also occur in negative tests."""
    v = values['version']
    packages = values['packages']
    pins = ' '.join(f'{p}={v}' for p in packages)
    contracts = [f"'{p}': '{v}'" for p in packages]
    result = {OBS: contracts}
    if family in APK:
        result.update({FIXED: [pins], NODE: [pins], NODE_TEST: [pins], MATRIX_TEST: contracts,
                       PROBE_TEST: [f"'{p}={v}'" for p in packages]})
        if family == 'busybox':
            result[NODE_TEST].append(f"template.replaceAll('{v}',obsolete)")
            # Keep the simulated repository one revision ahead of the requested world pins.
            upstream, _, revision = v.rpartition('-r')
            result[PROBE_TEST].extend([f'busybox-{upstream}-r{int(revision) + 1}:',
                                       f'world[busybox={v}]', f'world[ssl_client={v}]'])
        return result

    date = values['snapshot']
    cache = v.replace(':', '%3a')
    payloads = [f"{values['hashes'][p]}  {p}_{cache}_{'all' if p == 'locales' else 'amd64'}.deb"
                for p in packages]
    result[JAVA] = [f'{family}_snapshot={date}', pins, *payloads]
    result[JAVA_TEST] = [f"['{family}','{date}','{pins}']", f") version={v} ;;"]
    result[MATRIX_TEST] = [f"'{p}':'{v}'" for p in packages]
    key = {'apt': 'runnerSnapshotRequest', 'glibc': 'runnerGlibcSnapshotRequest',
           'shadow': 'runnerShadowSnapshotRequest'}[family]
    result[PROBE_TEST] = [f"('{family}','{key}','{date}')"]
    if family == 'shadow':
        result[JAVA_TEST].extend(payloads)
        result[PROBE_TEST].append(f'https://snapshot.ubuntu.com/ubuntu/{date}/dists/noble-security/InRelease')
        # Match the PURL encoding and keep the negative test targeting the original stale release.
        result[MATRIX_TEST].extend([f"release = '{quote(v.split(':')[1])}'",
                                    f"passwd['purl'].replace('{v.rsplit('ubuntu', 1)[1]}', '3.2')"])
    names = ', '.join(f'`{p}`' for p in packages)
    for guide in GUIDES:
        result[guide] = [f'| {family} | `{date}` | {names} | `{v}` |']
    return result


def render(root: Path, family: str, candidate: dict) -> dict[str, str]:
    """Project a verified package candidate into all active consumers of that pin."""
    if not isinstance(family, str):
        raise ValueError('Unknown dependency family')
    return render_many(root, {family: candidate})


def render_many(root: Path, candidates: dict[str, dict]) -> dict[str, str]:
    """Resolve all edits against one original per path, including shared recipes and tests."""
    if not isinstance(candidates, dict) or not candidates:
        raise ValueError('Expected package updates')
    current = inventory(root)['families']
    edits = {}
    for family, candidate in candidates.items():
        targets = paths(family)
        validate_update(current[family], candidate)
        before, after = _declarations(family, current[family]), _declarations(family, candidate)
        for path in targets:
            edits.setdefault(path, []).extend(zip(before[path], after[path], strict=True))

    result = {}
    for path in sorted(edits):
        text = read_source(root, path).decode()
        replacements = []
        for old, new in edits[path]:
            if text.count(old) != 1:
                raise ValueError(f'Missing or ambiguous declaration in {path}')
            start = text.index(old)
            replacements.append((start, start + len(old), new))
        # Applying right to left keeps offsets valid and cannot rematch generated fragments.
        boundary = len(text)
        for start, end, new in sorted(replacements, reverse=True):
            if end > boundary:
                raise ValueError(f'Overlapping declarations in {path}')
            text = text[:start] + new + text[end:]
            boundary = start
        result[path] = text
    return result
