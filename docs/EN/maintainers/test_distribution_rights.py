"""Offline contract checks. Synthetic changes exist only in memory."""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import check_distribution_rights as rights


SCHEMAS = 'implementation/schemas/cyclonedx-1.7/'
FIXTURE = 'implementation/tests/fixtures/l03/'
ALIAS = 'implementacion/scripts/deliver.sh'
CACHE = 'implementation/policies/kyverno/__pycache__/render.cpython-310.pyc'
INVENTORY = 'docs/EN/maintainers/repository-inventory.json'


def blob(data, mode='100644'):
    header = f'blob {len(data)}\0'.encode()
    return rights.Entry(mode, hashlib.sha1(header + data).hexdigest(), data)


class SyntheticTests(unittest.TestCase):
    def test_strict_objects(self):
        for raw in (b'[]', b'null', b'{"a":1,"a":2}', b'{"groups":{"x":{},"x":{}}}',
                    b'{"count":NaN}', b'{"a":"\xff"}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                rights.parse(raw)

    def test_drift_keeps_renames_modes_and_link_bytes_distinct(self):
        old = blob(b'original')
        new = blob(b'replacement')
        executable = replace(old, mode='100755')
        before = rights.Tree('a' * 40, 'b' * 40, {
            'same': old, 'old': old, 'mode': old, 'both': executable,
            'link': blob(b'../outside', '120000')})
        after = rights.Tree('c' * 40, 'd' * 40, {
            'same': old, 'new': old, 'mode': executable, 'both': new,
            'link': blob(b'/elsewhere', '120000')})
        self.assertEqual({}, rights.drift(before, before))
        self.assertEqual({'old': 'REMOVED', 'new': 'ADDED', 'mode': 'MODE',
                          'both': 'MODE+CONTENT', 'link': 'CONTENT'},
                         rights.drift(before, after))


class PinnedReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if rights.git(rights.ROOT, 'rev-parse', '--is-shallow-repository').strip() == b'true':
            request = (rights.BASE + '\n').encode()
            if rights.git(rights.ROOT, 'cat-file', '--batch-check', data=request).endswith(b' missing\n'):
                raise unittest.SkipTest(f'Shallow checkout lacks {rights.BASE}. Supply the pinned history.')
        cls.tree = rights.read_tree(rights.ROOT, rights.BASE)
        cls.policy = rights.parse(rights.SOURCE.read_bytes())
        cls.rows = rights.review(cls.tree, cls.policy)

    def test_coverage_never_confers_rights(self):
        self.assertEqual(995, len(self.rows))
        self.assertEqual(self.tree.entries.keys(), self.rows.keys())
        self.assertEqual('BLOCKED', self.policy['distribution'])
        self.assertEqual({'PROPOSE', 'ESCALATE', 'EXCLUDE'},
                         {row['treatment'] for row in self.rows.values()})
        for path, row in self.rows.items():
            entry = self.tree.entries[path]
            self.assertEqual((path, entry.mode, entry.oid, 'PENDING'),
                             (row['path'], row['mode'], row['blob'], row['authorization']))
            for key in ('scope', 'group', 'role', 'origin', 'basis', 'notices', 'action'):
                self.assertTrue(row[key].strip(), (path, key))
        self.assertEqual('EXCLUDE', self.rows[INVENTORY]['treatment'])

    def test_snapshot_and_init_are_different_sets(self):
        paths = set(self.rows)
        prefixes = ('bin/', 'src/', 'templates/node-http/', 'templates/java-http/',
                    'implementation/policies/', 'implementation/schemas/')
        engine = {p for p in paths if p.startswith(prefixes)}
        engine.update('implementation/' + name for name in (
            'versions.env', 'tools.lock.json', 'tooling/package.json', 'tooling/package-lock.json'))
        self.assertEqual(85, len(engine))
        engine.remove(CACHE)
        self.assertEqual('EXCLUDE', self.rows[CACHE]['treatment'])
        for profile, count in (('node', 10), ('java', 9)):
            self.assertEqual(engine, self.profile(profile))
            root = f'templates/{profile}-http/'
            copied = {p for p, r in self.rows.items() if r['init'] == profile}
            self.assertEqual(count, len(copied))
            self.assertEqual({p for p in paths if p.startswith(root)}, copied)
            for name in ('.gitignore', '.github/workflows/ci.yml', 'service/.dockerignore', 'README.md'):
                self.assertIn(root + name, copied)
            self.assertNotIn(root + 'golden-path.json', paths)
        service = {p for p in paths if p.startswith('implementation/services/quotes-node/')}
        workflows = {p for p in paths if p.startswith('.github/workflows/')}
        self.assertEqual((11, 7), (len(service), len(workflows)))
        self.assertEqual(engine | service | workflows | {'implementation/scripts/deliver.sh'},
                         self.profile('fixed'))

    def profile(self, name):
        return {p for p, r in self.rows.items() if name in r['profiles']}

    def test_aliases_are_never_second_copies(self):
        links = {p for p, entry in self.tree.entries.items() if entry.mode == '120000'}
        self.assertEqual(243, len(links))
        self.assertEqual(links, {p for p, r in self.rows.items() if r['origin'] == 'alias'})
        self.assertTrue(all(self.rows[p]['treatment'] == 'EXCLUDE' for p in links))
        self.assertNotEqual(self.rows[ALIAS]['blob'], self.rows['implementation/scripts/deliver.sh']['blob'])
        self.assertNotIn('implementacion/Makefile', links)

    def test_external_records_have_separate_boundaries(self):
        self.assertEqual('spdx', self.rows[SCHEMAS + 'spdx.schema.json']['group'])
        self.assertEqual('ESCALATE', self.rows[SCHEMAS + 'LICENSE']['treatment'])
        self.assertEqual('EXCLUDE', self.rows[FIXTURE + 'is-number/LICENSE']['treatment'])
        self.assertEqual('is-number', self.rows[FIXTURE + 'is-number/index.js']['origin'])

    def test_pinned_objects_cannot_be_substituted_even_with_the_same_path_list(self):
        for field in ('commit', 'tree'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                rights.review(replace(self.tree, **{field: '0' * 40}), self.policy)

    def test_pin_and_metadata_cannot_grant_or_hide_material(self):
        for section, key, value in (
                ((), 'distribution', 'APPROVED'), ((), 'commit', '0' * 40), ((), 'tree', '0' * 40),
                (('groups', 'engine'), 'authorization', 'APPROVED'),
                (('groups', 'node'), 'treatment', 'LICENSED'),
                (('groups', 'engine'), 'role', None), (('groups', 'engine'), 'action', '  '),
                (('groups', 'engine'), 'paths', ['bin/', 'src/', 'src/']),
                (('groups', 'node'), 'paths', ['templates/node-http/', 'bin/']),
                (('groups', 'java'), 'paths', ['../outside']),
                (('groups', 'fixed'), 'count', 12),
                (('groups', 'cyclonedx'), 'origin', 'repository'),
                (('groups', 'bytecode'), 'treatment', 'PROPOSE'),
                (('origins', 'cyclonedx'), 'references', [SCHEMAS + 'missing']),
                (('origins', 'repository'), 'basis', None),
                (('origins', 'is-number'), 'notices', ''),
                (('external', 'coverage'), 'paths', ['/outside'])):
            policy = copy.deepcopy(self.policy)
            target = policy
            for part in section:
                target = target[part]
            if value is None:
                del target[key]
            else:
                target[key] = value
            with self.subTest(section=section, key=key, value=value), self.assertRaises(ValueError):
                rights.review(self.tree, policy)

    def test_plausible_substitutions_need_fresh_review(self):
        for name in ('experimental', 'guides', 'origin', 'reference', 'basis', 'rights'):
            policy = copy.deepcopy(self.policy)
            if name in ('experimental', 'guides'):
                groups = policy['groups']
                groups['misc'] = groups.pop(name)
                if name == 'guides':
                    groups['misc'].update(scope='outside', treatment='EXCLUDE')
                else:
                    groups['misc']['treatment'] = 'PROPOSE'
            elif name == 'reference':
                policy['external']['coverage']['paths'] = ['README.md']
            elif name == 'origin':
                policy['origins']['cyclonedx']['basis'] = 'is-number 7.0.0'
            elif name == 'basis':
                policy['origins']['repository']['basis'] = 'Public source. Permission granted.'
            else:
                policy['groups']['fixed']['role'] = 'rights'
            with self.subTest(case=name), self.assertRaises(ValueError):
                rights.review(self.tree, policy)

    def rejected(self, changes):
        entries = self.tree.entries.copy()
        for name, entry in changes.items():
            if entry is None:
                del entries[name]
            else:
                entries[name] = entry
        with self.assertRaises(ValueError):
            rights.review(replace(self.tree, entries=entries), self.policy)

    def test_missing_renamed_new_mode_and_link_changes(self):
        hidden = 'templates/node-http/.gitignore'
        original = self.tree.entries[hidden]
        for changes in ({hidden: None}, {hidden: None, hidden + '.renamed': original},
                        {'src/new': original}, {'../outside': original},
                        {'bin/deliver': replace(self.tree.entries['bin/deliver'], mode='100644')},
                        {ALIAS: blob(b'/outside', '120000')}, {hidden: blob(b'README.md', '120000')}):
            with self.subTest(paths=list(changes)):
                self.rejected(changes)

    def test_swapped_content_and_consistent_but_rewritten_lock(self):
        path = 'templates/java-http/service/pom.xml'
        self.rejected({path: blob(b'changed JUnit version')})
        lock = FIXTURE + 'component-lock.json'
        record = rights.parse(self.tree.entries[lock].data)
        data = b'Permission is hereby granted but copyright removed'
        record['files']['LICENSE'] = hashlib.sha256(data).hexdigest()
        self.rejected({lock: blob(json.dumps(record).encode()),
                       FIXTURE + 'is-number/LICENSE': blob(data)})

    def test_locks_and_notices_must_match(self):
        for lock, version, license_path in (
                (SCHEMAS + 'lock.json', 'tag', SCHEMAS + 'LICENSE'),
                (FIXTURE + 'component-lock.json', 'version', FIXTURE + 'is-number/LICENSE')):
            with self.subTest(lock=lock):
                self.rejected({license_path: None})
                self.rejected({license_path: blob(b'changed notice')})
                record = rights.parse(self.tree.entries[lock].data)
                self.rejected({lock: blob(json.dumps({**record, version: '0.0.0'}).encode())})
                record['files']['LICENSE'] = '0' * 64
                self.rejected({lock: blob(json.dumps(record).encode())})

    def test_maintenance_inventory_must_cover_paths_once(self):
        source = rights.parse(self.tree.entries[INVENTORY].data)
        rows = source['entries']
        for entries in (rows[:-1], [*rows, rows[0]], [*rows[:-1], rows[0]]):
            with self.subTest(count=len(entries)):
                self.rejected({INVENTORY: blob(json.dumps({**source, 'entries': entries}).encode())})

    @staticmethod
    def cli(*args):
        return subprocess.run([sys.executable, '-B', '-I', '-S', rights.__file__, *args],
                              capture_output=True, text=True, timeout=30)

    def test_path_group_and_comparison(self):
        result = self.cli('--path', ALIAS)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual('implementation/scripts/deliver.sh', json.loads(result.stdout)['row']['alias_for'])
        result = self.cli('--group', 'java')
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(9, len(json.loads(result.stdout)['rows']))
        for revision in (rights.BASE, rights.TREE):
            result = self.cli('--compare', revision)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual('SAME_TREE', json.loads(result.stdout)['comparison']['status'])
        # A subtree is a valid Git tree, never a reviewed substitute.
        subtree = rights.git(rights.ROOT, 'rev-parse', rights.BASE + ':templates').decode().strip()
        result = self.cli('--compare', subtree)
        self.assertEqual(1, result.returncode, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(('CONSISTENT', 'BLOCKED', 'UNREVIEWED'),
                         (output['inventory'], output['distribution'], output['comparison']['status']))
        self.assertEqual('ADDED', output['comparison']['changes']['node-http/.gitignore'])
        self.assertNotIn('rows', output)

    def test_invalid_queries_and_missing_objects_fail_explicitly(self):
        for flag, value in (('--path', '../outside'), ('--path', 'src/unknown'),
                            ('--group', 'unknown'), ('--compare', 'HEAD'), ('--compare', '0' * 40)):
            result = self.cli(flag, value)
            with self.subTest(value=value):
                self.assertEqual(2, result.returncode)
                self.assertFalse(result.stdout)
                self.assertIn('BLOCKED', result.stderr)
                if value == '0' * 40:
                    self.assertIn('complete local clone', result.stderr)


class LocalObjectTests(unittest.TestCase):
    def test_shallow_boundary_and_untrusted_link_are_data(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            rights.git(root, 'init', '--bare', '--template=', '--object-format=sha1')

            def object_id(*args, data):
                return rights.git(root, *args, data=data).decode().strip()

            def store(kind, data):
                return object_id('hash-object', '-t', kind, '-w', '--stdin', data=data)

            link = store('blob', b'/unavailable')
            tree = object_id('mktree', data=f'120000 blob {link}\tlink\n'.encode())
            identity = 'Test <test@example.invalid> 1000000000 +0000'
            commit = store('commit', (f'tree {tree}\nparent {"1"*40}\nauthor {identity}\n'
                                      f'committer {identity}\n\nsynthetic\n').encode())
            (root / 'shallow').write_text(commit + '\n')
            self.assertEqual(b'true\n', rights.git(root, 'rev-parse', '--is-shallow-repository'))
            self.assertEqual(b'/unavailable', rights.read_tree(root, commit).entries['link'].data)
            missing = object_id('mktree', '--missing', data=f'100644 blob {"2"*40}\tmissing\n'.encode())
            with self.assertRaisesRegex(ValueError, 'complete local clone'):
                rights.read_tree(root, missing)


if __name__ == '__main__':
    unittest.main()
