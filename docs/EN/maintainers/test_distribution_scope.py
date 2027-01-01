"""Offline scope regressions. Use both actual revisions and in-memory mutations only."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from io import StringIO
import json
import unittest

import check_distribution_scope as scope


rights = scope.rights
RULES = 'docs/EN/maintainers/distribution-rights.json'
NOTICE = 'implementation/schemas/cyclonedx-1.7/LICENSE'
GATE = 'src/ci-verification-gate.mjs'
PARSER = 'src/bundle-envelope.mjs'
HOSTED = 'src/github-attestation.mjs'
ALIAS = 'implementacion/scripts/deliver.sh'


class ScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Missing history must fail the suite, even in a shallow checkout.
        cls.before = rights.read_tree(rights.ROOT, rights.BASE)
        cls.baseline = rights.read_tree(rights.ROOT, scope.BASE)
        cls.spec = rights.parse(scope.SOURCE.read_bytes())
        cls.original = rights.review(cls.before, rights.parse(cls.baseline.entries[RULES].data))
        cls.rows, cls.delta, cls.coverage = scope.build(cls.before, cls.baseline, cls.spec)

    def test_exact_escalations_keep_original_identity_and_pending_roles(self):
        self.assertEqual(Counter(PROPOSE=84, ESCALATE=58, EXCLUDE=853),
                         Counter(r['treatment'] for r in self.original.values()))
        expected = {p for p, r in self.original.items() if r['treatment'] == 'ESCALATE'}
        self.assertEqual(expected, self.rows.keys())
        self.assertEqual(Counter(KEEP=7, ISOLATE=12, RELOCATE=7, ADAPT=18, OMIT=14),
                         Counter(r['proposal'] for r in self.rows.values()))
        for path, row in self.rows.items():
            old = self.original[path]
            self.assertEqual(self.before.entries[path], self.baseline.entries[path])
            for key in ('path', 'mode', 'blob', 'treatment', 'role'):
                self.assertEqual(old[key], row[key], path)
            self.assertEqual(old['profiles'], row['capture'])
            self.assertEqual('PENDING', row['authorization'])
            for key in ('plan', 'role', 'need', 'loss', 'check', 'condition', 'operation'):
                self.assertTrue(row[key].strip(), (path, key))

    def test_reconciled_delta_is_disjoint_and_exact(self):
        changes = rights.drift(self.before, self.baseline)
        self.assertEqual((995, 998), (len(self.before.entries), len(self.baseline.entries)))
        self.assertEqual(Counter(ADDED=3, CONTENT=5), Counter(changes.values()))
        self.assertEqual(changes, {p: d['change'] for p, d in self.delta.items()})
        self.assertTrue(self.delta.keys().isdisjoint(self.rows))
        for path, row in self.delta.items():
            self.assertEqual('PENDING', row['authorization'])
            for tree, key in ((self.before, 'before'), (self.baseline, 'after')):
                entry = tree.entries.get(path)
                self.assertEqual(dict(mode=entry.mode, blob=entry.oid) if entry else None, row[key])

    def test_loaded_verification_helpers_and_optional_backend(self):
        self.assertEqual({'src/' + n + '.mjs' for n in (
            'check-bundle-profile', 'ci-verification-gate', 'download-bundle-inventory',
            'envelope-authorization', 'github-attestation', 'verified-bundle-statement')},
            set(self.rows[PARSER]['importedBy']))
        self.assertEqual([GATE], self.rows[HOSTED]['importedBy'])
        for path in (PARSER, HOSTED):
            self.assertEqual('KEEP', self.rows[path]['proposal'])
        for path in ('src/envelope-controller.py', 'src/envelope-runtime.mjs'):
            self.assertEqual('ISOLATE', self.rows[path]['proposal'])
            self.assertEqual({'fixed', 'node', 'java'}, set(self.rows[path]['capture']))

    def test_policy_inputs_are_not_starter_workflows(self):
        workflows = {p for p in self.baseline.entries if p.startswith('.github/workflows/')}
        self.assertEqual(workflows, {p for p, r in self.rows.items() if r['proposal'] == 'RELOCATE'})
        for path in workflows:
            self.assertEqual(['fixed'], self.rows[path]['capture'])
        for profile in ('node', 'java'):
            starter = f'templates/{profile}-http/.github/workflows/ci.yml'
            self.assertEqual(profile, self.original[starter]['init'])
            self.assertNotIn(starter, self.rows)

    def test_starters_are_copied_separately_and_configuration_is_generated(self):
        self.assertEqual({'fixed': 103, 'node': 84, 'java': 84}, self.coverage['capture'])
        engine = {p for p, r in self.original.items() if 'node' in r['profiles']}
        proposed = {p for p, r in self.original.items() if r['treatment'] == 'PROPOSE'}
        self.assertEqual((12, 12), (len(engine - proposed), len(proposed - engine)))
        for profile, count in (('node', 10), ('java', 9)):
            starter = self.coverage['init'][profile]
            self.assertEqual(count, starter['copied'])
            self.assertEqual('golden-path.json', starter['generated'])
            self.assertIn(starter['workflow'], engine)
            self.assertNotIn(starter['workflow'], self.rows)

    def test_offline_primary_references_and_locked_notice(self):
        root = NOTICE.removesuffix('LICENSE')
        lock = rights.parse(self.baseline.entries[root + 'lock.json'].data)
        for name, digest in lock['files'].items():
            row = self.rows[root + name]
            upstream = name if name == 'LICENSE' else 'schema/' + name
            info = row['primary']
            self.assertEqual('KEEP', row['proposal'])
            self.assertEqual(lock['repository'] + '/blob/' + lock['revision'] + '/' + upstream, info['url'])
            self.assertEqual((row['blob'], digest), (info['blob'], info['sha256']))
        spdx = self.rows[root + 'spdx.schema.json']['primary']
        self.assertEqual([79, 699], sorted(spdx['identifiers'].values()))
        self.assertIn(lock['revision'], spdx['generator'])
        self.assertTrue(all('d46e94e2c78ceede1cfc63cfa0396472d2798d4c' in url for url in spdx['identifiers']))

    def test_setup_and_optional_planning_are_outside_capture(self):
        for path, proposal, profiles in (
                ('implementation/Makefile', 'ADAPT', {'fixed', 'node', 'java'}),
                ('implementation/scripts/dependencies/packages.py', 'ISOLATE', {'node', 'java'}),
                ('implementation/tests/environment/config.test.mjs', 'OMIT', set())):
            row = self.rows[path]
            self.assertEqual((proposal, profiles, []), (row['proposal'], set(row['profiles']), row['capture']))
        for plan in self.spec['plans'].values():
            for path in plan.get('outside', []):
                self.assertEqual('EXCLUDE', self.original[path]['treatment'])

    def test_wrong_commits_trees_or_inverted_delta(self):
        for key in ('commit', 'tree'):
            for index in (0, 1):
                inputs = [self.before, self.baseline]
                inputs[index] = replace(inputs[index], **{key: '0' * 40})
                with self.subTest(key=key, index=index), self.assertRaises(ValueError):
                    scope.build(*inputs, self.spec)
        with self.assertRaises(ValueError):
            scope.build(self.baseline, self.before, self.spec)

    def test_alias_mode_notice_import_and_renamed_delta_are_not_inherited(self):
        old = self.baseline.entries

        def modified(path, data):
            return replace(old[path], data=data, oid=rights.git_digest('blob', data).hex())

        policies = rights.parse(old[RULES].data)
        del policies['groups']['experimental']['role']
        for path, new in ((ALIAS, modified(ALIAS, b'/outside')),
                          (PARSER, replace(old[PARSER], mode='100755')),
                          (GATE, modified(GATE, old[GATE].data.replace(b'github-', b'unknown-'))),
                          (NOTICE, modified(NOTICE, b'truncated notice')),
                          (RULES, modified(RULES, json.dumps(policies).encode())), (RULES, None)):
            entries = old.copy()
            if new is None:
                entries[path + '.renamed'] = entries.pop(path)
            else:
                entries[path] = new
            with self.subTest(path=path), self.assertRaises(ValueError):
                scope.build(self.before, replace(self.baseline, entries=entries), self.spec)

    def test_malformed_and_plausible_substitutions(self):
        for keys, value in (
                (('authorization',), 'GRANTED'), (('distribution',), 'APPROVED'),
                (('delta', RULES), 'CONTENT'), (('primary', 'spdx'), '0' * 40),
                (('plans', 'planner', 'profiles'), ['fixed', 'node']),
                (('plans', 'planner', 'condition'), ''),
                (('plans', 'verification', 'files', PARSER, 'role'), 'owner'),
                (('plans', 'verification', 'proposal'), 'OMIT'),
                (('plans', 'verification', 'files', PARSER, 'at'), ALIAS),
                (('plans', 'verification', 'files', PARSER, 'check'), ' '),
                (('plans', 'verification', 'files', HOSTED, 'authorization'), 'GRANTED'),
                (('plans', 'experimental', 'trace', 'src/run-delivery.sh'), ['unknown anchor']),
                (('plans', 'installation', 'outside'), [PARSER]),
                (('plans', 'schemas', 'files', NOTICE, 'upstreamBlob'), '0' * 40)):
            spec = deepcopy(self.spec)
            target = spec
            for key in keys[:-1]:
                target = target[key]
            target[keys[-1]] = value
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                scope.build(self.before, self.baseline, spec)

    def test_same_size_swap_duplicate_or_omission(self):
        for path in (None, GATE, 'src/envelope-controller.py', '../outside'):
            spec = deepcopy(self.spec)
            files = spec['plans']['verification']['files']
            record = files.pop(HOSTED)
            if path:
                files[path] = record
            with self.subTest(path=path), self.assertRaises(ValueError):
                scope.build(self.before, self.baseline, spec)

    def cli(self, expected, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = scope.main(list(args))
        self.assertEqual(expected, status, err.getvalue())
        if status == 2:
            self.assertFalse(out.getvalue())
            self.assertIn('Distribution BLOCKED', err.getvalue())
            return
        result = json.loads(out.getvalue())
        self.assertEqual(('CONSISTENT', 'BLOCKED', 'PENDING'),
                         (result['inventory'], result['distribution'], result['authorization']))
        return result

    def test_queries_and_profile_boundaries(self):
        self.assertEqual(self.delta, self.cli(0)['delta'])
        self.assertEqual(self.delta[RULES], self.cli(0, '--path', RULES)['row'])
        self.assertEqual(self.rows[NOTICE], self.cli(0, '--path', NOTICE)['row'])
        for profile, count in (('fixed', 33), ('node', 35), ('java', 35)):
            rows = self.cli(0, '--profile', profile)['rows']
            self.assertEqual(count, len(rows))
            self.assertEqual({p for p, r in self.rows.items() if profile in r['profiles']},
                             {r['path'] for r in rows})

    def test_comparison_uses_post_merge_baseline(self):
        for revision in (scope.BASE, scope.TREE):
            self.assertEqual({}, self.cli(0, '--compare', revision)['comparison']['changes'])
        result = self.cli(1, '--compare', rights.BASE)
        self.assertEqual('UNREVIEWED', result['comparison']['status'])
        self.assertEqual(rights.drift(self.baseline, self.before), result['comparison']['changes'])

    def test_invalid_queries_and_missing_objects_fail_closed(self):
        for option, value in (('--path', '../outside'), ('--path', ALIAS),
                              ('--compare', 'HEAD'), ('--compare', '0' * 40)):
            with self.subTest(value=value):
                self.cli(2, option, value)
