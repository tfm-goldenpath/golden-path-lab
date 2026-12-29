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
        return subprocess.run(['git', *args], cwd=repo, env=self.env, input=data, capture_output=True,
                              timeout=10, check=True).stdout.decode().strip()

    def commit(self, repo):
        self.git(repo, 'add', '-A')
        self.git(repo, 'commit', '-qm', 'synthetic input')
        return self.git(repo, 'rev-parse', 'HEAD')

    def invoke(self, *args, code=1):
        p = subprocess.run([sys.executable, '-B', '-E', '-S', self.script, 'plan-consumer',
                            '--consumer', self.consumer, *args], cwd=self.root, env=self.env,
                           capture_output=True, timeout=15)
        self.assertEqual(p.returncode, code, p.stderr[:200])
        for private in [SERVICE, self.root.name, 'PRIVATE', 'Traceback', '\x1b', '::error']:
            self.assertNotIn(private.encode(), p.stdout+p.stderr)
        return p

    def plan(self, *, code=1):
        return json.loads(self.invoke('--json', code=code).stdout)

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
