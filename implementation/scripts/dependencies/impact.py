"""Read committed dependency proposals. Discovery uses only bounded Git objects."""
import argparse
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import runpy
import selectors
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import action_impact as actions
import component_impact as components

SCHEMA = 'dependency-impact/v1'
MANIFEST = 'implementation/tooling/package.json'
LOCK = 'implementation/tooling/package-lock.json'
CLI = '@devcontainers/cli'
LAUNCHER = 'implementation/scripts/lane-a-validation.py'
SBOM = 'src/validate-sbom-schema.mjs'
SBOM_TEST = 'implementation/tests/unit/sbom-schema.test.mjs'
FORMATS = {'ajv': 'version', 'ajv-formats': 'formats', 'ajv-formats-draft2019': 'internationalFormats'}
PROBES = ['.devcontainer/implementation', '.devcontainer/defense', 'implementation/.devcontainer']
INPUTS = components.INPUTS | {MANIFEST, LOCK, LAUNCHER, SBOM, SBOM_TEST, actions.PINS, actions.LANE, actions.REGO}
REPO = 'https://github.com/tfm-goldenpath/golden-path-lab'
SEMVER = re.compile(r'[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}')


class Invalid(ValueError):
    """Fixed diagnostic only. Never pass a Git error or a PR value to the renderer."""


def git(*args, limit=524288, warnings=False):
    # Bound output before buffering even when an input tree has millions of paths.
    command = ['git', '--no-replace-objects', '--no-lazy-fetch', *args]
    stderr = subprocess.STDOUT if warnings else subprocess.DEVNULL
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stderr) as proc:
        data = bytearray()
        deadline = time.monotonic() + 10
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while selector.select(deadline - time.monotonic()):
                    part = os.read(proc.stdout.fileno(), 65536)
                    if not part:
                        if proc.wait(timeout=2):
                            raise Invalid('Git object unavailable. Check references and fetch full history.')
                        return bytes(data)
                    data.extend(part)
                    if len(data) > limit:
                        raise Invalid('Git input exceeds the review limit.')
            raise Invalid('Git read timed out.')
        finally:
            if proc.poll() is None:
                proc.kill()


def resolve(ref):
    if (not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._/-]{0,199}(?:~[0-9]{1,4}|\^)?', ref)
            or '..' in ref or '//' in ref):
        raise Invalid('Invalid Git reference.')
    # Git can warn about a branch/tag ambiguity and still exit successfully.
    sha = git('-c', 'core.warnAmbiguousRefs=true', 'rev-parse', '--verify', '--end-of-options',
              ref + '^{commit}', warnings=True).decode().strip()
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise Invalid('Expected one commit.')
    return sha


@lru_cache(maxsize=3)
def snapshot(revision):
    tree, files = {}, {}
    total = 0
    for entry in git('ls-tree', '-rlz', '--full-tree', revision).split(b'\0'):
        if not entry:
            continue
        meta, name = entry.split(b'\t', 1)
        path = name.decode()
        if path in tree or len(tree) >= 4096:
            raise Invalid('Duplicate path or excessive tree size.')
        tree[path] = meta
        if path not in INPUTS and not actions.WORKFLOW.fullmatch(path):
            continue
        mode, kind, oid, size = meta.split()
        if mode not in (b'100644', b'100755') or kind != b'blob':
            raise Invalid('Dependency input must be a regular file.')
        total += int(size)
        if int(size) > 262144 or total > 2097152 or len(files) >= 64:
            raise Invalid('Excessive dependency input size or count.')
        files[path] = git('cat-file', 'blob', oid.decode(), limit=int(size)).decode()
    return tree, files


def delta(base, head):
    left, before = snapshot(base)
    right, after = snapshot(head)
    changed = {path for path in left.keys() | right.keys() if left.get(path) != right.get(path)}
    if len(changed) > 160:
        raise Invalid('Too many changed paths. Require full review.')
    for path in changed:
        if (not re.fullmatch(r'[A-Za-z0-9._/-]{1,240}', path) or path.startswith('/')
                or {'', '..', '.', '.git'} & set(path.lower().split('/'))):
            raise Invalid('Unsafe path. Require full review.')
        if any(tree[path].split()[0] not in (b'100644', b'100755') for tree in (left, right) if path in tree):
            raise Invalid('Symbolic link or submodule change. Require full review.')
    return before, after, changed


