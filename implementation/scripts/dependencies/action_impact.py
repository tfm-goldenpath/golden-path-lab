"""Read the repository's plain uses declarations. Only explicit patch requests contact GitHub."""
from collections import defaultdict
import json
import re
import subprocess

PINS = 'implementation/tests/policies/test_dependabot_actions.py'
LANE = 'implementation/tests/unit/lane_a_validation_test.py'
REGO = 'implementation/policies/conftest/workflow.rego'
PAGES = 'implementation/tests/policies/test_pages_workflow.py'
PROTECTED = {'actions/configure-pages', 'actions/deploy-pages'}
CHECKS = {
    'actions/checkout': ['checkout-credentials', 'consumer-templates'],
    'actions/setup-node': ['node-runtime', 'cache-disabled', 'consumer-templates'],
    'actions/upload-artifact': ['retention-boundaries', 'development-no-upload'],
    'actions/attest': ['attestation-permissions', 'issuer-and-workflow-identity'],
    'devcontainers/ci': ['launcher-isolation', 'lane-a-development', 'experimental-envelope'],
    'actions/upload-pages-artifact': ['composite-upload-artifact-pin', 'offline-pages-packaging'],
    'actions/configure-pages': ['pages-rego-authorization', 'offline-pages-packaging'],
    'actions/deploy-pages': ['pages-rego-authorization', 'offline-pages-packaging'],
}
WORKFLOW = re.compile(r'(?:templates/[a-z0-9-]+/)?\.github/workflows/[a-zA-Z0-9_.-]+\.ya?ml')
SHA = r'[0-9a-f]{40}'
VERSION = r'[0-9]{1,10}\.[0-9]{1,10}\.[0-9]{1,10}'
USE = re.compile(rf'      (?:- |  )uses: ([\w.-]+/[\w.-]+)@({SHA})'
                 rf'(?: # v({VERSION})(?:; review in lane-a-validation\.md)?)?')
UNKNOWN = 'unrecognized action'


def _references(files):
    """Restrict inference and patching to the reviewed block syntax."""
    refs = defaultdict(lambda: defaultdict(list))
    count = 0
    for path in sorted(files):
        if not WORKFLOW.fullmatch(path):
            continue
        jobs = in_job = steps = step = False
        seen_jobs, seen_steps = set(), set()
        for line_no, line in enumerate(files[path].split('\n'), 1):
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            # A line resembling a uses key inside a YAML block scalar is
            # data. Recognize only our jobs -> job -> steps -> mapping shape.
            indent = len(line) - len(line.lstrip(' '))
            if indent == 0:
                jobs = line == 'jobs:'
                if jobs and seen_jobs:
                    raise ValueError('Duplicate jobs mapping')
            if indent <= 2:
                in_job = jobs and bool(re.fullmatch(r'  [a-zA-Z_][a-zA-Z0-9_-]*:', line))
                if in_job:
                    if line in seen_jobs:
                        raise ValueError('Duplicate workflow job')
                    seen_jobs.add(line)
                    job = line
            if indent <= 4:
                steps = in_job and line == '    steps:'
                if steps:
                    if job in seen_steps:
                        raise ValueError('Duplicate steps mapping')
                    seen_steps.add(job)
            if indent <= 6:
                step = steps and bool(re.match(r'      - (?:uses: |name: |&[a-zA-Z0-9_-]+$)', line))
            if not re.search(r'''\buses['"]? *:''', line):
                continue
            count += 1
            if count > 128:
                raise ValueError('Too many action references for automatic review')
            match = USE.fullmatch(line) if step else None
            step = False
            if not match or match[1] not in CHECKS:
                refs[UNKNOWN][path].append((line_no, None, None))
            else:
                refs[match[1]][path].append((line_no, match[2], match[3]))
    return refs


def _one(values):
    values = set(values)
    return next(iter(values)) if len(values) == 1 else None


