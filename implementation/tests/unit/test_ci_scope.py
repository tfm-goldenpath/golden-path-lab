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


def setUpModule():
    # A caller such as a Git hook can export the original repository and index.
    from unittest.mock import patch
    env = patch.dict(os.environ)
    env.start()
    unittest.addModuleCleanup(env.stop)
    for name in subprocess.check_output(['git', 'rev-parse', '--local-env-vars'], text=True).splitlines():
        os.environ.pop(name, None)


class ScopeTests(unittest.TestCase):
    def test_updater_configuration_and_pages_keep_shared_checks_without_deployment(self):
        config = '.github/dependabot.yml'
        tests = ['implementation/tests/policies/test_dependabot' + suffix + '.py'
                 for suffix in ('', '_actions', '_maven', '_proposals')]
        for paths in ([config], ['.github/workflows/demo-pages.yml'],
                      [config, *tests, 'docs/EN/maintainers/repository-inventory.json',
                       'docs/ES/maintainers/dependabot-tooling.md']):
            with self.subTest(paths=paths):
                self.assertEqual(scope.profile(paths), 'full')
                self.assertEqual(scope.envelope_jobs(paths), [])
                self.assertEqual(scope.dependency_checks(paths, []), ('none', 'none'))
                self.assertEqual(scope.envelope_jobs(paths, 'all'), list(scope.ENVELOPE_JOBS))

    def test_dependency_changes_preserve_shared_checks_and_runtime_coverage(self):
        all_jobs = list(scope.ENVELOPE_JOBS)
        pom = 'templates/java-http/service/pom.xml'
        for paths, jobs in (
                ([pom], ['producer', 'admission']),
                (['templates/node-http/service/package-lock.json'], ['producer', 'admission']),
                (['implementation/services/quotes-node/package.json'], ['producer', 'admission']),
                (['implementation/tooling/package.json', 'implementation/tooling/package-lock.json'], all_jobs),
                (['.github/workflows/ci.yml', 'templates/java-http/.github/workflows/ci.yml'], all_jobs),
                (['.github/workflows/demo-pages.yml', 'implementation/policies/conftest/workflow.rego'], all_jobs),
                (['.github/dependabot.yml', pom], all_jobs),
                (['.github/dependabot.yml', 'implementation/tests/policies/test_dependabot_new.py'], all_jobs)):
            with self.subTest(paths=paths):
                self.assertEqual(scope.profile(paths), 'full')
                self.assertEqual(scope.envelope_jobs(paths), jobs)
                self.assertEqual(scope.dependency_checks(paths, jobs), ('all', 'all'))

    def test_coordinated_patch_triggers_both_migrations_and_full_resolution(self):
        import sys
        from unittest.mock import patch
        with patch.object(sys, 'path', [str(script.parent / 'dependencies'), *sys.path]):
            from updates import APK, DEB, paths
        for families, expected in ((APK, 'apk'), (('apt',), 'deb'), (('glibc',), 'deb'),
                                   (('apt', 'glibc'), 'deb'), (DEB, 'deb'), (APK | DEB, 'all')):
            with self.subTest(families=list(families)):
                changed = sorted(set().union(*(paths(name) for name in families)))
                jobs = scope.envelope_jobs(changed)
                self.assertTrue({'producer', 'admission'} <= set(jobs))
                self.assertEqual(scope.dependency_checks(changed, jobs), ('all', expected))

    def test_preflight_covers_all_deployments_and_selects_consumer_migrations_by_input(self):
        fixed = 'implementation/services/quotes-node/Dockerfile'
        node = 'templates/node-http/service/Dockerfile'
        java = 'templates/java-http/service/Dockerfile'
        both = 'implementation/tests/integration/experimental-envelope-observations.py'
        for paths, jobs, resolution, migrations in (
                (None, ['selection'], 'none', 'none'), ([], ['controller'], 'none', 'none'),
                ([], ['producer'], 'apk', 'apk'), ([], ['admission'], 'all', 'all'),
                ([node, fixed, both], ['producer', 'admission'], 'all', 'apk'),
                ([java, both], ['producer', 'admission'], 'all', 'deb'),
                ([fixed, java], ['producer', 'admission'], 'all', 'all'),
                ([java, 'future-tool'], ['admission'], 'all', 'all'),
                ([both], ['producer', 'admission'], 'all', 'all'),
                (None, list(scope.ENVELOPE_JOBS), 'all', 'all')):
            with self.subTest(paths=paths, jobs=jobs):
                self.assertEqual(scope.dependency_checks(paths, jobs), (resolution, migrations))

    def test_preflight_gates_expensive_work_and_checks_retirement(self):
        workflow = (script.parents[2] / '.github/workflows/experimental-envelope.yml').read_text()
        plan = workflow.split('  scope:\n', 1)[1].split('\n  selection:\n', 1)[0]
        for item in ('--dependencies', 'maintenance.py verify --family', 'steps.plan.outputs.resolve',
                     'steps.plan.outputs.migrations', 'consumer-template.test.mjs', 'java-consumer.test.mjs',
                     'if: always()', 'label=gp.dependency-check'):
            self.assertIn(item, plan)
        tooling = 'npm ci --prefix implementation/tooling --ignore-scripts --no-audit --no-fund'
        self.assertIn(tooling, plan)
        self.assertLess(plan.index('maintenance.py verify'), plan.index(tooling))
        self.assertLess(plan.index(tooling), plan.index('node --test'))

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

    def test_unknown_experimental_inputs_always_select_all_jobs(self):
        for suffix in ('alt-crypto.py', 'alt-delivery.sh', 'new.py', 'extra.mjs',
                       'admission.sh.bak', 'nested/experimental-envelope-crypto.py'):
            path = 'implementation/tests/integration/experimental-envelope-' + suffix
            for paths in ([path], ['README.md', path], [path, 'implementation/tests/scenarios/l01.sh'],
                          ['src/envelope-controller.py', path]):
                with self.subTest(paths=paths):
                    self.assertEqual(scope.envelope_jobs(paths), list(scope.ENVELOPE_JOBS))

    def test_apk_helpers_cover_producer_and_admission(self):
        profile = 'implementation/tests/integration/experimental-envelope-profile.py'
        observations = 'implementation/tests/integration/experimental-envelope-observations.py'
        for helpers in ([profile], [observations], [profile, observations]):
            for paths in (helpers, ['docs/EN/consumer-quickstart.md', *helpers]):
                with self.subTest(paths=paths):
                    self.assertEqual(scope.envelope_jobs(paths), ['producer', 'admission'])
        self.assertEqual(scope.envelope_jobs([profile, observations, 'future-tool']), list(scope.ENVELOPE_JOBS))

    def test_product_prerequisites_run_in_the_existing_producer_before_delivery(self):
        exercise = 'implementation/tests/integration/product-preflight.py'
        for path in (exercise, 'src/preflight.mjs', 'src/setup.mjs', 'src/check-environment.sh',
                     'implementation/tooling/package-lock.json', 'implementation/versions.env'):
            with self.subTest(path=path):
                self.assertIn('producer', scope.envelope_jobs([path]))
        workflow = (script.parents[2] / '.github/workflows/experimental-envelope.yml').read_text()
        block = workflow.split('\n  producer:\n', 1)[1].split('\n  controller:', 1)[0]
        self.assertIn('make -C implementation doctor\n            python3 -B -I -S ' + exercise + '\n', block)
        self.assertLess(block.index(exercise), block.index('experimental-envelope-delivery.sh'))

    def test_known_experimental_inputs_keep_their_scopes(self):
        for name, jobs in [
            ('experimental-envelope-crypto.py', ['selection', 'producer']),
            ('experimental-envelope-delivery.sh', ['producer']),
            ('experimental-controller-trial.sh', ['controller', 'admission']),
            ('experimental-envelope-admission.sh', ['admission']),
            ('experimental-envelope-capacity.py', list(scope.ENVELOPE_JOBS)),
        ]:
            with self.subTest(name=name):
                self.assertEqual(scope.envelope_jobs(['implementation/tests/integration/' + name]), jobs)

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


