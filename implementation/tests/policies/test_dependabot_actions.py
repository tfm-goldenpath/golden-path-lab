"""Offline release pins and synthetic PRs. No workflow or action is executed."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
VERSIONS = Path('implementation/versions.env')
POLICY = Path('implementation/policies/conftest/workflow.rego')
PAGES = Path('.github/workflows/demo-pages.yml')
# Independently review upstream tag -> commit before admitting a new pair.
PINS = {
    'actions/checkout': ('3d3c42e5aac5ba805825da76410c181273ba90b1', 'v7.0.1'),
    'actions/setup-node': ('8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce', 'v7.2.0'),
    'actions/upload-artifact': ('cf430e030ddbb5b0abf93d22962f4752f3646cd9', 'v7.0.2'),
    'actions/attest': ('1e69f48acb82d1966a394da916b4c1698aa569d6', 'v4.2.2'),
    'actions/upload-pages-artifact': ('184611a949513b20f61dfa428290541c8711cfdf', 'v5.0.1'),
    'devcontainers/ci': ('513af61f4de4f75d37e4438f184ba4358f0fc1ca', 'v0.3.1900000450'),
    'actions/configure-pages': ('45bfe0192ca1faeb007ade9deae92b16b8254a0d', 'v6.0.0'),
    'actions/deploy-pages': ('368f82528645a54fb793d4d04e342629a3f51346', 'v5.0.1'),
}


def workflows(root):
    return sorted(p.relative_to(root) for prefix in ('', 'templates/*/')
                  for p in root.glob(prefix + '.github/workflows/*') if p.suffix in ('.yml', '.yaml'))


class ActionProposalTests(unittest.TestCase):
    @contextmanager
    def proposal(self, *changed):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = [*workflows(REPO), POLICY, VERSIONS]
            for path in files:
                (root/path).parent.mkdir(parents=True, exist_ok=True)
                with (root/path).open('xb') as copy:
                    copy.write((REPO/path).read_bytes())
            yield root
            self.assertEqual({p for p in files if (root/p).read_bytes() != (REPO/p).read_bytes()},
                             {Path(p) for p in changed})

    def test_current_releases_and_permissions(self):
        self.check_actions(REPO)

    def test_proposed_node_version_detects_stale_starters(self):
        with self.proposal(VERSIONS) as root:
            path = root/VERSIONS
            self.assertFalse(path.samefile(REPO/VERSIONS))
            path.write_text(re.sub(r'^NODE_VERSION=.*$', 'NODE_VERSION=99.0.0', path.read_text(), flags=re.M))
            with self.assertRaisesRegex(AssertionError, 'setup-node inputs in templates/'):
                self.check_actions(root)

    def test_setup_node_inputs_exclude_unreviewed_resolution_options(self):
        ci = Path('templates/node-http/.github/workflows/ci.yml')
        with self.proposal(ci) as root:
            path = root/ci
            path.write_text(path.read_text().replace('package-manager-cache: false',
                                                    'package-manager-cache: false\n          allow-alpha: true'))
            with self.assertRaisesRegex(AssertionError, 'setup-node inputs'):
                self.check_actions(root)

    def test_root_action_requires_explicit_review(self):
        for name in ('action.yml', 'action.yaml'):
            with self.subTest(name=name), self.proposal() as root:
                (root/name).write_text('name: Unreviewed\n')
                with self.assertRaisesRegex(AssertionError, 'root action'):
                    self.check_actions(root)

    def test_wrong_sha_mutable_ref_and_wrong_tag_comment(self):
        ci = Path('.github/workflows/ci.yml')
        sha, tag = PINS['actions/checkout']
        for old, new, cause in ((sha, '0'*40, 'unreviewed'), (sha, tag, 'immutable'),
                                (tag, 'v99.0.0', 'comment'),
                                ('contents: read', 'contents: write', 'permissions'),
                                ('fetch-depth: 0', 'token: ${{ secrets.TEST }}', 'secrets'),
                                ('persist-credentials: false', 'persist-credentials: true', 'credentials')):
            with self.subTest(value=new), self.proposal(ci) as root:
                (root/ci).write_text((root/ci).read_text().replace(old, new, 1))
                with self.assertRaisesRegex(AssertionError, cause):
                    self.check_actions(root)

    def test_repeated_action_requires_coordinated_review(self):
        action = 'actions/upload-artifact'
        files = [Path(f'.github/workflows/{name}.yml')
                 for name in ('lane-a-validation', 'paired-rg', 'golden-path')]
        sha, tag = PINS[action]
        with self.proposal(*files) as root:
            for path in files:
                text = (root/path).read_text().replace(f'{sha} # {tag}', '1'*40 + ' # v99.0.0')
                (root/path).write_text(text)
            with self.assertRaisesRegex(AssertionError, 'unreviewed'):
                self.check_actions(root)
            self.check_actions(root, {**PINS, action: ('1'*40, 'v99.0.0')})

    def test_root_only_update_leaves_templates_stale(self):
        action = 'actions/checkout'
        files = [p for p in workflows(REPO) if p.parts[0] == '.github'
                 and action + '@' in (REPO/p).read_text()]
        self.assertTrue(files)
        with self.proposal(*files) as root:
            sha, tag = PINS[action]
            for path in files:
                text = (root/path).read_text().replace(f'{sha} # {tag}', '2'*40 + ' # v99.0.0')
                (root/path).write_text(text.replace(sha, '2'*40))
            with self.assertRaisesRegex(AssertionError, 'unreviewed.*templates/'):
                self.check_actions(root, {**PINS, action: ('2'*40, 'v99.0.0')})

    def test_single_stale_starter_or_mismatched_release_is_rejected(self):
        node, version = PINS['actions/setup-node']
        pages, label = PINS['actions/upload-pages-artifact']
        for path, old, new, cause in (
            ('templates/node-http/.github/workflows/ci.yml', node, '1'*40, 'unreviewed'),
            ('templates/java-http/.github/workflows/ci.yml', node, '1'*40, 'unreviewed'),
            ('.github/workflows/ci.yml', version, 'v99.0.0', 'version comment'),
            (PAGES, pages, '2'*40, 'unreviewed'),
            (PAGES, label, 'v99.0.0', 'version comment'),
        ):
            with self.subTest(path=path, cause=cause), self.proposal(path) as root:
                target = root/path
                target.write_text(target.read_text().replace(old, new, 1))
                with self.assertRaisesRegex(AssertionError, cause):
                    self.check_actions(root)

    def test_pages_full_sha_update_without_policy_review(self):
        evaluate = runpy.run_path(REPO/'implementation/scripts/workflow-evaluation.py')['evaluate']
        with self.proposal(PAGES) as root:
            path = root/PAGES
            path.write_text(re.sub(r'actions/deploy-pages@[a-f0-9]{40}', 'actions/deploy-pages@' + '3'*40,
                                   path.read_text()))
            with self.assertRaisesRegex(AssertionError, 'unreviewed'):
                self.check_actions(root)
            decision = evaluate(path, root/POLICY)
            self.assertEqual(decision['classification'], 'DENY')
            self.assertEqual(decision['diagnostics'], ['EXCESSIVE_WRITE: deploy does not require pages=write'])

    def test_editing_pages_policy_does_not_authorize_an_unreviewed_release(self):
        with self.proposal(PAGES, POLICY) as root:
            for path in (root/PAGES, root/POLICY):
                path.write_text(re.sub(r'actions/deploy-pages@[a-f0-9]{40}',
                                       'actions/deploy-pages@' + '3'*40, path.read_text()))
            with self.assertRaisesRegex(AssertionError, 'unreviewed'):
                self.check_actions(root)

    def check_actions(self, root, pins=PINS):
        for name in ('action.yml', 'action.yaml'):
            self.assertFalse((root/name).exists() or (root/name).is_symlink(), 'Unreviewed root action')
        files = workflows(root)
        for language in ('java', 'node'):
            self.assertIn(Path(f'templates/{language}-http/.github/workflows/ci.yml'), files)
        parsed = json.loads(subprocess.check_output(
            ['conftest', 'parse', '--combine', '--parser', 'yaml', *files], cwd=root,
            text=True, timeout=30))
        self.assertCountEqual([Path(item['path']) for item in parsed], files)
        node_version, = re.findall(r'^NODE_VERSION=(\d+\.\d+\.\d+)$', (root/VERSIONS).read_text(), re.M)
        labelled = set()
        for item in parsed:
            path, doc = Path(item['path']), item['contents']
            events = doc.get('on', doc.get('true'))
            self.assertNotIn('pull_request_target', events, path)
            pr = 'pull_request' in events
            if pr:
                self.assertEqual(doc['permissions'], {'contents': 'read'}, f'permissions in {path}')
                self.assertNotRegex(json.dumps(doc), r'(?i)\bsecrets\b', path)
            uses = set()
            for job in doc['jobs'].values():
                if pr:
                    self.assertEqual(job.get('permissions', doc['permissions']), doc['permissions'], path)
                for step in (job, *job.get('steps', [])):
                    if 'uses' not in step:
                        continue
                    ref = step['uses']
                    name, _, sha = ref.partition('@')
                    self.assertRegex(sha, r'^[0-9a-f]{40}\Z', f'immutable SHA required in {path}')
                    self.assertIn(name, pins, path)
                    self.assertEqual(sha, pins[name][0], f'unreviewed {name} in {path}')
                    if name == 'actions/checkout':
                        self.assertIs(step.get('with', {}).get('persist-credentials'), False,
                                      f'persist-credentials must be false in {path}')
                    if name == 'actions/setup-node':
                        version = node_version if path.parts[0] == 'templates' else '${{ steps.versions.outputs.node }}'
                        self.assertEqual(step['with'], {'node-version': version, 'package-manager-cache': False},
                                         f'setup-node inputs in {path}')
                        self.assertIs(step['with'].get('package-manager-cache'), False, path)
                    uses.add(ref)
            if path.parts[0] == 'templates' and path.name == 'ci.yml':
                self.assertIn('actions/setup-node@' + pins['actions/setup-node'][0], uses, path)
            # YAML drops comments and expands aliases. Check the original plain
            # declarations too and require one version label per root action.
            lines = re.findall(r'^ *(?:- +)?uses: +(\S+) *(?:# *([^\n;]*)(?:;[^\n]*)?)?$',
                               (root/path).read_text(), re.M)
            self.assertEqual({ref for ref, _ in lines}, uses, path)
            for ref, label in lines:
                name = ref.partition('@')[0]
                if label:
                    self.assertEqual(label.strip(), pins[name][1], f'version comment in {path}')
                    if path.parts[0] == '.github':
                        labelled.add(name)
        self.assertEqual(labelled, set(pins))