def single(text, pattern):
    values = re.findall(pattern, text, re.M)
    return values[0] if len(values) == 1 else None


def launcher_pins(source, tests):
    def literal(key, pattern):
        if len(re.findall(rf'^\s*{key}\s*[:=]', source, re.M)) != 1:
            return None
        return single(source, rf"^{key} = '({pattern})'$")

    fixtures = [
        r"^ +self.assertEqual\(lock\['packages'\]\['node_modules/@devcontainers/cli'\]\['version'\], '([0-9.]+)'\)$",
        r"executable\(target, 'echo ([0-9.]+)'\)",
        r"executable\(outside / 'devcontainer', 'echo ([0-9.]+)'\)",
        r"devcontainer=([0-9.]+) outsideCheckout=true",
        r"exit 19; fi; echo ([0-9.]+)'",
    ]
    versions = {single(tests, pattern) for pattern in fixtures}
    return (literal('CLI_VERSION', '[0-9.]+'), literal('CLI_INTEGRITY', r'sha512-[A-Za-z0-9+/]{86}=='),
            versions.pop() if len(versions) == 1 else None)


def npm_data(files):
    def load(path):
        return json.loads(files.get(path, '{}'), object_pairs_hook=components.unique)

    manifest, lock = load(MANIFEST), load(LOCK)
    packages = lock.get('packages', {})
    return manifest.get('dependencies', {}), packages.get('', {}).get('dependencies', {}), packages


def npm_changes(before, after, changed):
    if changed.isdisjoint({MANIFEST, LOCK, LAUNCHER, SBOM, SBOM_TEST, actions.LANE}):
        return
    old, old_root, old_lock = npm_data(before)
    new, root, lock = npm_data(after)
    for name in (CLI, *FORMATS):
        key = 'node_modules/' + name
        entry = lock.get(key, {})
        guard, test = (LAUNCHER, actions.LANE) if name == CLI else (SBOM, SBOM_TEST)
        relevant = {MANIFEST, LOCK, guard, test}

        def authorization(files):
            source, tests = files.get(guard, ''), files.get(test, '')
            if name == CLI:
                return launcher_pins(source, tests)
            return (single(source, rf"report\.validator\.{FORMATS[name]}!==?'([0-9.]+)'"), None,
                    single(tests, r"assert\.equal\(report\.validator\.version,'([0-9.]+)'\)") if name == 'ajv' else None)

        auth, integrity, tested = authorization(after)
        if (old.get(name), old_root.get(name), old_lock.get(key), authorization(before)) == (
                new.get(name), root.get(name), entry or None, (auth, integrity, tested)):
            continue
        current = old.get(name)
        version = new.get(name)
        if version == current and old_lock.get(key, {}).get('version') != entry.get('version'):
            version = entry.get('version')
        elif version == current and old_root.get(name) != root.get(name):
            version = root.get(name)
        for v in (current, version):
            if v is not None and not SEMVER.fullmatch(v):
                raise Invalid('Expected exact numeric npm versions.')
        missing = set()
        previous = old_lock.get(key, {}).get('integrity') if current != version else None
        if not version or new.get(name) != version:
            missing.add(MANIFEST)
        if (not version or root.get(name) != version or entry.get('version') != version
                or entry.get('integrity') == previous
                or entry.get('resolved') != f"https://registry.npmjs.org/{name}/-/{name.split('/')[-1]}-{version}.tgz"
                or not re.fullmatch(r'sha512-[A-Za-z0-9+/]{85}[AQgw]==', entry.get('integrity') or '')):
            missing.add(LOCK)
        if auth != version or not auth:
            missing.add(guard)
        if name in (CLI, 'ajv') and tested != version:
            missing.add(test)
        checks = ['npm-ci', 'package-integrity']
        if name == CLI:
            if not integrity or integrity != entry.get('integrity') or integrity == previous:
                missing.add(guard)
            if (entry.get('bin') != {'devcontainer': 'devcontainer.js'}
                    or entry.get('engines') != {'node': '>=22.12.0'}):
                missing.add(LOCK)
            related = [f'{folder}/{p}' for folder in PROBES for p in ('devcontainer.json', 'devcontainer-lock.json')]
            checks += ['launcher-integrity', 'launcher-isolation', 'devcontainer-configuration', 'lane-a-development']
            advice = 'Check registry bytes, independent authorization, PATH isolation and all three container configurations.'
            consumers = ['Lane A', 'experimental envelope', 'development']
        else:
            related = ['implementation/schemas/cyclonedx-1.7/README.md']
            checks += ['sbom-schema', 'offline-formats', 'schema-hashes']
            advice = 'Check AJV and both format plugins with the offline schema and independent guard.'
            consumers = ['quotes-node', 'node-http', 'java-http']
        yield dict(ecosystem='npm', dependency=name, current=current, proposed=version,
                   status='INCOMPLETE' if missing else 'CONSISTENT', changed=sorted(changed & relevant),
                   canonical=[MANIFEST, LOCK], related=[guard, test, *related], missing=sorted(missing),
                   requiredChecks=checks, consumers=consumers, humanReviewRequired=True, rebuild=True, integration=True,
                   reason='Missing or conflicting pins.' if missing else 'Declared pins agree. Integrity and runtime still need verification.',
                   recommendation=advice,
                   locations=[f'{p}:{i}' for p in (MANIFEST, LOCK) for i, line in enumerate(after.get(p, '').splitlines(), 1)
                              if f'"{name}"' in line][:4])
    unknown = (set(old) | set(new) | set(root) | set(old_root)) - {CLI, *FORMATS}
    direct = {'node_modules/' + name for name in (CLI, *FORMATS)}
    if (any(old.get(name) != new.get(name) or old_root.get(name) != root.get(name) for name in unknown)
            or any(old_lock.get(k) != lock.get(k) for k in old_lock.keys() | lock.keys() if k and k not in direct)
            or any(set(json.loads(files.get(MANIFEST, '{}'))) - {'name', 'private', 'type', 'version', 'dependencies'}
                   for files in (before, after))):
        yield manual(changed & {MANIFEST, LOCK}, 'Other npm inputs')


