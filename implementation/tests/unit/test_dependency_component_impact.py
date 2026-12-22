"""Static dependency proposals using synthetic input. No resolver or image build."""
import json
import re
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/dependencies'))
import component_impact as impact
sys.path.pop(0)
ROOT = Path(__file__).resolve().parents[3]


def report(old, new):
    paths = {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}
    return {row['dependency']: row for row in impact.analyze(old, new, paths)}


class MavenChanges(unittest.TestCase):
    pom = (ROOT / impact.POM).read_text()

    def changes(self, text):
        return report({impact.POM: self.pom}, {impact.POM: text})

    def test_only_direct_version_changes_are_neutralized(self):
        for coordinate in ('junit-jupiter', 'maven-surefire-plugin'):
            doc = ET.fromstring(self.pom)
            node, = [e for e in doc.iter() if e.findtext(impact.NS + 'artifactId') == coordinate]
            node.find(impact.NS + 'version').text = '9.9.9'
            rows = self.changes(ET.tostring(doc, encoding='unicode'))
            self.assertEqual(list(rows), [coordinate])
            self.assertEqual(rows[coordinate]['status'], 'REVIEW_REQUIRED')
        self.assertFalse(self.changes(self.pom.replace('  <build>', '\n   <!-- harmless -->\n<build>')))

    def test_version_bump_does_not_hide_configuration(self):
        candidate = re.sub(r'(maven-surefire-plugin</artifactId>\s*<version>)[^<]+', r'\g<1>9.9.9', self.pom)
        self.assertNotEqual(candidate, self.pom)
        for key, edit in [
                ('true</failIfNoTests>', 'false</failIfNoTests>'),
                ('1</forkCount>', '2</forkCount>'),
                ('</argLine>', ' -Dcanary=private</argLine>'),
                ('test</scope>', 'compile</scope>'),
                ('</plugins>', '<plugin><artifactId>private</artifactId></plugin></plugins>'),
                ('</project>', '<repositories><repository/></repositories></project>'),
                ('</project>', '<profiles><profile/></profiles></project>'),
                ('</properties>', '<extra>private</extra></properties>'),
                ('</configuration>', '</configuration><executions/>'),
                ('25</maven.compiler.release>', '26</maven.compiler.release>')]:
            with self.subTest(key=key):
                self.assertIn(key, candidate)
                config = self.changes(self.pom.replace(key, edit, 1))
                self.assertEqual(config['POM']['status'], 'UNSUPPORTED')
                rows = self.changes(candidate.replace(key, edit, 1))
                self.assertEqual(rows['maven-surefire-plugin']['status'], 'REVIEW_REQUIRED')
                self.assertEqual(rows['POM']['status'], 'UNSUPPORTED')
                self.assertNotIn('private', str(rows))

    def test_plugin_order_deletion_and_duplicate_coordinates(self):
        document = ET.fromstring(self.pom)
        plugins = document.find(f'{impact.NS}build/{impact.NS}plugins')
        plugins[0], plugins[1] = plugins[1], plugins[0]
        self.assertIn('POM', self.changes(ET.tostring(document, encoding='unicode')))
        removed = plugins[0]
        plugins.remove(removed)
        rows = self.changes(ET.tostring(document, encoding='unicode'))
        self.assertEqual(rows[removed.findtext(impact.NS + 'artifactId')]['status'], 'INCOMPLETE')
        plugins.append(plugins[0])
        with self.assertRaises(ValueError):
            self.changes(ET.tostring(document, encoding='unicode'))


