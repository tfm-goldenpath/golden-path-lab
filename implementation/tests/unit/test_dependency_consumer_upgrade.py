"""Synthetic repositories. No network, external history or service execution."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts/dependencies'
PIN = 'golden-path.json'
DOCKER = 'service/Dockerfile'
IGNORE = 'service/.dockerignore'
POM = 'service/pom.xml'
CI = '.github/workflows/ci.yml'
ENGINE = 'https://github.com/tfm-goldenpath/golden-path-lab'
SERVICE = 'https://example.invalid/private/team'


class Planner(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix='gp-upgrade-')
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.engine, self.consumer = self.root/'engine', self.root/'other repo'
        self.env = dict(PATH=os.defpath, HOME=work.name, GIT_CONFIG_NOSYSTEM='1',
                        GIT_AUTHOR_NAME='Fixture', GIT_AUTHOR_EMAIL='fixture@example.invalid',
                        GIT_COMMITTER_NAME='Fixture', GIT_COMMITTER_EMAIL='fixture@example.invalid')
        for repo in [self.engine, self.consumer]:
            repo.mkdir()
            self.git(repo, 'init', '-q')
        self.git(self.engine, 'remote', 'add', 'origin', ENGINE)
        self.script = self.engine/'implementation/scripts/dependencies/maintenance.py'
        shutil.copytree(SCRIPTS, self.script.parent, ignore=shutil.ignore_patterns('__pycache__'))
        self.starter = self.engine/'templates/java-http'
        for profile in ['node', 'java']:
            template = self.engine/'templates'/(profile+'-http')
            for path in [DOCKER, IGNORE, CI] + ([POM] if profile == 'java' else []):
                (template/path).parent.mkdir(parents=True, exist_ok=True)
                (template/path).write_text('before\n')
        self.base = self.commit(self.engine)
        self.config = dict(schema='java-http-consumer/v1', repository=SERVICE, service='service',
                           engine=dict(repository=ENGINE, commit=self.base))
        self.write_config()
        shutil.copytree(self.starter, self.consumer, dirs_exist_ok=True)
        self.start = self.commit(self.consumer)
        for path in [DOCKER, POM, CI]:
            (self.starter/path).write_text('after\n')
        self.target = self.commit(self.engine)

    def write_config(self):
        (self.consumer/PIN).write_text(json.dumps(self.config, indent=2)+'\n')

    def git(self, repo, *args, data=None):
        # Disposable fixture commits must not detach workers that outlive the test.
        return subprocess.run(['git', '-c', 'maintenance.auto=false', *args], cwd=repo, env=self.env,
                              input=data, capture_output=True, timeout=10, check=True).stdout.decode().strip()

    def commit(self, repo):
        self.git(repo, 'add', '-A')
        self.git(repo, 'commit', '-qm', 'synthetic input')
        return self.git(repo, 'rev-parse', 'HEAD')

    def invoke(self, *args, code=1, cwd=None):
        p = subprocess.run([sys.executable, '-B', '-E', '-S', self.script, 'plan-consumer',
                            '--consumer', self.consumer, *args], cwd=cwd or self.root, env=self.env,
                           capture_output=True, timeout=15)
        self.assertEqual(p.returncode, code, p.stderr[:200])
        for private in [SERVICE, self.root.name, 'PRIVATE', 'Traceback', '\x1b', '::error']:
            self.assertNotIn(private.encode(), p.stdout+p.stderr)
        return p

    def plan(self, *, code=1):
        return json.loads(self.invoke('--json', code=code).stdout)

    def test_fixture_git_disables_background_maintenance(self):
        for repo in (self.engine, self.consumer):
            self.assertEqual(self.git(repo, 'config', '--type=bool', '--default=true',
                                      '--get', 'maintenance.auto'), 'false')
            self.assertEqual(self.git(repo, 'config', '--local', '--type=bool', '--default=true',
                                      '--get', 'maintenance.auto'), 'true')

    def test_java_three_commits_and_workflow_review(self):
        plan = self.plan()
        self.assertEqual(plan, self.plan())
        self.assertEqual(plan['schema'], 'consumer-upgrade/v1')
        self.assertEqual((plan['base'], plan['consumer'], plan['target']), (self.base,self.start,self.target))
        self.assertEqual(plan['origin'], 'unverified')
        self.assertEqual(plan['files'], {PIN:'update', DOCKER:'update', IGNORE:'unchanged', POM:'update'})
        self.assertEqual(plan['workflow']['comparison'], 'update')
        self.assertEqual(plan['status'], 'plan')
        self.assertEqual(self.git(self.consumer, 'status', '--porcelain'), '')

    def test_partial_migration_conflict_and_local_mode(self):
        (self.consumer/POM).write_text('after\n')
        (self.consumer/DOCKER).write_text('PRIVATE\n')
        (self.consumer/IGNORE).chmod(0o755)
        (self.consumer/CI).write_text('PRIVATE\n')
        self.commit(self.consumer)
        report = self.plan()
        self.assertEqual(report['files'], {PIN:'update', POM:'aligned', DOCKER:'conflict', IGNORE:'local'})
        self.assertEqual(report['status'], 'review')
        self.assertEqual(report['workflow']['comparison'], 'conflict')

    def test_node_pin_only_and_current_preserve_consumer_files(self):
        self.config['schema'] = 'node-http-consumer/v1'
        self.write_config()
        for name in ['package.json', 'package-lock.json','quality-gate.json']:
            (self.consumer/'service'/name).write_text('PRIVATE')
        self.git(self.consumer, 'remote', 'add', 'origin', SERVICE)
        self.commit(self.consumer)
        plan = self.plan()
        self.assertEqual(plan['files'], {PIN:'update', DOCKER:'unchanged', IGNORE:'unchanged'})
        self.assertEqual(plan['origin'], 'matches-local-url')
        self.config['engine']['commit'] = self.target
        self.write_config()
        self.commit(self.consumer)
        self.assertEqual(self.plan(code=0)['status'], 'current')

    def test_new_pin_alone_does_not_prove_a_previous_template(self):
        self.config['engine']['commit'] = self.target
        self.write_config()
        self.commit(self.consumer)
        self.assertEqual(self.plan()['files'][POM], 'local')

    def test_missing_base_or_managed_path(self):
        (self.consumer/POM).unlink()
        self.commit(self.consumer)
        self.assertEqual(self.plan(code=2)['files'][POM], 'missing')
        self.config['engine']['commit'] = 'b'*40
        self.write_config()
        self.commit(self.consumer)
        self.assertEqual(self.plan(code=2)['reason'], 'base-history')

    def test_patch_replaces_only_the_pin_and_pending_fixed_files(self):
        self.config['engine'] = dict(commit=self.base, repository=ENGINE)
        original = json.dumps(self.config, indent='\t', sort_keys=True).encode()
        (self.consumer/PIN).write_bytes(original)
        (self.consumer/POM).write_text('after\n')
        (self.consumer/CI).write_text('::error::PRIVATE\n')
        self.commit(self.consumer)
        plan = self.plan()
        self.assertTrue(plan['patchAvailable'])
        self.assertEqual(list(plan['changes']), [PIN, DOCKER])
        summary = self.invoke().stdout.decode()
        self.assertIn('Workflow', summary)
        self.assertIn('review-only', summary)
        self.assertIn(self.target, summary)
        diff = self.invoke('--target', self.target, '--diff').stdout
        self.assertNotIn(CI.encode(), diff)
        self.assertNotIn(POM.encode(), diff)
        self.assertEqual(self.git(self.consumer, 'status', '--porcelain'), '')
        copy = self.root/'review copy'
        shutil.copytree(self.consumer, copy)
        self.git(copy, 'apply', '--check', '-', data=diff)
        self.git(copy, 'apply', '-', data=diff)
        self.assertEqual((copy/PIN).read_bytes(), original.replace(self.base.encode(), self.target.encode()))
        self.assertEqual((copy/DOCKER).read_bytes(), (self.starter/DOCKER).read_bytes())

    def test_unsafe_or_conflicting_change_suppresses_the_entire_patch(self):
        for body in ['::error::PRIVATE\n','\x1b[31mPRIVATE\n','##[warning]PRIVATE\n',
                     'password=PRIVATE\n','x'*5000, 'x\n'*1025]:
            with self.subTest(length=len(body)):
                (self.starter/POM).write_text(body)
                self.commit(self.engine)
                self.assertEqual(self.invoke('--diff').stdout, b'')
                self.assertEqual(self.plan()['status'], 'review')
        (self.starter/POM).write_text('after\n')
        self.commit(self.engine)
        (self.consumer/DOCKER).write_text('PRIVATE')
        self.commit(self.consumer)
        self.assertEqual(self.invoke('--diff').stdout, b'')
        self.assertFalse(self.plan()['patchAvailable'])

    def test_private_context_in_compact_json_requires_manual_review(self):
        (self.consumer/PIN).write_text(json.dumps(self.config))
        self.commit(self.consumer)
        self.assertEqual(self.invoke('--diff').stdout, b'')
        self.assertEqual(self.plan()['blocked'], {PIN:'manual-diff'})

    def test_staged_changes_same_worktree_dirty_bytes_and_mode(self):
        path = self.consumer/DOCKER
        path.write_text('PRIVATE')
        self.git(self.consumer, 'add', DOCKER)
        path.write_text('before\n')
        self.assertEqual(self.plan(code=2)['reason'], 'dirty-index')
        self.git(self.consumer, 'add', DOCKER)
        path.write_text('PRIVATE')
        self.assertEqual(self.invoke('--diff', code=2).stdout, b'')
        path.write_text('before\n')
        path.chmod(0o755)
        self.assertEqual(self.plan(code=2)['reason'], 'dirty-worktree')

    def test_options_are_exact_and_diagnostics_are_closed(self):
        for args in [('--target', self.target[:10]), ('--target', self.base),
                     ('--target', self.base, '--target', self.target), ('--apply',),
                     ('--consumer', str(self.consumer)), ('--target', '::error::PRIVATE'),
                     ('--diff', '--json'), ('--diff', '--diff'), ('--tar', self.target)]:
            with self.subTest(args=args):
                self.invoke(*args, code=2)

    def test_java_apt_options_and_executable_target_are_representable(self):
        file = self.starter/DOCKER
        file.write_text('RUN apt-get -o Acquire::https::Timeout=15 -o Dir::Etc::parts=off\n')
        file.chmod(0o755)
        self.commit(self.engine)
        diff = self.invoke('--diff').stdout
        self.assertIn(b'Acquire::https::Timeout=15', diff)
        self.assertIn(b'new mode 100755', diff)
        copy = self.root/'mode copy'
        shutil.copytree(self.consumer, copy)
        self.git(copy, 'apply', '--check', '-', data=diff)
        self.git(copy, 'apply', '-', data=diff)
        self.assertEqual((copy/DOCKER).read_bytes(), file.read_bytes())
        self.assertTrue((copy/DOCKER).stat().st_mode & 0o111)

    def test_missing_input_takes_priority_over_conflict(self):
        (self.consumer/POM).unlink()
        (self.consumer/DOCKER).write_text('customized')
        self.commit(self.consumer)
        report = self.plan(code=2)
        self.assertEqual(report['status'], 'incomplete')
        self.assertEqual(report['files'][DOCKER], 'conflict')
        self.assertFalse(report['patchAvailable'])

    def test_external_metadata_links_are_rejected(self):
        ref = self.git(self.consumer, 'symbolic-ref', 'HEAD')
        blob = self.git(self.consumer, 'rev-parse', 'HEAD:'+POM)
        for path in [ref, 'objects/'+blob[:2]+'/'+blob[2:]]:
            entry = self.consumer/'.git'/path
            external = self.root/'outside'
            entry.rename(external)
            entry.symlink_to(external)
            try:
                self.assertEqual(self.plan(code=2)['reason'], 'repository-metadata')
            finally:
                entry.unlink()
                external.rename(entry)

    def test_real_git_commit_and_rollback_on_disposable_copies_for_both_profiles(self):
        for profile in ('java','node'):
            with self.subTest(profile=profile):
                self.config['schema'] = profile+'-http-consumer/v1'
                self.write_config()
                if profile == 'node':
                    (self.consumer/POM).unlink()
                    for name in ('package.json','package-lock.json'):
                        (self.consumer/'service'/name).write_text('{"name":"consumer"}\n')
                    (self.engine/'templates/node-http'/DOCKER).write_text('node target\n')
                    self.target = self.commit(self.engine)
                for name in (CI,'service/quality-gate.json','service/src/local','service/test/local'):
                    file = self.consumer/name
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text('PRIVATE\n')
                self.commit(self.consumer)
                initial = self.git(self.consumer, 'rev-parse', 'HEAD^{tree}')
                original = self.consumer
                self.consumer = self.root/(profile+' scratch')
                shutil.copytree(original, self.consumer)
                patch = self.invoke('--diff').stdout
                self.git(self.consumer, 'apply', '--check', '-', data=patch)
                self.git(self.consumer, 'apply', '-', data=patch)
                names = {PIN, DOCKER} | ({POM} if profile == 'java' else set())
                self.assertEqual(set(self.git(self.consumer, 'diff', '--name-only').splitlines()), names)
                for name in names-{PIN}:
                    template = self.engine/'templates'/(profile+'-http')/name
                    self.assertEqual((self.consumer/name).read_bytes(), template.read_bytes())
                self.commit(self.consumer)
                self.assertEqual(self.plan(code=0)['status'], 'current')
                self.assertEqual(self.invoke('--diff', code=0).stdout, b'')
                self.git(self.consumer, 'revert', '--no-edit', 'HEAD')
                self.assertEqual(self.git(self.consumer, 'rev-parse', 'HEAD^{tree}'), initial)
                self.consumer = original
                self.assertEqual(self.git(original, 'status', '--porcelain'), '')

    def test_canonical_origins_required_and_duplicate_urls_refused(self):
        self.git(self.engine, 'remote', 'set-url', 'origin', ENGINE+'.git')
        report = self.plan(code=2)
        self.assertIn('without a .git suffix', report['next'])
        self.assertEqual(self.git(self.engine, 'remote', 'get-url', 'origin'), ENGINE+'.git')
        self.git(self.engine, 'remote', 'set-url', 'origin', ENGINE)
        self.git(self.consumer, 'remote', 'add', 'origin', 'https://example.invalid/PRIVATE')
        self.assertEqual(self.plan(code=2)['reason'], 'consumer-origin')
        self.git(self.consumer, 'config', '--add', 'remote.origin.url', SERVICE)
        self.assertEqual(self.plan(code=2)['reason'], 'ambiguous-origin')

    def test_unrelated_newer_shallow_and_non_commit_pins(self):
        self.git(self.engine, 'tag', '-a', 'review', '-m', 'test tag', self.base)
        tag = self.git(self.engine, 'rev-parse', 'review')
        blob = self.git(self.engine, 'rev-parse', 'HEAD:templates/java-http/'+POM)
        unrelated = self.git(self.engine, 'commit-tree', 'HEAD^{tree}', '-m', 'other root')
        newer = self.git(self.engine, 'commit-tree', 'HEAD^{tree}', '-p', self.target, '-m', 'future')
        for pin in (tag, blob, unrelated, newer):
            self.config['engine']['commit'] = pin
            self.write_config()
            self.commit(self.consumer)
            self.assertEqual(self.plan(code=2)['status'], 'incomplete')
        self.config['engine']['commit'] = self.base
        self.write_config()
        self.commit(self.consumer)
        (self.engine/'.git/shallow').write_text(self.target+'\n')
        self.assertEqual(self.plan(code=2)['reason'], 'base-history')

    def test_duplicate_keys_and_invalid_values(self):
        raw = json.dumps(self.config)
        for bad in [raw.replace('"commit":', '"\\u0063ommit":null,"commit":'), raw+'{}',
                    raw.replace('"service": "service"', '"service": "../service"'),
                    raw.replace(self.config['schema'],'node-http-consumer/v2'),
                    raw.replace('"'+self.base+'"','[]'), raw.replace(ENGINE, ENGINE+'.git'),
                    raw.replace(SERVICE, 'https://PRIVATE@host/secret'), '['*1500, 'x'*65537]:
            (self.consumer/PIN).write_text(bad)
            self.commit(self.consumer)
            self.assertFalse(self.plan(code=2)['patchAvailable'])

    def test_symlinks_nonregular_and_unreadable_inputs(self):
        entry = self.consumer/POM
        entry.unlink()
        os.mkfifo(entry)
        self.assertEqual(self.plan(code=2)['reason'], 'unsafe-file')
        entry.unlink()
        entry.symlink_to(self.starter/POM)
        self.assertEqual(self.plan(code=2)['reason'], 'unsafe-file')
        self.commit(self.consumer)
        self.assertEqual(self.plan(code=2)['reason'], 'unsafe-file')
        entry.unlink()
        entry.write_text('before\n')
        self.commit(self.consumer)
        if os.geteuid() != 0:
            entry.chmod(0)
            self.assertEqual(self.plan(code=2)['reason'], 'unsafe-file')
            entry.chmod(0o644)
        folder = self.consumer/'service'
        folder.rename(self.root/'outside')
        folder.symlink_to(self.root/'outside')
        self.assertEqual(self.plan(code=2)['reason'], 'unsafe-file')

    def test_wrong_roots_and_submodule_entries(self):
        original = self.consumer
        nested = self.engine/'nested'
        shutil.copytree(original, nested)
        alias = self.root/'alias'
        alias.symlink_to(original)
        for self.consumer in (self.engine, nested, alias, original/'service', self.root):
            self.assertEqual(self.invoke('--diff', code=2).stdout, b'')
        self.consumer = original
        self.git(original, 'update-index', '--add', '--cacheinfo', '160000,'+self.start+','+POM)
        self.git(original, 'commit', '-qm', 'nonregular')
        self.assertEqual(self.plan(code=2)['reason'], 'unsafe-file')

    def test_no_checkout_filters_hooks_consumer_imports_or_writes(self):
        # Even a caller standing in a consumer with injected Git variables
        # and a custom attribute driver gets the actual committed objects.
        c = self.consumer
        marker = self.root/'unexpected'
        probe = self.root/'probe'
        probe.write_text('#!/bin/sh\n: > "$MARKER"\nexit 1\n')
        probe.chmod(0o755)
        (c/'.gitattributes').write_text('* filter=fixture diff=fixture\n')
        (c/'sitecustomize.py').write_text('raise RuntimeError("PRIVATE")\n')
        for key in ('filter.fixture.clean', 'filter.fixture.smudge', 'diff.fixture.textconv',
                    'core.fsmonitor', 'diff.external'):
            self.git(c, 'config', key, str(probe))
        shutil.copyfile(probe, c/'.git/hooks/post-index-change')
        (c/'.git/hooks/post-index-change').chmod(0o755)
        self.env.update(GIT_DIR=str(self.engine/'.git'), GIT_INDEX_FILE=str(self.root/'absent'),
                        MARKER=str(marker), PYTHONPATH=str(c), GIT_WORK_TREE=str(self.engine))
        def snapshot():
            return {p:(p.stat().st_mtime_ns,p.read_bytes()) for p in self.root.rglob('*') if p.is_file()}
        before = snapshot()
        self.assertEqual(self.plan()['status'], 'plan')
        self.env['PATH'] = str(self.root/'no-service-tools')
        self.assertTrue(self.invoke('--diff', cwd=c).stdout)
        self.assertEqual(before, snapshot())
        self.assertFalse(marker.exists())

    def test_replacements_cannot_mask_an_actual_conflict(self):
        (self.consumer/POM).write_text('PRIVATE\n')
        custom = self.commit(self.consumer)
        self.git(self.consumer, 'replace', custom, self.start)
        self.assertEqual(self.plan()['files'][POM], 'conflict')
        self.assertEqual(self.invoke('--diff').stdout,b'')
        self.git(self.engine, 'config', 'remote.origin.promisor', 'true')
        self.assertEqual(self.plan(code=2)['reason'], 'repository-config')

    def test_interruption_timeout_and_moved_head_stop_before_any_diff(self):
        import contextlib
        import io
        from unittest.mock import patch
        sys.path.insert(0, str(SCRIPTS))
        try:
            import consumer_upgrade as planner
        finally:
            sys.path.pop(0)
        args = ['--consumer', str(self.consumer), '--diff']
        with patch.object(planner.Repository, 'files', side_effect=KeyboardInterrupt), \
                contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO())) as output, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(planner.command(self.engine, args), 2)
            self.assertEqual(output.buffer.getvalue(), b'')
            self.assertIn('interrupted', err.getvalue())
        repo = planner.Repository(self.consumer)
        repo.deadline = 0
        with self.assertRaises(planner.Invalid) as stopped:
            repo.git('rev-parse', 'HEAD')
        self.assertEqual(stopped.exception.reason, 'time-limit')
        repo = planner.Repository(self.consumer)
        files = repo.files(repo.head, [PIN])
        (self.consumer/'README').write_text('new commit\n')
        self.commit(self.consumer)
        with self.assertRaises(planner.Invalid) as moved:
            repo.verify(files, [PIN])
        self.assertEqual(moved.exception.reason, 'changed-input')

    def test_size_errors_identify_the_file_and_bound_the_combined_patch(self):
        (self.starter/DOCKER).write_bytes(b'x'*65537)
        self.commit(self.engine)
        self.assertEqual(self.plan(code=2)['files'].get(DOCKER), 'size-limit')
        for name in (DOCKER, POM):
            (self.starter/name).write_text(('x'*100+'\n')*400)
        self.commit(self.engine)
        self.assertEqual(self.invoke('--diff').stdout, b'')
        self.assertEqual(self.plan()['blocked'], {POM:'manual-diff'})

    def test_bookworm_option_selection_is_offline_and_never_retries(self):
        from unittest.mock import patch
        sys.path.insert(0, str(SCRIPTS))
        try:
            import consumer_upgrade as planner
        finally:
            sys.path.pop(0)
        # A command double handles *every* invocation. Even the simulated
        # modern flag never reaches an older installed Git.
        launch = subprocess.Popen
        for minor in (39, 45):
            calls = []

            def fake_git(cmd, **kwargs):
                calls.append(cmd)
                self.assertEqual(kwargs['env']['GIT_ALLOW_PROTOCOL'], '')
                if minor == 39 and '--no-lazy-fetch' in cmd:
                    return launch(['/usr/bin/false'], **kwargs)  # unknown option
                if '--version' in cmd:
                    answer = f'git version 2.{minor}.5\n'
                elif 'config' in cmd:
                    answer = ''
                elif 'rev-parse' in cmd:
                    answer = self.start+'\n'
                elif 'cat-file' in cmd:
                    return launch(['/usr/bin/false'], **kwargs)  # ordinary read error
                else:
                    self.fail('unexpected Git command')
                return launch(['/usr/bin/printf', '%s', answer], **kwargs)

            with patch.object(subprocess, 'Popen', side_effect=fake_git):
                with self.assertRaises(planner.Invalid) as failed:
                    planner.Repository(self.consumer)
            self.assertEqual(failed.exception.reason, 'git-input')
            self.assertEqual(len(calls), 4)  # no retry with weaker options
            for cmd, expected in zip(calls, ['--version','config','rev-parse','cat-file']):
                self.assertIn(expected, cmd)
                self.assertEqual('--no-lazy-fetch' in cmd, minor >= 45 and expected in ('rev-parse','cat-file'))

    def test_installed_git_capture_stays_offline(self):
        from unittest.mock import patch
        sys.path.insert(0, str(SCRIPTS))
        try:
            import consumer_upgrade as planner
        finally:
            sys.path.pop(0)
        report = {}
        with patch.object(subprocess, 'Popen', wraps=subprocess.Popen) as executed:
            planner.capture(self.engine, self.consumer, self.target, report)
        self.assertEqual(report['status'], 'plan')
        self.assertTrue(executed.called)
        for call in executed.call_args_list:
            self.assertEqual(call.args[0][0], 'git')
            self.assertEqual(call.kwargs['env']['GIT_ALLOW_PROTOCOL'], '')
            self.assertEqual(call.kwargs['env']['GIT_NO_LAZY_FETCH'], '1')

    def test_refuse_split_index_before_git_can_freshen_it(self):
        self.git(self.consumer, 'update-index', '--split-index')
        parts = list((self.consumer/'.git').glob('sharedindex.*'))
        self.assertTrue(parts)
        for p in parts:
            os.utime(p, (1000000000,1000000000))
        before = [p.stat().st_mtime_ns for p in parts]
        self.assertEqual(self.plan(code=2)['reason'], 'split-index')
        self.assertEqual([p.stat().st_mtime_ns for p in parts], before)

    def test_reject_partial_clone_metadata_without_opening_objects(self):
        marker = self.engine/'.git/objects/pack/fixture.promisor'
        marker.parent.mkdir(exist_ok=True)
        marker.touch()
        self.assertEqual(self.plan(code=2)['reason'], 'partial-clone')
        marker.unlink()
        self.git(self.engine, 'config', 'remote.origin.partialclonefilter', 'blob:none')
        self.assertEqual(self.plan(code=2)['reason'], 'repository-config')
