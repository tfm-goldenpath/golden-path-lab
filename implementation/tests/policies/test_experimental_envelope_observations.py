"""Synthetic experimental profile records. These tests run no delivery or cluster."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

FILE = Path(__file__).parents[1] / 'integration/experimental-envelope-matrix.py'
spec = importlib.util.spec_from_file_location('observation_matrix', FILE)
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)
contract = matrix.observations

SHA = 'a' * 40
RUN = 'delivery-' + 'b' * 32
DIGEST = 'sha256:' + 'c' * 64
OTHER = 'delivery-' + 'd' * 32
INTERRUPTION = ('clientExit=124 calls=1 clientElapsedMs=4010 webhookMs=3960 observationElapsedMs=4170 '
                'deadlineSeconds=25 accepted=0 rejectionSeries=3 changed=none')


def receipt(**updates):
    return dict({'schema':'evidence-lifecycle-summary/v1', 'runId':RUN, 'mode':'development',
                 'operation':'run', 'finishedAt':'2026-07-01T10:00:00Z', 'exitStatus':0,
                 'functionalExitStatus':0, 'cleanupStatus':0, 'retentionStatus':0, 'retained':False},
                **updates)


def sample(profile):
    # Exercise the actual row and summary serializers, replacing only the probes.
    probe = object.__new__(matrix.Matrix)
    probe.rows = {}
    probe.identity = dict(profile=profile, revision=SHA, runId=RUN, digest=DIGEST)

    def simulate():
        for name, (expected, control) in contract.expectations(profile).items():
            observed = 'ACCEPT' if expected == 'OBSERVATION_ONLY' else expected
            details = {'admission-client-interrupted': INTERRUPTION,
                       'deadline-expired': ('phase=registry-paused operation=Pod-CREATE-dry-run exit=1 '
                                            'elapsedMs=25100 deadlineSeconds=25 webhookMs=25002 '
                                            'countedCallError=True cause=context deadline exceeded')}
            probe.record(name, expected, observed, control, details.get(name,''))

    probe.baseline = simulate
    probe.image = 'fixture@' + DIGEST
    probe.file = {'analysis.json': dict(image=probe.image, status='PASS',
                                        database={'sha256': {'trivy.db': 'c'*64}})}.__getitem__
    probe.node_packages = lambda: dict(contract.NODE_APK)
    probe.java_runtime = lambda: dict(contract.JAVA_RUNTIME)
    probe.runtime_negative = probe.defensive = probe.evidence = lambda *args: None
    with patch.object(matrix, 'Matrix', return_value=probe), patch.object(matrix, 'module'), \
            patch.object(matrix, 'fault'), patch.object(matrix.subprocess, 'check_output', return_value=SHA), \
            patch('sys.argv', ['matrix', 'observe', '--profile', profile]), redirect_stdout(io.StringIO()) as output:
        if matrix.main():
            raise AssertionError('Synthetic matrix failed')
    *rows, summary = map(json.loads, output.getvalue().splitlines())
    return rows, summary


class ObservationTests(unittest.TestCase):
    def validate(self, profile, rows, summary):
        contract.validate_matrix(profile, rows, summary, SHA, RUN, DIGEST)

    def test_complete_profile_and_declared_limits(self):
        for profile in ('fixed', 'node', 'java'):
            rows, summary = sample(profile)
            self.validate(profile, rows, summary)
            self.assertEqual('PARTIAL' if profile == 'fixed' else 'OBSERVED', summary['integrationStatus'])
            self.assertEqual('java-runtime-rejected' in summary['observed'], profile == 'java')
            self.assertEqual('installedApk' in summary, profile != 'java')
            self.assertEqual('javaRuntime' in summary, profile == 'java')
            if profile == 'java':
                with self.assertRaisesRegex(ValueError, 'javaRuntime'):
                    self.validate(profile, rows, dict(summary, javaRuntime={}))
            if profile != 'java':
                with self.assertRaisesRegex(ValueError, 'Trivy database'):
                    self.validate(profile, rows, dict(summary, nodeDatabaseSha256='c'*64 + '\nPRIVATE'))
                with self.assertRaisesRegex(ValueError, 'installedApk'):
                    self.validate(profile, rows, dict(summary, installedApk={}))
            self.assertEqual('controller-all-pods-stopped' in summary['observed'], profile == 'fixed')
        rows, summary = sample('fixed')
        self.assertEqual(set(summary['notExecuted']), {'F13-pre-issuance', 'L01-second-image',
                         'selected-fail-with-unselected-pass', 'hosted-wrong-issuer',
                         'interrupted-delivery', 'incomplete-cleanup'})
        for change in (dict(integrationStatus='OBSERVED'), dict(notExecuted={}), dict(observed={}),
                       dict(notExecuted={**summary['notExecuted'], 'http':'missing'})):
            with self.assertRaises(ValueError):
                self.validate('fixed', rows, {**summary, **change})

    def test_missing_or_duplicate_case_even_with_consistent_summary(self):
        for profile in ('node', 'java', 'fixed'):
            rows, summary = sample(profile)
            first, *rest = rows
            for invalid in ([], rest, rows + [first], rows + [dict(first, observed='POLICY_REJECTED')]):
                observed = {row['case']:row['observed'] for row in invalid}
                with self.subTest(profile=profile, count=len(invalid)), self.assertRaises(ValueError):
                    self.validate(profile, invalid, dict(summary, observed=observed))

    def test_case_and_summary_must_match_identity(self):
        rows, summary = sample('java')
        for change in (dict(profile='node'), dict(runId=OTHER), dict(digest='sha256:' + '7' * 64)):
            with self.assertRaises(ValueError):
                self.validate('java', rows, {**summary, **change})
            with self.assertRaises(ValueError):
                self.validate('java', [{**rows[0], **change}, *rows[1:]], summary)
        with self.assertRaises(ValueError):
            self.validate('java', rows, dict(summary, candidate='e' * 40))
        with self.assertRaises(ValueError):
            self.validate('java', [dict(rows[0], revision='e' * 40), *rows[1:]], summary)

    def test_induced_failures_require_their_control_even_if_matched(self):
        rows, summary = sample('fixed')
        for name, status in (('registry-unavailable', 'INTEGRATION_ERROR'),
                             ('expected-hash-missing', 'CONFIGURATION_ERROR'),
                             ('omit-results', 'POLICY_REJECTED')):
            self.assertEqual(summary['observed'][name], status)
            for change in (dict(control='unattributed'), dict(control='RBAC'), dict(matched=1),
                           dict(matched=False), dict(observed='NOT_EXECUTED'),
                           dict(expected='ACCEPT', observed='ACCEPT', matched=True)):
                changed = [{**row, **change} if row['case'] == name else row for row in rows]
                observed = {row['case']:row['observed'] for row in changed}
                with self.assertRaises(ValueError):
                    self.validate('fixed', changed, dict(summary, observed=observed))

    def test_interruption_requires_coherent_rejection_details(self):
        rows, summary = sample('fixed')
        row = next(r for r in rows if r['case'] == 'admission-client-interrupted')
        # A late cancellation can outlast the client, up through the first changed scrape.
        row['detail'] = INTERRUPTION.replace('3960', '4170')
        self.validate('fixed', rows, summary)
        for stale in ('', 1, INTERRUPTION.split(' accepted=')[0], INTERRUPTION.replace('Series=3', 'Series=1'),
                      INTERRUPTION.replace('3960', '25000'), INTERRUPTION.replace('none', 'no_error'),
                      INTERRUPTION.replace('clientElapsedMs=4010 ', '').replace('observationElapsedMs', 'elapsedMs'),
                      INTERRUPTION.replace('4010', '3999'), INTERRUPTION.replace('4010', '4171'),
                      INTERRUPTION.replace('3960', '4171'), INTERRUPTION.replace('4170', '25000'),
                      INTERRUPTION.replace('4010', '-1'), INTERRUPTION.replace('3960', 'nan'),
                      INTERRUPTION.replace('4170', 'inf'), INTERRUPTION.replace('4170', '4170.5'),
                      INTERRUPTION.replace('3960', '2100').replace('4170', '2500'),
                      INTERRUPTION.replace('accepted=0', 'accepted=1'), INTERRUPTION.replace('Seconds=25', 'Seconds=21')):
            row['detail'] = stale
            with self.subTest(detail=stale), self.assertRaisesRegex(ValueError, 'interruption counter'):
                self.validate('fixed', rows, summary)
        row['detail'] = INTERRUPTION
        deadline = next(r for r in rows if r['case'] == 'deadline-expired')
        original = deadline['detail']
        for stale in (None, original.replace('True', 'False'), original.replace('25100', '3000'),
                      original.replace('25002', '1'), original.replace('25002', '100000'),
                      original.replace('context deadline exceeded', 'accepted'),
                      original.replace('exit=1 ', 'exit=124 '), original.replace('25 webhook', '10 webhook')):
            deadline['detail'] = stale
            with self.subTest(detail=stale), self.assertRaisesRegex(ValueError, 'positive control'):
                self.validate('fixed', rows, summary)

    def test_draining_is_informational_and_distinct_from_stopped(self):
        rows, summary = sample('fixed')
        row = next(r for r in rows if r['case'] == 'controller-outage')
        row.update(observed='INTEGRATION_ERROR', control='unattributed')
        summary['observed']['controller-outage'] = 'INTEGRATION_ERROR'
        self.validate('fixed', rows, summary)
        row['matched'] = True
        with self.assertRaises(ValueError):
            self.validate('fixed', rows, summary)

    def test_lifecycle_and_kyverno_delivery(self):
        self.assertEqual(contract.validate_lifecycle(receipt()), RUN)
        for change in (dict(mode='candidate'), dict(operation='recovery'), dict(runId='other'),
                       dict(cleanupStatus=1), dict(retentionStatus=1), dict(retained=True),
                       dict(exitStatus=False), dict(functionalExitStatus=1), dict(finishedAt=None)):
            with self.assertRaises(ValueError):
                contract.validate_lifecycle(receipt(**change))
        checks = dict(runId=RUN, engine=SHA, imageDigest=DIGEST, status='PASS', source=SHA,
                      config='7' * 64, stopped=[], completed=contract.DELIVERY_STEPS)
        self.assertEqual(contract.validate_delivery(checks, SHA, RUN), DIGEST)
        for change in (dict(completed=checks['completed'][:-1]), dict(stopped=['admission']),
                       dict(runId=OTHER), dict(engine='5' * 40), dict(imageDigest='latest'), dict(status='ERROR')):
            with self.assertRaises(ValueError):
                contract.validate_delivery({**checks, **change}, SHA, RUN)

    def test_drill_recovery_preserves_initial_failure_and_proves_retirement(self):
        first = receipt(exitStatus=143, functionalExitStatus=143, cleanupStatus=1, retentionStatus=1, retained=True)
        recovered = receipt(operation='recovery', exitStatus=143, functionalExitStatus=143)
        drill = dict(schema='experimental-envelope-retirement/v1', revision=SHA, runId=RUN,
                     status='OBSERVED', functionalExitStatus=143, firstCleanupStatus=1, firstRetentionStatus=1,
                     recoveredCleanupStatus=0, recoveredRetentionStatus=0,
                     retained=False, containersRetired=3, volumesRetired=2)
        self.assertEqual(contract.validate_retirement(drill, SHA, first, recovered), RUN)
        for invalid in (dict(drill, revision='5' * 40), dict(drill, runId=OTHER), dict(drill, containersRetired=2),
                        dict(drill, volumesRetired=False), dict(drill, recoveredRetentionStatus=1)):
            with self.assertRaises(ValueError):
                contract.validate_retirement(invalid, SHA, first, recovered)
        for invalid in (receipt(), dict(recovered, runId=OTHER), dict(recovered, functionalExitStatus=0),
                        dict(recovered, cleanupStatus=1), dict(recovered, retained=True)):
            with self.assertRaises(ValueError):
                contract.validate_retirement(drill, SHA, first, invalid)
        with self.assertRaises(ValueError):
            contract.validate_retirement(drill, SHA, dict(first, retained=False), recovered)


def success(profile):
    lifecycle = receipt()
    fixed = profile in ('fixed', 'kyverno')
    checks = dict(runId=RUN, engine=SHA, imageDigest=DIGEST, status='PASS', source=SHA if fixed else '9'*40,
                  backend='kyverno' if profile == 'kyverno' else 'experimental-envelope',
                  consumer='fixed' if fixed else ('java' if profile == 'java' else 'node')+'-http-consumer/v1',
                  config='7'*64, stopped=[], completed=contract.DELIVERY_STEPS)
    if profile == 'retirement':
        return [receipt(exitStatus=143, functionalExitStatus=143, cleanupStatus=1, retentionStatus=1, retained=True),
                receipt(operation='recovery', exitStatus=143, functionalExitStatus=143),
                dict(schema=contract.DRILL, revision=SHA, runId=RUN, status='OBSERVED', functionalExitStatus=143,
                     firstCleanupStatus=1, firstRetentionStatus=1, recoveredCleanupStatus=0, recoveredRetentionStatus=0,
                     retained=False, containersRetired=3, volumesRetired=2)]
    if profile == 'kyverno':
        return [checks, lifecycle]
    report = dict(schema=contract.PROFILE, profile=profile, fixture=profile, engineSha=SHA,
                  lifecycle={k:lifecycle[k] for k in contract.LIFECYCLE_FIELDS}, producerExit=0,
                  matrixStarted=True, matrixComplete=True, exitStatus=0)
    if profile == 'f13':
        def case(name, observed, control, **details):
            return dict(schema=contract.BEFORE, case=name, observed=observed, control=control, runId=RUN, digest=DIGEST,
                        profile='node', revision=SHA, **details)
        rows = [case('f13-ci', 'MISSING_RESULTS', 'ci-verification-gate', beforeResultsExit=0,
                     authorizedExit=42, inventoryComplete=True, authenticatedPredicates=list(contract.TYPES.values())[:3],
                     stableInventory=True, resultsPresent=False, discovery='referrers-api', classic='MANIFEST_UNKNOWN'),
                case('f13-admission', 'NOT_EXECUTED', 'trusted-preparation', requestSent=False,
                     preparation='CONFIGURATION_ERROR', reason='DELIVERY_STAGE_NOT_ESTABLISHED'),
                case('f13-recovery', 'ACCEPT', 'restricted-actor/admission', authorizedExit=0,
                     authenticatedPredicates=list(contract.TYPES.values()), create='PASS', rollout='PASS', http='PASS',
                     preissuanceAdmission='NO_GO', deployedDigest=DIGEST, partialCatalog='INVALID_CATALOG_IMAGE')]
    elif profile == 'pair':
        second = 'sha256:' + '8'*64
        rows = [dict(schema=contract.PREPARED, initial=DIGEST, replacement=second, runId=RUN, profile='pair', revision=SHA)]
        for name, (expected, control) in contract.PAIR.items():
            rows.append(dict(schema=contract.CASE, case=name, profile=profile, runId=RUN, revision=SHA,
                             digest=DIGEST if name.startswith('l01-initial-') else second,
                             observed=expected, expected=expected, control=control, matched=True))
            if name.endswith('-intact'):
                rows[-1]['detail'] = 'checkpoints=update,pod-dry-run'
    else:
        cases, summary = sample(profile)
        rows = cases + [summary]
        if profile == 'java':
            report['consumerCheck'] = 'PASS'
            report['checkedConsumerCommit'] = checks['source']
            for material, key, date in (('apt','runnerSnapshotRequest','20261109T000000Z'),
                                         ('glibc','runnerGlibcSnapshotRequest','20261224T232803Z'),
                                         ('shadow','runnerShadowSnapshotRequest','20261217T100000Z')):
                report[key] = dict(snapshot=date, resource='noble-security/InRelease', curlExit=0, httpStatus='200')
                rows.append('#7 0.6 Java APT verified material=' + material)
            database = dict(sha256='a'*64, javaSha256='b'*64, updatedAt='2026-12-17T10:00:00.123456789Z',
                            downloadedAt='2026-12-17T10:04:08Z', javaUpdatedAt='2026-12-17T09:00:00+00:00')
            rows.append('Development analysis ' + json.dumps(dict(scanner='trivy', status='PASS', count=0,
                        database=database, findings=[], truncated=False)))
    return [*rows, checks, lifecycle, report]


def serialize(rows):
    for row in rows:
        if isinstance(row, str):
            yield row
        else:
            yield ('' if 'schema' in row else 'Development checks ') + json.dumps(row, separators=(',', ':'))


class ProfileIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.module = matrix.module('profile_ci', FILE.with_name('experimental-envelope-profile.py'))

    def report(self, profile, rows, status=0):
        import tempfile
        from contextlib import redirect_stderr
        import os
        with tempfile.TemporaryDirectory() as work:
            note = Path(work) / 'note'
            lines = list(serialize(rows))
            if status is not None:
                lines.append('Producer exit ' + str(status))
            note.write_text(''.join(profile+' '+line+'\n' for line in lines))
            with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors, \
                    patch.object(self.module, 'git', return_value=SHA), patch.dict(os.environ, GITHUB_SHA=SHA):
                code = self.module.report_ci(note, [profile])
        self.assertTrue(all(len(line.encode()) < 4096 for line in output.getvalue().splitlines()))
        return code, output.getvalue(), errors.getvalue()

    def test_pair_requires_both_rejection_checks_for_each_authorized_digest(self):
        for stage in ('initial', 'replacement'):
            for value in (None, 'checkpoints=update', 'checkpoints=pod-dry-run', 'checkpoints=pod-dry-run,update'):
                rows = success('pair')
                row = next(r for r in rows if r.get('case') == f'l01-{stage}-intact')
                if value is None:
                    del row['detail']
                else:
                    row['detail'] = value
                with self.subTest(stage=stage, value=value):
                    self.assertNotEqual(self.report('pair', rows)[0], 0)

    def test_complete_profiles_and_empty_reports(self):
        for profile in self.module.PROFILES:
            with self.subTest(profile=profile):
                code, output, errors = self.report(profile, success(profile))
                self.assertEqual((code, errors), (0, ''))
                self.assertIn('"integrity":"PASS"', output)
                self.assertEqual('"installedApk"' in output, profile in ('fixed', 'node'))
                self.assertEqual('"nodeDatabaseSha256":"'+'c'*64+'"' in output, profile in ('fixed', 'node'))
                if profile == 'fixed':
                    self.assertIn('"matrixStatus":"PARTIAL"', output)
                    self.assertIn('"admission-client-interrupted":"' + INTERRUPTION + '"', output)
                if profile == 'f13':
                    self.assertIn('"observed":"NOT_EXECUTED"', output)
                self.assertNotEqual(self.report(profile, [], status=None)[0], 0)
                self.assertNotEqual(self.report(profile, [])[0], 0)
                self.assertNotEqual(self.report(profile, success(profile)[1:])[0], 0)

    def test_java_public_check_is_required_and_bounded(self):
        rows = success('java')
        self.assertIn('"consumerCheck":"PASS"', self.report('java', rows)[1])
        del rows[-1]['consumerCheck']
        self.assertNotEqual(self.report('java', rows)[0], 0)
        rows[-1]['consumerCheck'] = 'PASS PRIVATE'
        code, output, _ = self.report('java', rows)
        self.assertNotEqual(code, 0)
        self.assertNotIn('PRIVATE', output)

    def test_java_public_check_reads_only_matching_capture(self):
        import subprocess
        receipt = dict(schema='java-http-consumer/v1', repository='https://example.invalid/envelope-probe-java',
                       binding={'engineCommit': SHA}, commit='9'*40)
        with patch.object(subprocess, 'run') as check:
            check.return_value.stdout = (json.dumps(receipt, indent=2) + '\nTools: PRIVATE\n').encode()
            self.assertEqual(self.module.check_java_consumer(Path('/tmp'), SHA), receipt['commit'])
            for change in (dict(repository='PRIVATE'), dict(binding={'engineCommit':'1'*40}), dict(commit='PRIVATE')):
                check.return_value.stdout = json.dumps({**receipt, **change}).encode()
                with self.assertRaisesRegex(ValueError, '^Public Java consumer check failed$'):
                    self.module.check_java_consumer(Path('/tmp'), SHA)

    def test_java_public_check_commits_must_match_delivery(self):
        rows = success('java')
        self.assertIn('"checkedConsumerCommit":"' + rows[-3]['source'] + '"', self.report('java', rows)[1])
        del rows[-1]['checkedConsumerCommit']
        self.assertNotEqual(self.report('java', rows)[0], 0)
        for value in (SHA, 'PRIVATE'):
            rows[-1]['checkedConsumerCommit'] = value
            code, output, errors = self.report('java', rows)
            self.assertNotEqual(code, 0)
            self.assertNotIn('PRIVATE', output + errors)

    def test_java_public_check_failure_stops_before_delivery_without_raw_output(self):
        from contextlib import redirect_stderr
        import subprocess
        for failure in (subprocess.CalledProcessError(1, 'PRIVATE'), subprocess.TimeoutExpired('PRIVATE', 90)):
            with patch('sys.argv', ['profile', 'java']), patch.object(self.module, 'git', return_value=SHA), \
                    patch.object(self.module, 'prepare'), patch.object(self.module, 'supervise') as run, \
                    patch.object(subprocess, 'run', side_effect=failure), redirect_stdout(io.StringIO()) as out, \
                    redirect_stderr(io.StringIO()) as errors:
                status = self.module.main()
            run.assert_not_called()
            self.assertNotEqual(status, 0)
            self.assertNotIn('PRIVATE', errors.getvalue() + out.getvalue())
            report = json.loads(out.getvalue())
            self.assertEqual(report['admissionMatrix'], 'NOT_EXECUTED')
            code, output, _ = self.report('java', [report], status=status)
            self.assertNotEqual(code, 0)
            self.assertIn('"consumerCheck":"ERROR"', output)

    def test_java_shadow_diagnostics_are_required_and_bounded(self):
        message = 'Java APT diagnostic phase=index exit=100 cause=http-503 attempt=1/2 material=shadow'
        self.assertEqual(self.module.public_diagnostic('#9 0.1 ' + message), message)
        rows = success('java')
        rows[-1]['runnerShadowSnapshotRequest']['extra'] = 'PRIVATE'
        rows.insert(0, message + ' PRIVATE')
        code, output, _ = self.report('java', rows)
        self.assertEqual(code, 0)
        for token in ('runnerShadowSnapshotRequest', 'Java APT verified material=shadow', 'javaSecurity',
                      'installedDeb', 'javaSha256', 'downloadedAt'):
            self.assertIn(token, output)
        self.assertNotIn('PRIVATE', output)
        for token in ('verified material=shadow', 'Development analysis '):
            self.assertNotEqual(self.report('java', [r for r in rows if token not in str(r)])[0], 0)
        for valid, invalid in (('material=shadow', 'material=shadow PRIVATE'), ('"a'+'a'*63+'"', '"PRIVATE"'),
                               ('2026-12-17T10:04:08Z', '2026-12-17T10:04:08Z PRIVATE')):
            bad = [r.replace(valid, invalid) if isinstance(r, str) else r for r in rows]
            code, output, _ = self.report('java', bad)
            self.assertNotEqual(code, 0)
            self.assertNotIn('PRIVATE', output)
        request = rows[-1].pop('runnerShadowSnapshotRequest')
        self.assertNotEqual(self.report('java', rows)[0], 0)
        for change in (dict(snapshot='20261210T150000Z'), dict(curlExit=False),
                       dict(httpStatus='200 PRIVATE'), dict(resource='PRIVATE')):
            rows[-1]['runnerShadowSnapshotRequest'] = dict(request, **change)
            code, output, _ = self.report('java', rows)
            self.assertNotEqual(code, 0)
            self.assertNotIn('PRIVATE', output)

    def test_node_preflight_uses_the_declared_base_and_direct_arguments_without_disclosing_output(self):
        import subprocess
        image, = [line.split('=', 1)[1] for line in (matrix.ROOT/'implementation/versions.env').read_text().splitlines()
                  if line.startswith('SERVICE_NODE_IMAGE=')]
        for code, text, expected in (
                (0, 'e45bcfae: Verifying Checksum\nOK: 14 MiB in 21 packages', 'resolved'),
                (4, 'e45bcfae: Verifying Checksum\nWARNING: fetching main: checksum mismatch', 'index-integrity'),
                (0, 'Downloaded 500 KiB', 'resolved'),
                (0, 'OK: 429 packages in 23 MiB', 'resolved'),
                (0, 'Downloaded 408 502 503 504 bytes', 'resolved'),
                (4, 'HTTP 500 Internal Server Error', 'transport'),
                (4, 'HTTP 429 Too Many Requests', 'transport'),
                (4, 'HTTP/1.1 503 Service Unavailable', 'transport'),
                (4, 'Downloaded 500 KiB, checksum mismatch', 'index-integrity'),
                (0, 'OK', 'resolved'), (81, '', 'architecture'), (82, '', 'repository'),
                (4, 'ERROR: unable to select packages:\n  busybox-1.37.0-r35:\n'
                    '    breaks: world[busybox=1.37.0-r34]', 'pin-unavailable'),
                (4, 'ERROR: unable to select packages: conflicting constraints', 'dependency-conflict'),
                (4, 'WARNING: fetching main: UNTRUSTED signature\nunable to select packages', 'index-integrity'),
                (4, 'WARNING: fetching main: temporary error\nbreaks: world[ssl_client=1.37.0-r34]', 'transport'),
                (4, 'WARNING: fetching main: v2 index format error', 'index-integrity'),
                (4, 'WARNING: fetching main: ADB signature block error', 'index-integrity'),
                (4, 'WARNING: fetching main: file format is invalid or inconsistent', 'index-integrity'),
                (4, 'WARNING: fetching main: DNS: transient error (try again later)', 'transport'),
                (4, 'WARNING: fetching main: HTTP 500: Internal Server Error', 'transport'),
                (4, 'WARNING: fetching main: Permission denied', 'repository'),
                (125, 'docker run failed', 'unattributed')):
            result = subprocess.CompletedProcess([], code, '', text + '\n::notice::PRIVATE')
            with self.subTest(expected=expected), redirect_stdout(io.StringIO()) as output, \
                    patch.object(self.module.subprocess, 'run', side_effect=[
                        result, subprocess.CompletedProcess([], 0, '', '')]) as run:
                self.assertEqual(self.module.check_apk(), int(code != 0))
                self.assertIn(f'result={expected} exit={code}', output.getvalue())
                self.assertNotIn('PRIVATE', output.getvalue())
        args, listing = [call.args[0] for call in run.call_args_list]
        self.assertIn('label=' + args[args.index('--label') + 1], listing)
        self.assertIn(image, args)
        self.assertIn('--rm', args)
        self.assertIn('--quiet', args)
        self.assertIn('--read-only', args)
        self.assertEqual(args[args.index('--platform') + 1], 'linux/amd64')
        self.assertIn('--no-cache --simulate --upgrade "$@"', args[args.index('-ec') + 1])
        self.assertNotIn('--allow-untrusted', ' '.join(args))
        self.assertCountEqual(args[args.index('package-check')+1:], ['busybox=1.37.0-r34', 'busybox-binsh=1.37.0-r34',
                              'ssl_client=1.37.0-r34', 'libcrypto3=3.5.10-r0', 'libssl3=3.5.10-r0'])

    def test_node_preflight_blocks_on_unconfirmed_retirement(self):
        import subprocess
        for result in (subprocess.CompletedProcess([], 0, 'OK', ''), subprocess.TimeoutExpired('docker', 150)):
            with patch.object(self.module.subprocess, 'run', side_effect=[result, OSError('PRIVATE')]), \
                    redirect_stdout(io.StringIO()) as output:
                self.assertEqual(self.module.check_apk(), 1)
                self.assertIn('cleanup', output.getvalue())
                self.assertNotIn('PRIVATE', output.getvalue())

    def test_shadow_probe_uses_exact_reviewed_https_snapshot(self):
        import subprocess
        with patch.object(self.module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '200', 'PRIVATE')) as run:
            result = self.module.java_snapshot_status('shadow')
        self.assertEqual(run.call_args.args[0][-1],
                         'https://snapshot.ubuntu.com/ubuntu/20261217T100000Z/dists/noble-security/InRelease')
        self.assertEqual(result, success('java')[-1]['runnerShadowSnapshotRequest'])
        with self.assertRaises(ValueError):
            self.module.java_snapshot_status('untrusted')

    def test_no_success_from_started_marker_or_repeated_cases(self):
        for profile in ('pair','f13'):
            rows = success(profile)
            for mixed in (rows[-3:], rows[:1]+rows[2:], [*rows, rows[1]], [*rows, dict(rows[1], control='other')],
                          [*rows, '{"schema":"experimental-envelope-admission-case/v1",'],
                          [*rows, json.dumps(rows[1], sort_keys=True)],
                          [*rows, rows[-1]], [*rows, rows[-2]], [*rows, rows[-3]]):
                code, output, errors = self.report(profile, mixed)
                self.assertNotEqual(code, 0)
                self.assertIn('"integrity":"ERROR"', output)
                self.assertIn('integrity error', errors)

    def test_revision_and_oracle_mismatches(self):
        for profile in ('pair', 'f13'):
            rows = success(profile)
            for index, changes in (
                (1, [dict(profile='java'), dict(revision='9'*40), dict(runId=OTHER), dict(digest='sha256:'+'5'*64),
                     dict(observed='POLICY_REJECTED'), dict(control='other')]),
                (-1, [dict(matrixComplete=False), dict(engineSha='9'*40), dict(lifecycle=dict(rows[-1]['lifecycle'],runId=OTHER)),
                      dict(exitStatus=1), dict(producerExit=1), dict(profile='java'), dict(integrity='ERROR'),
                      dict(admissionMatrix='NOT_EXECUTED'), dict(missingObservations=['case'])]),
                (-2, [dict(cleanupStatus=1), dict(retentionStatus=1), dict(retained=True), dict(functionalExitStatus=1)]),
                (-3, [dict(engine='9'*40), dict(runId=OTHER), dict(backend='kyverno'), dict(consumer='fixed')]),
            ):
                for change in changes:
                    with self.subTest(profile=profile, change=change):
                        invalid = list(rows)
                        invalid[index] = dict(rows[index], **change)
                        self.assertNotEqual(self.report(profile, invalid)[0], 0)
        rows = success('f13')
        for index, changes in (
            (0, [dict(beforeResultsExit=False), dict(authorizedExit=0), dict(inventoryComplete=False),
                 dict(authenticatedPredicates=['other']*3), dict(stableInventory=False), dict(resultsPresent=True),
                 dict(discovery='unknown'), dict(classic='FORBIDDEN')]),
            (1, [dict(requestSent=True), dict(reason='network'), dict(preparation='POLICY_REJECTED')]),
            (2, [dict(authorizedExit=42), dict(authenticatedPredicates=rows[0]['authenticatedPredicates']),
                 dict(create='FAIL'), dict(rollout='FAIL'), dict(deployedDigest='sha256:'+'2'*64),
                 dict(http='FAIL'), dict(preissuanceAdmission='GO')]),
        ):
            for change in changes:
                invalid = list(rows)
                invalid[index] = dict(rows[index], **change)
                self.assertNotEqual(self.report('f13', invalid)[0], 0, change)

    def test_pair_requires_each_phase_and_matching_prepared_digests(self):
        rows = success('pair')
        self.assertEqual(len(contract.PAIR), 9)
        for index, row in enumerate(rows[:-3]):
            self.assertNotEqual(self.report('pair', rows[:index]+rows[index+1:])[0], 0)
            for change in ([dict(initial='latest'), dict(replacement=DIGEST)] if not index else
                           [dict(matched=1), dict(control='unattributed'), dict(expected='INTEGRATION_ERROR'),
                            dict(digest=DIGEST if row['digest'] != DIGEST else rows[0]['replacement'])]):
                invalid = list(rows)
                invalid[index] = dict(row, **change)
                self.assertNotEqual(self.report('pair', invalid)[0], 0, row)

    def test_first_producer_error_survives_partial_or_malformed_diagnostics(self):
        rows = [dict(success('f13')[0], discovery='PRIVATE'*570), 'F13 integration error: recovery transport failure',
                '{"schema":"experimental-envelope-f13/v1","PRIVATE":']
        code, output, errors = self.report('f13', rows, 27)
        self.assertEqual((code, errors), (27, ''))
        self.assertIn('recovery transport failure', output)
        self.assertIn('"missingObservations":["f13-admission","f13-recovery"]', output)
        self.assertNotIn('PRIVATE', output)

    def test_supervisor_verifies_the_stream_even_when_producer_exits_zero(self):
        import tempfile
        from contextlib import redirect_stderr
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / 'run-id').write_text(RUN)
            for profile in ('f13','pair','node','fixed','java'):
                rows = success(profile)
                attempts = [(rows[:-1], 0, 0), (rows[-3:-1], 0, 1), (rows[-3:-1], 17, 17), (rows[:-1], 27, 27)]
                if profile == 'java':
                    attempts.append(([*rows[:-3], dict(rows[-3], source=SHA), rows[-2]], 0, 1))
                for records, code, expected in attempts:
                    proc = Mock()
                    proc.wait.return_value = code
                    proc.stdout = io.BytesIO(('\n'.join(serialize(records))+'\n').encode())
                    report = dict(engineSha=SHA, matrixComplete=False)
                    if profile == 'java':
                        report.update(consumerCheck='PASS', checkedConsumerCommit=rows[-3]['source'])
                    with patch.object(self.module, 'ENGINE', work), patch.object(self.module.subprocess, 'Popen') as popen, \
                            redirect_stdout(Mock()), redirect_stderr(io.StringIO()):
                        popen.return_value.__enter__.return_value = proc
                        self.assertEqual(self.module.supervise(profile, work, report), expected, report)
                    self.assertEqual(report['matrixComplete'], expected == 0)

    def test_workflow_filter_keeps_duplicate_even_when_schema_is_not_the_first_key(self):
        import subprocess
        import tempfile
        workflow = (matrix.ROOT / '.github/workflows/experimental-envelope.yml').read_text()
        capture = workflow.split("""awk -v note="$note" -v profile="$profile" '""", 1)[1].split("' || result=$?", 1)[0]
        with tempfile.TemporaryDirectory() as work:
            for profile in ('pair','f13','fixed','node','java'):
                note = Path(work) / profile
                rows = success(profile)
                duplicate = json.dumps(rows[1], sort_keys=True)
                lines = ['Error: omitted']*40 + list(serialize(rows)) + [duplicate]
                subprocess.run(['awk','-v','profile='+profile,'-v','note='+str(note),capture],
                               input='\n'.join(lines),text=True,check=True)
                received = note.read_text().splitlines()
                self.assertEqual(received[-1], profile+' '+duplicate)
                data = contract.Observations(profile)
                for line in received[:-1]:
                    data.add(line.split(' ', 1)[1])
                self.assertEqual(data.validate(SHA, supervisor=True), RUN)
                data.add(duplicate)
                with self.assertRaisesRegex(ValueError, 'Duplicate'):
                    data.validate(SHA, supervisor=True)

    def test_real_development_check_serializer_matches_the_python_contract(self):
        import os
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as work:
            state = Path(work) / RUN
            state.mkdir()
            (state/'state.json').write_text(json.dumps(dict(profile='delivery-v1', digest=DIGEST,
                                                            sourceCommit=SHA, configurationSha256='7'*64)))
            steps = dict.fromkeys(contract.DELIVERY_STEPS, dict(status='PASS'))
            (state/'delivery-steps.json').write_text(json.dumps(steps))
            output = subprocess.check_output(['node', str(matrix.ROOT/'src/contracts.mjs'), 'delivery-result',
                    str(state), '0', '0', 'kyverno'], text=True, env=dict(os.environ, GP_RUN_STATE=str(state),
                                                                      GP_RUN_MODE='development'))
            records = contract.Observations('kyverno')
            records.add(output)
            records.add(json.dumps(receipt()))
            self.assertEqual(records.validate(SHA), RUN)
            records.one('checks')['backend'] = 'experimental-envelope'
            with self.assertRaisesRegex(ValueError, 'backend'):
                records.validate(SHA)
