"""Synthetic update proposals projected into a temporary copy of the real contracts."""
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'implementation/scripts/dependencies'))
import updates
from updates import paths, render
from inventory import SOURCES, inventory
sys.path.pop(0)


NODE_TEST = 'implementation/tests/unit/consumer-template.test.mjs'
JAVA_TEST = 'implementation/tests/unit/java-consumer.test.mjs'
JAVA = 'templates/java-http/service/Dockerfile'
OBS = 'implementation/tests/policies/test_experimental_envelope_observations.py'
MATRIX = 'implementation/tests/policies/test_experimental_envelope_matrix.py'
GUIDES = [f'docs/{lang}/java-consumer-quickstart.md' for lang in ('EN', 'ES')]


def advance(old):
    version = re.sub(r'[0-9]+$', lambda m: str(int(m[0]) + 1), old['version'])
    result = dict(old, version=version)
    if old['ecosystem'] == 'deb':
        fmt = '%Y%m%dT%H%M%SZ'
        date = datetime.strptime(old['snapshot'], fmt) + timedelta(days=1)
        result.update(snapshot=date.strftime(fmt),
                      hashes={p: sha256((p + version).encode()).hexdigest() for p in old['packages']})
    return result


class UpdateTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for name in (*SOURCES, NODE_TEST, JAVA_TEST, OBS, MATRIX, *GUIDES):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)

    def test_family_edits_are_read_only_complete_and_reusable(self):
        for family in ('busybox', 'openssl', 'apt', 'glibc', 'shadow'):
            for iteration in range(2):
                with self.subTest(family=family, iteration=iteration):
                    before = inventory(self.root)
                    current = before['families'][family]
                    new = advance(current)
                    content = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
                    changes = render(self.root, family, new)
                    self.assertEqual(changes, render(self.root, family, new))
                    self.assertEqual(content, {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
                    self.assertEqual(set(changes), paths(family))
                    self.assertIn(new['version'], changes[MATRIX])
                    if current['ecosystem'] == 'apk':
                        self.assertIn(new['version'], changes[NODE_TEST])
                        self.assertIn(new['version'], changes[OBS])
                        self.assertIn("['1.37.0-r33','1.37.0-r31']", changes[NODE_TEST])
                    else:
                        for name in (JAVA, JAVA_TEST, OBS, *GUIDES):
                            self.assertIn(new['snapshot'], changes[name])
                        if family == 'shadow':
                            self.assertIn('login_1%3a', changes[JAVA])
                            self.assertIn(new['hashes']['passwd'], changes[JAVA_TEST])
                            self.assertIn("snapshot='20261210T150000Z'", changes[OBS])
                    for name, result in changes.items():
                        self.assertNotEqual(content[self.root / name], result.encode())
                        (self.root / name).write_text(result)
                    after = inventory(self.root)
                    self.assertEqual(after['images'], before['images'])
                    self.assertEqual(after['families'], {**before['families'], family: new})

    def test_malformed_stale_or_partial_proposals_cannot_render(self):
        current = inventory(self.root)['families']
        shadow = advance(current['shadow'])
        busybox = advance(current['busybox'])
        for family, candidate in [
            ('unknown', busybox), ([], busybox), ('openssl', busybox), ('apt', {}), ('busybox', current['busybox']),
            ('busybox', dict(busybox, paths=['.github/workflows/ci.yml'])),
            ('busybox', dict(busybox, packages=['busybox'])),
            ('busybox', dict(busybox, version='1.37.0-r2')),
            ('busybox', dict(busybox, version='1.37.0-r500\nRUN echo untrusted')),
            ('shadow', dict(shadow, version='4.13+dfsg1-4ubuntu3.9')),
            ('shadow', dict(shadow, snapshot='20260230T000000Z')),
            ('shadow', dict(shadow, snapshot=current['shadow']['snapshot'])),
            ('shadow', dict(shadow, hashes={'login': 'c' * 64})),
            ('shadow', dict(shadow, hashes={'login': 'c' * 64, 'passwd': 'c' * 64})),
            ('shadow', dict(shadow, hashes=dict(shadow['hashes'], passwd='not-a-hash'))),
            ('shadow', dict(shadow, hashes=current['shadow']['hashes'])),
        ]:
            with self.subTest(family=family, candidate=candidate), self.assertRaises(ValueError):
                render(self.root, family, candidate)

    def test_simultaneous_updates_preserve_all_edits_in_shared_files(self):
        for names in (('busybox', 'openssl'), ('apt', 'glibc', 'shadow'),
                      ('busybox', 'openssl', 'apt', 'glibc', 'shadow')):
            with self.subTest(families=names):
                for _ in range(2):
                    before = inventory(self.root)
                    candidates = {name: advance(before['families'][name]) for name in names}
                    # Several sources can use the same release snapshot on consecutive scans.
                    if 'shadow' in candidates:
                        for item in candidates.values():
                            if item['ecosystem'] == 'deb':
                                item['snapshot'] = candidates['shadow']['snapshot']
                    changes = updates.render_many(self.root, candidates)
                    self.assertEqual(changes.keys(), set().union(*(paths(name) for name in names)))
                    self.assertEqual(changes, updates.render_many(self.root, dict(reversed(candidates.items()))))
                    self.assertEqual(inventory(self.root), before)
                    for name, item in candidates.items():
                        self.assertIn(item['version'], changes[MATRIX])
                        if item['ecosystem'] == 'apk':
                            self.assertIn(item['version'], changes[NODE_TEST])
                            self.assertIn(item['version'], changes[OBS])
                        else:
                            self.assertIn(item['version'], changes[JAVA_TEST])
                            self.assertIn(item['snapshot'], changes[OBS])
                    for path, content in changes.items():
                        (self.root / path).write_text(content)
                    self.assertEqual(inventory(self.root), dict(before, families=before['families'] | candidates))

    def test_invalid_member_or_ambiguous_edit_rejects_entire_batch(self):
        current = inventory(self.root)['families']
        good = advance(current['busybox'])
        for candidates in (None, {}, {'busybox': good, 'unknown': good},
                           {'busybox': good, 'openssl': current['openssl']}):
            with self.subTest(candidates=candidates), self.assertRaises(ValueError):
                updates.render_many(self.root, candidates)
        path = self.root / MATRIX
        path.write_text(path.read_text() + "\n'libssl3': '" + current['openssl']['version'] + "'\n")
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            updates.render_many(self.root, {'busybox': good, 'openssl': advance(current['openssl'])})
        self.assertEqual(inventory(self.root)['families'], current)

    def test_drift_duplicate_and_symlink_in_edit_targets_are_rejected(self):
        candidate = advance(inventory(self.root)['families']['busybox'])
        path = self.root / NODE_TEST
        text = path.read_text()
        for bad in (text.replace('busybox=', 'busyboxX='), text + text):
            path.write_text(bad)
            with self.assertRaises(ValueError):
                render(self.root, 'busybox', candidate)
        path.unlink()
        path.symlink_to(ROOT / NODE_TEST)
        with self.assertRaises(ValueError):
            render(self.root, 'busybox', candidate)


if __name__ == '__main__':
    unittest.main()
