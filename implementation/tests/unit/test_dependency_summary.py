"""Run the actual CI summary steps with synthetic Git objects and step outcomes."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from test_dependency_impact import GitFixture, ROOT, CLI, MANIFEST


class SummaryTests(GitFixture):
    @classmethod
    def setUpClass(cls):
        data = subprocess.check_output(['conftest', 'parse', '--combine', '--parser', 'yaml',
                                        '.github/workflows/ci.yml'], cwd=ROOT, timeout=20)
        sequence = json.loads(data)[0]['contents']['jobs']['tests']['steps']
        cls.steps = {step.get('id'): step for step in sequence}
        cls.order = list(cls.steps)

    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runner = Path(temp.name)
        self.summary = self.runner / 'summary'
        self.output = self.runner / 'output'

    def execute(self, step, expected=0, **env):
        values = dict(os.environ, GITHUB_STEP_SUMMARY=str(self.summary), GITHUB_OUTPUT=str(self.output),
                      RUNNER_TEMP=str(self.runner), GITHUB_SERVER_URL='https://github.com',
                      GITHUB_REPOSITORY='tfm-goldenpath/golden-path-lab', GITHUB_RUN_ID='123',
                      GITHUB_RUN_ATTEMPT='1', GITHUB_SHA=self.git('rev-parse', 'HEAD'))
        result = subprocess.run(['bash', '-eo', 'pipefail', '-c', self.steps[step]['run']],
                                cwd=self.root, env={**values, **env}, timeout=20, text=True, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr)
        return self.summary.read_text() if self.summary.exists() else ''

    def trusted_base(self):
        scripts = 'implementation/scripts/'
        for name in ('ci-scope', 'dependencies/impact', 'dependencies/action_impact',
                     'dependencies/component_impact', 'dependencies/inventory', 'dependencies/updates'):
            path = scripts + name + '.py'
            self.write(path, (ROOT / path).read_text())
        self.base = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        self.write(scripts + 'dependencies/impact.py', 'raise SystemExit("untrusted analyzer executed")')

    def test_pr_summary_precedes_tests_and_uses_base_code(self):
        self.assertEqual(self.order[:3], ['checkout', 'impact', 'scope'])
        self.trusted_base()
        candidate = self.bump()
        merge = self.git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                         'commit-tree', 'HEAD^{tree}', '-p', self.base, '-p', candidate, '-m', 'merge')
        self.git('update-ref', 'HEAD', merge)
        text = self.execute('impact', BASE_SHA=self.base, PR_HEAD=candidate)
        for word in (CLI, 'INCOMPLETE', 'Pending coordination', 'launcher-integrity', MANIFEST + ':1'):
            self.assertIn(word, text)
        self.assertNotIn('PASS', text)
        self.assertFalse(any(f.is_dir() for f in self.runner.iterdir()))

    def test_push_bootstrap_and_malformed_inputs_preserve_full_validation(self):
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        self.bump()
        self.assertIn('NOT_EXECUTED', self.execute('impact', BASE_SHA='0' * 40, PR_HEAD=''))
        self.assertIn('full=true', self.output.read_text())
        self.trusted_base()
        self.write(MANIFEST, '{"private-canary":')
        self.commit()
        self.output.unlink()
        text = self.execute('impact', BASE_SHA='0' * 40, PR_HEAD='')
        self.assertIn('ERROR', text)
        self.assertNotIn('canary', text)
        self.assertIn('full=true', self.output.read_text())
        self.assertIn('steps.impact.outputs.full', self.steps['scope']['env']['REQUIRE_FULL'])

    def test_missing_trunk_or_partial_analyzer_never_preempts_the_shared_suite(self):
        self.trusted_base()
        (self.root / 'implementation/scripts/dependencies/updates.py').unlink()
        partial = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', partial)
        for scenario in ('partial', 'no trunk'):
            if scenario == 'no trunk':
                self.git('update-ref', '-d', 'refs/remotes/origin/main')
            self.summary.unlink(missing_ok=True)
            self.output.unlink(missing_ok=True)
            text = self.execute('impact', BASE_SHA=self.base, PR_HEAD='')
            self.assertIn('ERROR', text)
            self.assertIn('full=true', self.output.read_text())
            self.assertFalse(any(f.is_dir() for f in self.runner.iterdir()))

    def outcomes(self, scope, **states):
        step = self.steps['outcomes']
        self.assertEqual(self.order[-1], 'outcomes')
        self.assertEqual(step['if'], 'always()')
        def value(match):
            self.assertIn(match[1], self.steps)
            return states.get(match[1], 'success')
        data = re.sub(r'\$\{\{ steps\.(\w+)\.outcome \}\}', value, step['env']['CHECKS'])
        self.assertNotIn(r'$' + '{{', data)
        return self.execute('outcomes', CHECKS=data, PROFILE=scope, FAILURE_AREA='launcher')

    def test_failed_shared_check_preserves_status_and_shows_pending_controls(self):
        self.trusted_base()
        self.bump()
        self.execute('impact', BASE_SHA=self.base, PR_HEAD='')
        self.write('scripts/check-tool-versions.py', '')
        self.write('bin/make', '#!/bin/sh\necho "FAIL: test_launcher (__main__.ValidationTests)"\nexit 17\n')
        (self.root / 'bin/make').chmod(0o700)
        self.execute('shared', expected=17, GP_CI_DIR=str(self.runner),
                     PATH=str(self.root / 'bin') + os.pathsep + os.environ['PATH'])
        self.assertIn('area=launcher', self.output.read_text())
        summary = self.outcomes('full', shared='failure', java='skipped', retire='success')
        for word in ('INCOMPLETE', 'Failed', 'launcher', 'Blocked', '/actions/runs/123', 'Human review'):
            self.assertIn(word, summary)
        self.assertNotIn('test_launcher', summary)
        self.assertNotIn('continue-on-error', self.steps['shared'])

    def test_docs_skip_is_distinct_from_cancelled_and_success(self):
        summary = self.outcomes('docs', shared='skipped', retire='skipped', docs='cancelled')
        for word in ('Skipped', 'docs', 'Cancelled', 'Succeeded'):
            self.assertIn(word, summary)
        self.assertNotIn('Blocked', summary)
