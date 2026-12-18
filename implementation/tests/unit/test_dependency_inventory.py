"""Read-only inventory regressions. Mutations never touch the checkout."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'implementation/scripts/dependencies'))
from inventory import SOURCES, consumer_status, inventory, read_source
sys.path.pop(0)

ENV = 'implementation/versions.env'
FIXED = 'implementation/services/quotes-node/Dockerfile'
NODE = 'templates/node-http/service/Dockerfile'
JAVA = 'templates/java-http/service/Dockerfile'
OBS = 'implementation/tests/integration/experimental-envelope-observations.py'
TOOLCHAIN = 'src/java-toolchain.json'


class DependencyInventory(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        for name in SOURCES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, path)

    def test_inventory_locates_declarations_and_coordinates_families(self):
        before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        report = inventory(self.root)
        self.assertEqual(set(report['images']), {'node', 'builder', 'runtime'})
        self.assertEqual(set(report['versions']), {'node', 'java', 'maven'})
        self.assertEqual(report['families']['busybox']['packages'], ['busybox', 'busybox-binsh', 'ssl_client'])
        self.assertEqual(report['families']['openssl']['packages'], ['libcrypto3', 'libssl3'])
        for name, packages in [('apt', ['apt', 'libapt-pkg6.0t64']),
                               ('glibc', ['libc-bin', 'libc6', 'locales']),
                               ('shadow', ['login', 'passwd'])]:
            family = report['families'][name]
            self.assertEqual(family['packages'], packages)
            self.assertRegex(family['snapshot'], r'^\d{8}T\d{6}Z$')
            self.assertEqual(set(family['hashes']), set(packages))
        for name in SOURCES:
            self.assertIn(name, json.dumps(report['sources']))
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_missing_duplicate_uncoordinated_or_unpinned_inputs(self):
        for name, pattern, replacement in [
            (ENV, r'(?m)^SERVICE_NODE_IMAGE=.*$', r'\g<0>\n\g<0>'),
            (ENV, r'(?m)^SERVICE_NODE_IMAGE=.*$', r'\g<0>\n export SERVICE_NODE_IMAGE=node:latest'),
            (ENV, r'(?m)^NODE_VERSION=.*$', 'NODE_VERSION=0.1.0'),
            (FIXED, r'@sha256:[a-f0-9]{64}', ''),
            (NODE, r'FROM .*', 'FROM node:latest'),
            (NODE, r'busybox=\S+', r'\g<0> \g<0>'),
            (NODE, r'libssl3=\S+', ''),
            (FIXED, r'busybox-binsh=\S+', 'busybox-binsh=0.0.0-r0'),
            (NODE, r'--upgrade', '--allow-untrusted --upgrade'),
            (JAVA, 'ARG JAVA_RUNTIME_IMAGE=.*', r'\g<0>\n\g<0>'),
            (JAVA, 'FROM .* AS build', 'FROM alpine AS build'),
            (JAVA, 'arch=amd64', 'arch=arm64'),
            (JAVA, r'snapshot\.ubuntu\.com', 'unknown.invalid'),
            (JAVA, 'signed-by=', 'trusted=yes signed-by='),
            (JAVA, "UBUNTU_SNAPSHOT\nARG", "UBUNTU_SNAPSHOT\nRUN apt-get install login\nARG"),
            (JAVA, 'glibc_snapshot=.*', 'glibc_snapshot=20260230T010000Z'),
            (JAVA, r'login=\S+', 'login=1:0.0-0ubuntu1'),
            (JAVA, r'\w{64}  passwd_', 'abc  passwd_'),
            (JAVA, r'([a-f0-9]{64})(  login_[^\n]+\n)[a-f0-9]{64}', r'\1\2\1'),
            (JAVA, r'\w{64}  locales_.*\.deb', ''),
            (JAVA, r'\w{64}  libc6_.*\.deb', r'\g<0>\n\g<0>'),
            (JAVA, r'(_amd64\.deb)', '_arm64.deb'),
            (JAVA, r'\$shadow_snapshot', '$glibc_snapshot'),
            (TOOLCHAIN, '"java":', '"java": "25.0.0+1", "java":'),
            (TOOLCHAIN, r'"maven": "[^"]+"', '"maven": "0.0.1"'),
            (TOOLCHAIN, r'https://dlcdn\.apache\.org', 'https://unknown.invalid'),
            (OBS, r"'libcrypto3': '[^']+'", "'libcrypto3': '0.0.0-r0'"),
            (OBS, r"'passwd': '[^']+'", "'passwd': '1:0.0-0ubuntu1'"),
            (OBS, r"'busybox': '[^']+'", r"\g<0>, \g<0>"),
            (OBS, 'JAVA_RUNTIME = dict', "NODE_APK.update({'busybox': 'wrong'})\nJAVA_RUNTIME = dict"),
        ]:
            with self.subTest(name=name, pattern=pattern):
                original = (ROOT / name).read_text()
                mutated = re.sub(pattern, replacement, original, count=1)
                self.assertNotEqual(mutated, original)
                (self.root / name).write_text(mutated)
                try:
                    with self.assertRaises(ValueError):
                        inventory(self.root)
                finally:
                    (self.root / name).write_text(original)

    def test_no_execution_or_symlink_input(self):
        marker = self.root / 'canary'
        with (self.root / OBS).open('a') as f:
            f.write(f"\nopen({str(marker)!r}, 'w').close()\n")
        inventory(self.root)
        self.assertFalse(marker.exists())
        original = self.root / ENV
        original.unlink()
        original.symlink_to(ROOT / ENV)
        with self.assertRaises(ValueError):
            inventory(self.root)
        for invalid in [self.root / NODE, '../' + self.root.name + '/' + NODE]:
            with self.assertRaises(ValueError):
                read_source(self.root, invalid)

    def test_consumer_template_and_engine_migrate_together(self):
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        for profile in ('node', 'java'):
            consumer = self.root / profile
            service = consumer / 'service'
            service.mkdir(parents=True)
            template = ROOT / f'templates/{profile}-http/service'
            fixed = ['Dockerfile', '.dockerignore'] + (['pom.xml'] if profile == 'java' else [])
            for name in fixed:
                shutil.copyfile(template / name, service / name)
            config = {
                'schema': f'{profile}-http-consumer/v1', 'repository': 'https://example.test/consumer',
                'service': 'service',
                'engine': {'repository': 'https://github.com/tfm-goldenpath/golden-path-lab', 'commit': 'f' * 40},
            }
            pin = consumer / 'golden-path.json'
            pin.write_text(json.dumps(config))
            self.assertEqual(consumer_status(ROOT, consumer)['paths'], ['golden-path.json'])
            config['engine']['commit'] = head
            pin.write_text(json.dumps(config))
            for name in fixed:
                path = service / name
                original = path.read_bytes()
                path.write_bytes(original + b'\n')
                result = consumer_status(ROOT, consumer)
                self.assertEqual(result['status'], 'stale')
                self.assertEqual(result['paths'], ['service/' + name])
                self.assertIn(head, result['guidance'])
                self.assertNotEqual(path.read_bytes(), original)
                path.write_bytes(original)
            self.assertEqual(consumer_status(ROOT, consumer)['status'], 'compatible')
            missing = service / 'Dockerfile'
            missing.unlink()
            self.assertEqual(consumer_status(ROOT, consumer)['paths'], ['service/Dockerfile'])
            missing.symlink_to(template / 'Dockerfile')
            with self.assertRaises(ValueError):
                consumer_status(ROOT, consumer)
            missing.unlink()
            shutil.copyfile(template / 'Dockerfile', missing)
            pin.write_text(json.dumps({**config, 'repository': 'not a URL'}))
            with self.assertRaises(ValueError):
                consumer_status(ROOT, consumer)
            config['engine']['commit'] = 'main'
            pin.write_text(json.dumps(config))
            with self.assertRaises(ValueError):
                consumer_status(ROOT, consumer)


if __name__ == '__main__':
    unittest.main()