def manual(paths, label):
    return dict(ecosystem='manual', dependency=label, current=None, proposed=None,
                status='UNSUPPORTED', changed=sorted(paths), canonical=sorted(paths), related=[], missing=[],
                requiredChecks=['full-validation'], consumers=['review scope'], humanReviewRequired=True,
                rebuild=True, integration=True, reason='The analyzer cannot establish all affected pins.',
                recommendation='Review declarations, consumers and independent guards manually.', locations=[])


def update_type(row):
    left, right = row['current'], row['proposed']
    if not all(v and SEMVER.fullmatch(v) for v in (left, right)):
        return 'unknown'
    for label, old, new in zip(('major', 'minor', 'patch'), left.split('.'), right.split('.')):
        if int(old) != int(new):
            return label if int(new) > int(old) else 'downgrade'
    return 'same-version'


def report(base, head):
    before, after, changed = delta(base, head)
    rows = [*npm_changes(before, after, changed), *actions.analyze(before, after, changed),
            *components.analyze(before, after, changed)]
    seen = {path for row in rows for path in row['changed']}
    unclassified = {p for p in changed - seen if p in components.INPUTS | {MANIFEST, LOCK} or
                    (not actions.WORKFLOW.fullmatch(p) and
                     (p.endswith(('.lock', '.lock.json', 'Dockerfile', 'pom.xml', 'package.json',
                                  'package-lock.json', 'devcontainer.json', 'devcontainer-lock.json',
                                  'requirements.txt', 'pyproject.toml', 'go.mod', 'go.sum', 'build.gradle',
                                  'action.yml', 'action.yaml', 'dependabot.yml', 'dependabot.yaml'))
                      or '/.github/workflows/' in '/' + p))}
    if unclassified:
        rows.append(manual(unclassified, 'Unclassified dependency input'))
    if len(rows) > 48:
        raise Invalid('Too many affected dependencies. Require manual review.')
    for row in rows:
        row['updateType'] = update_type(row)
    left, right = snapshot(base)[0], snapshot(head)[0]
    return dict(base=base, head=head, changed=sorted(changed), added=sorted(right.keys() - left.keys()),
                removed=sorted(left.keys() - right.keys()), dependencies=rows)


