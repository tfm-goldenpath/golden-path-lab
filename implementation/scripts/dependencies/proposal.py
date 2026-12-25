"""Plan a coordinated Ready PR. Publication is simulated in memory only."""
import hashlib
import json
import re

from inventory import APK, DEB
from updates import _declarations, paths, validate_update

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

    def link(notice):
        if not isinstance(notice, dict):
            raise ValueError('Invalid advisory')
        code = _token(notice.get('id'), r'CVE-[0-9]{4}-[0-9]{4,10}' if apk else r'USN-[0-9]{1,8}-[0-9]{1,4}')
        if notice.get('url') != prefix + code:
            raise ValueError('Invalid advisory URL')
        text = f'[{code}]({prefix}{code})'
        if 'fixedVersion' in notice:
            version = _token(notice['fixedVersion'], r'[0-9][0-9a-zA-Z.+:~-]{0,127}')
            text += f' (fixed in {version})'
        return text

    links = {link(n) for n in notices}
    pending = {link(n) if 'id' in n else _token(n['fixedVersion'], r'[0-9][0-9a-zA-Z.+:~-]{0,127}')
               for n in findings.get('pendingAdvisories', [])}

    title = f"chore(deps): update {family} from {old['version']} to {new['version']}"
    lines = [f"Update {family} from `{old['version']}` to `{new['version']}` ({kind}).",
             f"Coordinate {', '.join(packages)} using [the signed package index]({source})."]
    if not apk:
        lines.append(f"Ubuntu snapshot `{old['snapshot']}` → `{new['snapshot']}` with updated payload hashes.")
    lines.extend(['', 'Risk — ' + RISK[kind], ', '.join(sorted(links)) or 'No linked vendor advisory.'])
    if pending:
        lines.append('Still awaiting a signed package — ' + ', '.join(sorted(pending)))
    return title, '\n'.join(lines)


def _matches(existing, branch):
    if not isinstance(existing, list):
        raise ValueError('Expected open pull requests')
    for pull in existing:
        if not isinstance(pull, dict) or not isinstance(pull.get('head'), dict):
            raise ValueError('Invalid pull request')
        ref = pull['head'].get('ref')
        # Reject malformed names rather than trimming a possible collision.
        if not isinstance(ref, str) or not ref or re.search(r'[\x00-\x20\x7f\ud800-\udfff]', ref):
            raise ValueError('Invalid pull request branch')
        if ref == branch:
            yield pull


def normalize_files(family, candidate, files):
    """Mask only the candidate's declared snapshot fields, never unrelated dates."""
    if family not in DEB:
        return files
    result = files.copy()
    date = candidate['snapshot']
    for path, declarations in _declarations(family, candidate).items():
        for fragment in declarations:
            if date in fragment and result[path].count(fragment) == 1:
                result[path] = result[path].replace(fragment, fragment.replace(date, '\0'))
    return result


def _digest(*items):
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()


def _single(family, current, candidate, findings):
    if not isinstance(family, str):
        raise ValueError('Unknown origin')
    return {family: (current, candidate, findings)}


def plan(family, current, candidate, files, findings, existing, *, trusted_bot_id=None, published=None):
    return plan_many(_single(family, current, candidate, findings), files, existing,
                     trusted_bot_id=trusted_bot_id, published=published)


