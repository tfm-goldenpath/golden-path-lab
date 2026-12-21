"""Synthetic Git proposals. Never install, source or import files from either commit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / 'implementation/scripts/dependencies/impact.py'
MANIFEST = 'implementation/tooling/package.json'
LOCK = 'implementation/tooling/package-lock.json'
PIN = 'implementation/scripts/lane-a-validation.py'
TEST = 'implementation/tests/unit/lane_a_validation_test.py'
CLI = '@devcontainers/cli'


class GitFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git('init', '-q', '-b', 'main')
        for path in (MANIFEST, LOCK, PIN, TEST, 'src/validate-sbom-schema.mjs', 'implementation/tests/unit/sbom-schema.test.mjs'):
            self.write(path, (ROOT / path).read_text())
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def commit(self):
        self.git('add', '-A')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def cli(self, *extra, base=None, fmt='json', code=0):
        proc = subprocess.run([sys.executable, '-B', '-I', '-S', str(SCRIPT), '--base=' + (base or self.base),
                               '--head', 'HEAD', '--format', fmt, *extra],
                              cwd=self.root, text=True, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return json.loads(proc.stdout) if fmt == 'json' else proc.stdout

    def bump(self, files=(MANIFEST, LOCK), package=CLI):
        version = json.loads((ROOT / MANIFEST).read_text())['dependencies'][package]
        for path in files:
            text = (self.root / path).read_text().replace(version, '9.9.9')
            if path == LOCK:
                obj = json.loads(text)
                obj['packages']['node_modules/' + package]['integrity'] = 'sha512-' + 'A' * 86 + '=='
                text = json.dumps(obj)
            if path == PIN:
                text = text.replace(next(line for line in text.splitlines() if line.startswith('CLI_INTEGRITY =')),
                                    "CLI_INTEGRITY = 'sha512-" + 'A' * 86 + "=='")
            self.write(path, text)
        return self.commit()


class ImpactTests(GitFixture):
    def test_ambiguous_revision_and_lock_root_only_change(self):
        manifest = json.loads((self.root / LOCK).read_text())
        manifest['packages']['']['dependencies'][CLI] = '9.9.9'
        self.write(LOCK, json.dumps(manifest))
        self.commit()
        row, = self.cli()['dependencies']
        self.assertEqual(row['proposed'], '9.9.9')
        self.assertIn(LOCK, row['missing'])
        self.git('tag', 'main', self.base)
        self.assertEqual(self.cli(base='main', code=2)['status'], 'ERROR')

    def test_partial_and_coordinated_launcher(self):
        self.bump()
        row, = self.cli()['dependencies']
        self.assertEqual(row['status'], 'INCOMPLETE')
        self.assertEqual(set(row['missing']), {PIN, TEST})
        self.assertIn('launcher-isolation', row['requiredChecks'])
        self.assertEqual(len([p for p in row['related'] if p.endswith('/devcontainer.json')]), 3)
        for name in (MANIFEST, LOCK):
            self.write(name, (ROOT / name).read_text())
        self.bump((MANIFEST, LOCK, PIN, TEST))
        row, = self.cli()['dependencies']
        self.assertEqual(row['status'], 'CONSISTENT')
        self.assertTrue(row['humanReviewRequired'])
        self.assertEqual(row['missing'], [])
        self.assertEqual(row['updateType'], 'major')
        self.assertEqual(self.cli(), self.cli())
        self.assertNotIn('PASS', self.cli(fmt='markdown'))

    def test_manifest_only_and_mixed_changes(self):
        self.write('extra/package.json', '{"dependencies":{"private-name":"private-data"}}')
        self.bump((MANIFEST,))
        report = self.cli()
        self.assertEqual({i['status'] for i in report['dependencies']}, {'INCOMPLETE', 'UNSUPPORTED'})
        self.assertIn(LOCK, next(i for i in report['dependencies'] if i['dependency'] == CLI)['missing'])
        self.assertNotIn('private-data', str(report))

    def test_pom_mixed_change_is_visible_but_raw_build_arguments_never_are(self):
        pom = 'templates/java-http/service/pom.xml'
        original = (ROOT / pom).read_text()
        self.write(pom, original)
        self.base = self.commit()
        self.write(pom, original.replace('<build>', '<build>\n<!-- whitespace -->'))
        self.commit()
        self.assertEqual(self.cli()['dependencies'], [])
        start = original.index('<version>', original.index('<artifactId>maven-surefire-plugin')) + len('<version>')
        bumped = original[:start] + '9.9.9' + original[original.index('</version>', start):]
        self.write(pom, bumped.replace('</argLine>', ' -Dprivate=canary</argLine>'))
        self.commit()
        report = self.cli()
        self.assertEqual([row['status'] for row in report['dependencies']], ['REVIEW_REQUIRED', 'UNSUPPORTED'])
        markdown = self.cli(fmt='markdown')
        self.assertIn('UNSUPPORTED', markdown)
        self.assertIn('build configuration', markdown)
        self.assertNotIn('canary', str(report) + markdown)

    def test_guard_edits_are_read_as_data_and_wrong_integrity_is_not_consistent(self):
        self.bump((MANIFEST, LOCK, PIN, TEST))
        self.write(PIN, "raise SystemExit('must never execute')\n" +
                   (self.root / PIN).read_text().replace('A' * 86, 'B' * 86))
        self.commit()
        row, = self.cli()['dependencies']
        self.assertEqual(row['missing'], [PIN])

    def test_ajv_requires_validator_and_schema_regressions(self):
        self.bump(package='ajv')
        row, = self.cli()['dependencies']
        self.assertIn('src/validate-sbom-schema.mjs', row['missing'])
        self.assertIn('implementation/tests/unit/sbom-schema.test.mjs', row['missing'])
        self.assertIn('sbom-schema', row['requiredChecks'])

    def test_reused_checksum_and_duplicate_authorization_are_incomplete(self):
        version = json.loads((ROOT / MANIFEST).read_text())['dependencies'][CLI]
        for path in (MANIFEST, LOCK, TEST, PIN):
            self.write(path, (ROOT / path).read_text().replace(version, '9.9.9'))
        self.commit()
        row, = self.cli()['dependencies']
        self.assertEqual(set(row['missing']), {LOCK, PIN})
        self.bump((MANIFEST, LOCK, TEST, PIN))
        self.write(PIN, (self.root / PIN).read_text() + '\nCLI_VERSION = "1.0.0"\n')
        self.commit()
        self.assertEqual(self.cli()['dependencies'][0]['missing'], [PIN])

    def test_partial_fixture_update_and_only_actual_changes_linked(self):
        partial = self.bump()
        self.bump((PIN, TEST))
        self.write(TEST, (self.root / TEST).read_text().replace('echo 9.9.9', 'echo 1.2.3'))
        self.commit()
        row, = self.cli()['dependencies']
        self.assertIn(TEST, row['missing'])
        summary = self.cli(base=partial, fmt='markdown')
        line, = [line for line in summary.splitlines() if line.startswith('- Changed')]
        self.assertIn(TEST, line)
        self.assertIn(PIN, line)
        self.assertNotIn(MANIFEST, line)

    def test_coordinated_ajv_does_not_invent_format_plugin_changes(self):
        self.bump((MANIFEST, LOCK, 'src/validate-sbom-schema.mjs',
                   'implementation/tests/unit/sbom-schema.test.mjs'), 'ajv')
        row, = self.cli()['dependencies']
        self.assertEqual((row['dependency'], row['status']), ('ajv', 'CONSISTENT'))

    def test_explicit_and_synthetic_stack_show_inherited_proposal_once(self):
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        first = self.bump((MANIFEST, LOCK, PIN, TEST))
        self.write('guide.md', 'documentation')
        head = self.commit()
        stack = self.cli('--stack-base', 'origin/main', base=first)
        self.assertEqual(stack['dependencies'], [])
        self.assertEqual(stack['cumulative']['dependencies'][0]['dependency'], CLI)
        tree = self.git('rev-parse', 'HEAD^{tree}')
        merge = self.git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid', 'commit-tree', tree, '-p', first, '-p', head, '-m', 'test merge')
        self.git('update-ref', 'HEAD', merge)
        actual = self.cli('--pr-head', head, base=first)
        self.assertEqual(actual['cumulative'], dict(stack['cumulative'], head=merge))
        self.assertEqual(actual['dependencies'], [])
        self.assertEqual(self.cli('--pr-head', first, base=first, code=2)['status'], 'ERROR')

    def test_deletion_rename_and_no_dependencies(self):
        self.write('README.md', 'local')
        self.commit()
        self.assertEqual(self.cli()['dependencies'], [])
        (self.root / MANIFEST).rename(self.root / 'renamed.json')
        self.commit()
        result = self.cli()
        self.assertIn(MANIFEST, result['removed'])
        self.assertIn('renamed.json', result['added'])
        self.assertIn(MANIFEST, result['dependencies'][0]['missing'])

    def test_malformed_oversized_unsafe_names_and_refs_cannot_leak_or_execute(self):
        for value in ('{"canary":', '{"a":1,"a":2}', 'x' * 270000):
            self.write(MANIFEST, value)
            self.commit()
            self.assertEqual(self.cli(code=2)['status'], 'ERROR')
        (self.root / MANIFEST).unlink()
        (self.root / MANIFEST).symlink_to('/etc/passwd')
        self.commit()
        self.assertEqual(self.cli(code=2)['status'], 'ERROR')
        (self.root / MANIFEST).unlink()
        self.write(MANIFEST, (ROOT / MANIFEST).read_text())
        self.write('hostile\n::warning::canary|[x](url)', 'ignored')
        self.commit()
        for ref in (self.base, '--help', 'HEAD;touch canary', 'HEAD:README.md'):
            result = self.cli(base=ref, fmt='markdown', code=2)
            self.assertIn('ERROR', result)
            self.assertNotIn('canary', result)
            self.assertNotIn('::', result)
        self.assertFalse((self.root / 'canary').exists())


if __name__ == '__main__':
    unittest.main()
