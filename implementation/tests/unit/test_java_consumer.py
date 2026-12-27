"""Synthetic reports/SQLite/containers; no genuine scanner or integration claim."""
import importlib.util
import contextlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import errno
import sys
import hashlib
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]

def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/'src'/name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

R = load('java-test-reports.py')
D = load('vulnerability-database.py')
J = load('java-tests.py')

class WorkRecovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gp-java-work-test-')
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name)
        self.receipt = J.lifecycle.create(self.parent, 'delivery', 'development')
        self.output = Path(self.receipt['stateDirectory'])

    def work(self, parent=None):
        work = Path(tempfile.mkdtemp(prefix='gp-java-test-', dir=parent or J.work_parent(self.output)))
        self.addCleanup(J.shutil.rmtree, work, ignore_errors=True)
        info = work.stat()
        (self.output/'java-test-work.json').write_text(json.dumps({'path':str(work),'device':info.st_dev,'inode':info.st_ino}))
        return work

    def test_work_is_contained_in_validated_private_storage(self):
        with patch.dict(os.environ, {'GP_RUN_PRIVATE':'/untrusted/environment'}):
            self.assertEqual(J.work_parent(self.output), Path(self.receipt['privateDirectory']))
        receipt = self.output/'evidence-lifecycle.json'
        contents = receipt.read_bytes(); receipt.unlink()
        foreign = self.parent/'foreign.json'; foreign.write_bytes(contents)
        receipt.symlink_to(foreign)
        with self.assertRaises((ValueError, OSError)):
            J.work_parent(self.output)

    def test_recorded_work_retires_after_container_cleanup_without_following_links(self):
        work = self.work()
        sentinel = self.parent/'sentinel'; sentinel.write_text('must survive')
        (work/'external').symlink_to(sentinel)
        def cleanup(output):
            self.assertTrue(work.exists())
        with patch.object(J, 'cleanup', side_effect=cleanup) as retired:
            J.cleanup_work(self.output)
            retired.assert_called_once_with(self.output)
        self.assertFalse(work.exists())
        self.assertEqual(sentinel.read_text(), 'must survive')

    def test_old_external_work_has_explicit_identity_checked_recovery(self):
        work = self.work(Path(tempfile.gettempdir()).resolve())
        with patch.object(J, 'cleanup'):
            J.cleanup_work(self.output)
            J.cleanup_work(self.output)
        self.assertFalse(work.exists())

    def test_failed_producer_retirement_or_replaced_work_keeps_recovery(self):
        work = self.work()
        with patch.object(J, 'cleanup', side_effect=ValueError('live producer')):
            with self.assertRaisesRegex(ValueError, 'live producer'):
                J.cleanup_work(self.output)
        self.assertTrue(work.exists())
        receipt = json.loads((self.output/'java-test-work.json').read_text())
        receipt['inode'] += 1
        (self.output/'java-test-work.json').write_text(json.dumps(receipt))
        with patch.object(J, 'cleanup'):
            with self.assertRaisesRegex(ValueError, 'identity changed'):
                J.cleanup_work(self.output)
        self.assertTrue(work.exists())

class MavenLoopback(unittest.TestCase):
    transport = load('../implementation/tests/integration/maven-resolution.py')

    def test_programmed_waits_distinguish_backoff_from_scheduling_delays(self):
        check = self.transport.check_waits
        check('persistent', [4010, 4100], (2000, 4000), [2000, 4000])
        check('502', [13], (0,), [])
        check('date', [5432], (6000,), [5420])
        for case, observed, expected, programmed in (
                ('502', [2000], (0,), [2000]),
                ('persistent', [4000, 4000], (2000, 4000), [4000, 4000]),
                ('seconds', [4000], (3000,), [4000]),
                ('recover', [2000], (2000,), []),
                ('date', [5010], (6000,), [2000]),
                ('recover', [120], (2000,), [2000])):
            with self.subTest(case=case), self.assertRaises(SystemExit):
                check(case, observed, expected, programmed)
        with self.assertRaisesRegex(SystemExit, 'INCONCLUSIVE'):
            check('502', [2000], (0,), [])

    def test_first_batch_timeout_is_bounded_and_inconclusive(self):
        from unittest.mock import Mock
        with self.transport.Site('graph-original', {}, (), None) as site:
            gate = site.gates['pom']
            request = Mock(server=site, path='/lab/item0/1/item0-1.pom')
            with patch.object(gate, 'wait', return_value=False) as wait, patch('time.sleep'):
                self.transport.Handler.do_GET(request)
            wait.assert_called_once_with(timeout=2)
            self.assertTrue(site.inconclusive)
            self.assertTrue(gate.is_set())
            self.assertEqual(site.active, 0)


class ResolverTelemetry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = load('../implementation/tests/integration/maven-telemetry.py')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.channel = self.t.Channel(self.root)
        self.addCleanup(self.channel.close)
        self.path = self.root / self.t.NAME
        self.key = self.path.read_bytes()

    def frame(self, *, window=1000, peak=1, corrupt=0, status=(0, 0, 0),
              pom=(1, 0, 1, 0, 7, 0), jar=(0,)*6, key=None):
        import hmac
        data = self.t.FRAME.pack(b'GPM1', window, peak, corrupt, *status, *pom, *jar, *([0]*12))
        return data + hmac.digest(key or self.key, data, 'sha256')

    def test_explicit_failure_and_recovered_bytes_are_distinct_from_http(self):
        self.path.write_bytes(self.frame(status=(1, 0, 0), pom=(2, 1, 1, 0, 7, 0)))
        sample = self.channel.read()
        self.assertEqual(sample['terminalHttp'], {'429': 1, '5xx': 0, 'other': 0})
        self.assertEqual(sample['progressBytes'], 7)
        self.assertEqual(sample['failedBytes'], 0)
        self.assertEqual(sample['failed'], 1)
        self.assertEqual(sample['windowNs'], 1000)
        self.assertIsNone(sample['http']['requests'])
        self.assertIsNone(sample['http']['retries'])
        self.assertIsNone(sample['byKind']['checksum'])
        with self.assertRaises(ValueError):
            self.channel.read()

    def test_empty_observation_differs_from_missing_and_zero_duration(self):
        t = self.t
        empty = dict(window=0, peak=0, pom=(0,)*6)
        self.assertIsNone(self.channel.read())
        for fields, duration in ((empty, None), (dict(window=0), 0)):
            data = self.frame(**fields)
            sample = t.decode(data, self.key)
            self.assertEqual(sample['windowNs'], duration)
            self.assertEqual(sample['initiated'], int(duration is not None))
        self.assertEqual(t.decode(self.frame(pom=(1, 1, 1, 0, 5, 5)), self.key)['failedBytes'], 5)
        server = self.frame(status=(0, 1, 0), pom=(1, 1, 0, 0, 0, 0))
        self.assertEqual(t.decode(server, self.key)['terminalHttp']['5xx'], 1)

    def test_mixed_truncated_duplicate_and_injected_data(self):
        data = self.frame()
        for bad in (data[:-1], data * 2, data + b'\n::notice::PRIVATE', self.frame(key=b'x'*32),
                    b'x'*5000, self.frame(peak=2), self.frame(window=901_000_000_000),
                    self.frame(status=(0, 1, 0)), self.frame(corrupt=1),
                    self.frame(corrupt=1, pom=(2, 1, 1, 0, 7, 0)),
                    self.frame(pom=(1, 2, 1, 0, 0, 0)), self.frame(pom=(1, 0, 0, 0, 1, 0)),
                    self.frame(pom=(1, 1, 1, 0, 3, 4)), self.frame(pom=(1, 1, 0, 0, 3, 3)),
                    self.frame(pom=(1, 0, 2, 1, 3, 0)), self.frame(pom=(1, 0, 1, 0, 1 << 60, 0))):
            with self.assertRaises(ValueError):
                self.t.decode(bad, self.key)

    def test_strict_connector_allows_one_checksum_reread_per_started_transfer(self):
        for row in ((1, 0, 2, 1, 7, 0), (1, 1, 2, 1, 7, 7), (1, 1, 1, 0, 7, 7)):
            sample = self.t.decode(self.frame(corrupt=1, pom=row), self.key)
            self.assertEqual(sample['restarts'], row[3])
        for pom, jar in (
                ((1, 0, 3, 2, 7, 0), (0,)*6),  # Two rereads on one transfer.
                ((1, 1, 2, 1, 7, 7), (0,)*6),  # A second corruption on that transfer.
                ((1, 0, 3, 2, 7, 0), (1, 0, 1, 0, 1, 0)),  # Another kind cannot lend capacity.
                ((1, 1, 2, 1, 7, 7), (1, 0, 1, 0, 1, 0))):
            with self.subTest(pom=pom, jar=jar), self.assertRaises(ValueError):
                self.t.decode(self.frame(corrupt=2, pom=pom, jar=jar), self.key)

    def test_replacement_deletion_and_links_are_never_adopted(self):
        self.path.write_bytes(self.frame())
        other = self.root / 'other'
        self.path.rename(other)
        self.path.symlink_to(other)
        with self.assertRaises(ValueError):
            self.channel.read()
        self.assertEqual(other.read_bytes(), self.frame())
        for name in ('remove', 'replace', 'link'):
            root = self.root / name
            root.mkdir()
            with self.t.Channel(root) as channel:
                path = root / self.t.NAME
                path.write_bytes(self.frame(key=path.read_bytes()))
                if name == 'link':
                    os.link(path, root / 'alias')
                else:
                    value = path.read_bytes()
                    path.unlink()
                    if name == 'replace':
                        path.write_bytes(value)
                with self.assertRaises(ValueError):
                    channel.read()

    def test_resolver_contrast_rejects_missing_inflated_and_misattributed_progress(self):
        module = MavenLoopback.transport
        sample = self.t.decode(self.frame(), self.key)
        counts = dict(bodyBytes=47, byKind=dict(pom=dict(bodyBytes=7), checksum=dict(bodyBytes=40)))
        module.check_meter('immediate', sample, counts, 1)
        for bad in (None, dict(sample, progressBytes=47), dict(sample, initiated=2),
                    dict(sample, byKind={**sample['byKind'], 'jar': sample['byKind']['pom']})):
            with self.assertRaises(SystemExit):
                module.check_meter('immediate', bad, counts, 1)

    def test_preexisting_channel_refused_and_descriptor_retired(self):
        with self.assertRaises(FileExistsError):
            self.t.Channel(self.root)
        fd = self.channel.fd
        self.channel.close()
        with self.assertRaises(OSError):
            os.fstat(fd)


