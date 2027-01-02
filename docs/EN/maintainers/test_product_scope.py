"""Real immutable cuts and adversarial local Git fixtures. No network or checkout."""
import argparse
import json
import os
import sys
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check_product_scope as product


rights = product.rights
LATEST = '7fe5810c0bcb25ccbb27b148976386fa519da681'


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cuts = product.history()
        cls.report = product.review(cls.cuts)

    def test_both_intervals_and_independent_totals(self):
        report = self.report
        self.assertEqual({'PROPOSE': 84, 'ESCALATE': 58, 'EXCLUDE': 853}, report['historical'])
        for key, added, edited in [('203-207', 3, 5), ('207-211', 7, 20), ('203-211', 10, 20)]:
            rows = report['deltas'][key]
            self.assertEqual(sorted(set(rows)), list(rows))
            self.assertEqual(added, sum(r['change'] == 'ADDED' for r in rows.values()))
            self.assertEqual(edited, sum(r['change'] == 'CONTENT' for r in rows.values()))
            for path, row in rows.items():
                self.assertEqual('PENDING', row['authorization'])
                self.assertEqual('UNREVIEWED', row['status'])
                left, right = key.split('-')
                for side, cut in [('before', left), ('after', right)]:
                    entry = self.cuts[cut].entries.get(path)
                    self.assertEqual(dict(type='blob', mode=entry.mode, blob=entry.oid) if entry else None, row[side])
        self.assertEqual(set(report['overlap']), {'docs/EN/maintainers/cloud-execution-plan.md',
                        'docs/ES/maintainers/cloud-execution-plan.md', rights.MAINTENANCE,
                        'docs/EN/maintainers/repository-map.md', 'implementation/TODO.md'})

    def test_escalations_are_historical_even_when_literals_survive(self):
        expected = {f'docs/{lang}/{name}.md': 'ADAPT' for lang in ('EN', 'ES')
                    for name in ('consumer-quickstart', 'java-consumer-quickstart', 'legitimate-delivery')}
        expected.update({'implementation/Makefile': 'ADAPT', 'implementation/scripts/check-environment.sh': 'ADAPT',
                         '.github/workflows/experimental-envelope.yml': 'RELOCATE'})
        self.assertEqual(expected, self.report['affectedEscalations'])
        for p, proposal in expected.items():
            row = self.report['deltas']['203-211'][p]
            self.assertNotEqual(row['before'], row['after'])
            self.assertEqual(proposal, row['historicalProposal'])
            self.assertNotIn('proposal', row)

    def test_rule_substitution_duplicate_and_omission(self):
        pairs = list(product.RULES)
        for rules in [pairs[:-1], pairs + pairs[:1], [(pairs[0][0], 'internal')] + pairs[1:]]:
            with self.assertRaises(ValueError):
                product.classify(self.report['deltas']['203-211'], rules)

    def test_cuts_bound_to_objects_and_modes(self):
        for key in product.PINS:
            cut = self.cuts[key]
            with self.assertRaises(ValueError):
                product.verify(key, rights.Tree('0' * 40, cut.tree, cut.entries))
            path = rights.MAINTENANCE
            old = cut.entries[path]
            for bad in [rights.Entry('100755', old.oid, old.data), rights.Entry(old.mode, old.oid, b'{}')]:
                with self.assertRaises(ValueError):
                    product.verify(key, rights.Tree(cut.commit, cut.tree, {**cut.entries, path: bad}))

    def test_cli_from_outside_and_literal_comparison(self):
        def query(*args):
            result = subprocess.run([sys.executable, '-B', '-I', '-S', product.__file__, *args],
                                    cwd=temp, capture_output=True, env={'GIT_DIR': temp, 'PATH': '/nonexistent'})
            return result.returncode, result.stdout
        with TemporaryDirectory() as temp:
            path = 'src/setup.mjs'
            code, out = query('--path', path)
            self.assertEqual(0, code)
            self.assertEqual(self.report['deltas']['203-211'][path], json.loads(out)['paths'][path])
            self.assertEqual(out, query('--path', path)[1])
            self.assertEqual(8, len(json.loads(query('--delta', '203-207')[1])['paths']))
            for value in (LATEST, self.cuts['211'].tree):
                self.assertEqual(0, query('--compare', value)[0])
            self.assertEqual(1, query('--compare', product.scope.BASE)[0])
            for args in [('--path', 'src/*'), ('--delta', '211'), ('--comp', LATEST),
                         ('--compare', 'HEAD', '--compare', LATEST), ('--compare', '0' * 40)]:
                self.assertEqual((2, b''), query(*args))
            self.assertFalse(list(Path(temp).iterdir()))


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cuts = product.history()
        cls.entries = cls.cuts['211'].entries
        cls.report = product.review(cls.cuts)

    def test_change_reason_and_exposure_are_independent_of_capture(self):
        rows = self.report['deltas']['203-211']
        for path, row in rows.items():
            for field in ('owner', 'reason', 'loss', 'check'):
                self.assertTrue(row[field].strip(), path)
            self.assertEqual('PENDING', row['authorization'])
        self.assertEqual(['fixed'], rows['.github/workflows/experimental-envelope.yml']['profiles'])
        self.assertEqual(['java'], rows['docs/ES/java-consumer-quickstart.md']['profiles'])
        self.assertEqual([], rows['implementation/Makefile']['profiles'])
        self.assertEqual(['fixed', 'node', 'java'], rows['src/delivery-source.mjs']['profiles'])
        for profile in product.scope.PROFILES:
            query = argparse.Namespace(path=None, compare=None, delta=None, profile=profile)
            result, code = product.query(query, self.cuts, self.report)
            self.assertEqual(0, code)
            self.assertEqual({p for p, r in rows.items() if profile in r['profiles']}, result['paths'].keys())
            self.assertEqual('BLOCKED', result['distribution'])
            self.assertIn('schemaOriginals', result)
            self.assertNotIn('implementation/Makefile', result['paths'])

    def test_identity_across_all_cuts_and_o5_intersection(self):
        capture = self.report['capture']
        original = capture['199']
        for key in ('203', '207'):
            self.assertEqual(original, capture[key])
        self.assertEqual((84, 103), (original['engine'], original['fixed']))
        current = capture['211']
        self.assertEqual((86, 105), (current['engine'], current['fixed']))
        self.assertEqual((72, 12, 12), (current['proposedEngine'], current['proposedFixedOnly'],
                                        current['escalatedEngine']))
        self.assertEqual(['src/preflight.mjs', 'src/setup.mjs'], current['newEngine'])
        inputs = self.report['inputs']
        self.assertEqual(7, sum(v['source'] == 'workflow-policy' for v in inputs.values()))
        self.assertEqual(11, sum(v['source'] == 'service' for v in inputs.values()))
        self.assertEqual('wrapper', inputs['implementation/scripts/deliver.sh']['source'])
        for name in ('conftest/workflow.rego', 'kyverno/render.py'):
            self.assertEqual('policy', inputs['implementation/policies/' + name]['source'])
        self.assertNotIn(rights.CACHE, inputs)
        self.assertEqual(5, len(self.report['schemaOriginals']))
        self.assertIn(rights.CDX + 'LICENSE', self.report['schemaOriginals'])
        self.assertEqual('starter', inputs['templates/java-http/service/.dockerignore']['source'])
        self.assertEqual('java', inputs['templates/java-http/service/.dockerignore']['init'])
        self.assertEqual(['fixed', 'node', 'java'], inputs['templates/node-http/.gitignore']['capture'])
        for name in ('bundle-envelope', 'github-attestation'):
            self.assertIn('src/ci-verification-gate.mjs', inputs['src/' + name + '.mjs']['staticImporters'])
        self.assertNotIn('src/preflight.mjs', inputs['src/setup.mjs']['staticImporters'])

    def test_init_consumer_policy_and_generation(self):
        profiles = self.report['profiles']
        self.assertNotIn('starter', profiles['fixed'])
        for name, count in [('node', 10), ('java', 9)]:
            init = profiles[name]['starter']
            self.assertEqual(count, init['copied'])
            self.assertEqual(count - 1, len(init['consumerInputs']))
            self.assertEqual('golden-path.json', init['generated'])
            self.assertIn(init['generated'], init['consumerInputs'])
            self.assertIn('.github/workflows/ci.yml', init['consumerInputs'])
            self.assertIn('service/.dockerignore', init['consumerInputs'])
            self.assertNotIn('.gitignore', init['consumerInputs'])

    def test_same_size_profile_swaps_and_false_matches(self):
        before = self.cuts['199']
        original = rights.review(before, rights.parse(self.cuts['203'].entries[product.scope.RULES].data))
        first, second = 'templates/java-http/.gitignore', 'templates/node-http/.gitignore'
        swapped = {**original, first: dict(original[first], init='node'), second: dict(original[second], init='java')}
        service = 'implementation/scripts/deliver.sh'
        wrong = {**original, first: dict(original[first], profiles=['fixed']),
                 service: dict(original[service], profiles=['fixed', 'node', 'java'])}
        parser, hosted = 'src/consumer.mjs', 'src/github-attestation.mjs'
        decisions = {**original, parser: dict(original[parser], treatment='ESCALATE'),
                     hosted: dict(original[hosted], treatment='PROPOSE')}
        for data in (swapped, wrong, decisions):
            with self.assertRaises(ValueError):
                product.selections('211', self.entries, data)
        for path, data in [('src/consumer.mjs', b'/*' + self.entries['src/consumer.mjs'].data + b'*/'),
                           ('src/ci-verification-gate.mjs', b'/*\n' + self.entries['src/ci-verification-gate.mjs'].data + b'*/'),
                           (first, None), (rights.CDX + 'LICENSE', None)]:
            entries = self.entries.copy()
            old = entries.pop(path)
            if data:
                entries[path] = rights.Entry(old.mode, rights.git_digest('blob', data).hex(), data)
            else:
                entries[path + '.other'] = old
            with self.assertRaises(ValueError):
                product.selections('211', entries, original)

    def test_independent_sets_reject_swaps_before_counting(self):
        names = {p for p, r in self.report['inputs'].items() if r['init'] == 'node'}
        product.check_paths('node', names)
        names.remove('templates/node-http/service/.dockerignore')
        names.add('templates/java-http/service/.dockerignore')
        with self.assertRaises(ValueError):
            product.check_paths('node', names)

    def test_decision_drift_with_unchanged_counts(self):
        plans = dict(product.IMPACT)
        plans['node-guide'], plans['java-guide'] = plans['java-guide'], plans['node-guide']
        with self.assertRaises(ValueError):
            product.validate_impact(plans)

    def test_host_boundaries_and_disks(self):
        host = self.report['host']
        setup = host['setup']
        self.assertEqual(3, len(setup['committed']))
        self.assertEqual(setup['committed'][1:], setup['projected'])
        self.assertEqual((19, 16, '@devcontainers/cli'), (setup['npm']['count'], len(setup['npm']['transitive']),
                                                         setup['npm']['excluded']))
        tools = host['tools']
        self.assertEqual({'trivy', 'cosign', 'conftest', 'helm'}, set(tools['securityProbes']))
        self.assertTrue({'free', 'nproc', 'df'} <= set(tools['commands']))
        self.assertIn('3.11', tools['python'])
        self.assertIn('Buildx', host['preflight']['docker'])
        self.assertIn('--product-tools', host['preflight']['toolsOnly'])
        self.assertIn('LICENSE', host['preflight']['full'])
        self.assertIn('act', host['maintenance']['doctor'])
        self.assertIn('Kyverno', host['delivery']['downloads'])
        self.assertEqual({'cpus': 4, 'memory': '16gb', 'storage': '32gb'}, host['maintenance']['declaredHost'])
        self.assertEqual(7, len(host['maintenance']['copy']))
        self.assertEqual([12.5, 12.5, 18.5], [self.report['profiles'][p]['singleDeviceGiB']
                                             for p in ('fixed', 'node', 'java')])
        self.assertEqual({'docker': 10, 'output': 3.5, 'temp': 5},
                         self.report['profiles']['java']['testFreeGiB'])

    def test_projection_and_provisioning_substitutions(self):
        path = 'implementation/tooling/package-lock.json'
        lock = rights.parse(self.entries[path].data)
        pin = lock['packages']['node_modules/moo']
        for altered in [dict(pin, resolved='https://example.invalid'), dict(pin, integrity='sha512-YQ=='),
                        dict(pin, dependencies={'@devcontainers/cli': '*'})]:
            packages = {**lock['packages'], 'node_modules/moo': altered}
            self.reject_host(path, json.dumps(dict(lock, packages=packages)).encode())
        for path, a, b in [('src/setup.mjs', b'projection.manifest', b'projection.lock'),
                           ('implementation/versions.env', b'DOCKER_VERSION=', b'DOCKER_VERSION=0'),
                           ('src/check-tool-versions.py', b'"cosign", "helm")', b'"cosign", "act")'),
                           ('src/check-environment.sh', b'free nproc df', b'free nproc du'),
                           ('implementation/Makefile', b'doctor:', b'noop:'),
                           ('implementation/.dockerignore', b'**', b'**\n!tests/'),
                           ('.devcontainer/defense/devcontainer.json', b'16gb', b'4gb')]:
            data = self.entries[path].data
            self.assertIn(a, data)
            self.reject_host(path, data.replace(a, b))

    def reject_host(self, name, changed):
        with self.assertRaises(ValueError, msg=name):
            product.review_host(lambda p: changed if p == name else self.entries[p].data)


