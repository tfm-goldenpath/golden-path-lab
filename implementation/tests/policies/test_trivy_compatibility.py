"""Synthetic SBOM/report pairs only. No scanner, image or database download."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / 'integration'))
import trivy_compatibility as check
import trivy_patch as trial

IMAGE = 'registry.invalid/node@sha256:' + 'a' * 64
ID = 'sha256:' + 'b' * 64
DB = {'schema': 1, 'metadata': {'Version': 2, 'UpdatedAt': '2026-01-01T00:00:00Z'},
      'sha256': {'metadata.json': 'c' * 64, 'trivy.db': 'd' * 64}}


def synthetic(directory, case='F04', version='1.0.0'):
    # Adapt the existing synthetic scenarios to a schema-valid Alpine inventory.
    oracle = json.loads((TESTS.parent / 'docs/EN/cases/F03-F04-L02/oracles.json').read_text())['cases'][case]
    name, installed = oracle['package'], oracle['version']
    os = {'type': 'operating-system', 'name': 'alpine', 'version': '3.23.1', 'bom-ref': 'os'}
    package = {'type': 'library', 'name': name, 'version': installed,
               'purl': f'pkg:npm/{name}@{installed}', 'bom-ref': 'lib'}
    apk = {'type': 'library', 'name': 'musl', 'version': '1', 'purl': 'pkg:apk/alpine/musl@1', 'bom-ref': 'apk'}
    root = {'type': 'container', 'name': IMAGE, 'bom-ref': 'image', 'properties': [
        {'name': 'aquasecurity:trivy:RepoDigest', 'value': IMAGE},
        {'name': 'aquasecurity:trivy:ImageID', 'value': ID}]}
    generator = {'name': 'trivy', 'type': 'application', 'version': version}
    sbom = {'bomFormat': 'CycloneDX', 'specVersion': '1.7', 'version': 1,
            'metadata': {'component': root, 'tools': {'components': [generator]}},
            'components': [os, apk, package], 'dependencies': [{'ref': 'os', 'dependsOn': ['apk']}]}
    finding = {'VulnerabilityID': oracle['target'], 'PkgName': name, 'InstalledVersion': installed,
               'Severity': oracle.get('severity'), 'FixedVersion': oracle.get('fixedVersion', '')}
    scan = {'Trivy': {'Version': version}, 'SchemaVersion': 2, 'ArtifactType': 'cyclonedx',
            'ArtifactName': str(directory / 'sbom.cdx.json'),
            'Metadata': {'Reference': IMAGE, 'RepoDigests': [IMAGE], 'ImageID': ID,
                         'OS': {'Family': 'alpine', 'Name': os['version']}},
            'Results': [{'Class': 'os-pkgs', 'Type': 'alpine', 'Target': 'Alpine'},
                        {'Class': 'lang-pkgs', 'Type': 'node-pkg', 'Target': 'Node.js',
                         'Vulnerabilities': [] if case == 'F03-repaired' else [finding]}]}
    return sbom, scan


def originals(path, sbom, scan):
    for name, value in [('sbom.cdx.json', sbom), ('vulnerabilities.json', scan)]:
        (path / name).write_text(json.dumps(value))


class TrivyComparison(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_real_policy_and_existing_targets_on_synthetic_inputs(self):
        for case, expected in [('F03-vulnerable', 'BLOCKED'), ('F03-repaired', 'PASS'),
                               ('F04', 'BLOCKED'), ('L02', 'PASS')]:
            with self.subTest(case=case):
                path = self.directory / case
                path.mkdir()
                originals(path, *synthetic(path, case))
                self.assertEqual(check.validate(path, IMAGE, '1.0.0', DB, case)['policy'], expected)

    def test_schema_and_image_checked_before_scan(self):
        for key in ('schema', 'tag', 'digest', 'generator'):
            with self.subTest(key=key):
                sbom, report = synthetic(self.directory)
                if key == 'schema':
                    sbom['components'][0]['extra'] = 'forbidden by vendored schema'
                if key == 'tag':
                    sbom['metadata']['component']['name'] = 'node:latest'
                if key == 'digest':
                    sbom['metadata']['component']['properties'][0]['value'] = IMAGE[:-1] + '0'
                if key == 'generator':
                    sbom['metadata']['tools']['components'][0]['version'] = '2.0.0'
                originals(self.directory, sbom, report)
                with self.assertRaises(ValueError):
                    check.validate_inventory(self.directory / 'sbom.cdx.json', IMAGE, '1.0.0')

    def test_incomplete_coverage_or_malformed_report_never_counts_as_rejection(self):
        for change in (
                lambda r: r['Results'].pop(0), lambda r: r['Results'].pop(1),
                lambda r: r['Metadata']['OS'].update(Family='debian'),
                lambda r: r['Metadata'].update(Reference=IMAGE[:-1] + '0'),
                lambda r: r['Metadata'].update(RepoDigests=IMAGE),
                lambda r: r['Metadata']['OS'].update(EOSL='false'),
                lambda r: r['Results'][1]['Vulnerabilities'][0].pop('InstalledVersion'),
                lambda r: r.update(Trivy={'Version': 'other'}),
                lambda r: r.update(Trivy={}, Version='1.0.0')):
            sbom, report = synthetic(self.directory)
            change(report)
            with self.assertRaises(ValueError):
                check.profile(sbom, report, '1.0.0', DB, 'BLOCKED')

    def test_incomplete_finding_rejected_by_real_policy_is_an_integration_error(self):
        sbom, report = synthetic(self.directory)
        report['Results'][1]['Vulnerabilities'][0].pop('Severity')
        originals(self.directory, sbom, report)
        # Isolate the actual Conftest output and production attribution checks.
        with patch.object(check, 'validate_inventory', return_value=check.read(self.directory / 'sbom.cdx.json')):
            with self.assertRaisesRegex(ValueError, 'validator failed'):
                check.validate(self.directory, IMAGE, '1.0.0', DB)
        result = json.loads((self.directory / 'vulnerability-policy.json').read_text())
        self.assertIn('TRIVY_VULNERABILITY_INVALID', result[0]['failures'][0]['msg'])

    def test_ambiguous_or_linked_original_is_not_read_as_scan_evidence(self):
        path = self.directory / 'sbom.cdx.json'
        path.write_text('{"Version": "1", "Version": "2"}')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            check.read(path)
        link = self.directory / 'vulnerabilities.json'
        link.symlink_to(path)
        with self.assertRaises(OSError):
            check.read(link)

    def test_order_and_ephemeral_references_do_not_mask_material_changes(self):
        first = synthetic(self.directory)
        second = synthetic(self.directory, version='1.0.1')
        sbom, report = second
        sbom['components'][0]['bom-ref'] = sbom['dependencies'][0]['ref'] = 'different'
        sbom['components'].reverse()
        sbom['metadata']['timestamp'] = '2026-01-01T00:00:00Z'
        report['Results'].reverse()
        left = check.profile(*first, '1.0.0', DB, 'BLOCKED')
        right = check.profile(*second, '1.0.1', DB, 'BLOCKED')
        left['fixtures'] = right['fixtures'] = {}
        self.assertEqual(check.compare(left, right)['findings'], 1)
        for key in ('Severity', 'FixedVersion', 'InstalledVersion', 'PkgName', 'VulnerabilityID',
                    'Fingerprint', 'duplicate'):
            with self.subTest(key=key):
                modified = copy.deepcopy(report)
                findings = modified['Results'][0]['Vulnerabilities']
                if key == 'duplicate':
                    findings.append(findings[0])
                else:
                    findings[0][key] = 'MEDIUM' if key == 'Severity' else 'changed'
                with self.assertRaises(ValueError):
                    check.compare(left, check.profile(sbom, modified, '1.0.1', DB, 'BLOCKED') | {'fixtures': {}})
        for key in ('db', 'component', 'graph', 'eol', 'policy'):
            with self.subTest(key=key):
                bom, scan = copy.deepcopy(second)
                db = copy.deepcopy(DB)
                if key == 'db':
                    db['sha256']['trivy.db'] = 'e' * 64
                if key == 'component':
                    bom['components'].append(dict(bom['components'][0], **{'bom-ref': 'another'}))
                if key == 'graph':
                    bom['dependencies'][0]['dependsOn'] = ['lib']
                if key == 'eol':
                    scan['Metadata']['OS']['EOSL'] = True
                status = 'PASS' if key == 'policy' else 'BLOCKED'
                with self.assertRaises(ValueError):
                    check.compare(left, check.profile(bom, scan, '1.0.1', db, status) | {'fixtures': {}})

    def test_ambiguous_instances_cannot_hide_a_redirected_edge(self):
        for field in ('dependsOn', 'provides'):
            for destination in ('lib2', 'lib'):
                with self.subTest(field=field, destination=destination):
                    bom, scan = synthetic(self.directory)
                    bom['components'].append(bom['components'][2] | {'bom-ref': 'lib2'})
                    bom['dependencies'] = [{'ref':'image', field:['lib']}, {'ref':'os', field:[destination]}]
                    with self.assertRaisesRegex(ValueError, 'Ambiguous'):
                        check.profile(bom, scan, '1.0.0', DB, 'BLOCKED')

    def test_isolated_duplicate_components_retain_multiplicity(self):
        bom, scan = synthetic(self.directory)
        bom['components'].append(bom['components'][2] | {'bom-ref': 'lib2'})
        bom['dependencies'].append({'ref':'lib2', 'dependsOn':[]})
        observed = check.profile(bom, scan, '1.0.0', DB, 'BLOCKED')
        self.assertEqual(observed['components'].most_common(1)[0][1], 2)
        bom['dependencies'][-1]['dependsOn'] = ['os']
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            check.profile(bom, scan, '1.0.0', DB, 'BLOCKED')

    def fixture_report(self):
        rows = []
        for case in ('F03-vulnerable', 'F03-repaired', 'F04', 'L02'):
            bom, report = synthetic(self.directory, case)
            npm = bom['components'][2]
            rows.append(dict(report['Results'][1], Target=case.lower()+'/package-lock.json',
                             Type='npm', Packages=[dict(Name=npm['name'], Version=npm['version'])]))
        return dict(Trivy={'Version':'1.0.0'}, SchemaVersion=2, ArtifactType='filesystem', Results=rows,
                    ArtifactName=str(TESTS/'fixtures/vulnerabilities'))

    def test_additional_targets_and_duplicate_or_unexpected_packages_stop_the_trial(self):
        path = self.directory/'fixtures.json'
        data = self.fixture_report()
        rows = data['Results']
        path.write_text(json.dumps(data))
        control = check.fixture_findings(path, '1.0.0')
        data['Trivy']['Version'] = '1.0.1'
        path.write_text(json.dumps(data | {'Results': rows[::-1]}))
        self.assertEqual(check.fixture_findings(path, '1.0.1'), control)
        critical = rows[0]['Vulnerabilities'][0]
        extra = rows[1] | {'Target': 'f03-repaired/package.json'}
        for fifth in (extra | {'Vulnerabilities': [critical]},
                      extra | {'Vulnerabilities': [critical | {'Severity': 'HIGH'}]},
                      extra | {'Target': 'other/package-lock.json'}, rows[1]):
            with self.subTest(target=fifth['Target']), self.assertRaises(ValueError):
                path.write_text(json.dumps(data | {'Results': rows + [fifth]}))
                check.fixture_findings(path, '1.0.1')
        for package, version in (('minimist', '1.2.5'), ('minimist', '1.2.8'), ('f03-repaired', '1.0.0')):
            modified = copy.deepcopy(rows)
            modified[1]['Packages'].append(dict(Name=package, Version=version))
            with self.subTest(version=version), self.assertRaises(ValueError):
                path.write_text(json.dumps(data | {'Results': modified}))
                check.fixture_findings(path, '1.0.1')

    def test_scanner_cannot_claim_a_repair_by_skipping_the_lockfile(self):
        path = self.directory/'fixtures.json'
        data = self.fixture_report()
        rows = data['Results']
        path.write_text(json.dumps(data))
        observed = check.fixture_findings(path, '1.0.0')
        self.assertEqual([x['findings'].total() for x in observed.values()], [1, 0, 1, 1])
        path.write_text(json.dumps(data | {'ArtifactName':'wrong'}))
        with self.assertRaises(ValueError):
            check.fixture_findings(path, '1.0.0')
        for change in (lambda r: r.pop(1), lambda r: r[1].update(Packages=[]),
                       lambda r: r.append(r[1] | {'Type':'wrong'}),
                       lambda r: r[1]['Vulnerabilities'].append({'Severity':'high'}),
                       lambda r: r[0]['Vulnerabilities'][0].update(FixedVersion='wrong'),
                       lambda r: r[2]['Vulnerabilities'][0].update(FixedVersion='2.0.2'),
                       lambda r: r[3]['Vulnerabilities'][0].update(Severity='HIGH')):
            modified = copy.deepcopy(rows)
            change(modified)
            path.write_text(json.dumps(data | {'Results': modified}))
            with self.assertRaises(ValueError):
                check.fixture_findings(path, '1.0.0')

    def test_one_target_path_and_two_independent_originals(self):
        targets = []

        def fake(args, directory, stage, **options):
            if stage == 'image':
                (directory/'sbom.cdx.json').write_text(args[0].parent.name)
            if stage == 'sbom':
                targets.append(args[-1])

        checks = dict(validate_inventory=lambda path, *_: ({}, trial.sha(path)),
                      validate=lambda *_: {}, fixture_findings=lambda *_: {})
        for version in ('control', 'candidate'):
            binary = self.directory/version/'trivy'
            binary.parent.mkdir()
            binary.write_bytes(b'fixture')
            with patch.object(trial, 'command', side_effect=fake), patch.object(trial, 'snapshot', return_value=DB), \
                    patch('builtins.print'):
                trial.scan(checks, binary, trial.sha(binary), IMAGE, self.directory/'cache', DB)
        self.assertEqual(targets, [self.directory/'reports/sbom.cdx.json']*2)
        for version in ('control', 'candidate'):
            self.assertEqual((self.directory/version/'reports/sbom.cdx.json').read_text(), version)

    def test_scanner_or_changed_database_stops_before_policy(self):
        for fault in ('image', 'sbom', 'database', 'original'):
            with self.subTest(fault=fault):
                arm = self.directory / fault
                arm.mkdir()
                binary = arm / 'trivy'
                binary.write_bytes(b'fixture')
                sbom = arm / 'reports/sbom.cdx.json'
                calls = []

                def fake(args, directory, stage, **options):
                    calls.append(stage)
                    if fault == stage:
                        raise ValueError('scanner error')
                    if stage == 'image' or fault == 'original':
                        sbom.write_text(stage)

                def validated(path, *_):
                    return {}, trial.sha(path)

                checks = dict(validate_inventory=validated, validate=self.fail)
                snapshots = [DB, {}, DB, DB] if fault == 'database' else [DB]*4
                with patch.object(trial, 'command', side_effect=fake), \
                        patch.object(trial, 'snapshot', side_effect=snapshots), \
                        patch('builtins.print'), \
                        self.assertRaisesRegex(ValueError, 'scanner error|database changed|inventory changed'):
                    trial.scan(checks, binary, trial.sha(binary), IMAGE, arm/'cache', DB)
                self.assertEqual(len(calls), 1 if fault in ('image', 'database') else 2)

    def test_snapshot_schema_freshness_and_bytes(self):
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        db = self.directory / 'db'
        db.mkdir()
        (db / 'trivy.db').write_bytes(b'database')
        metadata = dict(Version=2, UpdatedAt=(now-timedelta(hours=1)).isoformat(),
                        DownloadedAt=now.isoformat(), NextUpdate=(now+timedelta(hours=1)).isoformat())
        path = db / 'metadata.json'
        path.write_text(json.dumps(metadata))
        before = trial.snapshot(self.directory)
        (db / 'trivy.db').write_bytes(b'changed')
        self.assertNotEqual(before, trial.snapshot(self.directory))
        for invalid in (dict(Version=1), dict(NextUpdate=now.isoformat()),
                        dict(UpdatedAt=metadata['NextUpdate'])):
            path.write_text(json.dumps(metadata | invalid))
            with self.assertRaises(ValueError):
                trial.snapshot(self.directory)


if __name__ == '__main__':
    unittest.main()
