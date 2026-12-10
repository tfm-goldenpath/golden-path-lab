"""Synthetic orchestration regressions, without Docker or cryptographic claims."""
import importlib.util
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from contextlib import redirect_stdout

SPEC = importlib.util.spec_from_file_location('envelope_crypto', Path(__file__).parents[1] /
    'integration/experimental-envelope-crypto.py')
crypto = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(crypto)


class ExperimentalEnvelopeCryptoTests(unittest.TestCase):
    def test_synthetic_policy_keeps_subject_and_independent_types(self):
        expected = {kind: {'envelopeSha256': 'sha256:' + 'a' * 64} for kind in crypto.base.TYPES}
        policy = crypto.synthetic_policy('public key', expected, 'sha256:' + 'b' * 64)
        attestations = policy['spec']['authorities'][0]['attestations']
        self.assertEqual({a['predicateType'] for a in attestations}, set(crypto.base.TYPES.values()))
        for item in attestations:
            self.assertIn('input.subject[_].digest.sha256 == "' + 'b' * 64 + '"', item['policy']['data'])
        self.assertNotIn('input.predicate.authorized', attestations[0]['policy']['data'])
        for item in attestations[1:]:
            self.assertIn('input.predicate.authorized == true', item['policy']['data'])

    def instance(self, directory):
        instance = crypto.CryptoProbe(Path(directory), '/tester')
        instance.host = '127.0.0.1:1234'
        return instance

    def test_creation_without_id_cannot_delete_by_name(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            crypto.lifecycle.write_new(instance.output / 'registry-intent.json', {'name': 'gp-envelope-' + 'a' * 32})
            instance.command = Mock(return_value=subprocess.CompletedProcess([], 0, b'[{}]', b''))
            with self.assertRaisesRegex(ValueError, 'unreceipted'):
                instance.cleanup_registry()
            self.assertEqual(len(instance.command.call_args_list), 1)
            self.assertNotIn('rm', instance.command.call_args.args[1])

    def test_cleanup_refuses_replaced_container(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            receipt = {'id': 'a' * 64, 'name': 'gp-envelope-' + 'a' * 32}
            crypto.lifecycle.write_new(instance.output / 'registry-intent.json', {'name': receipt['name']})
            crypto.lifecycle.write_new(instance.output / 'registry-receipt.json', receipt)
            foreign = {'Id': 'b' * 64, 'Name': '/' + receipt['name'],
                       'Config': {'Labels': {'gp.cel-probe': receipt['name']}}}
            instance.command = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps([foreign]).encode(), b''))
            with self.assertRaisesRegex(ValueError, 'ownership'):
                instance.cleanup_registry()
            self.assertEqual(instance.command.call_count, 1)

    def test_absence_and_daemon_failure_remain_distinct(self):
        for diagnostic, succeeds in ((b'Error: No such object: owned', True), (b'permission denied', False)):
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as directory:
                instance = self.instance(directory)
                crypto.lifecycle.write_new(instance.output / 'registry-intent.json', {'name': 'gp-envelope-' + 'a' * 32})
                instance.command = Mock(return_value=subprocess.CompletedProcess([], 1, b'[]', diagnostic))
                if succeeds:
                    instance.cleanup_registry()
                else:
                    with self.assertRaises(ValueError):
                        instance.cleanup_registry()

    def test_complete_candidate_set_reaches_tester_without_filtering(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            envelopes = [b'good', b'bad', b'good']
            instance.publish_envelopes = Mock()
            instance.request = Mock(return_value=(b'original inventory', {}))
            instance.command = Mock(return_value=subprocess.CompletedProcess([], 1, b'{"errors":["connection refused"]}', b''))
            policy = Path(directory) / 'policy.json'
            policy.write_text('{}')
            with redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
                instance.evaluate_envelope('technical-error', {'digest': 'sha256:image'}, envelopes, policy, 'ACCEPT')
            instance.publish_envelopes.assert_called_once_with({'digest': 'sha256:image'}, envelopes)
            self.assertEqual(instance.observations[0]['observed'], 'INTEGRATION_ERROR')

    def test_recovery_keeps_original_functional_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            crypto.lifecycle.write_new(instance.output / 'state.json', {'functionalExitStatus': 143})
            with redirect_stdout(io.StringIO()), patch.object(instance, 'cleanup_registry'), patch.object(crypto, 'checked_context',
                    return_value={'stateDirectory': directory}), patch.object(crypto, 'CryptoProbe', return_value=instance):
                self.assertEqual(crypto.child(None, recover=True), 143)
            final = json.loads((instance.output / 'finalization.json').read_text())
            self.assertEqual(final['functionalExitStatus'], 143)
            self.assertEqual(final['cleanupStatus'], 0)
            self.assertTrue((instance.output / '.resources-retired').exists())

    def test_interruption_preserves_signal_and_finishes_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            with redirect_stdout(io.StringIO()), patch.object(instance, 'run', side_effect=InterruptedError(15)), \
                    patch.object(instance, 'cleanup_registry') as cleanup, patch.object(crypto, 'checked_context',
                    return_value={'stateDirectory': directory}), patch.object(crypto, 'CryptoProbe', return_value=instance):
                self.assertEqual(crypto.child('/tester'), 143)
            cleanup.assert_called_once()
            final = json.loads((instance.output / 'finalization.json').read_text())
            self.assertEqual(final['functionalExitStatus'], 143)
            self.assertEqual(final['cleanupStatus'], 0)

    def test_cleanup_failure_cannot_create_retirement_marker_or_hide_primary_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            with redirect_stdout(io.StringIO()), patch.object(instance, 'run', side_effect=InterruptedError(15)), \
                    patch.object(instance, 'cleanup_registry', side_effect=ValueError('cleanup failure')), \
                    patch.object(crypto, 'minimal_recovery') as minimize, patch.object(crypto, 'checked_context',
                    return_value={'stateDirectory': directory}), patch.object(crypto, 'CryptoProbe', return_value=instance):
                self.assertEqual(crypto.child('/tester'), 143)
            minimize.assert_called_once()
            final = json.loads((instance.output / 'finalization.json').read_text())
            self.assertEqual(final['functionalExitStatus'], 143)
            self.assertEqual(final['cleanupStatus'], 1)
            self.assertFalse((instance.output / '.resources-retired').exists())

    def test_prepared_comparison_reads_same_candidates_and_changes_only_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            image = '127.0.0.1:1234/bundles@sha256:' + 'b' * 64
            data = json.dumps({'images': [{'image': image, 'evidence': {'results': {'envelopeSha256': 'a' * 64}}}]}).encode()
            catalog = Path(directory) / 'input.json'
            catalog.write_bytes(data)
            policy = {'spec': {'policy': {'data': 'input.results.digest == "sha256:' + 'a' * 64 + '"'},
                               'authorities': [{'key': {'data': 'public key'}}]}}
            evaluated = {'authorityMatches': {'trusted': {'attestations': {
                kind: [{'digest': 'sha256:' + 'a' * 64}] for kind in crypto.base.TYPES}}}}
            log = 'Checking Authority: trusted\nValidating CIP level policy\nCIP level policy: ' + json.dumps(evaluated) + '\n'
            instance.command = Mock(side_effect=[
                subprocess.CompletedProcess([], 0, json.dumps(policy).encode(), b''),
                subprocess.CompletedProcess([], 0, b'', (log + 'Verification was successful!\n').encode()),
                subprocess.CompletedProcess([], 1, b'{"errors":["failed evaluating rego policy for type ClusterImagePolicy: policy is not compliant"]}', log.encode())])
            response = Mock(status=200)
            response.read.return_value = b'unchanged manifest'
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            connection = Mock()
            connection.getresponse.return_value = response
            with redirect_stdout(io.StringIO()), patch.object(crypto.http.client, 'HTTPConnection', return_value=connection) as dial:
                crypto.evaluate_prepared_catalog(instance, catalog, hashlib.sha256(data).hexdigest(), image)
            self.assertEqual(dial.call_count, 3)
            dial.assert_called_with('127.0.0.1', 1234, timeout=30)
            self.assertEqual(connection.close.call_count, 3)
            self.assertEqual(len(instance.observations), 2)
            self.assertTrue(all(item['matchesExpectation'] for item in instance.observations))
            actual = json.loads((instance.output / 'prepared-policy.json').read_text())
            comparison = json.loads((instance.output / 'prepared-comparison-policy.json').read_text())
            self.assertEqual(actual['spec']['authorities'], comparison['spec']['authorities'])
            self.assertEqual(actual, policy)
            self.assertEqual(catalog.read_bytes(), data)
            for call in instance.command.call_args_list[1:]:
                self.assertEqual(call.args[1][-3:], [image, '--log-level', 'debug'])

    def test_untrusted_catalog_hash_fails_before_renderer_or_tester(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            catalog = Path(directory) / 'input.json'
            catalog.write_bytes(b'{}')
            instance.command = Mock()
            with self.assertRaisesRegex(ValueError, 'trusted preparation'):
                crypto.evaluate_prepared_catalog(instance, catalog, '0' * 64, 'irrelevant')
            instance.command.assert_not_called()
            self.assertEqual(list(Path(directory).iterdir()), [catalog])

    def test_registry_fault_refuses_a_foreign_container_before_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            instance = self.instance(directory)
            receipt = {'id': 'a' * 64, 'name': 'gp-envelope-' + 'a' * 32}
            crypto.lifecycle.write_new(instance.output / 'registry-receipt.json', receipt)
            instance.command = Mock(return_value=subprocess.CompletedProcess([], 0, b'[{}]', b''))
            with self.assertRaisesRegex(ValueError, 'ownership'):
                instance.registry_unavailable({'digest': 'sha256:image'}, Path('policy'))
            self.assertEqual(instance.command.call_count, 1)
            self.assertEqual(instance.observations, [])

    def test_real_supervisor_retires_owned_success_and_failed_fixture_outputs(self):
        # Real lifecycle process/lock/retirement; only the Docker/crypto producer
        # is substituted. This establishes cleanup, not cryptographic success.
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted), tempfile.TemporaryDirectory() as directory:
                action = 'raise InterruptedError(15)' if interrupted else 'return None'
                code = ('import importlib.util\n'
                        f's=importlib.util.spec_from_file_location("fixture", {str(Path(crypto.__file__))!r})\n'
                        'm=importlib.util.module_from_spec(s);s.loader.exec_module(m)\n'
                        f'def producer(self):\n {action}\n'
                        'm.CryptoProbe.run=producer\n'
                        'raise SystemExit(m.child("/unused-tester"))\n')
                result = subprocess.run([sys.executable, str(crypto.ROOT / 'src/evidence-lifecycle.py'),
                    'supervise', '--parent', directory, '--kind', 'lab', '--mode', 'development', '--',
                    sys.executable, '-c', code], capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 143 if interrupted else 0, result.stderr)
                summaries = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
                outer = summaries[-1]
                self.assertEqual(outer['schema'], 'evidence-lifecycle-summary/v1')
                self.assertFalse(outer['retained'])
                self.assertEqual(outer['functionalExitStatus'], 143 if interrupted else 0)
                self.assertEqual(list(Path(directory).iterdir()), [])


if __name__ == '__main__':
    unittest.main()
