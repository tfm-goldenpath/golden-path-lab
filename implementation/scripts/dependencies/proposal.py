"""Plan one Ready PR per package origin. Publication is simulated in memory only."""
import hashlib
import json
import re

from inventory import APK, DEB
from updates import paths, validate_update

REPOSITORY = 'tfm-goldenpath/golden-path-lab'
APK_SOURCE = 'https://dl-cdn.alpinelinux.org/alpine/v3.23/main/x86_64/'
RISK = {
    'security': 'Review the vendor fixes even if the scanner reports no blockers.',
    'withdrawn': 'The pinned revision is unavailable. Rebuilding can fail until all consumers migrate.',
    'functional': 'Behavior may change. Check compatibility before updating consumers.',
}


def _token(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError('Invalid proposal field')
    return value


def _describe(family, old, new, findings):
    """Only project constrained text and official links into PR Markdown."""
    if not isinstance(family, str) or family not in (APK | DEB):
        raise ValueError('Unknown origin')
    if not all(isinstance(item, dict) for item in (old, new, findings)):
        raise ValueError('Invalid update metadata')
    apk = family in APK
    packages = (APK if apk else DEB)[family]
    if old.get('ecosystem') != ('apk' if apk else 'deb') or old.get('packages') != packages:
        raise ValueError('Uncoordinated update')
    validate_update(old, new)

    source = APK_SOURCE if apk else f"https://snapshot.ubuntu.com/ubuntu/{new['snapshot']}/"
    kind = findings.get('classification')
    if findings.get('source') != source or not isinstance(kind, str) or kind not in RISK:
        raise ValueError('Unexpected source or classification')
    notices = findings.get('advisories')
    if not isinstance(notices, list) or (kind == 'security' and not notices):
        raise ValueError('Missing advisories')
    prefix = 'https://security.alpinelinux.org/vuln/' if apk else 'https://ubuntu.com/security/notices/'
    links = set()
    for notice in notices:
        if not isinstance(notice, dict):
            raise ValueError('Invalid advisory')
        code = _token(notice.get('id'), r'CVE-[0-9]{4}-[0-9]{4,10}' if apk else r'USN-[0-9]{1,8}-[0-9]{1,4}')
        if notice.get('url') != prefix + code:
            raise ValueError('Invalid advisory URL')
        links.add(f'[{code}]({prefix}{code})')

    title = f"chore(deps): update {family} from {old['version']} to {new['version']}"
    lines = [f"Update {family} from `{old['version']}` to `{new['version']}` ({kind}).",
             f"Coordinate {', '.join(packages)} using [the signed package index]({source})."]
    if not apk:
        lines.append(f"Ubuntu snapshot `{old['snapshot']}` → `{new['snapshot']}` with updated payload hashes.")
    lines.extend(['', 'Risk — ' + RISK[kind], ', '.join(sorted(links)) or 'No linked vendor advisory.',
                  '', 'Require human review, consumer migration tests, real image and SBOM verification, '
                  'Trivy, policy checks and applicable admission before integration.'])
    return title, '\n'.join(lines)


def _matches(existing, branch):
    if not isinstance(existing, list):
        raise ValueError('Expected open pull requests')
    for pull in existing:
        if not isinstance(pull, dict) or not isinstance(pull.get('head'), dict):
            raise ValueError('Invalid pull request')
        ref = pull['head'].get('ref')
        if not isinstance(ref, str) or not ref:
            raise ValueError('Missing pull request branch')
        if ref == branch:
            yield pull


def plan(family, current, candidate, files, findings, existing, *, trusted_bot_id=None, published=None):
    """Use a complete open-PR listing. PR text cannot establish ownership or content.

    Only the simulator supplies a trusted bot identity and an independent mapping
    from (branch, number, head SHA) to the fingerprint of the last published proposal.
    """
    title, body = _describe(family, current, candidate, findings)
    if (not isinstance(files, dict) or not files or files.keys() != paths(family)
            or not all(isinstance(text, str) and text for text in files.values())):
        raise ValueError('Unexpected update paths or missing content')
    branch = 'automation/dependencies/' + family
    digest = hashlib.sha256(json.dumps([branch, title, body, files], sort_keys=True).encode()).hexdigest()
    result = dict(family=family, branch=branch, base='main', draft=False, autoMerge=False,
                  title=title, body=body, fingerprint=digest, paths=sorted(files), number=None, expectedHead=None)
    matches = list(_matches(existing, branch))
    if not matches:
        return dict(result, action='create')
    if len(matches) != 1:
        return dict(result, action='blocked', reason='duplicate')
    pull, = matches
    base, head, user = pull.get('base'), pull['head'], pull.get('user')
    number, sha = pull.get('number'), head.get('sha')
    if (pull.get('state') != 'open' or pull.get('draft') is not False or pull.get('auto_merge', True) is not None
            or type(number) is not int or number < 1 or not isinstance(base, dict) or base.get('ref') != 'main'
            or any(not isinstance(side.get('repo'), dict) or side['repo'].get('full_name') != REPOSITORY
                   for side in (base, head))):
        return dict(result, action='blocked', reason='incompatible-pr')
    if (type(trusted_bot_id) is not int or trusted_bot_id < 1 or not isinstance(user, dict)
            or user.get('type') != 'Bot' or type(user.get('id')) is not int or user['id'] != trusted_bot_id
            or not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{40}', sha)
            or not isinstance(published, dict) or (branch, number, sha) not in published):
        return dict(result, action='blocked', reason='unverified-owner-or-head')
    return dict(result, action='unchanged' if published[branch, number, sha] == digest else 'update',
                number=number, expectedHead=sha)


class Simulation:
    """Synthetic repository with an independent publication record. No GitHub writer."""

    def __init__(self):
        self.pulls = []
        self._published = {}

    def preview(self, *inputs):
        return plan(*inputs, self.pulls, trusted_bot_id=1, published=self._published)

    def publish(self, expected, *inputs, authorized=False):
        if authorized is not True:
            return dict(action='blocked', reason='missing-authority')
        proposal = self.preview(*inputs)
        if proposal != expected:
            return dict(action='blocked', reason='stale-plan')
        if proposal['action'] not in ('create', 'update'):
            return proposal
        branch = proposal['branch']
        number = proposal['number'] or max((p['number'] for p in self.pulls), default=0) + 1
        sha = proposal['fingerprint'][:40]  # Synthetic head identifier only.
        pull = dict(number=number, state='open', draft=False, auto_merge=None,
                    title=proposal['title'], body=proposal['body'], user=dict(type='Bot', id=1),
                    base=dict(ref='main', repo=dict(full_name=REPOSITORY)),
                    head=dict(ref=branch, sha=sha, repo=dict(full_name=REPOSITORY)))
        self.pulls = [p for p in self.pulls if p['number'] != number] + [pull]
        self._published.pop((branch, number, proposal['expectedHead']), None)
        self._published[branch, number, sha] = proposal['fingerprint']
        return dict(proposal, number=number)
