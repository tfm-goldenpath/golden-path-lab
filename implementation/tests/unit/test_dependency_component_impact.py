"""Static dependency proposals using synthetic input. No resolver or image build."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/dependencies'))
import component_impact as impact
sys.path.pop(0)


def report(old, new):
    paths = {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}
    return {row['dependency']: row for row in impact.analyze(old, new, paths)}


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
