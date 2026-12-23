"""Static checks of the Java starter and synthetic, unresolved Maven proposals."""
from pathlib import Path
import re
import runpy
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
SERVICE = REPO/'templates/java-http/service'
QUALITY = runpy.run_path(str(REPO/'src/java-quality-contract.py'))
NS = '{' + QUALITY['POM_NS'] + '}'
RUN = '11111111-1111-1111-1111-111111111111'


class MavenProposalTests(unittest.TestCase):
    def fields(self, node, names):
        # Reject duplicates before looking up values by name.
        self.assertCountEqual([child.tag for child in node], [NS + key for key in names.split()])
        return {child.tag.removeprefix(NS): child for child in node}

    def assert_starter(self, data):
        root = QUALITY['xml'](data, NS + 'project')
        project = self.fields(root, 'modelVersion groupId artifactId version name properties dependencies build')
        for version in root.iter(NS + 'version'):
            self.assertRegex(version.text or '', r'^[0-9]+\.[0-9]+\.[0-9]+\Z', 'expected exact version')
        self.assertEqual([project[key].text for key in ('modelVersion', 'groupId', 'artifactId', 'version')],
                         ['4.0.0', 'dev.goldenpath.trial', 'independent-java', '1.0.0'])
        properties = self.fields(project['properties'],
                                 'maven.compiler.release project.build.sourceEncoding project.build.outputTimestamp')
        self.assertEqual(properties['maven.compiler.release'].text, '25')
        self.assertEqual(properties['project.build.sourceEncoding'].text, 'UTF-8')
        self.assertEqual(properties['project.build.outputTimestamp'].text, '2026-11-09T00:00:00Z')
        dependency = self.fields(project['dependencies'], 'dependency')['dependency']
        junit = self.fields(dependency, 'groupId artifactId version scope')
        self.assertEqual([junit[key].text for key in ('groupId', 'artifactId', 'scope')],
                         ['org.junit.jupiter', 'junit-jupiter', 'test'])

        build = self.fields(project['build'], 'finalName plugins')
        self.assertEqual(build['finalName'].text, 'independent-java')
        plugins = build['plugins']
        self.assertCountEqual([p.findtext(NS + 'artifactId') for p in plugins],
                              [f'maven-{name}-plugin' for name in ('clean', 'resources', 'compiler', 'surefire', 'jar')])
        for plugin in plugins:
            self.assertEqual(plugin.tag, NS + 'plugin')
            self.assertEqual(plugin.findtext(NS + 'groupId'), 'org.apache.maven.plugins')
            artifact = plugin.findtext(NS + 'artifactId')
            configured = artifact in ('maven-surefire-plugin', 'maven-jar-plugin')
            fields = self.fields(plugin, 'groupId artifactId version' + (' configuration' if configured else ''))
            if artifact == 'maven-surefire-plugin':
                self.assertCountEqual([(child.tag, child.text) for child in fields['configuration']], [
                    (NS + 'failIfNoTests', 'true'), (NS + 'reuseForks', 'true'),
                    (NS + 'forkCount', '1'), (NS + 'argLine', '-Xmx128m -XX:ActiveProcessorCount=2')
                ], 'Surefire controls')
            elif artifact == 'maven-jar-plugin':
                archive = self.fields(fields['configuration'], 'archive')['archive']
                manifest = self.fields(archive, 'manifest')['manifest']
                self.assertCountEqual([(child.tag, child.text) for child in manifest], [
                    (NS + 'mainClass', 'trial.Server'), (NS + 'addDefaultImplementationEntries', 'true')
                ], 'Executable JAR manifest')
        # Exercise the real isolated JaCoCo transformation without launching Maven.
        QUALITY['derive_pom'](data, RUN)

    def test_java_starter(self):
        self.assert_starter((SERVICE/'pom.xml').read_bytes())

    def exercise(self, candidate, error=None):
        with tempfile.TemporaryDirectory() as temp:
            pom, dockerfile = Path(temp)/'pom.xml', Path(temp)/'Dockerfile'
            original = (SERVICE/'pom.xml').read_bytes()
            dockerfile.write_bytes((SERVICE/'Dockerfile').read_bytes())
            self.assertNotEqual(candidate, original)
            pom.write_bytes(candidate)
            if error:
                with self.assertRaisesRegex(AssertionError, error):
                    self.assert_starter(pom.read_bytes())
            else:
                self.assert_starter(pom.read_bytes())
            self.assertEqual(pom.read_bytes(), candidate)
            self.assertEqual(dockerfile.read_bytes(), (SERVICE/'Dockerfile').read_bytes())

    def test_junit_and_plugin_version_proposals(self):
        original = (SERVICE/'pom.xml').read_bytes()
        for name in (b'junit-jupiter', b'maven-surefire-plugin'):
            pin = re.compile(rb'(<artifactId>' + name + rb'</artifactId>\s*<version>)([^<]+)')
            version = pin.search(original)[2]
            major_minor, patch = version.rsplit(b'.', 1)
            bump = major_minor + b'.' + str(int(patch) + 1).encode()
            for value in (bump, b'LATEST', b'RELEASE', b'1.2.3-SNAPSHOT', b'[1,2)', b'${revision}'):
                with self.subTest(component=name, version=value):
                    edited = pin.sub(lambda match: match[1] + value, original, count=1)
                    self.exercise(edited, None if value == bump else 'exact version')

    def test_surefire_controls_cannot_be_removed_or_bypassed(self):
        original = (SERVICE/'pom.xml').read_bytes()
        flag = b'<failIfNoTests>true</failIfNoTests>'
        for change in (b'', flag.replace(b'true', b'false'), flag + b'<skipTests>true</skipTests>',
                       flag + b'<runLastFailed>true</runLastFailed>',
                       flag + b'<rerunFailingTestsCount>1</rerunFailingTestsCount>'):
            with self.subTest(change=change):
                self.exercise(original.replace(flag, change), 'Surefire')


if __name__ == '__main__':
    unittest.main()
