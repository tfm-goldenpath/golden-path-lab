"""Temporary Git histories for the required CI check's dispatch."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

script = Path(__file__).resolve().parents[2] / 'scripts/ci-scope.py'
spec = importlib.util.spec_from_file_location('ci_scope', script)
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)


class ScopeTests(unittest.TestCase):
    def test_envelope_selection_is_independent_of_future_branch_names(self):
        from unittest.mock import patch
        with patch.dict(os.environ, GITHUB_HEAD_REF='fix/controller-startup'):
            self.assertIn('controller', scope.envelope_jobs(['src/envelope-controller.py']))
            self.assertIn('admission', scope.envelope_jobs(['src/envelope-controller.py']))
            self.assertEqual(scope.envelope_jobs(['implementation/tests/integration/experimental-envelope-resilience.py']), ['admission'])
            self.assertIn('admission', scope.envelope_jobs(['templates/java-http/service/Dockerfile']))
            self.assertEqual(scope.envelope_jobs(['docs/EN/legitimate-delivery.md']), [])
            self.assertIn('controller', scope.envelope_jobs(['src/lib/local-environment.sh']))
            self.assertIn('selection', scope.envelope_jobs(['implementation/tests/integration/admission-selection-feasibility.py']))
            self.assertIn('selection', scope.envelope_jobs(['src/validate-sbom-schema.mjs']))
            self.assertEqual(scope.envelope_jobs([], 'producer'), ['producer'])
            self.assertEqual(scope.envelope_jobs(None), list(scope.ENVELOPE_JOBS))
            self.assertIn('producer', scope.envelope_jobs(['templates/java-http/service/Dockerfile']))
            with self.assertRaises(ValueError):
                scope.envelope_jobs([], 'unknown')

    def test_pair_driver_also_covers_the_shared_l01_step(self):
        self.assertEqual(scope.envelope_jobs(['implementation/tests/scenarios/l01.sh']), ['admission'])

    def test_hosted_verifier_changes_include_local_trust_regression(self):
        for name in ('github-attestation', 'ci-verification-gate', 'verified-bundle-statement', 'download-bundle-inventory'):
            self.assertEqual(scope.envelope_jobs(['src/' + name + '.mjs']), ['selection', 'producer', 'admission'])

    def test_f13_shared_inputs_and_unclassified_changes(self):
        for path in ('implementation/scripts/check-inventory-consistency.mjs',
                     'implementation/tests/integration/experimental-envelope-f13.mjs',
                     'implementation/tests/integration/experimental-envelope-f13.sh'):
            self.assertEqual(scope.envelope_jobs(['README.md', path]), ['admission'])
        for paths in (['future-tool'], ['future-tool', 'implementation/tests/scenarios/l01.sh'],
                      ['.github/workflows/experimental-envelope.yml'], ['implementation/versions.env']):
            self.assertEqual(scope.envelope_jobs(paths), list(scope.ENVELOPE_JOBS))
        self.assertEqual(scope.envelope_jobs(['docs/EN/maintainers/immutable-envelope-authorization.md']), [])

    def test_stack_uses_real_merge_parents_and_trunk_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            orig = os.getcwd()
            self.addCleanup(os.chdir, orig)
            os.chdir(tmp)
            def git(*args):
                return subprocess.check_output(['git', '-c', 'user.name=Fixture', '-c',
                                                'user.email=test@example.invalid', *args], text=True).strip()
            def commit(path):
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text('input')
                git('add', path)
                git('commit', '-qm', 'fixture')
                return git('rev-parse', 'HEAD')
            git('init', '-q', '-b', 'main')
            trunk = commit('README.md')
            git('update-ref', 'refs/remotes/origin/main', trunk)
            base = commit('src/envelope-controller.py')
            git('switch','-q','-c','child')
            head = commit('implementation/tests/scenarios/l01.sh')
            git('switch','-q','main')
            git('merge','-q','--no-ff','child','-m','synthetic')
            tested = git('rev-parse','HEAD')
            self.assertEqual(scope.envelope_jobs(scope.changed(base, tested)), ['admission'])
            self.assertEqual(scope.envelope_jobs(scope.stack_paths(base, tested, head)), ['controller','admission'])
            for args in [(head, tested, base), (trunk, tested, head), (base, head, head), (base, tested, '--help')]:
                self.assertIsNone(scope.stack_paths(*args))
            git('update-ref', '-d', 'refs/remotes/origin/main')
            self.assertIsNone(scope.stack_paths(base, tested, head))

    def test_workflow_uses_the_plan_for_future_prs_and_manual_runs(self):
        workflow = (script.parents[2] / '.github/workflows/experimental-envelope.yml').read_text()
        self.assertIn('  workflow_dispatch:', workflow)
        self.assertIn('  pull_request:', workflow)
        self.assertNotIn('github.head_ref', workflow)
        for job in scope.ENVELOPE_JOBS:
            block = workflow.split('\n  ' + job + ':\n', 1)[1].split('    runs-on:', 1)[0]
            self.assertIn('scope', block)
            if job != 'selection':
                self.assertIn('!cancelled() && !failure()', block)
                previous = scope.ENVELOPE_JOBS[scope.ENVELOPE_JOBS.index(job)-1]
                self.assertIn("needs." + previous + ".result == 'success'", block)
                self.assertIn("needs." + previous + ".result == 'skipped' && !contains(fromJSON(needs.scope.outputs.lanes), '" + previous + "')", block)
            self.assertIn("contains(fromJSON(needs.scope.outputs.lanes), '" + job + "')", block)

    def test_each_consumer_has_its_own_actions_annotation_budget(self):
        workflow = (script.parents[2] / '.github/workflows/experimental-envelope.yml').read_text()
        steps = workflow.split('      - name: ')
        for profile in ('fixed', 'node', 'java', 'pair', 'f13'):
            command = '--report-ci "$note" ' + profile + '\n'
            matches = [step for step in steps if command in step]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].count('--report-ci'), 1)

    def test_unknown_mixed_and_missing_baselines_require_full_validation(self):
        for paths in ([], None, ['docs/guide.md', 'src/code.py'], ['docs/tool.py'],
                      ['.github/workflows/ci.yml'], ['unknown.md'], ['docs/EN/new-runtime-input.md']):
            self.assertEqual(scope.profile(paths), 'full')
        self.assertIsNone(scope.changed('0' * 40, '1' * 40))
        self.assertIsNone(scope.changed('--help', '1' * 40))

    def test_renamed_code_cannot_hide_in_a_documentation_only_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            orig = os.getcwd()
            self.addCleanup(os.chdir, orig)
            os.chdir(tmp)
            def git(*args):
                return subprocess.check_output(['git', '-c', 'user.name=Fixture', '-c',
                                                'user.email=test@example.invalid', *args], text=True).strip()
            def commit():
                git('add', '-A')
                git('commit', '-qm', 'fixture')
                return git('rev-parse', 'HEAD')
            git('init', '-q')
            Path('source.py').write_text('input')
            first = commit()
            Path('docs/EN').mkdir(parents=True)
            Path('docs/EN/consumer-quickstart.md').write_text('test')
            second = commit()
            self.assertEqual(scope.profile(scope.changed(first, second)), 'docs')
            Path('source.py').rename('docs/EN/legitimate-delivery.md')
            third = commit()
            self.assertEqual(scope.profile(scope.changed(second, third)), 'full')
            Path('docs/EN/consumer-quickstart.md').unlink()
            self.assertEqual(scope.profile(scope.changed(third, commit())), 'docs')

    def test_changed_guide_links_to_local_headings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'docs').mkdir()
            (root/'docs/g.md').write_text('# Bounded run\n[valid](#bounded-run) [broken](bad.md)\n')
            self.assertEqual(scope.check_links(root, ['docs/g.md']), ['docs/g.md: missing bad.md'])


if __name__ == '__main__':
    unittest.main()
