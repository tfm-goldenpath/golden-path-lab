"""Synthetic publication and GitHub REST fixtures. No token, checkout or network."""
import copy
from itertools import combinations
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'implementation/scripts/dependencies'))
from proposal import APK_SOURCE, Simulation, plan
from inventory import DEB, inventory, JAVA, SOURCES
from updates import GUIDES, JAVA_TEST, paths, render, render_many
sys.path.pop(0)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dependency_fixtures import advance, next_ubuntu_snapshot
sys.path.pop(0)


def fixture():
    old = dict(ecosystem='apk', packages=['busybox', 'busybox-binsh', 'ssl_client'],
               version='1.37.0-r33')
    new = dict(old, version='1.37.0-r34')
    files = {path: 'SYNTHETIC FILE CONTENT' for path in paths('busybox')}
    finding = dict(classification='security', advisories=[
        dict(id='CVE-2026-38755', url='https://security.alpinelinux.org/vuln/CVE-2026-38755')],
        source='https://dl-cdn.alpinelinux.org/alpine/v3.23/main/x86_64/')
    return ['busybox', old, new, files, finding]


def ubuntu_change(current, snapshot, steps=1):
    finding = dict(classification='security', advisories=[
        dict(id='USN-9867-1', url='https://ubuntu.com/security/notices/USN-9867-1')],
        source=f'https://snapshot.ubuntu.com/ubuntu/{snapshot}/', checkedSnapshot=snapshot)
    return current, advance(current, snapshot, steps), finding


def shadow_update(day):
    """Same signed payloads and notice, from different snapshots of the same suite."""
    pins = inventory(ROOT)['families']
    current, candidate, finding = ubuntu_change(pins['shadow'], next_ubuntu_snapshot(pins, day))
    return ['shadow', current, candidate, render(ROOT, 'shadow', candidate), finding]


def render_batch(root, batch):
    return render_many(root, {name: candidate for name, (_, candidate, _) in batch.items()})