class ResolverCI(unittest.TestCase):
    t = load('../implementation/tests/integration/maven-telemetry.py')
    env = dict(GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='pull_request', GITHUB_JOB='tests',
               GITHUB_RUN_ID='1234', GITHUB_RUN_ATTEMPT='2', GITHUB_SHA='a'*40, GP_PR_HEAD='b'*40)

    def test_exact_host_identity_and_scope(self):
        identity = self.t.identity(self.env)
        self.assertEqual(identity['revision'], 'a'*40)
        self.assertEqual(identity['head'], 'b'*40)
        self.assertEqual(identity['ciRunAttempt'], '2')
        push = self.t.identity(dict(self.env, GITHUB_EVENT_NAME='push', GP_PR_HEAD=''))
        self.assertEqual(push['head'], push['revision'])
        self.assertNotEqual(push['event'], identity['event'])
        for changes in (dict(GITHUB_JOB='producer'), dict(GITHUB_RUN_ID='012'), dict(GITHUB_RUN_ATTEMPT=''),
                        dict(GITHUB_EVENT_NAME='workflow_dispatch'), dict(GITHUB_ACTIONS='false'),
                        dict(GITHUB_SHA='a'*40+'\n::notice::PRIVATE'), dict(GP_PR_HEAD=''),
                        dict(GITHUB_EVENT_NAME='push'), dict(GP_PR_HEAD='a'*40),
                        dict(GITHUB_SHA='0'*40), dict(GP_PR_HEAD='0'*40)):
            self.assertIsNone(self.t.identity({**self.env, **changes}))

    def test_missing_and_cancelled_are_distinct_and_not_counted_twice(self):
        for category, expected in [('interrupted', 'CANCELLED'), ('preparation-failure', 'UNAVAILABLE')]:
            meter = self.t.Meter(self.env)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                for _ in range(2):
                    meter.publish(dict(category=category, reason='\n::error::PRIVATE', processExitCode=None))
            self.assertNotIn('PRIVATE', out.getvalue())
            self.assertEqual(out.getvalue().count('::notice '), 1)
            notice = json.loads(out.getvalue().split('::')[-1])
            self.assertEqual(notice['status'], expected)
            self.assertIsNone(notice['transfers'])

    def test_compile_fallback_executes_the_original_arguments_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            # No compiler is available on this synthetic PATH. The consumer must still execute.
            stub = root/'mvn'
            stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\nexit 9\n')
            stub.chmod(0o700)
            meter = self.t.Meter(self.env)
            try:
                prefix = meter.prepare(root)
                self.assertEqual((root / 'ResolverMeter.java').read_bytes(),
                                 (ROOT/'implementation/tests/integration/ResolverMeter.java').read_bytes())
                command = [arg.replace('/work/', d + '/').replace('/tmp/gp-meter', d + '/classes') for arg in prefix]
                result = subprocess.run([*command, 'mvn', *J.MAVEN_ARGS, 'verify'], env=dict(PATH=d),
                                        cwd=d, capture_output=True, timeout=5, text=True)
                self.assertEqual(result.returncode, 9)
                self.assertEqual(result.stdout.splitlines(), [*J.MAVEN_ARGS, 'verify'])
                self.assertEqual(result.stderr, '')
            finally:
                meter.capture(True)
            self.assertIsNone(meter.transfers)

    def test_make_failure_before_maven_keeps_both_diagnostics(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'python3').symlink_to(sys.executable)
            docker = root/'docker'
            docker.write_text('#!/bin/sh\necho "::notice::PRIVATE" >&2\nexit 1\n')
            docker.chmod(0o700)
            output = root / 'service'
            cmd = [shutil.which('make', path=os.defpath), '-C', str(ROOT/'implementation'), 'test-java',
                   'JAVA_TEST_OUTPUT=' + str(output), '--silent', '--no-print-directory']
            result = subprocess.run(cmd, env=dict(self.env, PATH=d, GP_RESOLVER_TELEMETRY='1'),
                                    text=True, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn('PRIVATE', result.stdout + result.stderr)
            self.assertEqual(result.stdout.count('::error title=Java test summary::'), 1)
            line, = [line for line in result.stdout.splitlines() if line.startswith('::notice ')]
            record = json.loads(line.split('::')[-1])
            self.assertEqual((record['status'], record['reason']), ('UNAVAILABLE', 'before-maven'))
            self.assertIsNone(record['transfers'])

    def test_workflow_opt_in_is_confined_to_one_step(self):
        ci = (ROOT/'.github/workflows/ci.yml').read_text()
        positive = ci.split('name: Run bounded Java service tests')[1].split('- name:')[0]
        self.assertIn('GP_RESOLVER_TELEMETRY:', positive)
        self.assertIn('github.event.pull_request.head.sha', positive)
        self.assertEqual(ci.count('GP_RESOLVER_TELEMETRY:'), 1)


class MavenTraffic(unittest.TestCase):
    """Only fixed loopback fixtures, never an upstream repository."""
    m = MavenLoopback.transport

    def request(self, site, path, sends=None, broken_headers=False):
        from unittest.mock import Mock
        handler = Mock(server=site, path=path)
        handler.connection.send.side_effect = sends or (lambda data: len(data))
        if broken_headers:
            handler.end_headers.side_effect = BrokenPipeError('PRIVATE')
        self.m.Handler.do_GET(handler)
        return handler

    def test_partial_writes_are_charged_without_publishing_a_success(self):
        with self.m.Site('immediate', self.m.FILES, (), None) as site:
            self.request(site, self.m.PARENT, [2, 5, BrokenPipeError('PRIVATE')])
            summary = self.m.traffic(site)
            self.assertEqual(summary['bodyBytes'], 7)
            self.assertEqual(summary['partialBytes'], 7)
            self.assertEqual(summary['matchedBytes'], 0)
            self.assertEqual(summary['status'], {200: 1})
            self.assertIsNone(summary['windowMs'])
            self.assertTrue(site.failed)
            self.assertNotIn('PRIVATE', json.dumps(summary))

    def test_header_failure_and_no_http_are_not_zero_duration_samples(self):
        with self.m.Site('tls', self.m.FILES, (), None) as site:
            empty = self.m.traffic(site)
            self.assertIsNone(empty['windowMs'])
            self.assertEqual(empty['unanswered'], 0)
            self.request(site, self.m.PARENT, broken_headers=True)
            result = self.m.traffic(site)
            self.assertEqual(result['unanswered'], 1)
            self.assertEqual(result['status'], {})
            self.assertTrue(site.failed)
        with self.m.Site('timeout', self.m.FILES, (), None) as site, patch('time.sleep'):
            self.request(site, self.m.PARENT)
            self.assertEqual(self.m.traffic(site)['unanswered'], 1)
            self.assertIsNone(self.m.traffic(site)['windowMs'])
            self.assertFalse(site.failed)

    def test_errors_and_bad_checksums_do_not_become_valid_bytes(self):
        with self.m.Site('mismatch', self.m.FILES, (429,), None) as site:
            for path in (self.m.PARENT, self.m.PARENT, self.m.PARENT + '.sha1'):
                self.request(site, path)
            observed = self.m.traffic(site)
            self.assertEqual(observed['status'], {429: 1, 200: 2})
            size = len(self.m.FILES[self.m.PARENT])
            self.assertEqual(observed['matchedBytes'], size)
            self.assertEqual(observed['bodyBytes'], size + 40)
            self.assertEqual(observed['byKind']['checksum']['matchedBytes'], 0)
            self.assertEqual(observed['byKind']['pom']['requests'], 2)
            self.assertNotIn('/lab/', json.dumps(observed))

    def test_real_loopback_writes_cover_original_and_checksum(self):
        import http.client
        with self.m.Site('immediate', self.m.FILES, (), None) as site:
            worker = site.start(None)
            received = 0
            for path in (self.m.PARENT, self.m.PARENT + '.sha1'):
                connection = http.client.HTTPConnection('127.0.0.1', site.server_port, timeout=3)
                with contextlib.closing(connection):
                    connection.request('GET', path)
                    response = connection.getresponse()
                    received += len(response.read())
        self.assertFalse(worker.is_alive())
        measured = self.m.traffic(site)
        self.assertEqual(measured['status'], {200: 2})
        self.assertEqual(measured['bodyBytes'], received)
        self.assertEqual(measured['matchedBytes'], received)
        self.assertIsNotNone(measured['windowMs'])

    def test_incomplete_measurement_fails_closed(self):
        with self.m.Site('immediate', self.m.FILES, (), None) as site:
            site.requests.append((self.m.PARENT, 0))
            with self.assertRaises(SystemExit):
                self.m.traffic(site)

    def test_graph_coverage_and_no_credit_for_error_payloads(self):
        _, files = self.m.graph()
        with self.m.Site('plain', files, (), None) as site:
            for path in files:
                self.request(site, path)
                self.request(site, path + '.sha1')
            metrics = self.m.traffic(site)
            self.assertEqual(metrics['bodyBytes'], sum(map(len, files.values())) + 26 * 40)
            self.assertEqual(metrics['bodyBytes'], metrics['matchedBytes'])
            self.assertEqual({k: v['requests'] for k, v in metrics['byKind'].items()},
                             dict(pom=9, metadata=8, jar=9, checksum=26))
        from unittest.mock import Mock
        with self.m.Site('plain', {}, (), None) as site:
            site.requests.append((self.m.PARENT, 0))
            handler = Mock(server=site, path=self.m.PARENT)
            handler.connection.send.side_effect = [3, 4]
            self.m.respond(handler, 1, 503, b'PRIVATE')
            metrics = self.m.traffic(site)
            self.assertEqual((metrics['bodyBytes'], metrics['matchedBytes']), (7, 0))
            self.assertNotIn('PRIVATE', json.dumps(metrics))

    def test_job_totals_reject_dropped_or_duplicate_cases(self):
        with self.m.Site('plain', self.m.FILES, (), None) as site:
            self.request(site, self.m.PARENT)
            row = self.m.traffic(site)
        cases = [dict(case=name, requests=1, repeated=0, statusRetries=0, traffic=row)
                 for name in self.m.SUITE]
        total = self.m.job_totals(cases)
        self.assertEqual(self.m.job_totals(iter(cases)), total)
        self.assertEqual(total['requests'], 20)
        self.assertEqual(total['bodyBytes'], 20 * len(self.m.FILES[self.m.PARENT]))
        for bad in (cases[:-1], cases[:-1] + cases[:1], cases + cases[:1]):
            with self.assertRaises(SystemExit):
                self.m.job_totals(bad)

        for changes in (dict(matchedBytes=total['bodyBytes'] + 1), dict(partialBytes=-1),
                        dict(partialBytes=1), dict(bodyBytes=None)):
            with self.subTest(changes=changes), self.assertRaises(SystemExit):
                self.m.job_totals([dict(cases[0], traffic={**row, **changes}), *cases[1:]])

    def test_job_totals_reject_impossible_counters_even_when_sums_balance(self):
        pom = dict(requests=1, bodyBytes=7, matchedBytes=5)
        metrics = dict(status={200: 1}, unanswered=0, windowMs=1, partialBytes=0,
                       bodyBytes=7, matchedBytes=5, byKind={'pom': pom})
        cases = [dict(case=name, requests=1, repeated=0, statusRetries=0, traffic=metrics)
                 for name in self.m.SUITE]
        for changes in (dict(status={200: 2, 429: -1}), dict(status={200: True}),
                        dict(status={200.0: 1}), dict(status={201: 1}), dict(status={'200': 1}),
                        dict(unanswered=False), dict(windowMs=-1), dict(partialBytes=0.0),
                        dict(byKind={'other': pom}), dict(byKind={'pom': dict(pom, requests=True)}),
                        dict(byKind={'pom': dict(pom, bodyBytes=7.0)}),
                        dict(byKind={'pom': dict(pom, matchedBytes=5.0)}),
                        dict(byKind={'pom': dict(pom, requests=2),
                                     'jar': dict(requests=-1, bodyBytes=0, matchedBytes=0)})):
            with self.subTest(changes=changes), self.assertRaises(SystemExit):
                self.m.job_totals([dict(cases[0], traffic={**metrics, **changes}), *cases[1:]])
        for changes in (dict(statusRetries=5), dict(statusRetries=1), dict(statusRetries=False),
                        dict(requests=True), dict(repeated=2), dict(repeated=-1), dict(repeated=0.0)):
            with self.subTest(changes=changes), self.assertRaises(SystemExit):
                self.m.job_totals([{**cases[0], **changes}, *cases[1:]])
        groups = dict(pom=dict(pom, bodyBytes=4), jar=dict(requests=1, bodyBytes=3, matchedBytes=0))
        balanced = dict(metrics, status={200: 2}, byKind=groups)
        with self.assertRaises(SystemExit):  # POM matches more bytes than were written.
            self.m.job_totals([dict(cases[0], requests=2, traffic=balanced), *cases[1:]])

    def test_unanswered_requests_cannot_supply_bytes_or_elapsed_time(self):
        pom = dict(requests=1, bodyBytes=0, matchedBytes=0)
        metrics = dict(status={}, unanswered=1, windowMs=None, partialBytes=0,
                       bodyBytes=0, matchedBytes=0, byKind={'pom': pom})
        cases = [dict(case=name, requests=1, repeated=0, statusRetries=0, traffic=metrics)
                 for name in self.m.SUITE]
        for changes in (dict(windowMs=1), dict(bodyBytes=7, byKind={'pom': dict(pom, bodyBytes=7)})):
            with self.subTest(changes=changes), self.assertRaises(SystemExit):
                self.m.job_totals([dict(cases[0], traffic={**metrics, **changes}), *cases[1:]])

    def test_transport_status_retries_are_not_checksum_rereads(self):
        import time

        def validate(_root, site, _deadline):
            for _ in range(2):
                self.request(site, self.m.PARENT)
                self.request(site, self.m.PARENT + '.sha1')
            return {'failureKind': 'checksum-mismatch', 'resolutionScope': 'parent-pom'}, 123

        with patch.object(self.m, 'validate', validate):
            result = self.m.probe(time.monotonic() + 5, 'mismatch', expected='checksum-mismatch')
        self.assertEqual([result[k] for k in ('requests', 'repeated', 'statusRetries', 'durationMs')],
                         [4, 2, 0, 123])
        self.assertEqual(result['traffic']['byKind']['checksum']['bodyBytes'], 80)

    def test_capped_server_and_failed_transfer_cannot_pass(self):
        import time
        with self.m.Site('plain', self.m.FILES, (), None) as site:
            for _ in range(65):
                self.request(site, self.m.PARENT)
            self.assertEqual(len(site.requests), 64)
            self.assertTrue(site.failed)

        def validate(_root, site, _deadline):
            self.request(site, self.m.PARENT, [5, BrokenPipeError('PRIVATE')])
            return {}, 10

        with patch.object(self.m, 'validate', validate), contextlib.redirect_stderr(io.StringIO()) as log:
            with self.assertRaisesRegex(SystemExit, 'incomplete response'):
                self.m.probe(time.monotonic() + 5, 'immediate')
        self.assertIn('"partialBytes":5', log.getvalue())
        self.assertNotIn('PRIVATE', log.getvalue())

    def test_interruption_after_start_retires_listener_and_private_directory(self):
        import time
        saved = {}
        original = self.m.Site.start

        def interrupt(site, root):
            saved.update(worker=original(site, root), root=root)
            raise InterruptedError()

        with patch.object(self.m.Site, 'start', interrupt), self.assertRaises(InterruptedError):
            self.m.probe(time.monotonic() + 5, 'immediate')
        self.assertFalse(saved['worker'].is_alive())
        self.assertFalse(saved['root'].exists())


class MavenReuse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load('../implementation/tests/integration/maven-reuse.py')

    def test_fill_and_second_reader_pay_for_every_verified_pair(self):
        m = self.model
        result = m.compare()
        self.assertEqual(result['cold'], dict(requests=104, bodyBytes=8624, verified=52, hits=0))
        self.assertEqual(result['candidate'], dict(requests=68, bodyBytes=5744, verified=52, hits=18))
        self.assertEqual(result['saved'], dict(requests=36, bodyBytes=2880))
        self.assertEqual(result['logicalFillBytes'], 2880)
        self.assertEqual(m.compare(budget=2880), result)
        self.assertEqual(m.compare(age=m.TTL - 1), result)

    def test_zero_overlap_withdrawal_expiration_and_capacity(self):
        m = self.model
        for changes in (dict(budget=0), dict(withdrawn=True), dict(age=m.TTL), dict(context='other'),
                        dict(origin='other')):
            with self.subTest(changes=changes):
                result = m.compare(**changes)
                self.assertEqual(result['cold'], result['candidate'])
                self.assertEqual(result['saved'], dict(requests=0, bodyBytes=0))
        small = m.compare(budget=2879)
        self.assertLessEqual(small['logicalFillBytes'], 2879)
        self.assertLess(small['candidate']['hits'], 18)
        self.assertEqual(small['logicalFillBytes'], small['saved']['bodyBytes'])
        with self.assertRaises(ValueError):
            m.compare(budget=m.BUDGET + 1)
        for bad in (-1, True, 1.5, None):
            with self.assertRaises(ValueError):
                m.compare(age=bad)
            with self.assertRaises(ValueError):
                m.compare(budget=bad)

    def test_immutable_identity_bound_view_and_mandatory_metadata(self):
        m = self.model
        view = m.freeze(m.read(), m.BUDGET)
        key = next(iter(view))
        self.assertIsInstance(view[key].body, bytes)
        with self.assertRaises(TypeError):
            view[key] = None
        self.assertEqual(len(view), 18)
        self.assertEqual(sum(r.key.path.endswith('.xml') and not r.hit for r in m.read(view)), 8)
        for other in (key._replace(origin='other'), key._replace(context='other'),
                      key._replace(path=key.path.replace('/1/', '/2/')), key._replace(digest='0'*64)):
            self.assertNotIn(other, view)
        self.assertFalse(view[key].valid(key._replace(digest='0'*64)))
        self.assertFalse(m.freeze(m.read(view), m.BUDGET))  # readers cannot refill
        self.assertFalse(m.freeze(m.read(context='job'), m.BUDGET))

    def test_equal_jar_bytes_cannot_cross_identities_or_promote_a_reader_copy(self):
        m = self.model
        cold = m.read()
        a, b = [r for r in cold if r.key.path.endswith('.jar')][:2]
        for foreign in (b.pair, a.pair._replace()):
            self.assertEqual(a.pair, foreign)
            self.assertIsNot(a.pair, foreign)
            view = {a.key: foreign}
            self.assertFalse(any(r.hit for r in m.read(view)))
            for value in (a.pair, foreign):
                forged = tuple(r._replace(hit=True, pair=value) if r == a else r for r in cold)
                self.assertIsNone(m.savings(cold, cold, forged, view))

    def test_untrusted_first_fill_invalidates_savings_even_with_an_authentic_view(self):
        m = self.model
        first = m.read()
        view = m.freeze(first, m.BUDGET)
        a, b = [r for r in first if r.key.path.endswith('.jar')][:2]
        swapped = {a.key: b.pair, b.key: a.pair}
        forged = tuple(r._replace(pair=swapped.get(r.key, r.pair)) for r in first)
        self.assertEqual(first, forged)
        self.assertIsNot(a.pair, b.pair)
        self.assertFalse(m.freeze(forged, m.BUDGET))
        self.assertIsNone(m.savings(forged, first, m.read(view), view))

    def test_no_promotion_for_errors_partial_bytes_or_unverified_sidecars(self):
        m = self.model
        reads = m.read()
        row = reads[0]
        pair = row.pair
        tampered = pair.body[:-1]
        for bad in (pair._replace(status=429), pair._replace(body=tampered),
                    pair._replace(checksum_status=404, checksum=b''),
                    pair._replace(checksum_status=None, checksum=b''),
                    pair._replace(checksum=b'0'*40),
                    pair._replace(body=tampered, checksum=hashlib.sha1(tampered).hexdigest().encode())):
            with self.subTest(status=bad.status):
                self.assertFalse(bad.valid(row.key))
                self.assertFalse(m.freeze((row._replace(pair=bad), *reads[1:]), m.BUDGET))
                self.assertFalse(m.read({row.key: bad})[0].hit)
        self.assertFalse(m.freeze(reads[:-1], m.BUDGET))

    def test_incomplete_sample_preserves_cost_without_claiming_savings(self):
        m = self.model
        for incident in ('429', 'partial', 'missing', 'mismatch'):
            result = m.compare(incident=incident)
            self.assertIsNone(result['saved'])
            self.assertEqual(result['cold']['verified'], result['candidate']['verified'])
            self.assertLess(result['candidate']['verified'], 52)
        self.assertEqual(m.compare(incident='429')['candidate']['requests'], 53)
        self.assertEqual(m.compare(incident='partial')['candidate']['bodyBytes'], 4319)
        self.assertEqual(m.compare(incident='missing')['candidate']['requests'], 54)

    def test_reject_false_gains_from_changed_coverage_or_skipped_verification(self):
        m = self.model
        cold = m.read()
        metadata = next(i for i, row in enumerate(cold) if row.key.path.endswith('.xml'))
        for rows in (cold[:-1], cold[::-1], (cold[0], *cold[:-1]),
                     tuple(row._replace(hit=True) if i == metadata else row for i, row in enumerate(cold))):
            self.assertIsNone(m.savings(cold, cold, rows, {}))
        self.assertIsNone(m.savings(cold, cold, m.read(m.freeze(cold, m.BUDGET)), {}))
        with patch.object(m, 'graph', return_value=('', {})), self.assertRaises(ValueError):
            m.fixture()

    def test_no_external_process_network_or_identity_in_summary(self):
        m = self.model
        with patch('socket.socket', side_effect=AssertionError), patch('subprocess.Popen', side_effect=AssertionError):
            output = json.dumps(m.study())
            self.assertEqual(output, json.dumps(m.study()))
        for forbidden in ('/lab/', '.jar', '.pom', 'http', 'sha1', 'origin=', 'file:'):
            self.assertNotIn(forbidden, output)


class Reports(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='synthetic java reports ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.file = self.root/'TEST-synthetic.xml'
        self.good = '<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="synthetic" classname="Fixture"/></testsuite>'
        self.file.write_text(self.good)

    def diagnose(self, logs=b'', reports=()):
        with (self.root/'unit-tests.log').open('w+b') as stream:
            stream.write(logs)
            stream.flush()
            return R.process_diagnostic(reports, 2, stream.fileno())

    def test_surefire_assertions_require_complete_fresh_consistent_reports(self):
        failed = self.good.replace('failures="0"', 'failures="1"').replace(
            '/>', '><failure type="org.opentest4j.AssertionFailedError">PRIVATE</failure></testcase>')
        reports = [(2, self.good.encode()), (3, failed.encode())]
        result = self.diagnose(reports=reports)
        self.assertEqual((result['phase'], result['category']), ('tests', 'assertion-failure'))
        self.assertEqual(result['diagnostic'], {'tests': 2, 'assertionsFailed': 1})
        self.assertNotIn('PRIVATE', json.dumps(result))
        for bad in [b'<testsuite', b'<!DOCTYPE testsuite><testsuite/>',
                    failed.replace('failures="1"', 'failures="0"').encode(),
                    failed.encode('utf-16')]:
            with self.subTest(bad=bad[:12]):
                result = self.diagnose(reports=[*reports, (3, bad)])
                self.assertEqual(result['category'], 'unknown')
                self.assertEqual(result['diagnostic']['surefire'], 'invalid')
        self.assertEqual(self.diagnose(reports=[(1, failed.encode())])['category'], 'unknown')
        unknown = failed.replace('org.opentest4j.AssertionFailedError', 'custom.Private')
        self.assertEqual(self.diagnose(reports=[(2, unknown.encode())])['category'], 'unknown')
        self.assertEqual(self.diagnose()['diagnostic']['surefire'], 'missing')

    def test_bounded_log_projects_only_fixed_maven_or_vm_diagnostics(self):
        private = b'Authorization: Bearer SECRET\n::error::PRIVATE\n-----BEGIN PRIVATE KEY-----\n'
        cases = [
            (b'[ERROR] COMPILATION ERROR :', 'compilation-failure', 'execution'),
            (b'[ERROR] Failed to execute goal on project trial: Could not resolve dependencies for project SECRET',
             'dependency-resolution', 'download'),
            (b'[ERROR] Could not transfer artifact SECRET from/to https://user:SECRET@host/?token=PRIVATE',
             'dependency-resolution', 'download'),
            (b'# A fatal error has been detected by the Java Runtime Environment:', 'jvm-termination', 'execution'),
            (b'fictional compiler failure attributed to Maven Central', 'unknown', 'execution'),
            (b'[ERROR] COMPILATION ERROR :\n[ERROR] Could not transfer artifact SECRET',
             'unknown', 'execution'),
        ]
        for message, category, phase in cases:
            with self.subTest(category=category):
                result = self.diagnose(private + message + b'\n')
                self.assertEqual((result['category'], result['phase']), (category, phase))
                serialized = json.dumps(result)
                for marker in ('SECRET', 'PRIVATE', '::error::', 'https://', 'Authorization'):
                    self.assertNotIn(marker, serialized)

    def test_reviewed_maven_aliases_and_acquisition_limits(self):
        project = R.ET.parse(ROOT/'templates/java-http/service/pom.xml')
        self.assertEqual(set(R.COMPONENTS), {
            entry.findtext('{*}groupId')+':'+entry.findtext('{*}artifactId')
            for kind in ('dependency','plugin') for entry in project.findall('.//{*}'+kind)})
        self.assertEqual(J.MAVEN_ARGS, ('-B', '-ntp', '--strict-checksums', '-Dmaven.repo.local=/work/repository',
            '-Daether.connector.basic.downstreamThreads=2', '-Daether.dependencyCollector.bf.threads=2',
            '-Daether.transport.http.retryHandler.count=2', '-Daether.transport.http.retryHandler.interval=2000',
            '-Daether.transport.http.retryHandler.intervalMax=10000',
            '-Daether.transport.http.retryHandler.serviceUnavailable=429,502,503,504',
            '-Daether.transport.http.connectTimeout=15000', '-Daether.transport.http.requestTimeout=60000'))

    def test_resolver_transport_symptoms_and_allowlisted_plugin(self):
        plugin = 'org.apache.maven.plugins:maven-surefire-plugin'
        log = (f'[ERROR] Plugin {plugin}:PRIVATE or one of its dependencies could not be resolved:\n'
               f'[ERROR] \tThe following artifacts could not be resolved: {plugin}:pom:PRIVATE (absent): '
               f'Could not transfer artifact {plugin}:pom:PRIVATE from/to central (https://user:SECRET@host/): ')
        for status, kind in [(429,'http-rate-limit'), (502,'http-server-error'), (503,'http-server-error'),
                             (504,'http-server-error'), (401,'http-access-denied'), (403,'http-access-denied'),
                             (404,'http-not-found')]:
            with self.subTest(status=status):
                result = self.diagnose((log+f'HTTP Status: {status}\nRetry-After: 2\n').encode())
                self.assertEqual(result['category'], 'dependency-resolution')
                self.assertEqual('check availability' in result['reason'], status == 429)
                self.assertEqual(result['diagnostic'], dict(surefire='missing', log='examined', truncated=False,
                    resolutionScope='plugin', component='maven-surefire-plugin', failureKind=kind, httpStatus=status))
                self.assertNotRegex(json.dumps(result), 'PRIVATE|SECRET|https:|org.apache|Retry-After')

    def test_dependency_symptoms_are_never_raw_diagnostics(self):
        line = ('[ERROR] Could not transfer artifact org.junit.jupiter:junit-jupiter:jar:SECRET '
                'from/to central (https://PRIVATE/): ')
        for reason, kind in [
                ('java.net.UnknownHostException: PRIVATE', 'dns-resolution'),
                ('PRIVATE: Temporary failure in name resolution', 'dns-resolution'),
                ('Connect to PRIVATE failed: Connect timed out', 'connection-timeout'),
                ('Read timed out', 'read-timeout'), ('Connection reset', 'connection-reset'),
                ('Connection refused', 'connection-refused'),
                ('PKIX path building failed: PRIVATE', 'tls-validation'),
                ('Checksum validation failed, expected SECRET but got PRIVATE', 'checksum-mismatch'),
                ('Checksum validation failed, no checksums available', 'missing-checksum'),
                ('unexpected response ::error::PRIVATE 503', 'unknown')]:
            with self.subTest(kind=kind):
                result = self.diagnose((line+reason+'\n').encode())
                fields = result['diagnostic']
                self.assertEqual((fields['resolutionScope'],fields['component'],fields['failureKind']),
                                 ('dependency','junit-jupiter',kind))
                self.assertNotIn('httpStatus',fields)
                self.assertNotRegex(json.dumps(result), 'SECRET|PRIVATE|::error|https:|org.junit')

    def test_resolution_context_and_untrusted_coordinates(self):
        transfer = 'Could not transfer artifact unreviewed:PRIVATE:pom:1 from/to r (https://SECRET/): HTTP Status: 503'
        for text, scope in [
                ('[FATAL] Non-resolvable parent POM for PRIVATE: '+transfer, 'parent-pom'),
                ('[ERROR] Non-resolvable import POM: '+transfer, 'imported-pom'),
                ('[ERROR] Could not transfer metadata PRIVATE from/to x (https://SECRET/): HTTP Status: 503', 'metadata'),
                ('[ERROR] Plugin org.apache.maven.plugins:maven-clean-plugin:1 or one of its dependencies '
                 'could not be resolved:\n[ERROR] \t'+transfer, 'transitive-dependency'),
                ('[ERROR] '+transfer.replace('unreviewed:PRIVATE','other:maven-clean-plugin'), 'unknown')]:
            with self.subTest(scope=scope):
                fields = self.diagnose((text+'\n').encode())['diagnostic']
                self.assertEqual((fields['resolutionScope'],fields['component'],fields['httpStatus']),
                                 (scope,'unknown',503))
        for text,kind in [('[ERROR] Could not find artifact SECRET in central', 'unresolved-artifact'),
                          ('[ERROR] Could not parse metadata SECRET', 'invalid-metadata')]:
            fields = self.diagnose((text+'\n').encode())['diagnostic']
            self.assertEqual(fields['failureKind'],kind)
            self.assertNotIn('httpStatus',fields)

    def test_uncertain_transfers_do_not_establish_an_http_status(self):
        transfer = b'[ERROR] Could not transfer artifact org.junit.jupiter:junit-jupiter:jar:1 from/to r (https://x/): '
        status = transfer+b'HTTP Status: 503'
        for raw in (status, status+b'0\n', status+b' and HTTP Status: 502\n', status+b'\xff\n',
                    status+b' -> '+transfer+b'Read timed out\n',
                    status+b'\n[ERROR] Could not transfer artifact incomplete\n',
                    status.replace(b'org.junit.jupiter:junit-jupiter:jar:1', b'incomplete')+b'\n',
                    status+b', reason phrase: PKIX path building failed\n',
                    b'[ERROR] Plugin org.apache.maven.plugins:maven-clean-plugin:1 or one of its dependencies '
                    b'could not be resolved:\n'+status+b'\n',
                    status+b'\n'+transfer+b'Read timed out\n', status+b'\n'+transfer+b'HTTP Status: 404\n',
                    transfer+b'Cookie: PRIVATE HTTP Status: 429\n', transfer+b'HTTP Status: 999\n',
                    transfer+b'::error::status code: 503\n', status+b'\x1b]8;secret\n',
                    status+b'\n[ERROR] COMPILATION ERROR :\n'):
            with self.subTest(raw=raw):
                fields = self.diagnose(raw)['diagnostic']
                self.assertNotIn('httpStatus',fields)
                self.assertEqual(fields.get('failureKind','unknown'),'unknown')

    def test_log_window_excludes_older_signals_and_special_files(self):
        signal = b'[ERROR] COMPILATION ERROR :\n'
        for padding in [b'x' * 8192, b'x\n' * 41]:
            result = self.diagnose(signal + padding)
            self.assertTrue(result['diagnostic']['truncated'])
            self.assertEqual(result['category'], 'unknown')
            self.assertLess(len(json.dumps(result)), 4096)
        result = self.diagnose(b'x'*8192 + b'\n' + signal)
        self.assertEqual(result['category'], 'compilation-failure')
        self.assertTrue(result['diagnostic']['truncated'])
        read_fd, write_fd = os.pipe()
        try:
            with patch.object(R.os, 'pread', side_effect=AssertionError('read special file')):
                result = R.process_diagnostic([], 0, read_fd)
                self.assertEqual(result['diagnostic']['log'], 'unavailable')
        finally:
            os.close(write_fd)
            os.close(read_fd)

    def test_valid_report_and_process_status(self):
        self.assertEqual(R.validate(self.root, 0, 0)['tests'], 1)
        with self.assertRaisesRegex(ValueError, 'process failed'):
            R.validate(self.root, 0, 7)

    def test_surefire_retries_cannot_mask_an_earlier_failure(self):
        quality = load('java-quality-contract.py')
        for marker in ('flakyFailure', 'flakyError', 'rerunFailure', 'rerunError'):
            data = self.good.replace('/>', f'><{marker}/></testcase>').encode()
            self.file.write_bytes(data)
            with self.subTest(marker=marker, gate='ordinary'), self.assertRaisesRegex(ValueError, 'rerun'):
                R.validate(self.root, 0, 0)
            with self.subTest(marker=marker, gate='quality'), self.assertRaisesRegex(ValueError, 'rerun'):
                quality.surefire([data])

    def test_surefire_change_rejected_before_launch(self):
        service = self.root/'service'
        service.mkdir()
        pom = (ROOT/'templates/java-http/service/pom.xml').read_bytes()
        plugin = b'<artifactId>maven-surefire-plugin</artifactId><version>'
        for change in (pom.replace(plugin, plugin + b'9.'),
                       pom.replace(b'</argLine>', b'</argLine><runLastFailed>true</runLastFailed>'),
                       pom.replace(b'</argLine>', b'</argLine><rerunFailingTestsCount>1</rerunFailingTestsCount>')):
            self.assertNotEqual(change, pom)
            (service/'pom.xml').write_bytes(change)
            with patch.object(J, 'execute') as launch, self.assertRaisesRegex(ValueError, 'Unsupported Java POM'):
                J.run(service, self.root/'out')
            launch.assert_not_called()

    def test_empty_missing_failed_skipped_malformed_and_inconsistent(self):
        for data in ['', '<bad>', self.good.replace('tests="1"', 'tests="0"'),
                     self.good.replace('failures="0"', 'failures="1"'),
                     self.good.replace('skipped="0"', 'skipped="1"'),
                     self.good.replace('/>', '><skipped/></testcase>'),
                     self.good.replace('tests="1"', 'tests="2"'),
                     '<!DOCTYPE testsuite>'+self.good]:
            with self.subTest(data=data):
                self.file.write_text(data)
                with self.assertRaises(Exception): R.validate(self.root, 0, 0)
        self.file.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing'): R.validate(self.root, 0, 0)

    def test_stale_and_symlink(self):
        os.utime(self.file, ns=(1, 1))
        with self.assertRaisesRegex(ValueError, 'Stale'): R.validate(self.root, 2, 0)
        self.file.unlink()
        sentinel = self.root/'harmless-sentinel'; sentinel.write_text('SYNTHETIC SENTINEL')
        self.file.symlink_to(sentinel)
        with self.assertRaisesRegex(ValueError, 'nonregular'): R.validate(self.root, 0, 0)

class Database(unittest.TestCase):
    def test_required_java_missing_corrupt_and_hash_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root/'db').mkdir()
            (root/'db/trivy.db').write_bytes(b'SYNTHETIC MAIN DB')
            (root/'db/metadata.json').write_text(json.dumps({'Version':2, 'UpdatedAt':'synthetic'}))
            old = D.identity(root)
            self.assertEqual(old['schema'], 1)
            with self.assertRaises(ValueError): D.identity(root, True)
            (root/'java-db').mkdir()
            file=root/'java-db/trivy-java.db'
            (root/'java-db/metadata.json').write_text(json.dumps({'Version':1, 'UpdatedAt':'synthetic'}))
            file.write_text('CORRUPT SYNTHETIC DB')
            with self.assertRaises(sqlite3.DatabaseError): D.identity(root, True)
            file.unlink()
            with sqlite3.connect(file) as db:
                db.execute('CREATE TABLE artifacts(id INTEGER PRIMARY KEY, group_id TEXT, artifact_id TEXT)')
                db.execute('CREATE TABLE indices(artifact_id INTEGER, version TEXT, sha1 BLOB, archive_type TEXT)')
            before=D.identity(root, True)
            self.assertEqual(before['schema'], 2)
            self.assertEqual(D.identity(root), old)
            with sqlite3.connect(file) as db: db.execute("INSERT INTO artifacts VALUES(1, 'synthetic', 'changed')")
            self.assertNotEqual(before['java']['sha256'], D.identity(root, True)['java']['sha256'])
            file.unlink(); file.symlink_to(root/'db/trivy.db')
            with self.assertRaises(ValueError): D.identity(root, True)

class MavenBuilder(unittest.TestCase):
    """Simulate a Docker client independently of daemon state. Never start a container."""

    def setUp(self):
        self.module = load('../implementation/tests/integration/maven-resolution.py')
        self.cid = 'a' * 64
        self.created = False
        self.calls = []
        self.failure = set()
        self.output, self.errors = io.StringIO(), io.StringIO()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(tempfile, 'tempdir', temp.name))
        self.enterContext(patch.dict(self.module.RUNNER, capacity=lambda path: None))
        self.enterContext(patch.dict(self.module.RUNNER['docker'].__globals__, client_output=self.docker))
        self.enterContext(patch.object(subprocess, 'run', side_effect=AssertionError('unexpected client')))
        self.enterContext(patch.object(sys, 'argv', ['probe', '--from-builder']))
        self.enterContext(patch.dict(os.environ, GITHUB_ACTIONS='true'))
        self.enterContext(contextlib.redirect_stdout(self.output))
        self.enterContext(contextlib.redirect_stderr(self.errors))
        self.probes = self.enterContext(patch.object(self.module, 'main', return_value={'passed': 18}))

    def docker(self, command, **kwargs):
        action, *args = command
        self.calls.append(action)
        self.assertNotIn('--mount', args)
        image = J.PIN['builderImage']
        if action == 'image':
            self.assertEqual(args, ['inspect', image])
            if 'volume' in self.failure:
                return '[{"Config":{"Volumes":{"/cache":{}}}}]'
            return '[{"Config":{}}]'
        if action == 'create':
            self.assertIn('--pull=never', args)
            self.assertIn(image, args)
            self.receipt = Path(args[args.index('--cidfile') + 1])
            self.assertIn('goldenpath.java-test=' + str(self.receipt.parent), args)
            self.created = True
            if 'unknown' not in self.failure:
                self.receipt.write_text(self.cid)
            if 'create' in self.failure:
                raise subprocess.TimeoutExpired('PRIVATE', 60)
            return self.cid
        if action == 'inspect':
            self.assertEqual(args, [self.cid])
            owner = 'foreign' if 'foreign' in self.failure else str(self.receipt.parent)
            return json.dumps([dict(Id=self.cid, Image='sha256:'+'b'*64, Config=dict(Image=image, Labels={'goldenpath.java-test':owner}))])
        if action == 'cp':
            self.assertTrue(args[0].startswith(self.cid + ':/'))
            dest = Path(args[1])
            self.assertNotEqual(dest.parent, self.receipt.parent)
            (dest/'bin').mkdir(parents=True)
            file = dest/'bin'/('java' if dest.name == 'jdk' else 'mvn')
            file.touch(mode=0o700)
            if 'interrupt' in self.failure:
                raise InterruptedError()
            if 'copy' in self.failure and dest.name == 'maven':
                raise subprocess.TimeoutExpired('PRIVATE', 60)
            return ''
        if action == 'ps':
            return self.cid if self.created and 'late' not in self.failure else ''
        self.assertEqual((action, args), ('rm', ['-f', self.cid]))
        if 'remove' not in self.failure:
            self.created = False
        return self.cid

    def rejected(self):
        self.errors.seek(0)
        self.errors.truncate()
        with self.assertRaises(SystemExit) as failure:
            self.module.cli()
        message = str(failure.exception) + self.errors.getvalue()
        self.assertNotIn('PRIVATE', message)
        self.assertNotIn('cleanup', self.output.getvalue())
        self.assertNotIn('::notice', self.output.getvalue())
        return message

    def test_implicit_volumes_rejected_before_creation(self):
        self.failure = {'volume'}
        self.assertIn('volumes', self.rejected())
        self.assertEqual(self.calls, ['image'])

    def test_timeout_and_interruption_retire_only_the_recorded_container(self):
        for stage in ('create', 'copy', 'interrupt'):
            with self.subTest(stage=stage):
                self.failure = {stage}
                self.assertIn('InterruptedError' if stage == 'interrupt' else 'TimeoutExpired', self.rejected())
                self.assertFalse(self.created)
                self.assertEqual(self.calls[-2:], ['rm', 'ps'])
                self.assertEqual(list(self.root.iterdir()), [])
                self.probes.assert_not_called()

    def test_uncertain_or_foreign_resource_is_never_removed(self):
        for failure in ({'create', 'unknown'}, {'create', 'unknown', 'late'}, {'foreign'}):
            with self.subTest(failure=failure):
                self.failure = failure
                self.assertIn('recovery', self.rejected())
                self.assertNotIn('rm', self.calls)
                self.assertTrue(self.receipt.parent.exists())
                self.probes.assert_not_called()

    def test_unconfirmed_retirement_preserves_primary_error_and_minimal_receipt(self):
        self.failure = {'copy', 'remove'}
        message = self.rejected()
        self.assertIn('TimeoutExpired', message)
        self.assertIn('recovery', message)
        self.assertEqual(self.receipt.read_text(), self.cid)
        self.assertEqual(list(self.root.rglob('*')), [self.receipt.parent, self.receipt])
        self.probes.assert_not_called()

    def test_deletion_failure_suppresses_success_even_after_probes_pass(self):
        with patch.object(tempfile.TemporaryDirectory, '_rmtree', side_effect=OSError('PRIVATE')):
            self.assertIn('OSError', self.rejected())
        self.probes.assert_called_once()
        self.assertFalse(self.created)

    def test_success_only_after_both_resources_are_retired(self):
        def observe(line):
            self.assertFalse(self.created)
            self.assertEqual(list(self.root.iterdir()), [])
            return io.StringIO.write(self.output, line)
        with patch.object(self.output, 'write', observe):
            self.module.cli()
        self.assertEqual(self.calls.count('cp'), 2)
        self.assertEqual(self.calls[-2:], ['rm', 'ps'])
        self.assertEqual(self.output.getvalue().count('"cleanup":"complete"'), 1)


