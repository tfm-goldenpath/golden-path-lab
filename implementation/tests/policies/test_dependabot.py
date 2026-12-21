"""Bounded version-update configuration contract; no bot/resolver execution."""
import copy
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
CONFIG = '.github/dependabot.yml'
SCHEMA_PACKAGES = {'ajv', 'ajv-formats', 'ajv-formats-draft2019'}


def updater_paths(paths):
    """Include alternative YAML and repository-local Renovate filenames."""
    return {p for p in paths if re.fullmatch(
        r'dependabot\.ya?ml|renovate\.json[5c]?|\.renovaterc(?:\.json[5c]?)?', Path(p).name)}


class DependabotTests(unittest.TestCase):
    def config(self, path=REPO/CONFIG):
        # Conftest keeps the last value of a duplicate YAML key. Require
        # simple block mappings and account for every key before and after parsing.
        raw_keys = []
        for line in path.read_text().splitlines():
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            field = re.fullmatch(r' *(?:- )?(?:([a-z-]+):)? *(?:"[^"]*"|[0-9]+)?', line)
            self.assertIsNotNone(field, 'Use plain keys and literal values in block YAML')
            if field[1]:
                raw_keys.append(field[1])
        parsed_keys = []
        def mapping(obj):
            parsed_keys.extend(obj)
            return obj
        config = json.loads(subprocess.check_output(
            ['conftest', 'parse', '--parser', 'yaml', str(path)],
            text=True, timeout=30), object_hook=mapping)
        self.assertCountEqual(raw_keys, parsed_keys, 'Unexpected or duplicate keys')
        return config

    def assert_bounded(self, config):
        # An explicit allowlist prevents hidden ignores, credentials, extra
        # ecosystems/locations and grouping settings from broadening this scope.
        self.assertEqual(set(config), {'version', 'updates'})
        self.assertEqual(config['version'], 2)
        schedules = {
            'npm': ('/implementation/tooling', 'monday', 3),
            'maven': ('/templates/java-http/service', 'tuesday', 2),
            'github-actions': ('/', 'wednesday', 2),
        }
        updates = config['updates']
        self.assertCountEqual([u['package-ecosystem'] for u in updates], schedules)
        for update in updates:
            ecosystem = update['package-ecosystem']
            directory, day, limit = schedules[ecosystem]
            expected = {
                'package-ecosystem': ecosystem,
                'directory': directory,
                'schedule': {'interval': 'weekly', 'day': day, 'time': '08:00', 'timezone': 'Europe/Madrid'},
                'open-pull-requests-limit': limit,
            }
            if ecosystem == 'npm':
                expected['versioning-strategy'] = 'increase'
                expected['groups'] = {'schema-validation': {
                    'applies-to': 'version-updates',
                    'patterns': sorted(SCHEMA_PACKAGES),
                    'update-types': ['minor', 'patch'],
                }}
            self.assertEqual(update, expected)

    def test_real_configuration(self):
        self.assert_bounded(self.config())

    def test_scope_and_privilege_expansions_are_rejected(self):
        mutations = [
            lambda c, u, g: u.update(directory='/'),
            lambda c, u, g: u.update(directory='/implementation/*'),
            lambda c, u, g: u.update(directories=['/implementation/tooling', '/']),
            lambda c, u, g: u.update({'package-ecosystem': 'github-actions'}),
            lambda c, u, g: c['updates'].append(copy.deepcopy(u)),
            lambda c, u, g: u.pop('open-pull-requests-limit'),
            lambda c, u, g: u.update({'open-pull-requests-limit': 10}),
            lambda c, u, g: u['schedule'].pop('timezone'),
            lambda c, u, g: u['schedule'].update(interval='daily'),
            lambda c, u, g: u.update({'versioning-strategy': 'widen'}),
            lambda c, u, g: g.update(patterns=['*']),
            lambda c, u, g: g['patterns'].append('@devcontainers/cli'),
            lambda c, u, g: g['update-types'].append('major'),
            lambda c, u, g: g.update({'applies-to': 'security-updates'}),
            lambda c, u, g: u.update(ignore=[{'dependency-name': '*'}]),
            lambda c, u, g: c.update(registries={'private': {'type': 'npm-registry'}}),
            lambda c, u, g: u.update(registries=['private']),
            lambda c, u, g: c.update(automerge=True),
        ]
        baseline = self.config()
        for index, mutate in enumerate(mutations):
            value = copy.deepcopy(baseline)
            update = next(u for u in value['updates'] if u['package-ecosystem'] == 'npm')
            mutate(value, update, update['groups']['schema-validation'])
            with self.subTest(index=index), self.assertRaises(AssertionError):
                self.assert_bounded(value)

    def test_isolated_configuration_proposals(self):
        original = (REPO/CONFIG).read_text()
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'dependabot.yml'
            other = Path(work)/'package.json'
            other.write_bytes((REPO/'implementation/tooling/package.json').read_bytes())
            for ecosystem, directory in [('docker', '/templates/java-http/service'),
                                         ('npm', '/implementation/tooling/subdir'),
                                         ('maven', '/implementation/tests/fixtures'),
                                         ('npm', '/implementation/evidence')]:
                # Duplicate the last schedule with another source or an overlapping path.
                tail = original[original.index('  - package-ecosystem: "github-actions"'):]
                candidate = tail.replace('github-actions', ecosystem).replace('"/"', f'"{directory}"')
                path.write_text(original + candidate)
                with self.subTest(path=directory), self.assertRaisesRegex(AssertionError, 'Element counts'):
                    self.assert_bounded(self.config(path))
            for line in ['version: 1', 'version: 2']:
                path.write_text(line + '\n' + original)
                with self.subTest(line=line), self.assertRaisesRegex(AssertionError, 'keys'):
                    self.assert_bounded(self.config(path))
            self.assertEqual(other.read_bytes(), (REPO/'implementation/tooling/package.json').read_bytes())

    def test_each_schedule_rejects_broader_or_hidden_updates(self):
        config = self.config()
        for baseline in config['updates']:
            name = baseline['package-ecosystem']
            for change in (
                {'directory': '/implementation/tests/fixtures'},
                {'directories': ['/', '/templates/*']},
                {'directory': '/implementation/evidence'},
                {'open-pull-requests-limit': 0},
                {'registries': ['*']},
                {'groups': {'all': {'patterns': ['*']}}},
                {'ignore': [{'dependency-name': '*'}]},
                {'exclude-paths': ['**/*']},
                {'insecure-external-code-execution': 'allow'},
            ):
                candidate = copy.deepcopy(config)
                next(u for u in candidate['updates'] if u['package-ecosystem'] == name).update(change)
                with self.subTest(ecosystem=name, change=change), self.assertRaises(AssertionError):
                    self.assert_bounded(candidate)

    def test_no_second_repository_updater(self):
        paths = subprocess.check_output(
            ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'],
            cwd=REPO, text=True).strip('\0').split('\0')
        self.assertEqual(updater_paths(paths), {CONFIG})
        for path in paths:
            if Path(path).name == 'package.json':
                self.assertNotIn('renovate', json.loads((REPO/path).read_text()), path)

    def test_alternative_updater_names_are_detected(self):
        for path in ('.github/dependabot.yaml', 'renovate.json', '.github/renovate.json5',
                     '.renovaterc', '.renovaterc.json', 'renovate.jsonc', '.renovaterc.jsonc', '.gitlab/renovate.json',
                     '.renovate/renovate.json5'):
            with self.subTest(path=path):
                self.assertNotEqual(updater_paths([CONFIG, path]), {CONFIG})


if __name__ == '__main__': unittest.main()
