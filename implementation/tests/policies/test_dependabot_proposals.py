"""Offline proposals for the tooling manifest, lock and independent launcher guard."""
import base64
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
CLI = '@devcontainers/cli'
PINS = {CLI, 'ajv', 'ajv-formats', 'ajv-formats-draft2019'}


class ToolingProposals(unittest.TestCase):
    def assert_pins(self, tooling):
        manifest = json.loads((tooling / 'package.json').read_text())
        lock = json.loads((tooling / 'package-lock.json').read_text())
        self.assertEqual(set(manifest), {'name', 'version', 'type', 'private', 'dependencies'}, 'manifest fields')
        self.assertIs(manifest['private'], True)
        self.assertEqual(lock['lockfileVersion'], 3)
        pins, packages = manifest['dependencies'], lock['packages']
        self.assertEqual(set(packages['']), {'name', 'version', 'dependencies'}, 'root lock fields')
        self.assertEqual(set(pins), PINS)
        self.assertEqual(pins, packages['']['dependencies'], 'root lock mismatch')
        for name, version in pins.items():
            self.assertRegex(version, r'^\d+\.\d+\.\d+$', name)
            self.assertEqual(version, packages['node_modules/' + name]['version'])
        # Include transitive tarballs. npm ci verifies their actual bytes.
        for key, entry in packages.items():
            if not key:
                continue
            name = key.rsplit('node_modules/', 1)[-1]
            tarball = f"{name.split('/')[-1]}-{entry['version']}.tgz"
            self.assertEqual(entry.get('resolved'), f'https://registry.npmjs.org/{name}/-/{tarball}', key)
            self.assertRegex(entry.get('integrity') or '', r'^sha512-[A-Za-z0-9+/]{85}[AQgw]==$', f'{key} integrity')

    def test_tooling_pins_remain_exact_and_match_lock(self):
        self.assert_pins(ROOT / 'tooling')

    def test_cli_proposal_requires_both_files_and_separate_launcher_review(self):
        with tempfile.TemporaryDirectory() as work:
            tooling = Path(work)
            manifest, lock = tooling / 'package.json', tooling / 'package-lock.json'
            for path in (manifest, lock):
                shutil.copyfile(ROOT / 'tooling' / path.name, path)
            guard = tooling / 'lane-a-validation.py'
            shutil.copyfile(ROOT / 'scripts' / guard.name, guard)
            original = guard.read_bytes()
            with patch.object(sys, 'path', [str(ROOT / 'scripts'), *sys.path]):
                check = runpy.run_path(str(guard))['check_launcher_pin']
            check(tooling, 'v22.12.0')

            proposal = json.loads(manifest.read_text())
            for key in ('devDependencies', 'optionalDependencies', 'peerDependencies', 'overrides'):
                with self.subTest(key=key):
                    added = {key: {'fast-uri': '^3.1.9'}}
                    manifest.write_text(json.dumps({**proposal, **added}))
                    with self.assertRaisesRegex(AssertionError, 'manifest fields'):
                        self.assert_pins(tooling)

            prefix, revision = proposal['dependencies'][CLI].rsplit('.', 1)
            version = f'{prefix}.{int(revision) + 1}'
            proposal['dependencies'][CLI] = version
            manifest.write_text(json.dumps(proposal))
            with self.assertRaisesRegex(AssertionError, 'root lock mismatch'):
                self.assert_pins(tooling)

            updated = json.loads(lock.read_text())
            packages = updated['packages']
            packages['']['dependencies'][CLI] = version
            entry = packages['node_modules/' + CLI]
            entry.update(version=version, resolved=f'https://registry.npmjs.org/{CLI}/-/cli-{version}.tgz',
                         integrity='sha512-' + base64.b64encode(hashlib.sha512(b'synthetic').digest()).decode())
            lock.write_text(json.dumps(updated))
            self.assert_pins(tooling)
            with self.assertRaisesRegex(ValueError, 'Unexpected Dev Containers CLI pin'):
                check(tooling, 'v22.12.0')

            entry.pop('integrity')
            lock.write_text(json.dumps(updated))
            with self.assertRaisesRegex(AssertionError, 'integrity'):
                self.assert_pins(tooling)
            self.assertEqual(guard.read_bytes(), original)
            self.assertEqual(set(tooling.iterdir()), {manifest, lock, guard})


if __name__ == '__main__':
    unittest.main()