class ToolchainChanges(unittest.TestCase):
    configs = [p + '/devcontainer.json' for p in ('.devcontainer/implementation',
               '.devcontainer/defense', 'implementation/.devcontainer')]
    locks = [p.replace('container.json', 'container-lock.json') for p in configs]
    starters = [f'templates/{lang}-http/.github/workflows/ci.yml' for lang in ('java', 'node')]
    controller = 'src/envelope-controller.py'

    def setUp(self):
        self.before = {path: (ROOT / path).read_text() for path in
                       [impact.ENV, impact.DEV, impact.FIXED, impact.NODE, impact.TOOLCHAIN, impact.JAVA,
                        impact.LOCK, impact.QUALITY, self.controller, *self.starters, *self.configs, *self.locks]}
        self.env = impact._values(self.before)[0]
        self.after = self.before.copy()

    def change_env(self, **entries):
        for key, value in entries.items():
            self.after[impact.ENV] = self.after[impact.ENV].replace(key + '=' + self.env[key], key + '=' + value)

    def check(self, name, missing=()):
        row = report(self.before, self.after)[name]
        self.assertEqual(row['status'], 'INCOMPLETE' if missing else 'REVIEW_REQUIRED', row)
        self.assertCountEqual(row['missing'], missing)
        self.assertTrue(row['requiredChecks'] and row['consumers'] and row['humanReviewRequired'])

    def test_node_version_covers_both_distributions_and_consumers(self):
        self.change_env(NODE_VERSION='24.99.1')
        self.check('node', [impact.ENV, impact.NODE, impact.FIXED, impact.DEV, *self.starters])
        for path in [impact.ENV, impact.NODE, impact.FIXED, impact.DEV, *self.starters]:
            self.after[path] = self.after[path].replace(self.env['NODE_VERSION'], '24.99.1')
        self.check('node')
        for stale in (impact.NODE, impact.FIXED, impact.DEV, *self.starters):
            with self.subTest(path=stale):
                current = self.after[stale]
                self.after[stale] = self.before[stale]
                self.check('node', [stale])
                self.after[stale] = current

    def test_engine_version_is_independent_of_feature_version(self):
        self.change_env(DOCKER_VERSION='29.99.1')
        self.check('docker', self.configs)
        for index, path in enumerate(self.configs):
            self.after[path] = self.before[path].replace(self.env['DOCKER_VERSION'], '29.99.1')
            self.check('docker', self.configs[index + 1:])
        self.after[self.locks[1]] = self.before[self.locks[1]].replace('sha256:', 'sha512:')
        self.check('docker', [self.locks[1]])

    def test_feature_update_needs_fresh_locks_and_both_environment_assertions(self):
        guard = 'implementation/tests/environment/config.test.mjs'
        self.before[guard] = self.after[guard] = (ROOT / guard).read_text()
        feature, = json.loads(self.before[self.configs[0]])['features']
        version = feature.rsplit(':', 1)[1]
        target = '4.99.1'
        for path in self.configs + self.locks:
            self.after[path] = self.before[path].replace(version, target)
        self.check('docker', [guard, *self.locks])
        for path in self.locks:
            self.after[path] = re.sub(r'sha256:[a-f0-9]{64}', 'sha256:' + 'c' * 64, self.after[path])
        self.check('docker', [guard])
        self.after[guard] = self.before[guard].replace(feature, feature.replace(version, target))
        self.check('docker', [guard])
        self.after[guard] = self.before[guard].replace(version, target)
        self.check('docker')
        row = report(self.before, self.after)['docker']
        self.assertEqual(row['proposed'], self.env['DOCKER_VERSION'])
        self.assertIn('test-env', row['requiredChecks'])

    def test_environment_pin_changed_or_removed_without_a_feature_update(self):
        guard = 'implementation/tests/environment/config.test.mjs'
        self.before[guard] = (ROOT / guard).read_text()
        self.after[guard] = self.before[guard].replace('docker-in-docker:', 'docker-in-docker:9.')
        self.check('docker', [guard])
        del self.after[guard]
        self.check('docker', [guard])

    def test_changed_configuration_alone_and_invalid_or_missing_config(self):
        path = self.configs[0]
        for text in [self.before[path].replace(self.env['DOCKER_VERSION'], '29.99.1'), '{', '{}', None]:
            with self.subTest(data=text is None):
                if text is None:
                    self.after.pop(path)
                else:
                    self.after[path] = text
                self.check('docker', [path])
        del self.after[self.locks[0]]
        self.check('docker', [path, self.locks[0]])

    def test_feature_change_does_not_hide_other_configuration(self):
        self.change_env(DOCKER_VERSION='29.99.1')
        for path in self.configs:
            self.after[path] = self.before[path].replace(self.env['DOCKER_VERSION'], '29.99.1')
        self.after[path] = self.after[path].replace('"cpus": 4', '"cpus": 2')
        rows = report(self.before, self.after)
        self.assertEqual(rows['docker']['status'], 'REVIEW_REQUIRED')
        self.assertIn('UNSUPPORTED', {r['status'] for r in rows.values()})

    def test_independent_release_guards_cannot_silently_disappear(self):
        guard = 'src/envelope-authorization.mjs'
        self.before[guard] = (ROOT / guard).read_text()
        self.check('cosign', [guard])
        self.after[guard] = self.before[guard].replace("version!=='v", "version!=='v9.")
        self.check('cosign', [guard])

    def test_kubernetes_image_cli_checksum_and_controller_not_kind_release(self):
        target = '1.99.1'
        self.change_env(KUBERNETES_VERSION=target, KUBECTL_SHA256='c'*64)
        self.check('kubernetes', [impact.ENV, self.controller])
        self.change_env(KIND_NODE_IMAGE=f'kindest/node:v{target}@sha256:' + 'd'*64)
        self.check('kubernetes', [self.controller])
        self.after[self.controller] = self.before[self.controller].replace(self.env['KUBERNETES_VERSION'], target)
        self.check('kubernetes')
        self.assertNotIn('kind', report(self.before, self.after))
        self.after[impact.ENV] = self.after[impact.ENV].replace('c'*64, self.env['KUBECTL_SHA256'])
        self.check('kubernetes', [impact.ENV])

    def test_maven_and_jdk_require_matching_urls_images_and_recipes(self):
        for key, version, tag in [('maven', '3.99.1', 'builderImage'), ('jdk', '25.99.1+9', 'runtimeImage')]:
            with self.subTest(key=key):
                self.after = self.before.copy()
                tool = json.loads(self.before[impact.TOOLCHAIN])
                field = 'java' if key == 'jdk' else key
                old, tool[field] = tool[field], version
                tool[key + 'Sha' + ('256' if key == 'jdk' else '512')] = 'a' * (64 if key == 'jdk' else 128)
                self.after[impact.TOOLCHAIN] = json.dumps(tool)
                self.check(key, [impact.TOOLCHAIN, impact.JAVA])
                self.assertEqual(list(report(self.before, self.after)), [key])
                image = tool[tag].replace(old.replace('+', '_'), version.replace('+', '_'))
                self.after[impact.JAVA] = self.before[impact.JAVA].replace(tool[tag], image)
                tool[tag] = image
                self.after[impact.TOOLCHAIN] = json.dumps(tool)
                self.check(key, [impact.TOOLCHAIN])
                tool[key+'Url'] = tool[key+'Url'].replace(old, version).replace(
                    old.replace('+', '%2B'), version.replace('+', '%2B')).replace(
                    old.replace('+', '_'), version.replace('+', '_'))
                self.after[impact.TOOLCHAIN] = json.dumps(tool)
                self.check(key)
                self.after[impact.JAVA] = self.before[impact.JAVA]
                self.check(key, [impact.JAVA])

    def test_checksum_reuse_missing_and_unknown_environment_fields(self):
        self.change_env(NPM_VERSION='12.99.1', KIND_VERSION='0.99.1', BUILDX_VERSION='0.99.1', BUILDX_SHA256='')
        for name in ('kind', 'npm', 'buildx'):
            self.check(name, [impact.ENV])
        self.after[impact.ENV] += 'UNRECOGNIZED=private-value\n'
        rows = report(self.before, self.after)
        self.assertIn('UNSUPPORTED', {r['status'] for r in rows.values()})
        self.assertNotIn('private-value', str(rows))

    def test_digest_padding_and_stale_release_identifiers(self):
        self.change_env(NPM_INTEGRITY='sha512-' + 'B'*86 + '==')
        self.check('npm', [impact.ENV])
        lock = json.loads(self.before[impact.LOCK])
        tool = lock['tools']['conftest']
        old = tool['version']
        tool.update(version='9.9.9', sha256='d' * 64)
        for field in ('release', 'url', 'checksumSource'):
            tool[field] = tool[field].replace(old, '9.9.9')
        self.after[impact.LOCK] = json.dumps(lock)
        self.check('conftest', [impact.LOCK])
        tool['verification']['identity'] = tool['verification']['identity'].replace(old, '9.9.9')
        self.after[impact.LOCK] = json.dumps(lock)
        self.check('conftest')

    def test_jdk_must_support_compiler_release_but_can_be_newer(self):
        self.before[impact.POM] = self.after[impact.POM] = (ROOT / impact.POM).read_text()
        tool = json.loads(self.before[impact.TOOLCHAIN])
        for major in ('24', '26'):
            for path in (impact.TOOLCHAIN, impact.JAVA):
                self.after[path] = self.before[path].replace('25.', major + '.').replace(
                    'temurin-25-', f'temurin-{major}-').replace('temurin25-', f'temurin{major}-').replace(
                    'OpenJDK25U', f'OpenJDK{major}U').replace(tool['jdkSha256'], 'b'*64)
            self.check('jdk', [impact.POM] if major == '24' else [])

    def test_tool_urls_kyverno_chart_and_jacoco_members_are_coupled(self):
        lock = json.loads(self.before[impact.LOCK])
        for name in ('helm', 'cosign', 'conftest', 'kyverno', 'trivy'):
            lock['tools'][name].update(version='9.9.9', sha256='d' * 64)
        self.after[impact.LOCK] = json.dumps(lock)
        for name in ('helm', 'cosign', 'conftest', 'kyverno', 'trivy'):
            self.assertIn(impact.LOCK, report(self.before, self.after)[name]['missing'])
        jacoco = json.loads(self.before[impact.QUALITY])
        self.after[impact.QUALITY] = json.dumps(jacoco).replace(jacoco['version'], '9.9.9').replace(jacoco['sha256'], 'f'*64)
        self.check('jacoco', [impact.QUALITY])

    def test_valid_release_metadata_does_not_invent_new_requirements(self):
        lock = json.loads(self.before[impact.LOCK])
        for name, tool in lock['tools'].items():
            tool['verifiedAt'] = '2030-01-01'
        self.after[impact.LOCK] = json.dumps(lock)
        for name in lock['tools']:
            self.check(name)
        lock['charts']['kyverno']['appVersion'] = '9.9.9'
        self.after[impact.LOCK] = json.dumps(lock)
        self.check('kyverno', [impact.LOCK])