class LocalObjects(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git('init', '--bare', '--initial-branch=main', '--object-format=sha1', '--template=')
        self.blob = self.git('hash-object', '-w', '--stdin', data=b'../outside')
        self.tree = self.make_tree({'first': '100644'})
        self.commit = self.git('commit-tree', self.tree, data=b'fixture\n')

    def git(self, *args, data=b''):
        env = dict(PATH='/usr/bin:/bin', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
        for role in ('AUTHOR', 'COMMITTER'):
            env[f'GIT_{role}_NAME'] = 'Fixture'
            env[f'GIT_{role}_EMAIL'] = 'fixture@example.invalid'
        return subprocess.check_output(['git', *args], input=data, cwd=self.root, env=env).decode().strip()

    def make_tree(self, paths):
        rows = [f'{mode} blob {self.blob}\t{name}\0'.encode(errors='surrogateescape') for name, mode in paths.items()]
        return self.git('mktree', '-z', data=b''.join(rows))

    def test_special_names_are_literal_links_never_followed(self):
        names = {p: '120000' for p in ['-x', ':*', '[q]', 'a\tb', 'a\nb', 'ab\\cd', 'a b', 'á', '\udcff']}
        cut = product.load(self.root, self.make_tree(names))
        self.assertEqual(set(names), set(cut.entries))
        self.assertTrue(all(e.data == b'../outside' for e in cut.entries.values()))

    def test_identity_drift_and_renames(self):
        old = product.load(self.root, self.commit)
        new = product.load(self.root, self.make_tree({'first': '100755', 'added': '100644'}))
        rows = product.delta(old, new)
        self.assertEqual(['ADDED', 'MODE'], [r['change'] for r in rows.values()])
        moved = product.load(self.root, self.make_tree({'renamed': '100644'}))
        self.assertEqual({'first': 'REMOVED', 'renamed': 'ADDED'},
                         {k: v['change'] for k, v in product.delta(old, moved).items()})
        other = self.git('commit-tree', self.tree, '-p', self.commit, data=b'other\n')
        self.assertFalse(product.delta(old, product.load(self.root, other)))

    def test_replacements_aliases_and_missing_history(self):
        replacement = self.git('commit-tree', self.make_tree({'second': '100644'}), data=b'alternate\n')
        self.git('replace', self.commit, replacement)
        self.git('config', 'alias.cat-file', '!false')
        alias = 'f' * 40
        self.git('update-ref', 'refs/heads/' + alias, self.commit)
        with patch.dict(os.environ, GIT_DIR='/missing', GIT_CONFIG_COUNT='100', GIT_EXEC_PATH='/missing'):
            self.assertEqual(self.tree, product.load(self.root, self.commit).tree)
        for invalid in [self.blob, self.commit[:8], self.commit.upper(), 'HEAD', self.commit + '^{tree}',
                        alias, LATEST, '--help', 'a' * 40 + '\n']:
            with self.assertRaises(ValueError):
                product.load(self.root, invalid)
        with self.assertRaises(ValueError):
            product.history(self.root)

    def test_malformed_trees_and_incomplete_blobs_fail_closed(self):
        for name in (b'', b'..', b'd/x'):
            with self.assertRaises(ValueError):
                list(product.children(b'100644 ' + name + b'\0' + bytes.fromhex(self.blob)))
        item = b'100644 file\0' + bytes.fromhex(self.blob)
        for data in (item * 2, item[:-1], item + b'corrupt'):
            with self.assertRaises(ValueError):
                list(product.children(data))
        gitlink = self.git('mktree', data=f'160000 commit {self.commit}\tother\n'.encode())
        missing = self.git('mktree', '--missing', data=b'100644 blob ' + b'1' * 40 + b'\tmissing\n')
        for tree in (gitlink, missing):
            with self.assertRaises(ValueError):
                product.load(self.root, tree)

    def test_hash_correct_but_malformed_commit(self):
        tree = f'tree {self.tree}\n'.encode()
        raw = self.git('cat-file', 'commit', self.commit).encode() + b'\n'
        for data in (tree, tree + raw, raw.replace(b'author ', b'author\n')):
            oid = self.git('hash-object', '-w', '--literally', '-t', 'commit', '--stdin', data=data)
            with self.assertRaises(ValueError):
                product.load(self.root, oid)

    def test_expanded_paths_have_an_aggregate_budget(self):
        children = self.make_tree({str(i): '100644' for i in range(2200)})
        tree = self.git('mktree', data=f'040000 tree {children}\t'.encode() + b'x' * 4096 + b'\n')
        with self.assertRaises(ValueError):
            product.load(self.root, tree)

    def test_substituted_object_bytes(self):
        other = self.git('commit-tree', self.tree, data=b'changed\n')

        def loose(oid):
            return self.root / 'objects' / oid[:2] / oid[2:]

        loose(self.commit).unlink()
        loose(other).rename(loose(self.commit))
        with self.assertRaises(ValueError):
            product.load(self.root, self.commit)
