"""Real immutable cuts and adversarial local Git fixtures. No network or checkout."""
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