class DockerPreparation(unittest.TestCase):
    """Local CLI double. No registry, image or Docker socket is used."""
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.out = self.root/'output'
        self.client = self.root/'docker'
        self.client.write_text('#!/bin/sh\ncase "$1" in\n'
                               '  create) echo "$SYNTHETIC_DOCKER_ERROR" >&2; exit 125;;\n'
                               '  ps) exit 0;;\n  *) exit 99;;\nesac\n')
        self.client.chmod(0o700)
        self.enterContext(patch.dict(os.environ, PATH=str(self.root), GITHUB_ACTIONS='true'))
        self.enterContext(patch.object(tempfile, 'tempdir', temporary.name))

    def invoke(self, message):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(J, 'capacity'), patch.dict(os.environ, SYNTHETIC_DOCKER_ERROR=message), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = J.main([str(ROOT/'templates/java-http/service'), str(self.out)])
        self.assertEqual(code, 1)
        self.assertFalse((self.out/'java-tests.json').exists())
        line, = [v for v in err.getvalue().splitlines() if v.startswith('Java test summary ')]
        summary = json.loads(line.removeprefix('Java test summary '))
        self.assertEqual(out.getvalue().count('::'), 2)
        self.assertEqual(json.loads(out.getvalue().split('::error title=Java test summary::')[1]), summary)
        self.assertNotIn('SYNTHETIC_SECRET', out.getvalue()+err.getvalue()+(self.out/'java-test-errors.json').read_text())
        return summary

    def test_create_reports_registry_rate_limit_before_start(self):
        summary = self.invoke('Error response from daemon: failed to resolve reference "SYNTHETIC_SECRET": '
                              'unexpected status from HEAD request to https://registry.invalid/v2/demo/manifests/v: '
                              '429 Too Many Requests')
        self.assertEqual(summary.get('operation'), 'image-acquisition', summary)
        self.assertEqual(summary['symptom'], 'http-429')
        self.assertIsNone(summary['processExitCode'])
        self.assertEqual(summary['cleanup'], 'pending')

    def test_create_without_registry_context_does_not_infer_authentication_or_http(self):
        prefix = 'Error response from daemon: '
        for i, (message, operation, symptom) in enumerate((
                ('pull access denied for SYNTHETIC_SECRET, repository does not exist or may require docker login',
                 'image-acquisition', 'denied-or-missing'),
                ('create failed: SYNTHETIC_SECRET 429', 'create', 'client-failure'),
                ('failed to resolve reference "x": body: 401 Unauthorized', 'image-acquisition', 'acquisition-failed'))):
            with self.subTest(operation=operation, symptom=symptom):
                self.out = self.root/str(i)
                result = self.invoke(prefix+message)
                self.assertEqual((result['operation'], result['symptom']), (operation, symptom))
                self.assertEqual(result['temporaries'], 'recovery-pending')

    def test_explicit_access_status_manifest_and_transport(self):
        prefix = b'docker: Error response from daemon: '
        resolve = b'failed to resolve reference "registry.invalid:429/pin": '
        http = b'unexpected status from GET request to https://registry.invalid/v2/demo/manifests/v: '
        for line, kind in (
                (resolve+http+b'401 Unauthorized', 'http-401'),
                (resolve+http+b'403 Forbidden', 'http-403'),
                (resolve+http+b'429 Too Many Requests', 'http-429'),
                (resolve+http+b'503 Service Unavailable', 'registry-unavailable'),
                (resolve+b'registry.invalid/pin: not found', 'image-unavailable'),
                (b'manifest unknown: manifest unknown', 'image-unavailable'),
                (b'Head "https://registry.invalid/v2/": dial tcp: lookup registry.invalid: no such host',
                 'registry-unavailable'),
                (b'Get "https://registry.invalid/v2/": unauthorized: authentication required',
                 'authentication-required'),
                (resolve+b'unrelated body: '+http+b'403 Forbidden', 'acquisition-failed'),
                (resolve+b'unrelated body: authentication required', 'acquisition-failed'),
                (resolve+b'unrelated body: manifest unknown', 'acquisition-failed'),
                (resolve+b'unrelated body: connection refused', 'acquisition-failed')):
            with self.subTest(kind=kind):
                self.assertEqual(R.create_symptom(prefix+line+b'\n'), ('image-acquisition', kind))
        for sample in (http+b'401 Unauthorized\n', b'429\n', prefix+resolve+http+b'429 Too Many Requests',
                       prefix+resolve+http+b'401 Unauthorized\n'+prefix+resolve+http+b'403 Forbidden\n'):
            self.assertEqual(R.create_symptom(sample), ('create', 'client-failure'))

    def test_large_concurrent_pipes_are_drained_and_only_a_bounded_tail_is_classified(self):
        self.client.write_text('#!'+sys.executable+' -I\n'+"""
import os, sys
if sys.argv[1] == 'ps':
    sys.exit(0)
for _ in range(32):
    os.write(2, b'x'*65536)
    os.write(1, b'y'*65536)
os.write(2, b'\\n::error::SYNTHETIC_SECRET\\nError response from daemon: manifest unknown\\n')
sys.exit(125)
""")
        with patch.object(J, 'DOCKER_TIMEOUT', 5), patch.object(J.reports, 'create_symptom',
                wraps=R.create_symptom) as parse:
            result = self.invoke('ignored')
        self.assertEqual(result['symptom'], 'image-unavailable')
        self.assertLessEqual(len(parse.call_args.args[0]), J.STDERR_LIMIT)
        with self.assertRaisesRegex(J.DockerFailure, 'client-failure'):
            J.docker('inspect', 'untested')

    def test_stalled_metadata_client_reaped_and_timeout_has_no_private_arguments(self):
        self.client.write_text('#!'+sys.executable+' -I\nimport time\ntime.sleep(30)\n')
        launched = []
        popen = subprocess.Popen
        def launch(*args, **kwargs):
            launched.append(popen(*args, **kwargs))
            return launched[-1]
        with patch.object(J, 'DOCKER_TIMEOUT', .3), patch.object(J.subprocess, 'Popen', side_effect=launch):
            with self.assertRaises(subprocess.TimeoutExpired) as caught:
                J.docker('info', 'SYNTHETIC_SECRET')
        self.assertNotIn('SYNTHETIC_SECRET', repr(caught.exception)+str(vars(caught.exception)))
        self.assertIsNotNone(launched[0].poll())
        self.assertTrue(launched[0].stdout.closed and launched[0].stderr.closed)

    def test_failure_parser_never_displaces_failed_create(self):
        with patch.object(J.reports, 'create_symptom', side_effect=ValueError('SYNTHETIC_SECRET')):
            result = self.invoke('SYNTHETIC_SECRET')
        self.assertEqual((result['operation'], result['symptom']), ('create', 'client-failure'))
        self.assertEqual(result['cleanup'], 'pending')
        self.out = self.root/'formatter'
        with patch.object(J.reports, 'project_container', side_effect=ValueError('SYNTHETIC_SECRET')):
            result = self.invoke('SYNTHETIC_SECRET')
        self.assertEqual((result['category'], result['cleanup']), ('preparation-failure','pending'))

    def test_incomplete_or_conflicting_stdout_cannot_bind_a_different_receipt(self):
        for i, error in enumerate((subprocess.TimeoutExpired('SYNTHETIC_SECRET', 60),
                                    InterruptedError('SYNTHETIC_SECRET'), OSError('SYNTHETIC_SECRET'),
                                    J.DockerFailure('invalid-response'))):
            self.out = self.root/str(i)
            def client(args):
                (self.out/'java-test-container.id').write_text('b'*64)
                raise error
            with patch.object(J, 'client_output', side_effect=client) as request:
                result = self.invoke('unused')
                self.assertEqual(result['cleanup'], 'pending')
                with self.assertRaises(ValueError):
                    J.cleanup_work(self.out)
                self.assertEqual(request.call_count, 1)

    def test_failed_create_with_receipt_requires_verified_retirement_before_collection(self):
        cid = 'a'*64
        for removal in ('ok', 'failed'):
            self.out = self.root/removal
            calls = []
            def client(args):
                calls.append(args[0])
                if args[0] == 'create':
                    (self.out/'java-test-container.id').write_text(cid)
                    raise J.DockerFailure('http-403', 'image-acquisition', receipt_only=True)
                if args[0] == 'ps':
                    return cid if 'rm' not in calls else ''
                if args[0] == 'inspect':
                    return container_info(self.out)
                if removal == 'failed':
                    raise subprocess.CalledProcessError(1, 'SYNTHETIC_SECRET', stderr=b'::error::SYNTHETIC_SECRET')
                return cid
            with patch.object(J, 'client_output', side_effect=client), patch.object(J, 'collect', wraps=J.collect) as collect:
                result = self.invoke('unused')
            self.assertEqual(calls[:4], ['create', 'ps', 'inspect', 'rm'])
            self.assertEqual(result['symptom'], 'http-403')
            self.assertEqual(result['operation'], 'image-acquisition')
            self.assertIsNone(result['processExitCode'])
            self.assertEqual(collect.call_count, int(removal == 'ok'))
            self.assertEqual(result['cleanup'], 'complete' if removal == 'ok' else 'pending')
            self.assertEqual(result['temporaries'], 'retired' if removal == 'ok' else 'recovery-pending')

    def test_malformed_inspect_before_and_after_start_forbids_attribution(self):
        for when in ('initial-inspect', 'state-inspect'):
            for i, malformed in enumerate(('{"token":"SYNTHETIC_SECRET', '{"ExitCode":0,"ExitCode":1}', '[]')):
                self.out = self.root/(when+str(i))
                def client(args):
                    if args[0] == 'create':
                        (self.out/'java-test-container.id').write_text('a'*64)
                        return 'a'*64
                    if args[0] == 'ps':
                        return ''
                    return malformed if when == 'initial-inspect' or '--format' in args else container_info(self.out)
                with patch.object(J, 'client_output', side_effect=client), patch.object(J.subprocess, 'run',
                        return_value=subprocess.CompletedProcess([], 0)) as start:
                    summary = self.invoke('unused')
                self.assertEqual(start.call_count, int(when == 'state-inspect'))
                self.assertEqual(summary['operation'], when)
                self.assertIsNone(summary['processExitCode'])
                self.assertIn(summary['symptom'], ('invalid-state', 'invalid-response'))

    def test_make_service_boundary_for_info_space_and_interrupted_create(self):
        # Exercise the actual wrapper, Make target and entry point. Replace only
        # Docker and the free-space reading. No daemon or 10 GiB disk required.
        import shutil
        make = shutil.which('make', path=os.defpath)
        (self.root/'make').symlink_to(make)
        python = self.root/'python3'
        python.write_text('#!'+sys.executable+' -I\n'+"""
import os, runpy, shutil, sys, types
def space(path):
    if os.environ['CASE'] == 'unmeasured':
        raise OSError('SYNTHETIC_SECRET')
    return types.SimpleNamespace(free=0 if os.environ['CASE'] == 'full' else 16*1024**3)
shutil.disk_usage = space
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
""")
        python.chmod(0o700)
        self.client.write_text('#!'+sys.executable+' -I\n'+"""
import os, signal, sys
if sys.argv[1] == 'ps':
    sys.exit(0)
if sys.argv[1] == 'info' and os.environ['CASE'] != 'info':
    print('/SYNTHETIC_SECRET')
    sys.exit(0)
if os.environ['CASE'] == 'interrupt':
    os.kill(os.getppid(), signal.SIGTERM)
print('::error::SYNTHETIC_SECRET', file=sys.stderr)
print('Error response from daemon: failed to resolve reference "SYNTHETIC_SECRET": '
      'unexpected status from HEAD request to https://registry.invalid/v2/name: 429 Too Many Requests', file=sys.stderr)
sys.exit(125)
""")
        for case, operation, category in (('info', 'docker-info', 'capacity-unavailable'),
                                          ('unmeasured', 'capacity', 'capacity-unavailable'),
                                          ('full', 'capacity', 'insufficient-capacity'),
                                          ('registry', 'image-acquisition', 'preparation-failure'),
                                          ('interrupt', 'create', 'interrupted')):
            with self.subTest(case=case):
                output = self.root/('SYNTHETIC_SECRET-'+case)
                result = subprocess.run([sys.executable, '-I', '-B', __file__, '--real-service', str(output)],
                    env=dict(PATH=str(self.root), CASE=case, GITHUB_ACTIONS='true', TMPDIR=str(self.root)),
                    text=True, capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn('SYNTHETIC_SECRET', result.stdout+result.stderr)
                self.assertEqual(result.stdout.count('::error title=Java test summary::'), 1)
                summary, = [json.loads(line.split('Java test summary ')[1]) for line in result.stderr.splitlines()
                            if line.startswith('Java test summary ')]
                annotation, = [json.loads(line.split('summary::')[1]) for line in result.stdout.splitlines()
                               if line.startswith('::error title=Java test summary::')]
                self.assertEqual(summary, annotation)
                self.assertEqual((summary['operation'],summary['category']), (operation, category))
                self.assertEqual(summary['commandExitCode'], 1)
                self.assertIsNone(summary['processExitCode'])
                self.assertEqual(output.exists(), case in ('registry', 'interrupt'))
                if case in ('registry', 'interrupt'):
                    self.assertEqual(summary['cleanup'], 'pending')
                    self.assertIn('recovery material remains pending', result.stdout)
                if case == 'registry':
                    self.assertEqual(summary['symptom'], 'http-429')

    def test_interrupted_create_with_no_receipt_cannot_be_retired_by_a_later_empty_listing(self):
        self.out.mkdir()
        work = self.root/'work'
        work.mkdir()
        with patch.object(J, 'docker', side_effect=subprocess.TimeoutExpired('SYNTHETIC_SECRET', 60)):
            _, _, _, retired, errors = J.execute(work, self.out, ['mvn'])
        self.assertFalse(retired)
        self.assertEqual([stage for stage, _ in errors], ['execution', 'cleanup'])
        self.assertNotIn('SYNTHETIC_SECRET', repr(errors))
        with patch.object(J, 'docker', return_value='') as docker:
            with self.assertRaisesRegex(ValueError, 'Unconfirmed'):
                J.cleanup_work(self.out)
            docker.assert_not_called()

    def test_completed_client_without_cid_does_not_prove_daemon_rejection(self):
        result = self.invoke('error during connect: SYNTHETIC_SECRET connection reset by peer')
        self.assertEqual(result['operation'], 'create')
        self.assertEqual((result['cleanup'], result['temporaries'], result['collection']),
                         ('pending', 'recovery-pending', 'not-executed'))
        work = Path(J.lifecycle.regular_json(self.out/'java-test-work.json')['path'])
        self.assertEqual(J.docker('ps', '-aq', '--no-trunc', '--filter', 'label=goldenpath.java-test='+str(self.out)), '')
        with self.assertRaises(ValueError):
            J.cleanup_work(self.out)
        self.assertTrue(work.exists())
        self.assertFalse((self.out/'java-test-exit.txt').exists())

    def test_signal_while_polling_docker_info_is_not_lost(self):
        self.client.write_text('#!'+sys.executable+' -I\n'+"""
import os, signal, time
os.kill(os.getppid(), signal.SIGTERM)
time.sleep(.3)
raise SystemExit(1)
""")
        result = subprocess.run([sys.executable, '-I', '-B', str(ROOT/'src/java-tests.py'),
                                 str(ROOT/'templates/java-http/service'), str(self.out)],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 1)
        summary = json.loads(result.stderr.removeprefix('Java test summary '))
        self.assertEqual((summary['operation'], summary['category']), ('docker-info', 'interrupted'))
        self.assertIsNone(summary['processExitCode'])
        self.assertEqual(summary['temporaries'], 'not-created')

    def test_conflicting_receipt_blocks_wrapper_recovery_until_original_cid_is_verified(self):
        output, descriptor, identity = create_real_output(self.out)
        self.addCleanup(os.close, descriptor)
        original, other = 'a'*64, 'b'*64
        receipt = output/'java-test-container.id'
        live = {original}
        calls = []

        def client(args):
            calls.append(args)
            if args[0] == 'create':
                receipt.write_text(other)
                return original
            if args[0] == 'ps':
                if args[-1].startswith('label='):
                    return '\n'.join(live)
                value = args[-1].removeprefix('id=')
                return value if value in live else ''
            if args[0] == 'inspect':
                return container_info(output)
            if args[0] == 'rm':
                live.remove(args[-1])
                return args[-1]
            raise AssertionError('unexpected operation')

        with patch.object(J, 'capacity'), patch.object(J, 'client_output', side_effect=client), \
                patch.object(J.subprocess, 'run') as start, contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(ValueError):
                J.run(ROOT/'templates/java-http/service', output)
            start.assert_not_called()
            summary = json.loads(err.getvalue().split('Java test summary ')[1])
            self.assertEqual((summary['cleanup'], summary['temporaries'], summary['collection']),
                             ('pending', 'recovery-pending', 'not-executed'))
            work = Path(J.lifecycle.regular_json(output/'java-test-work.json')['path'])
            for replacement in (other, None, 'c'*64):
                if replacement is None:
                    receipt.unlink()
                else:
                    receipt.write_text(replacement)
                with self.assertRaises(ValueError):
                    retire_real_output(output, identity, descriptor, output)
                self.assertEqual(live, {original})
                self.assertTrue(output.exists() and work.exists())
                self.assertNotIn('rm', [args[0] for args in calls])
            receipt.write_text(original)
            retire_real_output(output, identity, descriptor, output)
            self.assertEqual([args for args in calls if args[0]=='rm'], [('rm','-f',original)])
            self.assertFalse(live or output.exists() or work.exists())

    def test_bad_initial_identity_prevents_both_start_and_removal(self):
        for key in ('Id', 'Image', 'owner', 'reference'):
            with self.subTest(key=key):
                out = self.root/key
                out.mkdir()
                cid = 'a'*64
                info, = json.loads(container_info(out))
                if key == 'owner':
                    info['Config']['Labels']['goldenpath.java-test'] = 'SYNTHETIC_SECRET'
                elif key == 'reference':
                    info['Config']['Image'] = 'SYNTHETIC_SECRET'
                else:
                    info[key] = 'SYNTHETIC_SECRET'
                def docker(*args):
                    if args[0] == 'create':
                        (out/'java-test-container.id').write_text(cid)
                    return json.dumps([info]) if args[0] == 'inspect' else cid
                observed = {}
                with patch.object(J, 'docker', side_effect=docker) as client, patch.object(J.subprocess, 'run') as start:
                    _, _, _, retired, errors = J.execute(self.root, out, ['mvn'], observation=observed)
                self.assertEqual(observed['operation'], 'initial-inspect')
                self.assertIsNone(observed['processExitCode'])
                self.assertFalse(retired)
                self.assertNotIn('SYNTHETIC_SECRET', repr(errors))
                self.assertNotIn('rm', [call.args[0] for call in client.call_args_list])
                start.assert_not_called()


class Ownership(unittest.TestCase):
    def test_immutable_id_owner_and_image_required(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); cid='a'*64
            (root/'java-test-container.id').write_text(cid)
            correct={'Id':cid, 'Image':'sha256:'+'b'*64, 'Config':{'Labels':{'goldenpath.java-test':str(root)}, 'Image':J.PIN['builderImage']}}
            for key in ('Id', 'owner', 'image'):
                wrong=json.loads(json.dumps(correct))
                if key=='Id': wrong[key]='b'*64
                elif key=='owner': wrong['Config']['Labels']['goldenpath.java-test']='foreign'
                else: wrong['Config']['Image']='foreign'
                with patch.object(J, 'docker', side_effect=[cid,json.dumps([wrong])]) as docker:
                    with self.assertRaisesRegex(ValueError,'foreign'): J.cleanup(root)
                    self.assertEqual(docker.call_count,2)
            with patch.object(J, 'docker', side_effect=[cid,json.dumps([correct]),cid,'']) as docker:
                J.cleanup(root); self.assertEqual(docker.call_args_list[-2].args,('rm','-f',cid))
            with patch.object(J, 'docker', return_value='') as docker: J.cleanup(root)
            with patch.object(J, 'docker', side_effect=RuntimeError('transport')):
                with self.assertRaises(RuntimeError): J.cleanup(root)

    def test_absence_confirmation_and_ambiguous_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); cid = 'a'*64
            correct = {'Id':cid, 'Image':'sha256:'+'b'*64, 'Config':{'Labels':{'goldenpath.java-test':str(root)}, 'Image':J.PIN['builderImage']}}
            # In-memory ID allows retirement when receipt writing failed.
            with patch.object(J, 'docker', side_effect=[cid, json.dumps([correct]), cid, cid]):
                with self.assertRaisesRegex(ValueError, 'not confirmed'): J.cleanup(root, cid=cid)
            with patch.object(J, 'docker', return_value=cid) as docker:
                with self.assertRaisesRegex(ValueError, 'Unresolved'): J.cleanup(root, creation_attempted=True)
                self.assertEqual(docker.call_count, 1)  # No deletion by label alone.
            (root/'java-test-container.id').symlink_to(root/'missing')
            with self.assertRaisesRegex(ValueError, 'Symlinked'): J.cleanup(root)