class StackHistoryTests(unittest.TestCase):
    """Build ordinary and stacked event checkouts without GitHub or persistent refs."""

    main = 'refs/remotes/origin/main'
    guide = 'README.md'
    decision = 'docs/EN/maintainers/immutable-envelope-authorization.md'
    controller = 'src/envelope-controller.py'
    all_jobs = ['selection', 'producer', 'controller', 'admission']

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(directory.name)
        self.git('init', '-q', '-b', 'main')
        self.trunk = self.edit(None, self.guide)
        self.git('update-ref', self.main, self.trunk)

    @staticmethod
    def git(*args):
        return subprocess.check_output(['git', '-c', 'user.name=Fixture', '-c',
                                        'user.email=test@example.invalid', *args], text=True).strip()

    def commit(self, tree, *parents):
        flags = [arg for p in parents for arg in ('-p', p)]
        return self.git('commit-tree', tree, *flags, '-m', 'fixture')

    def edit(self, parent, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('a') as f:
            f.write('change\n')
        self.git('add', '-A')
        return self.commit(self.git('write-tree'), *([parent] if parent else []))

    def merge(self, base, head):
        return self.commit(self.git('rev-parse', head+'^{tree}'), base, head)

    def stack(self, *paths):
        parent = merged = self.trunk
        for path in paths:
            base = parent
            parent = self.edit(base, path)
            merged = self.merge(merged, parent)
        return base, merged, parent

    def test_native_documentation_stack_like_109(self):
        event = self.stack(self.guide, self.decision)
        paths = scope.stack_paths(*event)
        self.assertEqual(paths, sorted([self.guide, self.decision]))
        self.assertEqual(scope.profile(paths), 'full')  # The ADR is outside EDITORIAL.
        self.assertEqual(scope.envelope_jobs(paths), [])

    def assert_scope(self, event, paths, jobs, profile='full', reason='stack'):
        result = scope.compare_stack(*event)
        self.assertEqual(result.reason, reason)
        self.assertEqual(result.paths, sorted(paths) if paths is not None else None)
        self.assertEqual(scope.profile(result.paths), profile)
        self.assertEqual(scope.envelope_jobs(result.paths), jobs)

    def fallback(self, event, reason):
        self.assert_scope(event, None, self.all_jobs, reason=reason)

    def test_ordinary_pr(self):
        for path, jobs, profile in [(self.guide, [], 'docs'), (self.controller, ['controller', 'admission'], 'full')]:
            with self.subTest(path=path):
                self.git('read-tree', '--reset', '-u', self.trunk)
                self.assert_scope(self.stack(path), [path], jobs, profile, 'ordinary')

    def test_direct_merge_cannot_drop_a_fast_forward_heads_functional_input(self):
        head = self.edit(self.trunk, self.controller)
        self.git('read-tree', '--reset', '-u', self.trunk)
        docs = self.edit(self.trunk, self.guide)
        merge = self.commit(self.git('rev-parse', docs + '^{tree}'), self.trunk, head)
        self.fallback((self.trunk, merge, head), 'invalid-chain')

    def test_three_and_four_editorial_layers(self):
        paths = [self.guide, 'README.es.md', 'implementation/TODO.md', 'docs/EN/legitimate-delivery.md']
        for depth in (3, 4):
            with self.subTest(depth=depth):
                self.git('read-tree', '--reset', '-u', self.trunk)
                self.assert_scope(self.stack(*paths[:depth]), paths[:depth], [], 'docs')

    def test_inherited_inputs(self):
        for path, jobs in [
            ('.github/dependabot.yml', []),
            ('templates/java-http/service/pom.xml', ['producer', 'admission']),
            ('implementation/tooling/package-lock.json', self.all_jobs),
            ('implementation/tests/integration/experimental-envelope-alt-crypto.py', self.all_jobs),
            ('implementation/tests/integration/experimental-envelope-profile.py', ['producer', 'admission']),
            ('implementation/tests/integration/experimental-envelope-observations.py', ['producer', 'admission']),
            ('src/other.mjs', ['producer', 'admission']),
            (self.controller, ['controller', 'admission']),
            ('src/contracts.mjs', ['selection', 'producer', 'admission']),
            ('implementation/policies/kyverno/render.py', ['producer', 'admission']),
            ('.github/workflows/ci.yml', self.all_jobs),
            ('.github/workflows/experimental-envelope.yml', self.all_jobs),
            ('implementation/scripts/ci-scope.py', self.all_jobs),
            ('implementation/versions.env', self.all_jobs),
            ('implementation/tools.lock.json', self.all_jobs),
            ('future\n--input', self.all_jobs),
        ]:
            with self.subTest(path=path):
                self.git('read-tree', '--reset', '-u', self.trunk)
                self.assert_scope(self.stack(path, self.guide, self.decision),
                                  [path, self.guide, self.decision], jobs)

    def test_delete_rename_and_intermediate_revert(self):
        for rename in (False, True):
            with self.subTest(rename=rename):
                self.git('read-tree', '--reset', '-u', self.trunk)
                lower = self.edit(self.trunk, self.controller)
                if rename:
                    Path(self.controller).rename('README.es.md')
                else:
                    Path(self.controller).unlink()
                self.git('add', '-A')
                base = self.commit(self.git('write-tree'), lower)
                head = self.edit(base, self.guide)
                first = self.merge(self.merge(self.trunk, lower), base)
                paths = [self.controller, self.guide] + (['README.es.md'] if rename else [])
                self.assert_scope((base, self.merge(first, head), head), paths, ['controller', 'admission'])

    def test_direct_merge_also_preserves_changes_reverted_within_the_lower_branch(self):
        lower = self.edit(self.trunk, '.github/workflows/ci.yml')
        self.git('read-tree', '--reset', '-u', self.trunk)
        base = self.commit(self.git('write-tree'), lower)
        head = self.edit(base, self.guide)
        tested = self.merge(base, head)
        self.assertEqual(scope.changed(self.trunk, tested), [self.guide])
        self.assert_scope((base, tested, head), [self.guide, '.github/workflows/ci.yml'],
                          self.all_jobs, reason='ordinary')

    def test_direct_documentation_layers_are_bounded(self):
        base = self.trunk
        for _ in range(scope.MAX_STACK_DEPTH - 1):
            base = self.edit(base, self.guide)
        head = self.edit(base, 'README.es.md')
        self.assert_scope((base, self.merge(base, head), head), [self.guide, 'README.es.md'],
                          [], 'docs', 'ordinary')
        upper = self.edit(head, self.guide)
        self.fallback((head, self.merge(head, upper), upper), 'depth-limit')

    def test_direct_deletion_and_rename_out_of_trunk(self):
        self.trunk = self.edit(self.trunk, self.controller)
        self.git('update-ref', self.main, self.trunk)
        for rename in (False, True):
            self.git('read-tree', '--reset', '-u', self.trunk)
            if rename:
                Path(self.controller).rename('README.es.md')
            else:
                Path(self.controller).unlink()
            paths = [self.controller, self.guide] + (['README.es.md'] if rename else [])
            self.assert_scope(self.stack(self.guide, self.guide), paths, ['controller', 'admission'])

    def test_unknown_experimental_change_reverted_before_documentation(self):
        path = 'implementation/tests/integration/experimental-envelope-alt-delivery.sh'
        lower = self.edit(self.trunk, path)
        self.git('read-tree', '--reset', '-u', self.trunk)
        base = self.commit(self.git('write-tree'), lower)
        head = self.edit(base, self.guide)
        first = self.merge(self.merge(self.trunk, lower), base)
        tested = self.merge(first, head)
        self.assertEqual(scope.changed(self.trunk, tested), [self.guide])
        self.assert_scope((base, tested, head), [path, self.guide], self.all_jobs)

    def test_unknown_experimental_deletion_and_rename_to_known_input(self):
        path = 'implementation/tests/integration/experimental-envelope-alt-crypto.py'
        self.trunk = self.edit(self.trunk, path)
        self.git('update-ref', self.main, self.trunk)
        for target in (None, 'implementation/tests/integration/experimental-envelope-crypto.py'):
            with self.subTest(target=target):
                self.git('read-tree', '--reset', '-u', self.trunk)
                if target:
                    Path(path).rename(target)
                else:
                    Path(path).unlink()
                paths = [path, self.guide] + ([target] if target else [])
                self.assert_scope(self.stack(self.guide, self.guide), paths, self.all_jobs)

    def test_unrelated_equal_tree_wrong_tree_and_wrong_lower_head(self):
        base, _, head = self.stack('README.es.md', self.guide)
        tree = self.git('rev-parse', base+'^{tree}')
        alien = self.commit(tree)
        # Even an identical tree cannot substitute an unrelated root or sibling.
        other = self.edit(self.trunk, 'other')
        for first in (alien, self.merge(alien, base), self.merge(other, base),
                      self.merge(self.trunk, alien), self.commit(tree, base, self.trunk),
                      self.commit(self.git('rev-parse', head+'^{tree}'), self.trunk, base)):
            self.fallback((base, self.merge(first, head), head), 'invalid-chain')

    def test_wrong_parents_and_unexpected_shape(self):
        base, tested, head = self.stack(self.guide, self.decision)
        first = self.git('rev-parse', tested+'^1')
        tree = self.git('write-tree')
        for wrong in (self.merge(head, first), self.merge(first, base), self.commit(tree, first),
                      self.commit(tree, first, head, self.trunk)):
            self.fallback((base, wrong, head), 'invalid-parents')
        wrong_tree = self.commit(self.git('rev-parse', base+'^{tree}'), first, head)
        self.fallback((base, wrong_tree, head), 'invalid-chain')
        # A lower head outside the upper head's lineage is not a stack.
        other = self.commit(tree, self.trunk)
        self.fallback((base, self.merge(first, other), other), 'invalid-chain')

    def test_invalid_missing_and_non_commit_objects(self):
        event = self.stack(self.guide, self.decision)
        self.git('tag', '-a', 'fixture', '-m', 'fixture', event[0])
        for bad, reason in [('a'*39, 'invalid-sha'), ('--help', 'invalid-sha'), ('0'*40, 'invalid-sha'),
                            ('', 'invalid-sha'), ('f'*40, 'git-error'),
                            (self.git('rev-parse', 'fixture'), 'not-commit'),
                            (self.git('write-tree'), 'not-commit')]:
            for i in range(3):
                with self.subTest(bad=bad, position=i):
                    self.fallback((*event[:i], bad, *event[i+1:]), reason)

    def test_missing_trunk_and_shallow_repository(self):
        event = self.stack('README.es.md', self.guide)
        Path('.git/shallow').write_text(self.trunk+'\n')
        self.fallback(event, 'shallow')
        Path('.git/shallow').unlink()
        self.git('update-ref', '-d', self.main)
        self.fallback(event, 'git-error')

        # A tag cannot replace the exact remote tracking ref.
        self.git('update-ref', 'refs/tags/'+self.main, self.trunk)
        self.fallback(event, 'git-error')

    def test_multiple_common_bases(self):
        left = self.edit(self.trunk, 'README.es.md')
        right = self.edit(self.trunk, self.guide)
        a = self.merge(left, right)
        b = self.merge(right, left)
        self.fallback((a, self.merge(a, b), b), 'ambiguous-ancestry')
        self.git('update-ref', self.main, a)
        tip = self.edit(b, self.decision)
        self.fallback((b, self.merge(b, tip), tip), 'ambiguous-ancestry')

    def test_trunk_advanced_after_event(self):
        event = self.stack(self.controller, self.guide)
        self.git('read-tree', '--reset', '-u', self.trunk)
        self.git('update-ref', self.main, self.edit(self.trunk, 'unrelated-main-file'))
        self.assert_scope(event, [self.controller, self.guide], ['controller', 'admission'])

    def test_trunk_change_in_lower_merge_requires_full_validation(self):
        base, _, head = self.stack('README.es.md', self.guide)
        self.git('read-tree', '--reset', '-u', self.trunk)
        newer = self.edit(self.trunk, self.controller)
        self.git('update-ref', self.main, newer)
        self.git('read-tree', '--reset', '-u', base)
        self.git('checkout', newer, '--', self.controller)
        first = self.commit(self.git('write-tree'), newer, base)
        self.git('checkout', head, '--', self.guide)
        tested = self.commit(self.git('write-tree'), first, head)
        self.fallback((base, tested, head), 'invalid-chain')

    def test_depth_limit(self):
        self.assert_scope(self.stack(*([self.guide] * scope.MAX_STACK_DEPTH)), [self.guide], [], 'docs')
        self.git('read-tree', '--reset', '-u', self.trunk)
        self.fallback(self.stack(*([self.guide] * (scope.MAX_STACK_DEPTH+1))), 'depth-limit')

    def test_operational_git_error(self):
        from unittest.mock import patch
        event = self.stack(self.guide, self.decision)
        with patch.object(scope.subprocess, 'run', side_effect=OSError('unavailable')):
            self.fallback(event, 'git-error')
        with patch.object(scope, 'changed', return_value=None):
            self.fallback(event, 'git-error')

    def test_manual_profiles_and_safe_summary(self):
        import json
        import sys
        summary = Path('summary')
        for choice in ['auto', 'all', *self.all_jobs]:
            output = subprocess.check_output(
                [sys.executable, str(script), 'bad\n## injected', self.trunk, '--pr-head', '', '--envelope', choice],
                env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)), text=True)
            self.assertEqual(json.loads(output.removeprefix('lanes=')),
                             [choice] if choice in self.all_jobs else self.all_jobs)
        self.assertNotIn('injected', summary.read_text())
        self.assertIn('invalid-sha', summary.read_text())


if __name__ == '__main__':
    unittest.main()