def compare(base, head, *, stack_base=None, pr_head=None):
    result = report(base, head)
    if pr_head:
        # Use the same ancestry checks as the deployment selector. No network or checkout.
        selector = runpy.run_path(str(HERE.parent / 'ci-scope.py'))
        comparison = selector['compare_stack'](base, head, pr_head)
        if comparison.paths is None:
            raise Invalid('Unverified PR ancestry. Require full validation.')
        stack_base = comparison.ancestor
    if stack_base and stack_base != base:
        if git('merge-base', '--all', base, stack_base).decode().strip() != stack_base:
            raise Invalid('Stack base is not an ancestor of the PR base.')
        result['cumulative'] = report(stack_base, head)
    return dict(schema=SCHEMA, humanReviewRequired=True, **result)


def markdown(result):
    lines = ['## Dependency review', '', 'Static comparison only. Compatibility, advisories and approval remain open.']
    if result.get('status') == 'ERROR':
        return '\n'.join([*lines, '', '**ERROR** · ' + result['reason'], 'Keep full validation.'])
    for title, section in [('Current change', result), ('Cumulative stack', result.get('cumulative'))]:
        if not section:
            continue
        base, head = section['base'], section['head']
        lines.extend(['', f'### {title} · [`{base[:10]}…{head[:10]}`]({REPO}/compare/{base}...{head})', ''])
        if not section['dependencies']:
            lines.append('No supported dependency delta detected. Review any inputs outside this inventory.')
            continue
        lines += ['| Dependency | Current | Proposed | Static status |',
                  '| --- | --- | --- | --- |']
        for row in section['dependencies']:
            def display(key):
                sha = row.get(key + 'Sha')
                text = row[key] or 'unknown'
                return f'`{text}`' + (f' · `{sha[:12]}`' if sha else '')
            lines.append(f"| `{row['dependency']}` | {display('current')} | {display('proposed')} | {row['status']} |")
        for row in section['dependencies']:
            def links(paths):
                items = []
                targets = [target for p in paths for target in
                           ([loc for loc in row['locations'] if loc.startswith(p + ':')] or [p])]
                for item in targets[:10]:
                    path, _, line = item.partition(':')
                    revision = base if path in section['removed'] else head
                    anchor = '#L' + line if line else ''
                    items.append(f'[`{item}`]({REPO}/blob/{revision}/{path}{anchor})')
                if len(targets) > 10:
                    items.append('… see JSON')
                return ', '.join(items)
            lines += ['', f"**{row['dependency']}** · {row['reason']}",
                      f"- Changed · {links(row['changed'])}"]
            if row['missing']:
                lines.append('- Pending coordination · ' + links(row['missing']))
            lines.extend(['- Required checks · ' + ', '.join(row['requiredChecks']),
                          '- ' + row['recommendation']])
    text = '\n'.join(lines)
    if len(text.encode()) > 900000:
        return '## Dependency review\n\n**ERROR** · Summary too large. Inspect JSON and keep full validation.'
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--head', required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--stack-base', help='also report the net stack relative to this ancestor')
    group.add_argument('--pr-head', help='PR event head when --head is a synthetic merge')
    group.add_argument('--suggest-action', choices=sorted(actions.CHECKS),
                       help='verify the upstream release via gh and print only a mechanical usage diff')
    parser.add_argument('--format', choices=['json', 'markdown'], default='markdown')
    args = parser.parse_args()
    try:
        base, head = resolve(args.base), resolve(args.head)
        if args.suggest_action:
            inputs = delta(base, head)
            try:
                patch = actions.patch(*inputs, args.suggest_action)
            except ValueError as error:
                raise Invalid(str(error)) from None
            print(patch, end='')
            return 0
        result = compare(base, head, stack_base=args.stack_base and resolve(args.stack_base),
                         pr_head=args.pr_head and resolve(args.pr_head))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError, subprocess.SubprocessError) as error:
        reason = str(error) if isinstance(error, Invalid) else 'Malformed, ambiguous or unavailable dependency input.'
        result = dict(schema=SCHEMA, status='ERROR', humanReviewRequired=True, reason=reason)
        if args.suggest_action:
            print('ERROR · ' + reason, file=sys.stderr)
            return 2
    print(json.dumps(result, sort_keys=True) if args.format == 'json' else markdown(result))
    return 2 if result.get('status') == 'ERROR' else 0


if __name__ == '__main__':
    sys.exit(main())