def container_info(output):
    return json.dumps([dict(Id='a'*64, Image='sha256:'+'b'*64,
                            Config=dict(Image=J.PIN['builderImage'], Labels={'goldenpath.java-test':str(output)}))])


def exited(**state):
    return dict({'Status':'exited', 'StartedAt':'2026-01-01T00:00:00.123Z',
                 'ExitCode':0, 'OOMKilled':False, 'Running':False, 'Error':''}, **state)


class Execution(unittest.TestCase):
    def test_process_status_fresh_working_directory_limits_and_interrupt_cleanup(self):
        service=ROOT/'templates/java-http/service'
        for status in (0, 5, 'interrupt'):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as temp:
                out=Path(temp)/'observations'
                calls=[]
                def docker(*args):
                    calls.append(args)
                    if args[0]=='create':
                        (out/'java-test-container.id').write_text('a'*64)
                        return 'a'*64
                    if '--format' in args: return json.dumps(exited())
                    return container_info(out)
                def execute(command, **kwargs):
                    self.assertEqual(command, ['docker','start','-a','a'*64])
                    create=calls[0]
                    self.assertEqual(create[create.index('--workdir')+1], '/work/service')
                    self.assertEqual(create[create.index('--memory')+1], '1g')
                    self.assertEqual(create[create.index('--cpus')+1], '2')
                    self.assertEqual(create[create.index('--entrypoint')+1:],
                                     ('mvn', J.PIN['builderImage'], *J.MAVEN_ARGS, 'verify'))
                    self.assertNotIn('docker.sock', str(create))
                    mount=create[create.index('--mount')+1]
                    work=Path(mount.split('src=')[1].split(',dst=')[0])
                    self.assertTrue((work/'service/src/test/resources/greeting.json').is_file())
                    self.assertFalse((work/'service/target').exists())
                    reports=work/'service/target/surefire-reports'; reports.mkdir(parents=True)
                    (reports/'TEST-synthetic.xml').write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="synthetic" classname="Fixture"/></testsuite>')
                    if status=='interrupt': raise InterruptedError('synthetic interruption')
                    return type('Result', (), {'returncode':status})()
                with patch.object(J,'capacity'), patch.object(J,'docker',side_effect=docker), patch.object(J.subprocess,'run',side_effect=execute), patch.object(J,'cleanup') as cleanup:
                    if status==0:
                        J.run(service,out)
                        self.assertEqual(json.loads((out/'java-tests.json').read_text())['tests'],1)
                    else:
                        with self.assertRaises((ValueError,InterruptedError)): J.run(service,out)
                        self.assertFalse((out/'java-tests.json').exists())
                    cleanup.assert_called_once_with(out, cid='a'*64, creation_attempted=True)
                    self.assertTrue((out/'java-test-reports/TEST-synthetic.xml').is_file())
                    self.assertNotEqual((out/'java-test-exit.txt').read_text().strip(), '0' if status else '1')