def plan_many(changes, files, existing, *, trusted_bot_id=None, published=None):
    """Plan a single patch. All five families share contracts and test files."""
    if not changes or not isinstance(files, dict) or files.keys() != set().union(*(paths(k) for k in changes)):
        raise ValueError('Unexpected update paths or missing content')
    if not all(isinstance(text, str) and text and '\0' not in text for text in files.values()):
        raise ValueError('Invalid update content')
    families = sorted(changes)
    group = families[0] if len(families) == 1 else 'coordinated'
    branch = 'automation/dependencies/' + group
    normalized = files
    descriptions, stable, pinned = [], {}, {}
    for family in families:
        current, candidate, findings = changes[family]
        title, body = _describe(family, current, candidate, findings)
        descriptions.append(body)
        pinned[family] = (current, candidate)
        identity = candidate.copy()
        if family in DEB:
            body = body.replace(identity.pop('snapshot'), '\0')
            normalized = normalize_files(family, candidate, normalized)
        stable[family] = (current, identity, body)
    if len(families) > 1:
        title = 'chore(deps): coordinate ' + ', '.join(families)
    body = '\n\n'.join(descriptions)
    body += ('\n\nRequire human review, consumer migration tests, real image and SBOM verification, '
             'Trivy, policy checks and applicable admission before integration.')
    # The exact patch binds publication to a specific snapshot. Equivalence
    # ignores only the new timestamp on the same packages, hashes and edits.
    content = _digest(branch, title, body, pinned, files)
    digest = _digest(branch, title, stable, normalized)
    result = dict(family=group, families=families, branch=branch, base='main', draft=False, autoMerge=False,
                  title=title, body=body, fingerprint=digest, contentDigest=content,
                  paths=sorted(files), number=None, expectedHead=None)
    matches = list(_matches(existing, branch))
    if any(pull['head']['ref'].startswith('automation/dependencies/') and pull['head']['ref'] != branch
           for pull in existing):
        return dict(result, action='blocked', reason='overlapping-proposal')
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
    prior = published[branch, number, sha]
    if (not isinstance(prior, dict)
            or not all(isinstance(prior.get(k), str) and prior[k] for k in ('title', 'body'))
            or not all(isinstance(prior.get(k), str) and re.fullmatch('[a-f0-9]{64}', prior[k])
                       for k in ('fingerprint', 'contentDigest'))
            or prior['contentDigest'][:40] != sha):
        return dict(result, action='blocked', reason='invalid-publication-record')
    if prior.get('families') != families:
        return dict(result, action='blocked', reason='changed-proposal-scope')
    # Text can veto reuse after the identity checks. An edit need not move the Git head.
    if pull.get('title') != prior['title'] or pull.get('body') != prior['body']:
        return dict(result, action='blocked', reason='changed-pr-text')
    if prior['fingerprint'] == digest:
        return dict(result, action='unchanged', number=number, expectedHead=sha,
                    body=prior['body'], contentDigest=prior['contentDigest'])
    return dict(result, action='update', number=number, expectedHead=sha)


class Simulation:
    """Synthetic repository with an independent publication record. No GitHub writer."""

    def __init__(self):
        self.pulls = []
        self._published = {}

    def preview(self, family, current, candidate, files, findings):
        return self.preview_many(_single(family, current, candidate, findings), files)

    def preview_many(self, changes, files):
        proposal = plan_many(changes, files, self.pulls, trusted_bot_id=1, published=self._published)
        if proposal['action'] == 'blocked':
            return proposal
        # A simulation owns at most one coordinated PR and its current head.
        if len(self._published) > 1 or (self._published and proposal['action'] == 'create'):
            return dict(proposal, action='blocked', reason='orphaned-publication')
        # Number allocation and replacement both depend on the entire list.
        numbers = [p.get('number') for p in self.pulls]
        if any(type(n) is not int or n < 1 for n in numbers) or len(set(numbers)) != len(numbers):
            return dict(proposal, action='blocked', reason='invalid-pr-numbers')
        return proposal

    def publish(self, expected, family, current, candidate, files, findings, *, authorized=False):
        return self.publish_many(expected, _single(family, current, candidate, findings), files,
                                 authorized=authorized)

    def publish_many(self, expected, changes, files, *, authorized=False):
        if authorized is not True:
            return dict(action='blocked', reason='missing-authority')
        proposal = self.preview_many(changes, files)
        # Dictionary equality alone treats booleans and equal numbers as interchangeable.
        if proposal != expected or any(type(expected[k]) is not type(v) for k, v in proposal.items()):
            return dict(action='blocked', reason='stale-plan')
        if proposal['action'] not in ('create', 'update'):
            return proposal
        branch = proposal['branch']
        number = proposal['number'] or max((p['number'] for p in self.pulls), default=0) + 1
        sha = proposal['contentDigest'][:40]  # Synthetic head identifier only.
        pull = dict(number=number, state='open', draft=False, auto_merge=None,
                    title=proposal['title'], body=proposal['body'], user=dict(type='Bot', id=1),
                    base=dict(ref='main', repo=dict(full_name=REPOSITORY)),
                    head=dict(ref=branch, sha=sha, repo=dict(full_name=REPOSITORY)))
        self.pulls = [p for p in self.pulls if p['number'] != number] + [pull]
        self._published.pop((branch, number, proposal['expectedHead']), None)
        self._published[branch, number, sha] = dict(
            fingerprint=proposal['fingerprint'], contentDigest=proposal['contentDigest'],
            title=proposal['title'], body=proposal['body'], families=proposal['families'].copy())
        return dict(proposal, number=number)