def _controls(name, files):
    """Read literal expectations as data, never import PR code or evaluate policy."""
    result = {PINS: re.findall(rf"^    '{re.escape(name)}': \('({SHA})', 'v({VERSION})'\),$",
                                files.get(PINS, ''), re.M)}
    if name in ('actions/checkout', 'actions/setup-node', 'devcontainers/ci'):
        result[LANE] = re.findall(rf"'{re.escape(name)}@({SHA})'", files.get(LANE, ''))
    if name in PROTECTED:
        result[REGO] = re.findall(rf'\.uses == "{re.escape(name)}@({SHA})"', files.get(REGO, ''))
    return result


def _impact(name, left, right, before, after, changed):
    paths = sorted(set(left) | set(right))

    def pins(group, path):
        return [r[1:] for r in group.get(path, [])]

    def labelled_roots(group):
        return {(sha, tag) for path in group if path.startswith('.github/')
                for sha, tag in pins(group, path) if tag}

    guards, reviewed = _controls(name, before), _controls(name, after)
    edited = {p for p in paths if pins(left, p) != pins(right, p)}
    edited.update(p for p in guards if guards[p] != reviewed[p])
    if name == UNKNOWN:
        edited.update(changed.intersection(paths))
    if not edited:
        return None

    old = [p for path in left for p in pins(left, path)]
    new = [p for path in right for p in pins(right, path)]
    origins = {sha for sha, _ in old if sha}
    current = _one(origins)
    previous_labels = labelled_roots(left)
    # Suggestions still require a single original pin and agreement across all labels.
    version = _one(tag for _, tag in old if tag) if current and previous_labels else None
    destinations = {sha for sha, _ in new if sha}
    root_labels = labelled_roots(right)
    proposed = _one(destinations)
    if len(destinations) == 2:
        # A starter-only change cannot nominate a replacement for unchanged
        # root workflows. A split candidate always remains incomplete.
        root_edited = any(p.startswith('.github/') for p in edited)
        proposed = _one(destinations - origins) if current and root_edited else _one(sha for sha, _ in root_labels)
    target = _one(tag for sha, tag in root_labels if sha == proposed)
    pending = {p for p in paths if len(right.get(p, [])) < len(left.get(p, []))
               or any(sha != proposed or (tag and tag != target) for sha, tag in pins(right, p))}
    # Only root workflows establish historical release pairs. A stale starter
    # label must fail while present, without invalidating its own repair.
    conflict = any((sha == proposed) != (tag == target) for sha, tag in previous_labels)
    if not target or conflict:
        pending.update(right)
    missing = {p for p, values in reviewed.items()
               if not values or set(values) != ({(proposed, target)} if p == PINS else {proposed})}
    related = set(guards)
    checks = ['release-tag-and-sha', 'workflow-policy-F01-F02', *CHECKS.get(name, [])]
    pages = 'pages' in name
    if pages:
        related.update([PAGES, 'implementation/tests/defense_demo/test_pages.py'])
    if name == 'actions/setup-node':
        related.update([PAGES, 'implementation/versions.env'])
    if name == 'actions/upload-artifact':
        related.add('implementation/tests/unit/evidence-lifecycle.test.mjs')
    if name == 'actions/attest':
        related.add('src/github-attestation.mjs')
    if name == 'devcontainers/ci':
        related.add('implementation/scripts/lane-a-validation.py')
    status = 'INCOMPLETE' if pending else 'REVIEW_REQUIRED'
    reason = ('Missing or conflicting workflow pins or version comments.' if pending else
              'Independent authorization pending.' if missing else 'Release compatibility requires review.')
    if len(origins) > 1:
        reason = 'Mixed base pins. ' + reason
    if name == UNKNOWN:
        status, reason = 'UNSUPPORTED', 'Unrecognized action or ambiguous workflow syntax.'
    return dict(ecosystem='github-actions', dependency=name, current=version, proposed=target,
                currentSha=current, baseShas=sorted(origins), proposedSha=proposed,
                status=status, changed=sorted(edited),
                canonical=[p for p in paths if p.startswith('.github/')], related=sorted(related | set(paths)),
                missing=sorted(pending | missing), requiredChecks=checks,
                consumers=sorted({p.split('/')[1] if p.startswith('templates/') else 'repository' for p in paths}),
                humanReviewRequired=True, rebuild=name == 'devcontainers/ci', integration=not pages,
                reason=reason, recommendation='Verify release identity, synchronize uses and review independent pins.'
                if not pages else 'Check Pages and nested actions offline. Do not publish.',
                locations=[f'{p}:{line}' for p in paths for line, _, _ in right.get(p, left.get(p, []))])