class CollectionBoundary(unittest.TestCase):
    """Mocked Docker; all external contents are harmless synthetic sentinels."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='synthetic java boundary ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root/'evidence'
        self.sentinel = self.root/'external'
        self.sentinel.write_bytes(b'HARMLESS EXTERNAL SENTINEL: MUST NOT BE COLLECTED')
        self.work = None
        self.produce = lambda: None
        self.exit = 0
        self.retired = False
        self.state = exited()
        self.good = '<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="synthetic" classname="Fixture"/></testsuite>'

    def docker(self, *args):
        if args[0] == 'create':
            mount = args[args.index('--mount')+1]
            self.work = Path(mount.split('src=')[1].split(',dst=')[0])
            self.addCleanup(J.shutil.rmtree, self.work, ignore_errors=True)
            Path(args[args.index('--cidfile')+1]).write_text('a'*64)
            return 'a'*64
        if '--format' in args:
            return json.dumps(self.state)
        return container_info(self.out)

    def execute(self, *args, **kwargs):
        self.report = self.work/'service/target/surefire-reports'
        self.report.mkdir(parents=True)
        (self.report/'TEST-synthetic.xml').write_text(self.good)
        self.produce()
        if isinstance(self.exit, BaseException): raise self.exit
        return type('Result', (), {'returncode':self.exit})()

    def retire(self, *args, **kwargs):
        self.retired = True

    def run_mock(self, meter=None):
        with patch.object(J, 'capacity'), patch.object(J, 'docker', side_effect=self.docker), \
             patch.object(J.subprocess, 'run', side_effect=self.execute), \
             patch.object(J, 'cleanup', side_effect=self.retire) as cleanup:
            try:
                J.run(ROOT/'templates/java-http/service', self.out, meter=meter)
            finally:
                self.cleanup_calls = cleanup.call_count

    def assert_no_external(self):
        for file in self.out.rglob('*'):
            if file.is_file():
                self.assertNotIn(self.sentinel.read_bytes(), file.read_bytes(), str(file))
        self.assertFalse((self.out/'java-tests.json').exists())

    def test_interruption_during_publication_keeps_the_first_error(self):
        meter = ResolverCI.t.Meter(ResolverCI.env)
        self.exit, self.state = 1, exited(ExitCode=1)
        with patch.object(meter, 'publish', side_effect=KeyboardInterrupt):
            with self.assertRaisesRegex(ValueError, 'Java test process'):
                self.run_mock(meter)
        self.assertFalse(self.work.exists())
        self.assertIsNone(meter.channel.fd)

    def test_signal_during_execution_retires_channel_and_keeps_cancellation(self):
        import signal
        for sig in (signal.SIGINT, signal.SIGTERM):
            self.out = self.root / str(sig)
            self.produce = lambda: signal.raise_signal(sig)
            meter = ResolverCI.t.Meter(ResolverCI.env)
            previous = signal.signal(sig, signal.default_int_handler)
            try:
                with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(KeyboardInterrupt):
                    self.run_mock(meter)
            finally:
                signal.signal(sig, previous)
            self.assertEqual(self.cleanup_calls, 1)
            self.assertFalse(self.work.exists())
            self.assertIsNone(meter.channel.fd)
            self.assertEqual(json.loads(out.getvalue().split('::')[-1])['status'], 'CANCELLED')

    def test_complete_zero_window_does_not_read_log_or_use_other_invocation(self):
        import hmac
        t = ResolverCI.t
        meter = t.Meter(ResolverCI.env)
        def produce():
            slot = self.work / t.NAME
            fields = t.FRAME.pack(b'GPM1', 0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 73, 0, *([0]*18))
            slot.write_bytes(fields + hmac.digest(slot.read_bytes(), fields, 'sha256'))
            (self.out/'unit-tests.log').write_text('::notice::PRIVATE HTTP 429')
        self.produce = produce
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.run_mock(meter)
        self.assertEqual(out.getvalue().count('::notice '), 1)
        self.assertNotIn('PRIVATE', out.getvalue())
        record = json.loads(out.getvalue().split('::')[-1])
        self.assertEqual(record['status'], 'COMPLETE')
        self.assertEqual(record['transfers']['progressBytes'], 73)
        self.assertEqual(record['transfers']['terminalHttp']['429'], 0)
        self.assertEqual(record['transfers']['windowNs'], 0)
        self.assertFalse(self.work.exists())
        self.assertIsNone(meter.channel.fd)

    def test_meter_failure_and_forged_stdout_cannot_change_service_result(self):
        meter = ResolverCI.t.Meter(ResolverCI.env)
        def tamper():
            slot = self.work / ResolverCI.t.NAME
            slot.unlink()
            slot.write_bytes(b'::notice title=Maven telemetry::PRIVATE')
            (self.out/'unit-tests.log').write_bytes(b'::notice title=Maven telemetry::PRIVATE')
        self.produce = tamper
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.run_mock(meter)
        self.assertEqual(self.cleanup_calls, 1)
        self.assertTrue((self.out/'java-tests.json').is_file())
        self.assertFalse(self.work.exists())
        self.assertNotIn('PRIVATE', out.getvalue())
        record = json.loads(out.getvalue().split('::')[-1])
        self.assertEqual(record['status'], 'ERROR')
        self.assertIsNone(record['transfers'])

    def test_meter_on_verified_container_exit_preserves_failures_and_retirement(self):
        import hmac
        t = ResolverCI.t
        meter = t.Meter(ResolverCI.env)
        self.exit, self.state = 1, exited(ExitCode=1)
        def produce():
            slot = self.work / t.NAME
            fields = t.FRAME.pack(b'GPM1', 42, 1, 0, 1, 0, 0, 1, 1, 0, 0, 0, 0, *([0]*18))
            slot.write_bytes(fields + hmac.digest(slot.read_bytes(), fields, 'sha256'))
        self.produce = produce
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaisesRegex(ValueError, 'Java test process'):
            self.run_mock(meter)
        record = json.loads(out.getvalue().split('::')[-1])
        self.assertEqual(record['status'], 'PARTIAL')
        self.assertEqual(record['transfers']['terminalHttp']['429'], 1)
        self.assertFalse(self.work.exists())
        self.assertFalse((self.out/'java-tests.json').exists())
        self.assertEqual(self.cleanup_calls, 1)

    def test_meter_preparation_and_emit_errors_do_not_mask_collection_error(self):
        meter = ResolverCI.t.Meter(ResolverCI.env)
        self.produce = lambda: (self.report/'external.txt').symlink_to(self.sentinel)
        with patch.object(meter, 'prepare', side_effect=OSError), patch.object(meter, 'publish', side_effect=OSError):
            with self.assertRaises(J.UnsafeJavaOutput):
                self.run_mock(meter)
        self.assertEqual(self.cleanup_calls, 1)
        self.assertTrue(self.work.exists())  # Unsafe collection still requires explicit recovery.
        record = J.lifecycle.regular_json(self.out/'java-test-work.json')
        J.retire_work(self.work, record, {self.work.parent})
        self.assertFalse(self.work.exists())
        self.assert_no_external()

    def test_external_report_symlink_never_collected(self):
        self.produce = lambda: (self.report/'external.txt').symlink_to(self.sentinel)
        with self.assertRaises(Exception): self.run_mock()
        self.assert_no_external()
        self.assertTrue(self.retired)
        self.assertEqual(json.loads((self.out/'java-test-errors.json').read_text())[0]['type'], 'ValueError')

    def test_timeout_and_exit_receipt_enospc_still_retire(self):
        self.exit = subprocess.TimeoutExpired('synthetic docker start', 900)
        original = Path.write_text
        def write(path, *args, **kwargs):
            if path.name == 'java-test-exit.txt': raise OSError(errno.ENOSPC, 'synthetic ENOSPC')
            return original(path, *args, **kwargs)
        with patch.object(Path, 'write_text', write):
            with self.assertRaises(subprocess.TimeoutExpired): self.run_mock()
        self.assertEqual(self.cleanup_calls, 1)
        self.assert_no_external()

    def test_symlinked_roots_intermediate_and_artifacts(self):
        for kind in ('report-root', 'intermediate', 'target', 'service', 'repository', 'jar', 'pom'):
            with self.subTest(kind=kind):
                self.out = self.root/kind
                def produce():
                    if kind == 'report-root':
                        J.shutil.rmtree(self.report); self.report.symlink_to(self.root, target_is_directory=True)
                    elif kind == 'intermediate':
                        (self.report/'nested').symlink_to(self.root, target_is_directory=True)
                    elif kind in ('target', 'service'):
                        folder = self.work/'service'
                        if kind == 'target': folder /= 'target'
                        J.shutil.rmtree(folder); folder.symlink_to(self.root, target_is_directory=True)
                    elif kind == 'repository':
                        (self.work/'repository').symlink_to(self.root, target_is_directory=True)
                    else:
                        (self.report.parent/('generated.'+kind)).symlink_to(self.sentinel)
                self.produce = produce
                with self.assertRaises((ValueError, OSError)): self.run_mock()
                self.assert_no_external()
                self.assertEqual(self.cleanup_calls, 1)

    def test_fifo_and_socket_reject_without_opening(self):
        import socket
        for kind in ('fifo', 'socket'):
            with self.subTest(kind=kind):
                self.out = self.root/kind
                sock = socket.socket(socket.AF_UNIX)
                def produce():
                    path = self.report/'nonregular'
                    if kind == 'fifo': os.mkfifo(path)
                    else: sock.bind(str(path))
                self.produce = produce
                try:
                    with self.assertRaisesRegex(ValueError, 'Unsafe'): self.run_mock()
                    self.assert_no_external()
                finally: sock.close()

    def test_link_swap_at_open_cannot_read_external_target(self):
        original = os.open
        def open_file(path, flags, *args, **kwargs):
            if path == 'TEST-synthetic.xml':
                file = self.report/path
                file.unlink(); file.symlink_to(self.sentinel)
            return original(path, flags, *args, **kwargs)
        with patch.object(J.os, 'open', open_file):
            with self.assertRaises(OSError): self.run_mock()
        self.assert_no_external()

    def test_retirement_before_collection_and_safe_original_bytes(self):
        original = J.collect
        def collect(*args):
            self.assertTrue(self.retired)
            return original(*args)
        with patch.object(J, 'collect', side_effect=collect): self.run_mock()
        report = self.out/'java-test-reports/TEST-synthetic.xml'
        self.assertEqual(report.read_text(), self.good)
        receipt = json.loads((self.out/'java-tests.json').read_text())
        self.assertEqual(receipt['reports']['TEST-synthetic.xml'], R.digest(report))
        self.assertFalse(self.work.exists())

    def test_cleanup_failure_preserves_work_and_skips_collection(self):
        def fail(*args, **kwargs): raise RuntimeError('synthetic retirement failure')
        self.retire = fail
        with patch.object(J, 'collect') as collect:
            with self.assertRaisesRegex(RuntimeError, 'retirement failure'): self.run_mock()
            collect.assert_not_called()
        self.assertTrue(self.work.is_dir())
        self.assertTrue((self.out/'java-test-work.json').is_file())
        self.assertEqual((self.out/'java-test-container.id').read_text(), 'a'*64)
        self.assertFalse((self.out/'java-tests.json').exists())
        self.assertFalse((self.out/'java-test-exit.txt').exists())

    def test_delivery_collection_failure_retains_only_contained_recoverable_work(self):
        lifecycle = J.lifecycle.create(self.root, 'delivery', 'development')
        self.out = Path(lifecycle['stateDirectory'])
        self.produce = lambda: (self.report/'external.txt').symlink_to(self.sentinel)
        with self.assertRaisesRegex(ValueError, 'Unsafe'):
            self.run_mock()
        self.assertTrue(self.work.is_relative_to(Path(lifecycle['privateDirectory'])))
        self.assertTrue(self.work.exists())
        self.assertTrue((self.out/'java-test-errors.json').is_file())
        with patch.object(J, 'cleanup'):
            J.cleanup_work(self.out)
        self.assertFalse(self.work.exists())
        self.assert_no_external()

    def test_interruption_collection_enospc_keeps_primary(self):
        self.exit = InterruptedError('synthetic SIGINT')
        with patch.object(J, 'collect', side_effect=OSError(errno.ENOSPC, 'synthetic ENOSPC')):
            with self.assertRaisesRegex(InterruptedError, 'SIGINT') as caught: self.run_mock()
        self.assertIn('ENOSPC', str(caught.exception.__notes__))
        self.assertEqual(self.cleanup_calls, 1)
        self.assertTrue(self.work.is_dir())
        self.assert_no_external()

    def test_exit_and_manifest_write_failures(self):
        original = Path.write_text
        for name in ('java-test-container.json', 'java-test-exit.txt', 'java-build-artifacts.json', 'java-tests.json.partial'):
            with self.subTest(name=name):
                self.out = self.root/name
                def write(path, *args, **kwargs):
                    if path.name == name: raise OSError(errno.ENOSPC, 'synthetic write failure')
                    return original(path, *args, **kwargs)
                with patch.object(Path, 'write_text', write):
                    with self.assertRaisesRegex(OSError, 'write failure'): self.run_mock()
                self.assertEqual(self.cleanup_calls, 1)
                self.assert_no_external()

    def test_artifact_read_and_hash_failures(self):
        self.produce = lambda: (self.report.parent/'app.jar').write_bytes(b'synthetic jar')
        for operation in ('read', 'hash'):
            self.out = self.root/operation
            if operation == 'read':
                failure = patch.object(J.os, 'read', side_effect=OSError('synthetic read failure'))
            else:
                failure = patch.object(J.hashlib, 'sha256', side_effect=ValueError('synthetic hash failure'))
            with failure:
                with self.assertRaisesRegex((OSError, ValueError), 'failure'): self.run_mock()
            self.assertEqual(self.cleanup_calls, 1)
            self.assert_no_external()

    def test_collection_limits_and_normal_artifact(self):
        self.produce = lambda: (self.report.parent/'app.jar').write_bytes(b'synthetic jar')
        for bound in ('MAX_ENTRIES', 'MAX_DEPTH', 'MAX_FILE_BYTES', 'MAX_ARTIFACT_BYTES',
                      'MAX_REPORT_FILE_BYTES', 'MAX_REPORT_BYTES'):
            with self.subTest(bound=bound):
                self.out = self.root/bound
                with patch.object(J, bound, 0):
                    with self.assertRaisesRegex(ValueError, 'limit exceeded'): self.run_mock()
                self.assertEqual(self.cleanup_calls, 1)
                self.assert_no_external()
        self.out = self.root/'normal'
        self.run_mock()
        manifest = json.loads((self.out/'java-build-artifacts.json').read_text())
        self.assertEqual(manifest, [{'path':'service/target/app.jar',
                                   'sha256':J.hashlib.sha256(b'synthetic jar').hexdigest()}])

    def test_process_failure_with_valid_reports_remains_failure(self):
        self.exit = 7
        with self.assertRaisesRegex(ValueError, 'exit status 7'): self.run_mock()
        self.assertTrue((self.out/'java-test-reports/TEST-synthetic.xml').exists())
        self.assert_no_external()

    def test_oom_running_and_daemon_error_are_failures(self):
        for key, value in (('OOMKilled', True), ('Running', True), ('Error', 'synthetic daemon failure'), ('ExitCode', 137)):
            with self.subTest(key=key):
                self.out = self.root/key
                self.state = exited()
                self.state[key] = value
                with self.assertRaisesRegex(ValueError, 'process failed'): self.run_mock()
                self.assert_no_external()

    def test_runner_preserves_stale_report_times(self):
        self.produce = lambda: os.utime(self.report/'TEST-synthetic.xml', ns=(1, 1))
        with self.assertRaisesRegex(ValueError, 'Stale'): self.run_mock()
        self.assertEqual((self.out/'java-test-reports/TEST-synthetic.xml').stat().st_mtime_ns, 1)
        self.assert_no_external()

    def test_execution_and_cleanup_failures_both_recorded(self):
        self.exit = subprocess.TimeoutExpired('synthetic docker start', 900)
        def fail(*args, **kwargs): raise RuntimeError('synthetic retirement failure')
        self.retire = fail
        with self.assertRaises(subprocess.TimeoutExpired) as caught: self.run_mock()
        self.assertIn('retirement failure', str(caught.exception.__notes__))
        self.assertTrue(self.work.exists())
        self.assert_no_external()

class RunnerDiagnostics(unittest.TestCase):
    """Real runner/collection/retirement with synthetic container responses."""
    setUp = CollectionBoundary.setUp
    docker = CollectionBoundary.docker
    execute = CollectionBoundary.execute
    retire = CollectionBoundary.retire

    def invoke(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(J, 'capacity'), patch.object(J, 'docker', side_effect=self.docker), \
             patch.object(J.subprocess, 'run', side_effect=self.execute), \
             patch.object(J, 'cleanup', side_effect=self.retire), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = J.main([str(ROOT/'templates/java-http/service'), str(self.out)])
        summaries = [json.loads(line.removeprefix('Java test summary ')) for line in stderr.getvalue().splitlines()
                     if line.startswith('Java test summary ')]
        self.assertEqual(len(summaries), 1)
        self.assertEqual(code, summaries[0]['commandExitCode'])
        return code, summaries[0], stdout.getvalue(), stderr.getvalue()

    def failing_process(self):
        self.exit = 1
        self.state['ExitCode'] = 1

    def test_assertion_diagnostic_precedes_work_retirement_and_final_summary_is_truthful(self):
        self.failing_process()
        self.good = '<testsuite tests="1" failures="1" errors="0" skipped="0"><testcase name="synthetic" classname="Fixture"><failure type="org.opentest4j.AssertionFailedError">SYNTHETIC_SECRET ::error::unsafe</failure></testcase></testsuite>'
        original = J.retire_work
        def remove(*args):
            self.assertTrue(self.retired)
            self.assertTrue(self.work.exists())
            self.assertIn('Java test diagnostic ', sys.stderr.getvalue())
            self.assertNotIn('SYNTHETIC_SECRET', sys.stderr.getvalue())
            return original(*args)
        with patch.object(J, 'retire_work', side_effect=remove):
            code, summary, stdout, stderr = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual((summary['phase'], summary['category']), ('tests', 'assertion-failure'))
        self.assertEqual(summary['processExitCode'], 1)
        self.assertEqual(summary['diagnostic'], {'tests': 1, 'assertionsFailed': 1})
        self.assertEqual((summary['cleanup'], summary['temporaries'], summary['collection']), ('complete', 'retired', 'complete'))
        self.assertFalse(self.work.exists())
        self.assertNotIn('Traceback', stderr)
        self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)

    def test_compilation_dependency_and_jvm_messages_use_only_safe_categories(self):
        self.failing_process()
        for category, message in (
            ('compilation-failure', '[ERROR] COMPILATION ERROR :'),
            ('dependency-resolution', '[ERROR] Could not transfer artifact synthetic:secret:1 from https://token@invalid/'),
            ('jvm-termination', '# A fatal error has been detected by the Java Runtime Environment:')):
            with self.subTest(category=category):
                self.out = self.root/category
                def produce():
                    with (self.out/'unit-tests.log').open('ab') as log:
                        log.write(('SYNTHETIC_SECRET\n::error::unsafe\n'*1000+message+'\n').encode())
                self.produce = produce
                code, summary, stdout, stderr = self.invoke()
                self.assertEqual(code, 1)
                self.assertEqual(summary['category'], category)
                self.assertTrue(summary['diagnostic']['truncated'])
                self.assertLess(len(stderr), 4096)
                self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)
                self.assertNotIn('https://token@', stdout+stderr)
                self.assertFalse(self.work.exists())

    def test_timeout_interruption_and_oom_only_report_known_exit_codes(self):
        for category, exception, state, expected in (
            ('timeout', subprocess.TimeoutExpired('SYNTHETIC_SECRET', 900), {}, None),
            ('interrupted', InterruptedError('SYNTHETIC_SECRET'), {}, None),
            ('out-of-memory', 0, {'OOMKilled': True, 'ExitCode': 137}, 137)):
            with self.subTest(category=category):
                self.out = self.root/category
                self.exit = exception
                self.state = exited(**state)
                code, summary, stdout, stderr = self.invoke()
                self.assertEqual(code, 1)
                self.assertEqual(summary['category'], category)
                self.assertEqual(summary['processExitCode'], expected)
                self.assertEqual(summary['cleanup'], 'complete')
                self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)

    def test_client_failure_or_unfinished_state_is_not_a_maven_rejection(self):
        for state, expected in (({}, 0), ({'Running': True}, None), ({'Error': 'SYNTHETIC_SECRET'}, None)):
            with self.subTest(state=state):
                self.out = self.root/('client-'+str(len(list(self.root.iterdir()))))
                self.exit = 9
                self.state = exited(**state)
                with patch.object(J.reports, 'process_diagnostic') as classify:
                    code, summary, stdout, stderr = self.invoke()
                    classify.assert_not_called()
                self.assertEqual(code, 1)
                self.assertEqual(summary['processExitCode'], expected)
                self.assertNotEqual(summary['category'], 'assertion-failure')
                self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)
                if expected == 0:
                    self.assertEqual(summary['symptom'], 'client-failure')
                    self.assertIn('Docker client failed with exit status 9', (self.out/'java-test-errors.json').read_text())

    def test_bad_state_lookup_does_not_replace_first_client_failure_or_invent_a_process_exit(self):
        self.exit = 125
        self.state = {'Status':'created', 'Error':'SYNTHETIC_SECRET'}
        code, result, stdout, stderr = self.invoke()
        errors = (self.out/'java-test-errors.json').read_text()
        self.assertEqual((code, result['operation'], result['symptom']), (1, 'start', 'client-failure'))
        self.assertIsNone(result['processExitCode'])
        self.assertNotIn('SYNTHETIC_SECRET', errors+stdout+stderr)
        first, later = json.loads(errors)
        self.assertEqual(first['message'], 'Docker client failed with exit status 125')
        self.assertEqual(later['stage'], 'state inspection')

    def test_cleanup_failure_after_success_keeps_verified_process_zero(self):
        def fail(*args, **kwargs):
            raise J.DockerFailure('client-failure')
        self.retire = fail
        code, result, _, _ = self.invoke()
        self.assertEqual((code, result['operation'], result['category']), (1, 'cleanup', 'cleanup-failure'))
        self.assertEqual(result['processExitCode'], 0)
        self.assertEqual((result['temporaries'], result['collection']), ('recovery-pending', 'not-executed'))
        self.assertFalse((self.out/'java-tests.json').exists())

    def test_never_started_or_malformed_state_cannot_issue_success_or_an_exit_code(self):
        for i, invalid in enumerate((dict(Status='created'), dict(StartedAt='0001-01-01T00:00:00Z'),
                                     dict(ExitCode=False), dict(ExitCode=256), dict(OOMKilled='false'),
                                     dict(Running=0), dict(Error='SYNTHETIC_SECRET'))):
            with self.subTest(fields=list(invalid)):
                self.out = self.root/str(i)
                self.state = exited(**invalid)
                code, summary, stdout, stderr = self.invoke()
                self.assertEqual((code, summary['operation'], summary['category']),
                                 (1, 'state-inspect', 'process-state-error'))
                self.assertIsNone(summary['processExitCode'])
                self.assertFalse((self.out/'java-tests.json').exists())
                self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr+(self.out/'java-test-errors.json').read_text())

    def test_missing_and_invalid_reports_are_verification_failures(self):
        for category, content in (('missing-report', None), ('invalid-report', '<testsuite'), ('invalid-report', '<unrelated/>')):
            with self.subTest(category=category, content=content):
                self.out = self.root/('report-'+str(len(list(self.root.iterdir()))))
                def produce():
                    path = self.report/'TEST-synthetic.xml'
                    if content is None:path.unlink()
                    else:path.write_text(content)
                self.produce = produce
                code, summary, _, _ = self.invoke()
                self.assertEqual(code, 1)
                self.assertEqual((summary['phase'], summary['category']), ('verification', category))
                self.assertEqual(summary['processExitCode'], 0)
                self.assertEqual(summary['temporaries'], 'retired')

    def test_log_link_or_special_file_is_never_read(self):
        for kind in ('symlink', 'fifo'):
            with self.subTest(kind=kind):
                self.out = self.root/kind
                def produce():
                    log = self.out/'unit-tests.log'; log.unlink()
                    if kind == 'symlink':log.symlink_to(self.sentinel)
                    else:os.mkfifo(log)
                self.produce = produce
                code, summary, stdout, stderr = self.invoke()
                self.assertEqual(code, 1)
                self.assertEqual(summary['category'], 'unsafe-output')
                self.assertNotIn('HARMLESS EXTERNAL SENTINEL', stdout+stderr)
                self.assertFalse(self.work.exists())

    def test_log_creation_race_never_overwrites_or_follows_existing_output(self):
        original_docker = self.docker
        for kind in ('regular', 'symlink', 'fifo'):
            with self.subTest(kind=kind):
                self.out = self.root/('log-create-'+kind)
                def docker(*args):
                    result = original_docker(*args)
                    if args[0] == 'create':
                        log = self.out/'unit-tests.log'
                        if kind == 'regular':log.write_bytes(b'OWNED SYNTHETIC ORIGINAL')
                        elif kind == 'symlink':log.symlink_to(self.sentinel)
                        else:os.mkfifo(log)
                    return result
                before = self.sentinel.read_bytes()
                with patch.object(self, 'docker', side_effect=docker):
                    code, summary, stdout, stderr = self.invoke()
                self.assertEqual((code, summary['category']), (1, 'unsafe-output'))
                self.assertIsNone(summary['processExitCode'])
                self.assertEqual(self.sentinel.read_bytes(), before)
                if kind == 'regular':self.assertEqual((self.out/'unit-tests.log').read_bytes(), b'OWNED SYNTHETIC ORIGINAL')
                self.assertNotIn('HARMLESS EXTERNAL SENTINEL', stdout+stderr)

    def test_diagnostic_failure_keeps_primary_and_still_retires(self):
        self.failing_process()
        with patch.object(J.reports, 'process_diagnostic', side_effect=RuntimeError('SYNTHETIC_SECRET')):
            code, summary, stdout, stderr = self.invoke()
        self.assertEqual((code, summary['category'], summary['processExitCode']), (1, 'unknown', 1))
        self.assertEqual(summary['temporaries'], 'retired')
        self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)
        self.assertFalse(self.work.exists())

    def test_initial_formatter_failure_preserves_primary_and_cleanup(self):
        self.failing_process()
        with patch.object(J, 'failure_diagnostic', side_effect=RuntimeError('SYNTHETIC_SECRET')):
            code, summary, stdout, stderr = self.invoke()
        self.assertEqual((code, summary['category']), (1, 'unknown'))
        self.assertEqual(summary['temporaries'], 'retired')
        self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)
        self.out = self.root/'api-primary'
        with patch.object(J, 'failure_diagnostic', side_effect=RuntimeError('SYNTHETIC_SECRET')), \
             contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'exit status 1'):
                CollectionBoundary.run_mock(self)
        self.assertTrue(self.retired)
        self.assertFalse(self.work.exists())

    def test_failed_collection_never_exposes_partial_diagnostics(self):
        self.failing_process()
        self.produce = lambda: (self.report/'unsafe').symlink_to(self.sentinel)
        with patch.object(J.reports, 'process_diagnostic') as classify:
            code, summary, stdout, stderr = self.invoke()
            classify.assert_not_called()
        self.assertEqual(code, 1)
        self.assertEqual(summary['category'], 'unknown')
        self.assertEqual((summary['collection'], summary['temporaries']), ('failed', 'recovery-pending'))
        self.assertTrue(self.work.exists())

    def test_work_cleanup_failure_cannot_publish_success(self):
        with patch.object(J, 'retire_work', side_effect=OSError('SYNTHETIC_SECRET')):
            code, summary, stdout, stderr = self.invoke()
        self.assertEqual((code, summary['category']), (1, 'cleanup-failure'))
        self.assertEqual((summary['cleanup'], summary['temporaries']), ('pending', 'recovery-pending'))
        self.assertFalse((self.out/'java-tests.json').exists())
        self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)

    def test_existing_error_receipt_is_not_overwritten_or_followed(self):
        self.out.mkdir()
        (self.out/'java-test-errors.json').symlink_to(self.sentinel)
        self.failing_process()
        original = self.sentinel.read_bytes()
        code, summary, _, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertEqual(self.sentinel.read_bytes(), original)
        self.assertEqual(summary['temporaries'], 'retired')

    def test_preflight_capacity_categories_safe_identity_and_native_annotation(self):
        for error, category in ((J.JavaCapacityError('SYNTHETIC_SECRET'), 'insufficient-capacity'),
                                (PermissionError('SYNTHETIC_SECRET'), 'capacity-unavailable')):
            with self.subTest(category=category):
                stdout, stderr = io.StringIO(), io.StringIO()
                with patch.object(J, 'capacity', side_effect=error), patch.dict(os.environ, {
                    'GITHUB_ACTIONS':'true', 'GITHUB_SHA':'a'*40, 'GITHUB_RUN_ID':'123', 'GITHUB_RUN_ATTEMPT':'2'}), \
                     contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = J.main([str(ROOT/'templates/java-http/service'), str(self.out)])
                summary = json.loads(stderr.getvalue().removeprefix('Java test summary '))
                self.assertEqual((code, summary['category']), (1, category))
                self.assertIsNone(summary['processExitCode'])
                self.assertEqual((summary['cleanup'], summary['temporaries']), ('not-required', 'not-created'))
                self.assertEqual(summary['revision'], 'a'*40)
                self.assertEqual((summary['ciRunId'], summary['ciRunAttempt']), ('123', '2'))
                self.assertEqual(len(stdout.getvalue().splitlines()), 1)
                self.assertTrue(stdout.getvalue().startswith('::error title=Java test summary::'))
                self.assertNotIn('SYNTHETIC_SECRET', stdout.getvalue()+stderr.getvalue())

    def test_success_is_brief_and_untrusted_ci_identity_is_omitted(self):
        with patch.dict(os.environ, {'GITHUB_SHA':'::error::unsafe', 'GITHUB_RUN_ID':'1\n::error::bad', 'GITHUB_RUN_ATTEMPT':'9'*21}):
            code, summary, _, stderr = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual(len(stderr.splitlines()), 1)
        self.assertEqual(summary['category'], 'success')
        self.assertEqual(summary['temporaries'], 'retired')
        self.assertNotIn('revision', summary)
        self.assertNotIn('ciRunId', summary)
        self.assertNotIn('ciRunAttempt', summary)

    def test_maven_rate_limit_is_not_a_registry_signal(self):
        self.failing_process()
        def produce():
            with (self.out/'unit-tests.log').open('ab') as log:
                log.write(b'[ERROR] Could not transfer artifact org.junit.jupiter:junit-jupiter:jar:1 '
                          b'from/to central (https://SYNTHETIC_SECRET/): HTTP Status: 429\n')
        self.produce = produce
        code, result, stdout, stderr = self.invoke()
        self.assertEqual((code, result['operation'], result['category']), (1, 'start', 'dependency-resolution'))
        self.assertEqual(result['diagnostic']['httpStatus'], 429)
        self.assertNotIn('symptom', result)
        self.assertNotIn('SYNTHETIC_SECRET', stdout+stderr)

    def test_resolution_summary_and_annotation_agree_after_retirement(self):
        self.failing_process()
        def produce():
            with (self.out/'unit-tests.log').open('ab') as log:
                log.write(b'[ERROR] Could not transfer artifact org.junit.jupiter:junit-jupiter:pom:SECRET '
                          b'from/to central (https://PRIVATE/): status code: 503, reason phrase: unavailable\n')
        self.produce = produce
        with patch.dict(os.environ, {'GITHUB_ACTIONS':'true'}):
            code, summary, stdout, stderr = self.invoke()
        self.assertEqual((code, summary['cleanup'], summary['temporaries']), (1,'complete','retired'))
        self.assertEqual(summary['diagnostic']['httpStatus'],503)
        notice = json.loads(stdout.split('::error title=Java test summary::')[1])
        self.assertEqual(notice['diagnostic'], summary['diagnostic'])
        self.assertNotRegex(stdout+stderr, 'SECRET|PRIVATE|https:|org.junit')

    def test_api_negative_is_not_an_actions_error_annotation(self):
        self.failing_process()
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {'GITHUB_ACTIONS':'true'}), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            with self.assertRaises(ValueError):CollectionBoundary.run_mock(self)
        self.assertIn('Java test summary ', stderr.getvalue())
        self.assertNotIn('::error', stdout.getvalue())

def real_link_negative(output):
    """Real pinned-container fixture; deliberately creates a harmless dangling link.

    Runs sequentially after the normal real service test in CI. The sentinel is
    outside the producer mount; neither credentials nor the Docker socket enter.
    Capacity and ownership checks are the ordinary runner's, without overrides.
    """
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='gp-real-java-link-') as temporary:
        fixture = Path(temporary)
        sentinel = fixture/'harmless-external-sentinel'
        content = ('HARMLESS EXTERNAL SENTINEL '+os.urandom(32).hex()).encode()
        sentinel.write_bytes(content)
        service = fixture/'service'
        J.shutil.copytree(ROOT/'templates/java-http/service', service)
        (service/'src/test/java/trial/GeneratedLinkTest.java').write_text(
            'package trial;\nimport java.nio.file.*;\nimport org.junit.jupiter.api.Test;\n'
            'class GeneratedLinkTest { @Test void generatedLink() throws Exception {\n'
            'Files.createDirectories(Path.of("target/surefire-reports"));\n'
            'Files.createSymbolicLink(Path.of("target/surefire-reports/external.txt"), '
            'Path.of('+json.dumps(str(sentinel))+'));\n}}\n')
        attempt = output/'attempt'
        with (output/'runner.log').open('w') as log:
            process = subprocess.run([sys.executable, str(ROOT/'src/java-tests.py'),
                                      str(service), str(attempt)], stdout=log, stderr=subprocess.STDOUT)
        if process.returncode == 0 or (attempt/'java-tests.json').exists():
            raise AssertionError('Unsafe generated link was accepted')
        errors = json.loads((attempt/'java-test-errors.json').read_text())
        if len(errors) != 1 or errors[0]['stage'] != 'collection' or errors[0]['type'] != 'ValueError' or not errors[0]['message'].startswith('Unsafe Java generated entry'):
            raise AssertionError('Failure is not attributable to generated-link rejection')
        if (attempt/'java-test-exit.txt').read_text().strip() != '0':
            raise AssertionError('Maven did not complete successfully before collection rejection')
        cid = (attempt/'java-test-container.id').read_text().strip()
        if J.docker('ps', '-aq', '--no-trunc', '--filter', 'id='+cid):
            raise AssertionError('Producer was not retired')
        hashes = {}
        for file in output.rglob('*'):
            if file.is_symlink(): raise AssertionError('Uploadable evidence contains a symlink')
            if file.is_file():
                data = file.read_bytes()
                if content in data: raise AssertionError('External sentinel contents retained')
                hashes[str(file.relative_to(output))] = hashlib.sha256(data).hexdigest()
        (output/'boundary-result.json').write_text(json.dumps({
            'boundary': 'real-java-container-generated-link', 'result': 'REJECTED',
            'container': cid, 'retired': True, 'externalBytesRetained': False,
            'runnerExit': process.returncode, 'files': hashes}, indent=2)+'\n')
        # The runner deliberately retains rejected work for diagnosis. This test
        # owns it, has verified producer absence and has retained original logs.
        recovery = json.loads((attempt/'java-test-work.json').read_text())
        work = Path(recovery['path'])
        info = work.lstat()
        if work.is_symlink() or (info.st_dev, info.st_ino) != (recovery['device'], recovery['inode']):
            raise AssertionError('Recovery work identity changed')
        J.shutil.rmtree(work)  # fd-safe shutil.rmtree does not follow fixture links.


def retire_created_output(output, identity, directory_fd=None):
    """Use the existing fd-bound retirement for an explicitly owned CI fixture."""
    spec = importlib.util.spec_from_file_location('workflow_retirement',
        ROOT/'implementation/tests/scenarios/workflows.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.retire(output, identity, directory_fd)


def create_real_output(output):
    """Allocate a new fixture; no entry point adopts a pre-existing directory."""
    output = Path(os.path.abspath(output))
    if output.resolve() != output:
        raise ValueError('Noncanonical Java CI fixture')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    descriptor = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    info = os.fstat(descriptor)
    return output, descriptor, (info.st_dev, info.st_ino)


def check_created_output(output, identity, descriptor):
    """Prove that the current name still selects the directory pinned at creation."""
    import stat
    named, opened = output.lstat(), os.fstat(descriptor)
    if (output.resolve(strict=True) != output or any(
            not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or (info.st_dev, info.st_ino) != identity for info in (named, opened))):
        raise ValueError('Java CI directory identity changed; recovery refused')


def retire_real_output(output, identity, descriptor, evidence,
                       evidence_identity=None, evidence_descriptor=None):
    # Recovery reads resource receipts by path. Reject a replacement before any
    # such reads, not only before the later descriptor-bound file retirement.
    check_created_output(output, identity, descriptor)
    if evidence == output:
        J.cleanup_work(evidence)
    elif evidence_descriptor is not None:
        if evidence.parent != output:
            raise ValueError('Unexpected Java CI evidence directory')
        check_created_output(evidence, evidence_identity, evidence_descriptor)
        J.cleanup_work(evidence)
    elif evidence.exists() or evidence.is_symlink():
        raise ValueError('Java CI evidence ownership was not recorded')
    retire_created_output(output, identity, descriptor)


def run_real_command(argv, observation, timeout=None, **kwargs):
    """Keep make/runner clients in one owned group until it is confirmed closed."""
    import signal
    process = subprocess.Popen(argv, start_new_session=True, **kwargs)
    observation['retired'] = False
    owner = None
    try:
        try:
            owner = J.lifecycle.identity(process.pid)
        except (FileNotFoundError, ProcessLookupError):
            owner = {'pid':process.pid, 'startTicks':None,
                     'bootId':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
        return subprocess.CompletedProcess(argv, process.wait(timeout=timeout))
    finally:
        try:
            if owner is None:
                J.lifecycle.group_signal(process, signal.SIGKILL)
                process.wait(timeout=5)
            else:
                J.lifecycle.retire_group(owner)
                process.wait(timeout=5)
                observation['retired'] = True
        except BaseException:
            pass  # The caller retains recovery and reports incomplete retirement.


def real_service(output):
    """Run the unchanged real positive command, then retire its explicit output."""
    import signal
    output, descriptor, identity = create_real_output(output)
    status, primary, producer = 1, None, {}
    def interrupted(signum, _frame):
        raise InterruptedError('Real Java fixture interrupted')
    handlers = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        process = run_real_command(['make', '-C', str(ROOT/'implementation'), 'test-java',
            'JAVA_TEST_OUTPUT='+str(output), '--silent', '--no-print-directory'], producer)
        status = process.returncode if process.returncode >= 0 else 128-process.returncode
    except BaseException as error:
        primary = error
        raise
    finally:
        for sig in handlers:
            signal.signal(sig, signal.SIG_IGN)
        try:
            # A returned Make command must explicitly confirm group retirement.
            # Only a pre-launch exception can leave no producer to retire.
            if (primary is None or producer) and producer.get('retired') is not True:
                raise ValueError('Java client retirement remains unconfirmed')
            retire_real_output(output, identity, descriptor, output)
            print('Java service test reports retired after producer cleanup.')
        except BaseException:
            print('::error title=Java test cleanup::Owned recovery material remains pending; no reports were published.')
            if primary is not None:
                primary.add_note('Java service fixture cleanup remains pending')
            status = status or 1
        finally:
            os.close(descriptor)
            for sig, previous in handlers.items():
                signal.signal(sig, previous)
    return status


class RealServiceLifecycleTests(unittest.TestCase):
    def setUp(self):
        import io
        temporary = tempfile.TemporaryDirectory(prefix='gp-ci-output-test-')
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name)
        self.output = self.parent/'java-service-tests'
        console = patch('sys.stdout', new=io.StringIO())
        console.start()
        self.addCleanup(console.stop)

    def test_success_and_failure_preserve_command_code_and_retire_output(self):
        for status in (0, 2):
            with self.subTest(status=status):
                def run(argv, observation, **kwargs):
                    self.assertEqual(argv[:4], ['make', '-C', str(ROOT/'implementation'), 'test-java'])
                    self.assertEqual(argv[4], 'JAVA_TEST_OUTPUT='+str(self.output))
                    self.assertNotIn('stdout', kwargs)
                    self.assertNotIn('stderr', kwargs)
                    observation['retired'] = True
                    (self.output/'original.txt').write_text('synthetic report')
                    return subprocess.CompletedProcess(argv, status)
                def cleanup(path):
                    self.assertTrue((path/'original.txt').is_file())
                with patch(__name__+'.run_real_command', side_effect=run), patch.object(J, 'cleanup_work', side_effect=cleanup):
                    self.assertEqual(real_service(self.output), status)
                self.assertFalse(self.output.exists())

    def test_preexisting_directory_is_never_adopted(self):
        self.output.mkdir()
        sentinel = self.output/'sentinel'
        sentinel.write_text('must remain')
        with patch(__name__+'.run_real_command') as command, patch.object(J, 'cleanup_work') as cleanup:
            with self.assertRaises(FileExistsError):
                real_service(self.output)
        command.assert_not_called()
        cleanup.assert_not_called()
        self.assertEqual(sentinel.read_text(), 'must remain')

    def test_replaced_output_is_rejected_before_resource_recovery(self):
        original = self.parent/'original-output'
        def run(argv, observation):
            observation['retired'] = True
            (self.output/'owned.txt').write_text('owned recovery material')
            self.output.rename(original)
            self.output.mkdir()
            (self.output/'foreign.txt').write_text('foreign recovery material')
            return subprocess.CompletedProcess(argv, 0)
        with patch(__name__+'.run_real_command', side_effect=run), patch.object(J, 'cleanup_work') as cleanup:
            self.assertEqual(real_service(self.output), 1)
        cleanup.assert_not_called()
        self.assertEqual((self.output/'foreign.txt').read_text(), 'foreign recovery material')
        self.assertEqual((original/'owned.txt').read_text(), 'owned recovery material')

    def test_replaced_attempt_is_rejected_before_resource_recovery(self):
        def run(argv, observation, **kwargs):
            observation['retired'] = True
            attempt = Path(argv[-1])
            self.assertTrue(attempt.is_dir(), 'Attempt must be allocated before the child starts')
            (attempt/'owned.txt').write_text('owned recovery material')
            attempt.rename(self.output/'original-attempt')
            attempt.mkdir()
            (attempt/'foreign.txt').write_text('foreign recovery material')
            return subprocess.CompletedProcess(argv, 1)
        with patch(__name__+'.run_real_command', side_effect=run), patch.object(J, 'cleanup_work') as cleanup, \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'identity changed'):
                real_assertion_negative(self.output)
        cleanup.assert_not_called()
        self.assertEqual((self.output/'attempt/foreign.txt').read_text(), 'foreign recovery material')
        self.assertEqual((self.output/'original-attempt/owned.txt').read_text(), 'owned recovery material')

    def test_controlled_assertion_uses_preallocated_attempt_and_retires(self):
        def run(argv, observation, *, stdout, **kwargs):
            observation['retired'] = True
            attempt = Path(argv[-1])
            self.assertTrue(attempt.is_dir())
            (attempt/'java-test-work.json').write_text(json.dumps({'path':str(self.parent/'retired-work')}))
            (attempt/'java-test-exit.txt').write_text('7\n')
            (attempt/'java-test-container.id').write_text('a'*64)
            summary = {'category':'assertion-failure', 'phase':'tests', 'commandExitCode':1,
                'processExitCode':7, 'cleanup':'complete', 'temporaries':'retired',
                'collection':'complete', 'diagnostic':{'tests':3, 'assertionsFailed':1}}
            stdout.write(b'Java test summary '+json.dumps(summary).encode()+b'\n')
            return subprocess.CompletedProcess(argv, 1)
        console = io.StringIO()
        with patch(__name__+'.run_real_command', side_effect=run), patch.object(J, 'docker', return_value=''), \
             patch.object(J, 'cleanup_work') as cleanup, contextlib.redirect_stdout(console):
            real_assertion_negative(self.output)
        cleanup.assert_called_once_with(self.output/'attempt')
        self.assertFalse(self.output.exists())
        notice = json.loads(console.getvalue().split('::', 2)[2])
        self.assertEqual(notice['processExitCode'], 7)
        self.assertEqual(notice['fixture'], 'retired')

    def test_complete_notice_precedes_outer_retirement_and_cannot_override_failure(self):
        import hmac
        t = ResolverCI.t
        for retired, status in ((None, 0), (False, 0), (True, 0), (True, 2)):
            with self.subTest(retired=retired, status=status):
                output = self.parent / f'java-{retired}-{status}'
                def run(argv, observation):
                    meter = t.Meter(ResolverCI.env)
                    meter.prepare(output)
                    slot = output / t.NAME
                    frame = t.FRAME.pack(b'GPM1', 42, 1, 0, 0, 0, 0, 1, 0, 1, 0, 7, 0, *([0]*18))
                    slot.write_bytes(frame + hmac.digest(slot.read_bytes(), frame, 'sha256'))
                    meter.capture(True)
                    meter.publish(dict(category='success', cleanup='complete', collection='complete',
                                       temporaries='retired', processExitCode=0, commandExitCode=0))
                    if retired is not None:
                        observation['retired'] = retired
                    return subprocess.CompletedProcess(argv, status)
                failure = RuntimeError('pending recovery') if retired else None
                with patch(__name__+'.run_real_command', side_effect=run), \
                     patch.object(J, 'cleanup_work', side_effect=failure) as cleanup, \
                     contextlib.redirect_stdout(io.StringIO()) as console:
                    self.assertEqual(real_service(output), status or 1)
                notice, error = console.getvalue().splitlines()
                self.assertEqual(json.loads(notice.split('::')[-1])['status'], 'COMPLETE')
                self.assertTrue(error.startswith('::error title=Java test cleanup::'))
                self.assertEqual(cleanup.called, bool(retired))
                self.assertTrue(output.exists())

    def test_cleanup_failure_preserves_primary_code_and_recovery(self):
        for status in (0, 2):
            with self.subTest(status=status):
                output = self.parent/('java-'+str(status))
                def run(argv, observation):
                    observation['retired'] = True
                    return subprocess.CompletedProcess(argv, status)
                with patch(__name__+'.run_real_command', side_effect=run), \
                     patch.object(J, 'cleanup_work', side_effect=RuntimeError('synthetic pending recovery')):
                    self.assertEqual(real_service(output), status or 1)
                self.assertTrue(output.exists())

    def test_interruption_preserves_primary_and_retires_output(self):
        with patch(__name__+'.run_real_command', side_effect=InterruptedError('synthetic interruption')), \
             patch.object(J, 'cleanup_work'):
            with self.assertRaisesRegex(InterruptedError, 'synthetic interruption'):
                real_service(self.output)
        self.assertFalse(self.output.exists())

    def test_unconfirmed_client_retirement_never_discards_recovery(self):
        def run(argv, observation):
            observation['retired'] = False
            return subprocess.CompletedProcess(argv, 2)
        with patch(__name__+'.run_real_command', side_effect=run), patch.object(J, 'cleanup_work') as cleanup:
            self.assertEqual(real_service(self.output), 2)
        cleanup.assert_not_called()
        self.assertTrue(self.output.exists())

    def test_owned_client_descendant_is_retired_before_return(self):
        pidfile = self.parent/'descendant.json'
        script = ('import json,pathlib,subprocess,sys; '
                  'child=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"]); '
                  'pathlib.Path(sys.argv[1]).write_text(str(child.pid))')
        observed = {}
        result = run_real_command([sys.executable, '-c', script, str(pidfile)], observed)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(observed['retired'])
        try:
            self.assertFalse(J.lifecycle.live(J.lifecycle.identity(int(pidfile.read_text()))))
        except (FileNotFoundError, ProcessLookupError):
            pass


def real_assertion_negative(output):
    """Real pinned Maven/JUnit failure, with only a checked summary made public."""
    import signal
    output, descriptor, identity = create_real_output(output)
    attempt = output/'attempt'
    attempt_descriptor, attempt_identity = None, None
    summary, primary, producer = None, None, {}
    def interrupted(signum, _frame):
        raise InterruptedError('Controlled Java fixture interrupted')
    handlers = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        check_created_output(output, identity, descriptor)
        attempt, attempt_descriptor, attempt_identity = create_real_output(attempt)
        service = output/'service'
        J.shutil.copytree(ROOT/'templates/java-http/service', service)
        (service/'src/test/java/trial/DiagnosticAssertionTest.java').write_text(
            'package trial;\nclass DiagnosticAssertionTest {\n'
            ' @org.junit.jupiter.api.Test void controlledAssertion() {\n'
            '  org.junit.jupiter.api.Assertions.assertEquals(1, 2, "HTTP Status: 429");\n'
            ' }\n}\n')
        # No persistent runner-log copy and no build-controlled output echoed to
        # Actions. The runner's bounded, structured line is the only input used.
        with tempfile.TemporaryFile(dir=output) as captured:
            process = run_real_command([sys.executable, str(ROOT/'src/java-tests.py'),
                str(service), str(attempt)], producer, timeout=1000,
                stdout=captured, stderr=subprocess.STDOUT)
            captured.seek(0)
            data = captured.read(65537)
        check_created_output(output, identity, descriptor)
        check_created_output(attempt, attempt_identity, attempt_descriptor)
        if len(data) > 65536:
            raise AssertionError('Java assertion fixture console output exceeded its bound')
        prefix = b'Java test summary '
        summaries = [line[len(prefix):] for line in data.splitlines() if line.startswith(prefix)]
        if len(summaries) != 1:
            raise AssertionError('Expected exactly one structured Java diagnostic')
        try:
            summary = json.loads(summaries[0])
        except (ValueError, UnicodeError):
            raise AssertionError('Malformed Java diagnostic') from None
        expected = {'category': 'assertion-failure', 'phase': 'tests', 'commandExitCode': 1,
                    'cleanup': 'complete', 'temporaries': 'retired', 'collection': 'complete'}
        if (not isinstance(summary, dict) or process.returncode != 1
                or any(summary.get(key) != value for key, value in expected.items())
                or type(summary.get('commandExitCode')) is not int
                or type(summary.get('processExitCode')) is not int or summary['processExitCode'] == 0
                or summary.get('diagnostic') != {'tests': 3, 'assertionsFailed': 1}):
            raise AssertionError('Real Java failure did not satisfy the assertion diagnostic contract')
        if (attempt/'java-tests.json').exists():
            raise AssertionError('Failed Java tests issued a successful receipt')
        if int((attempt/'java-test-exit.txt').read_text()) != summary['processExitCode']:
            raise AssertionError('Diagnostic process status differs from the original exit receipt')
        recovery = J.lifecycle.regular_json(attempt/'java-test-work.json')
        work = Path(recovery['path'])
        if work.exists() or work.is_symlink():
            raise AssertionError('Java assertion working directory was not retired')
        cid = (attempt/'java-test-container.id').read_text().strip()
        if J.docker('ps', '-aq', '--no-trunc', '--filter', 'id='+cid):
            raise AssertionError('Java assertion producer was not retired')
    except BaseException as error:
        primary = error
        raise
    finally:
        for sig in handlers:
            signal.signal(sig, signal.SIG_IGN)
        try:
            if producer and not producer.get('retired'):
                raise ValueError('Java client retirement remains unconfirmed')
            retire_real_output(output, identity, descriptor, attempt,
                               attempt_identity, attempt_descriptor)
        except BaseException:
            print('Java assertion fixture cleanup pending; owned recovery material retained.', file=sys.stderr)
            if primary is None:
                raise
            primary.add_note('Java assertion fixture cleanup remains pending')
        finally:
            if attempt_descriptor is not None:
                os.close(attempt_descriptor)
            os.close(descriptor)
            for sig, previous in handlers.items():
                signal.signal(sig, previous)
    # Only verified integers and fixed engine text reach native Actions metadata.
    notice = {'case':'controlled-assertion', 'phase':'tests', 'category':'assertion-failure',
              'processExitCode':summary['processExitCode'], 'commandExitCode':1,
              'tests':3, 'assertionsFailed':1, 'cleanup':'complete', 'temporaries':'retired',
              'collection':'complete', 'fixture':'retired'}
    print('::notice title=Java assertion diagnostic regression::'+json.dumps(notice))


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--real-link-negative':
        real_link_negative(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == '--real-assertion-negative':
        real_assertion_negative(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == '--real-service':
        try:
            status = real_service(sys.argv[2])
        except BaseException:
            print('Real Java service validation could not complete safely.', file=sys.stderr)
            status = 1
        sys.exit(status)
    else:
        unittest.main()