class ProposalTests(unittest.TestCase):
    def test_coordinated_review_binds_all_five_families_to_one_exact_plan(self):
        registry = Simulation()
        pins = inventory(ROOT)['families']
        self.assertEqual(set(pins), {'apt', 'busybox', 'glibc', 'openssl', 'shadow'})

        def scan(day):
            date = next_ubuntu_snapshot(pins, day)
            withdrawal = dict(classification='withdrawn', advisories=[], source=APK_SOURCE)
            changes = {name: ubuntu_change(pin, date) if name in DEB else (pin, advance(pin), withdrawal)
                       for name, pin in pins.items()}
            return changes, render_batch(ROOT, changes)

        first, later = scan(1), scan(2)
        planned = registry.preview_many(*first)
        refreshed = registry.preview_many(*later)
        self.assertEqual(planned['families'], sorted(pins))
        self.assertEqual(planned['fingerprint'], refreshed['fingerprint'])
        self.assertNotEqual(planned['contentDigest'], refreshed['contentDigest'])
        created = registry.publish_many(planned, *first, authorized=True)
        self.assertEqual((created['action'], created['number']), ('create', 1))
        before = copy.deepcopy(vars(registry))
        repeated = registry.preview_many(*later)
        self.assertEqual(repeated['action'], 'unchanged')
        for field in ('fingerprint', 'contentDigest', 'number', 'body'):
            self.assertEqual(repeated[field], created[field])
        self.assertEqual(registry.publish_many(repeated, *later, authorized=True), repeated)

        changes = dict(later[0])
        changes.pop('openssl')
        partial = changes, render_batch(ROOT, changes)
        conflict = registry.preview_many(*partial)
        self.assertEqual(conflict['reason'], 'changed-proposal-scope')
        self.assertEqual(registry.publish_many(conflict, *partial, authorized=True)['action'], 'blocked')
        changes['openssl'] = pins['openssl'], advance(pins['openssl'], steps=2), later[0]['openssl'][2]
        updated = changes, render_batch(ROOT, changes)
        update = registry.preview_many(*updated)
        self.assertEqual(update['action'], 'update')
        self.assertEqual(update['expectedHead'], repeated['expectedHead'])
        for field in ('fingerprint', 'contentDigest'):
            self.assertNotEqual(update[field], repeated[field])
        self.assertEqual(registry.publish_many(update, *updated)['reason'], 'missing-authority')
        self.assertEqual(registry.publish_many(repeated, *updated, authorized=True)['reason'], 'stale-plan')
        self.assertEqual(vars(registry), before)
        self.assertEqual(registry.publish_many(update, *updated, authorized=True), update)
        after = copy.deepcopy(vars(registry))
        self.assertEqual(registry.publish_many(update, *updated, authorized=True)['reason'], 'stale-plan')
        self.assertEqual(vars(registry), after)
        current = registry.preview_many(*updated)
        self.assertEqual((current['action'], current['number']), ('unchanged', created['number']))
        self.assertEqual(current['contentDigest'], update['contentDigest'])
        self.assertNotEqual(current['expectedHead'], repeated['expectedHead'])

    def test_batch_dedup_never_overwrites_a_sibling_on_a_partial_rescan(self):
        original = inventory(ROOT)
        pins = original['families']
        snapshot = next_ubuntu_snapshot(pins, days=3)
        for size in range(len(DEB) + 1):
            for selected in combinations(DEB, size):
                with self.subTest(previous=selected), tempfile.TemporaryDirectory() as work:
                    root = Path(work).resolve()
                    for path in set(SOURCES).union(*(paths(name) for name in DEB)):
                        (root / path).parent.mkdir(parents=True, exist_ok=True)
                        (root / path).write_bytes((ROOT / path).read_bytes())
                    changed = {name: advance(pins[name], snapshot) for name in selected}
                    if changed:
                        for path, content in render_many(root, changed).items():
                            (root / path).write_text(content)
                    projected = inventory(root)
                    self.assertEqual(projected, dict(original, families=pins | changed))
                    self._check_next_proposal(root, projected['families'])

    def _check_next_proposal(self, root, pins):
        registry = Simulation()
        for day in (1, 2):
            date = next_ubuntu_snapshot(pins, day)
            self.assertEqual(date, next_ubuntu_snapshot(dict(reversed(pins.items())), day))
            self.assertGreater(date, max(pins[name]['snapshot'] for name in DEB))
            batch = {name: ubuntu_change(pins[name], date) for name in DEB}
            files = render_batch(root, batch)
            for name, (_, candidate, _) in batch.items():
                self.assertIn(f'{name}_snapshot={date}', files[JAVA])
                self.assertIn(f"['{name}','{date}','", files[JAVA_TEST])
                for guide in GUIDES:
                    self.assertIn(f'| {name} | `{date}` |', files[guide])
                self.assertIn(candidate['version'], files[JAVA_TEST])
            proposal = registry.preview_many(batch, files)
            reverse = dict(reversed(batch.items()))
            self.assertEqual(files, render_batch(root, reverse))
            self.assertEqual(proposal, registry.preview_many(reverse, files))
            published = registry.publish_many(proposal, batch, files, authorized=True)
            self.assertEqual(published['action'], 'create' if day == 1 else 'unchanged')
            self.assertEqual(published['number'], 1)

        batch['apt'] = ubuntu_change(pins['apt'], date, steps=2)
        files = render_batch(root, batch)
        update = registry.preview_many(batch, files)
        self.assertEqual(update['action'], 'update')
        self.assertEqual(registry.publish_many(update, batch, files, authorized=True)['number'], 1)
        self.assertEqual(registry.preview_many(batch, files)['action'], 'unchanged')
        subset = {name: batch[name] for name in ('apt', 'glibc')}
        partial = registry.preview_many(subset, render_batch(root, subset))
        self.assertEqual((partial['action'], partial['reason']), ('blocked', 'changed-proposal-scope'))
        self.assertEqual(len(registry.pulls), 1)
        for path, content in files.items():
            (root / path).write_text(content)
        expected = {name: candidate for name, (_, candidate, _) in batch.items()}
        self.assertEqual(inventory(root)['families'], pins | expected)

    def test_unknown_publication_record_cannot_claim_equivalence(self):
        args = fixture()
        registry = Simulation()
        created = registry.publish(registry.preview(*args), *args, authorized=True)
        key, = registry._published
        for invalid in [created['fingerprint'], {}, dict(created, contentDigest='0'*64),
                        dict(created, title=None), dict(created, body=None)]:
            with self.subTest(invalid=invalid):
                registry._published[key] = invalid
                self.assertEqual(registry.preview(*args)['action'], 'blocked')

    def test_equivalent_daily_snapshots_retain_the_original_reviewed_patch(self):
        first, later = shadow_update(1), shadow_update(2)
        self.assertNotEqual(first[3], later[3])
        registry = Simulation()
        original = registry.preview(*first)
        self.assertEqual(registry.publish(original, *first)['reason'], 'missing-authority')
        self.assertEqual(registry.publish(original, *later, authorized=True)['reason'], 'stale-plan')
        self.assertFalse(registry.pulls)
        created = registry.publish(original, *first, authorized=True)
        before = copy.deepcopy(registry.pulls)
        repeated = registry.publish(registry.preview(*later), *later, authorized=True)
        self.assertEqual(repeated['action'], 'unchanged')
        self.assertEqual(registry.pulls, before)
        self.assertEqual(repeated['number'], created['number'])
        self.assertEqual(repeated['title'], created['title'])
        self.assertEqual(repeated['body'], created['body'])
        self.assertIn(first[2]['snapshot'], repeated['body'])
        self.assertNotIn(later[2]['snapshot'], repeated['body'])
        fresh = plan(*later, [])
        self.assertEqual(fresh['fingerprint'], original['fingerprint'])
        self.assertNotEqual(fresh['contentDigest'], original['contentDigest'])
        self.assertEqual(repeated['contentDigest'], original['contentDigest'])

    def test_stable_identity_still_detects_changed_payloads_pins_notices_and_edits(self):
        first, later = shadow_update(1), shadow_update(2)
        registry = Simulation()
        first[3][JAVA] += '\n# Unrelated date ' + first[2]['snapshot']
        registry.publish(registry.preview(*first), *first, authorized=True)
        later[3][JAVA] += '\n# Unrelated date ' + first[2]['snapshot']
        self.assertEqual(registry.preview(*later)['action'], 'unchanged')
        for field in ('payload', 'prior-hash', 'prior-date', 'notices', 'other-content', 'risk'):
            changed = copy.deepcopy(later)
            if field == 'payload':
                changed[2]['hashes']['login'] = 'e'*64
            elif field == 'prior-hash':
                changed[1]['hashes']['login'] = 'f'*64
            elif field == 'prior-date':
                changed[1]['snapshot'] = first[2]['snapshot']
            elif field == 'notices':
                changed[4]['advisories'].append(dict(
                    id='USN-9877-1', url='https://ubuntu.com/security/notices/USN-9877-1'))
            elif field == 'other-content':
                changed[3][JAVA] = changed[3][JAVA].replace(
                    '# Unrelated date ' + first[2]['snapshot'], '# Unrelated date ' + later[2]['snapshot'])
            else:
                changed[4]['classification'] = 'withdrawn'
            with self.subTest(field=field):
                self.assertEqual(registry.preview(*changed)['action'], 'update')

    def test_single_ready_pr_per_family_includes_scope_risk_and_vendor(self):
        args = fixture()
        pr = plan(*args, [])
        self.assertEqual((pr['action'], pr['base'], pr['branch'], pr['number']),
                         ('create', 'main', 'automation/dependencies/busybox', None))
        self.assertIs(pr['draft'], False)
        self.assertIs(pr['autoMerge'], False)
        self.assertNotIn('SYNTHETIC FILE CONTENT', json.dumps(pr))
        for value in ('1.37.0-r33', '1.37.0-r34', 'ssl_client', 'CVE-2026-38755',
                      'https://security.alpinelinux.org/', 'Risk', 'human review'):
            self.assertIn(value, pr['body'])
        args[3] = dict(reversed(list(args[3].items())))
        self.assertEqual(pr, plan(*args, []))

    def test_ubuntu_group_has_snapshot_and_notice(self):
        old = dict(ecosystem='deb', packages=['login', 'passwd'], version='1:4.13+dfsg1-4ubuntu3.4', hashes={'login': 'a' * 64, 'passwd': 'b' * 64},
                   snapshot='20261210T150000Z')
        new = dict(old, version='1:4.13+dfsg1-4ubuntu3.5', hashes={'login': 'c' * 64, 'passwd': 'd' * 64},
                   snapshot='20261217T100000Z')
        finding = dict(classification='security', advisories=[
            dict(id='USN-9867-1', url='https://ubuntu.com/security/notices/USN-9867-1')],
            source='https://snapshot.ubuntu.com/ubuntu/20261217T100000Z/')
        pr = plan('shadow', old, new, {p: 'synthetic' for p in paths('shadow')}, finding, [])
        for value in ('USN-9867-1', '20261217T100000Z', '20261210T150000Z', '1:4.13+dfsg1-4ubuntu3.5'):
            self.assertIn(value, pr['body'])
        with self.assertRaises(ValueError):
            plan('shadow', old, new, {p: 'synthetic' for p in paths('shadow')},
                 dict(finding, source='https://snapshot.ubuntu.com/ubuntu/20261210T150000Z/'), [])

    def test_invalid_or_untrusted_input_is_rejected(self):
        for index, key, bad in [
                (0, None, 'busybox\n@everyone'), (2, 'version', 'a\n## forged'),
                (2, 'version', '1.37.0-r33'), (2, 'version', '1.37.0-r31'), (2, 'packages', ['busybox']),
                (2, 'ecosystem', 'deb'), (3, None, {}), (3, None, {'../README.md': 'x'}),
                (3, '.github/workflows/ci.yml', 'x'), (4, 'classification', 'ignore'),
                (4, 'advisories', []), (4, 'source', 'https://dl-cdn.alpinelinux.org.evil/'),
                (4, 'advisories', [dict(id='CVE-2026-38755', url='https://example.com')]),
                (4, 'advisories', [dict(id='CVE-2026-38755', url='https://security.alpinelinux.org/vuln/CVE-2026-38756')])]:
            args = fixture()
            if key is None:
                args[index] = bad
            else:
                args[index][key] = bad
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                plan(*args, [])
        args = fixture()
        args[1]['packages'] = args[2]['packages'] = ['sh', 'bin']
        with self.assertRaises(ValueError):
            plan(*args, [])
        for response in (None, {}, [None], [{'head': {}}]):
            with self.subTest(response=response), self.assertRaises(ValueError):
                plan(*fixture(), response)

    def test_simulation_create_repeat_update_preserves_number(self):
        registry = Simulation()
        sibling = dict(number=7, head=dict(ref='human-change'))
        registry.pulls.append(copy.deepcopy(sibling))
        args = fixture()
        first = registry.publish(registry.preview(*args), *args, authorized=True)
        self.assertEqual(first['action'], 'create')
        self.assertEqual(first['number'], 8)
        copy_before = copy.deepcopy(vars(registry))
        same = registry.publish(registry.preview(*args), *args, authorized=True)
        self.assertEqual(same['action'], 'unchanged')
        self.assertEqual(vars(registry), copy_before)
        args[2]['version'] = '1.37.0-r35'
        args[4].update(classification='withdrawn', advisories=[])
        args[3][next(iter(args[3]))] += ' change'
        second = registry.publish(registry.preview(*args), *args, authorized=True)
        self.assertEqual(second['action'], 'update')
        self.assertEqual(first['number'], second['number'])
        self.assertNotEqual(first['fingerprint'], second['fingerprint'])
        self.assertEqual(len(registry.pulls), 2)
        self.assertIn(sibling, registry.pulls)
        self.assertEqual(registry.preview(*args)['action'], 'unchanged')

    def test_foreign_unverified_or_duplicate_pr_cannot_be_updated(self):
        args = fixture()
        for change in ('fork', 'base', 'draft', 'closed', 'user', 'head', 'number', 'duplicate', 'auto_merge'):
            registry = Simulation()
            registry.publish(registry.preview(*args), *args, authorized=True)
            pr = registry.pulls[0]
            self.assertEqual(plan(*args, registry.pulls)['action'], 'blocked')
            if change == 'fork':
                pr['head']['repo']['full_name'] = 'attacker/golden-path-lab'
            elif change == 'base':
                pr['base']['ref'] = 'other'
            elif change == 'draft':
                pr['draft'] = True
            elif change == 'closed':
                pr['state'] = 'closed'
            elif change == 'user':
                pr['user']['id'] += 1
            elif change == 'number':
                pr['number'] += 1
            elif change == 'head':
                pr['head']['sha'] = 'b' * 40
            elif change == 'duplicate':
                registry.pulls.append(copy.deepcopy(pr))
            else:
                pr['auto_merge'] = {'enabled': True}
            before = copy.deepcopy(vars(registry))
            with self.subTest(change=change):
                blocked = registry.preview(*args)
                self.assertEqual(blocked['action'], 'blocked')
                self.assertEqual(registry.publish(blocked, *args, authorized=True)['action'], 'blocked')
                self.assertEqual(vars(registry), before)

    def test_missing_or_ambiguous_simulated_pr_cannot_be_replaced(self):
        for case in ('missing', 'renamed', 'orphan', 'collision', 'boolean', 'zero', 'unnumbered'):
            registry = Simulation()
            args = fixture()
            registry.publish(registry.preview(*args), *args, authorized=True)
            args[2]['version'] = '1.37.0-r35'
            if case == 'missing':
                registry.pulls.clear()
            elif case == 'renamed':
                registry.pulls[0]['head']['ref'] = 'human-change'
            elif case == 'orphan':
                key, = registry._published
                registry._published[key[0], 2, key[2]] = registry._published[key].copy()
            else:
                # True compares equal to 1 in Python. Never remove a sibling by accident.
                numbers = dict(collision=1, boolean=True, zero=0, unnumbered=None)
                registry.pulls.append(dict(number=numbers[case], head=dict(ref='human-change')))
            with self.subTest(case=case):
                before = copy.deepcopy(vars(registry))
                proposal = registry.preview(*args)
                result = registry.publish(proposal, *args, authorized=True)
                self.assertEqual(vars(registry), before)
                self.assertEqual((proposal['action'], result['action']), ('blocked', 'blocked'))

    def test_simulation_requires_exact_plan_field_types(self):
        for field, value in (('number', True), ('number', 1.0), ('draft', 0), ('autoMerge', 0)):
            with self.subTest(field=field, value=value):
                registry = Simulation()
                args = fixture()
                registry.publish(registry.preview(*args), *args, authorized=True)
                args[2]['version'] = '1.37.0-r35'
                expected = registry.preview(*args)
                self.assertEqual(expected['action'], 'update')
                before = copy.deepcopy(vars(registry))
                altered = {**expected, field: value}
                result = registry.publish(altered, *args, authorized=True)
                self.assertEqual(result, dict(action='blocked', reason='stale-plan'))
                self.assertEqual(vars(registry), before)

    def test_simulation_preserves_human_edits_between_preview_and_publish(self):
        for field in ('title', 'body'):
            for edit in ('changed', 'missing'):
                with self.subTest(field=field, edit=edit):
                    registry = Simulation()
                    args = fixture()
                    registry.publish(registry.preview(*args), *args, authorized=True)
                    args[2]['version'] = '1.37.0-r35'
                    pending = registry.preview(*args)
                    self.assertEqual(pending['action'], 'update')
                    pull, = registry.pulls
                    if edit == 'changed':
                        pull[field] += ' (review in progress)'
                    else:
                        del pull[field]
                    before = copy.deepcopy(vars(registry))
                    repeat = registry.preview(*fixture())
                    update = registry.preview(*args)
                    result = registry.publish(pending, *args, authorized=True)
                    self.assertEqual((repeat['action'], update['action'], result['action']),
                                     ('blocked', 'blocked', 'blocked'))
                    self.assertEqual(update['reason'], 'changed-pr-text')
                    self.assertEqual(result['reason'], 'stale-plan')
                    self.assertEqual(vars(registry), before)

    def test_matching_pr_text_does_not_authorize_an_unknown_head(self):
        registry = Simulation()
        args = fixture()
        pr = registry.publish(registry.preview(*args), *args, authorized=True)
        registry.pulls[0]['head']['sha'] = 'f' * 40
        for body in (pr['body'], pr['body'] + pr['fingerprint']):
            registry.pulls[0]['body'] = body
            result = registry.preview(*args)
            self.assertEqual(result['action'], 'blocked')
            self.assertEqual(result['reason'], 'unverified-owner-or-head')

    def test_simulation_rechecks_authority_and_detects_races(self):
        registry = Simulation()
        args = fixture()
        expected = registry.preview(*args)
        for override in ({}, {'authorized': 'yes'}, {'authorized': 1}):
            self.assertEqual(registry.publish(expected, *args, **override)['action'], 'blocked')
            self.assertFalse(registry.pulls)
            self.assertFalse(registry._published)
        registry.publish(expected, *args, authorized=True)
        before = copy.deepcopy(registry.pulls)
        self.assertEqual(registry.publish(expected, *args, authorized=True)['action'], 'blocked')
        self.assertEqual(registry.pulls, before)
        args[4].update(classification='functional', advisories=[])
        pending = registry.preview(*args)
        self.assertEqual(pending['action'], 'update')
        registry.pulls[0]['head']['sha'] = 'd' * 40
        before = copy.deepcopy(vars(registry))
        self.assertEqual(registry.publish(pending, *args, authorized=True)['action'], 'blocked')
        self.assertEqual(vars(registry), before)


if __name__ == '__main__':
    unittest.main()