class ComponentImpactTests(unittest.TestCase):
    def test_java_build_changes_require_real_quality_and_a_consumer_migration(self):
        pom = ('<project xmlns="http://maven.apache.org/POM/4.0.0">\n'
               '<dependencies><dependency><groupId>org.junit.jupiter</groupId>'
               '<artifactId>junit-jupiter</artifactId><version>6.1.3</version></dependency></dependencies>\n'
               '<build><plugins><plugin><groupId>org.apache.maven.plugins</groupId>'
               '<artifactId>maven-surefire-plugin</artifactId><version>3.6.1</version></plugin></plugins></build>'
               '</project>')
        old = {impact.POM: pom}
        new = {impact.POM: pom.replace('3.6.1', '3.7.0').replace('6.1.3', '6.1.4')}
        rows = report(old, new)
        self.assertEqual(set(rows), {'junit-jupiter', 'maven-surefire-plugin'})
        plugin = rows['maven-surefire-plugin']
        self.assertEqual((plugin['current'], plugin['proposed']), ('3.6.1', '3.7.0'))
        self.assertEqual(plugin['locations'], [impact.POM + ':3'])
        for row in rows.values():
            self.assertEqual(row['status'], 'REVIEW_REQUIRED')
            self.assertTrue(row['rebuild'] and row['integration'] and row['humanReviewRequired'])
            self.assertIn('src/java-quality-contract.py', row['related'])
            self.assertIn('java-assertion-negative', row['requiredChecks'])
            self.assertIn('java-quality', row['requiredChecks'])
        self.assertEqual(report(old, {})['maven-surefire-plugin']['status'], 'INCOMPLETE')
        unknown = report(old, {impact.POM: pom.replace('junit-jupiter', 'secret-value')})
        self.assertIn('UNSUPPORTED', {r['status'] for r in unknown.values()})
        self.assertNotIn('secret-value', str(unknown))

    def test_ambiguous_documents_and_unsafe_xml_are_rejected(self):
        for path, text in [(impact.POM, '<project>'), (impact.POM, '<!DOCTYPE project><project/>'),
                           (impact.LOCK, '{"tools": {}, "tools": {}}'),
                           (impact.ENV, 'KIND_VERSION=0.1.0\nKIND_VERSION=0.2.0')]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                report({}, {path: text})

    def test_tool_requires_checksum_and_installer_review(self):
        def lock(version):
            return {impact.LOCK: json.dumps({'tools': {'trivy': {'version': version, 'sha256': 'a'*64}}})}
        row = report(lock('1.0.0'), lock('1.0.1'))['trivy']
        self.assertEqual(row['status'], 'INCOMPLETE')
        self.assertIn('src/check-tool-versions.py', row['related'])
        self.assertIn('implementation/scripts/install-security-tools.sh', row['related'])

    def test_image_changes_find_untouched_copies(self):
        image = 'node:24.0.0-alpine3.23@sha256:'
        old = {impact.ENV: 'SERVICE_NODE_IMAGE=' + image + 'a'*64,
               impact.NODE: 'ARG NODE_IMAGE=' + image + 'a'*64,
               impact.FIXED: 'ARG NODE_IMAGE=' + image + 'a'*64}
        new = {**old, impact.NODE: 'ARG NODE_IMAGE=' + image + 'b'*64}
        row, = report(old, new).values()
        self.assertEqual(row['status'], 'INCOMPLETE')
        self.assertCountEqual(row['missing'], [impact.ENV, impact.FIXED])

    def test_mixed_tool_updates_surface_unknown_entries_without_their_values(self):
        old = {impact.LOCK: '{"tools": {}}', impact.QUALITY: '{"version": "0.8.16"}'}
        new = {impact.LOCK: '{"tools":{"cosign":{"version":"3.1.6"},"unknown-private":{}}}',
               impact.QUALITY: '{"version":"0.8.17"}'}
        findings = report(old, new)
        self.assertIn('cosign', findings)
        self.assertEqual(findings['jacoco']['status'], 'INCOMPLETE')
        self.assertNotIn('unknown-private', str(findings))
        self.assertIn('UNSUPPORTED', {r['status'] for r in findings.values()})

    def test_os_changes_use_the_signed_package_adapter(self):
        old = {impact.NODE: 'RUN apk add busybox=1.0.0-r1 busybox-binsh=1.0.0-r1 ssl_client=1.0.0-r1',
               impact.JAVA: 'apt_snapshot=20261001T000000Z'}
        old[impact.FIXED] = old[impact.NODE]
        new = {**old, impact.NODE: old[impact.NODE].replace('r1', 'r2'), impact.JAVA: 'apt_snapshot=20261002T000000Z'}
        rows = report(old, new)
        self.assertIn(impact.FIXED, rows['busybox']['missing'])
        self.assertNotIn(impact.NODE, rows['busybox']['missing'])
        self.assertEqual(rows['busybox']['proposed'], '1.0.0-r2')
        for family in ('apt', 'busybox'):
            self.assertIn('implementation/scripts/dependencies/maintenance.py', rows[family]['related'])
            self.assertIn('implementation/tests/integration/experimental-envelope-observations.py',
                          rows[family]['missing'])
            self.assertEqual(rows[family]['status'], 'INCOMPLETE')


if __name__ == '__main__':
    unittest.main()