def analyze(before, after, changed):
    old, new = _references(before), _references(after)
    return [result for name in sorted(set(old) | set(new))
            if (result := _impact(name, old[name], new[name], before, after, changed))]


def _api(path, query):
    try:
        return json.loads(subprocess.check_output(
            ['gh', 'api', '--hostname', 'github.com', '--method', 'GET', path, '--jq', query],
            stderr=subprocess.DEVNULL, timeout=15))
    except (OSError, ValueError, subprocess.SubprocessError):
        raise ValueError('Cannot verify official GitHub release') from None


def patch(before, after, changed, action):
    """Zero-context hunks contain only recognized uses lines, never surrounding PR text."""
    previous, candidate = _references(before), _references(after)
    if action not in CHECKS or UNKNOWN in previous or UNKNOWN in candidate:
        raise ValueError('Unrecognized or ambiguous action update')
    left, right = previous[action], candidate[action]
    if left.keys() != right.keys() or any(len(left[p]) != len(right[p]) for p in left):
        raise ValueError('Action call sites require manual review')
    row = _impact(action, left, right, before, after, changed)
    if not row:
        raise ValueError('No action update')
    sha, version = row['proposedSha'], row['proposed']
    old, prior = row['currentSha'], row['current']
    if not all((sha, version, old, prior)) or sha == old or version == prior:
        raise ValueError('Expected a unique tagged release change')
    lines = []
    for path, refs in right.items():
        # Only version substitutions at the same reviewed call sites can
        # justify an edit. Reject moved, renamed or otherwise changed steps.
        source = after[path].split('\n')
        baseline = before[path].split('\n')
        restored = source.copy()
        for (old_line, _, _), (number, pin, tag) in zip(left[path], refs):
            if old_line != number:
                raise ValueError('Moved action call site')
            if pin == sha:
                restored[number - 1] = source[number - 1].replace('@' + sha, '@' + old).replace(
                    '# v' + version, '# v' + prior)
        if restored != baseline:
            raise ValueError('Workflow has changes beyond action pin substitutions')
        edits = []
        for number, pin, tag in refs:
            if tag and tag != (prior if pin == old else version):
                raise ValueError('Conflicting action version comments')
            if pin == old:
                if number == len(source):
                    raise ValueError('Expected newline-terminated workflow reference')
                original = source[number - 1]
                updated = original.replace('@' + old, '@' + sha).replace('# v' + prior, '# v' + version)
                edits.extend([f'@@ -{number} +{number} @@', '-' + original, '+' + updated])
        if edits:
            lines.extend([f'--- a/{path}', f'+++ b/{path}', *edits])
    if not lines:
        raise ValueError('No outstanding mechanical workflow changes')
    # Both action and version are constrained before constructing any API path.
    root, tag = 'repos/' + action, 'v' + version
    release = _api(f'{root}/releases/tags/{tag}', '[.tag_name,.draft,.prerelease]')
    if release != [tag, False, False]:
        raise ValueError('Expected an official stable release')
    ref = _api(f'{root}/git/ref/tags/{tag}', '[.object.type,.object.sha]')
    if isinstance(ref, list) and len(ref) == 2 and ref[0] == 'tag' and re.fullmatch(SHA, str(ref[1])):
        ref = _api(f'{root}/git/tags/{ref[1]}', '[.object.type,.object.sha]')
    if ref != ['commit', sha]:
        raise ValueError('Release tag does not resolve to the proposed SHA')
    return '\n'.join(lines) + '\n'
