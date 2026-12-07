"""Synthetic temporary runs: no Docker, real delivery, or historical archives."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import signal
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[3] / 'src/evidence-lifecycle.py'
spec = importlib.util.spec_from_file_location('evidence_lifecycle', SCRIPT)
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)

CHILD = '''
import json,os,pathlib,sys
s=pathlib.Path(os.environ['GP_RUN_STATE'])
(s/'functional.json').write_text('{"synthetic":true}')
(s/'.resources-retired').touch()
(s/'finalization.json').write_text(json.dumps({'exitStatus':int(sys.argv[1]),'functionalExitStatus':int(sys.argv[1]),'cleanupStatus':int(sys.argv[2]),'retentionStatus':0}))
sys.exit(int(sys.argv[1]) or int(sys.argv[2]))
'''


class EvidenceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='gp-lifecycle-test-')
        self.addCleanup(self.tmp.cleanup)
        self.parent = Path(self.tmp.name)

    def invoke(self, mode='development', functional=0, cleanup=0, child=CHILD):
        result = subprocess.run([sys.executable, str(SCRIPT), 'supervise', '--parent', str(self.parent),
                                 '--kind', 'delivery', '--mode', mode, '--', sys.executable,
                                 '-c', child, str(functional), str(cleanup)], capture_output=True, text=True)
        return result, json.loads(result.stdout.splitlines()[-1])

    def test_development_pass_retires_owned_outputs_without_an_archive(self):
        result, summary = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(summary['retained'])
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_functional_failure_remains_failure_after_successful_retirement(self):
        result, summary = self.invoke(functional=17)
        self.assertEqual(result.returncode, 17)
        self.assertEqual(summary['functionalExitStatus'], 17)
        self.assertFalse(summary['retained'])
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_cleanup_failure_retains_owned_recovery_and_never_passes(self):
        result, summary = self.invoke(cleanup=23)
        self.assertEqual(result.returncode, 23)
        self.assertTrue(summary['retained'])
        state = Path(summary['recoveryDirectory'])
        self.assertTrue((state / 'functional.json').is_file())
        self.assertFalse(list(self.parent.rglob('*.tar.gz')))

    def test_candidate_retains_originals_but_does_not_package(self):
        result, summary = self.invoke(mode='candidate')
        self.assertEqual(result.returncode, 0, result.stderr)
        state = Path(summary['recoveryDirectory'])
        self.assertEqual(L.inspect(state)['mode'], 'candidate')
        self.assertTrue((state / 'functional.json').is_file())
        self.assertFalse(list(self.parent.rglob('*.tar.gz')))

    def test_missing_finalization_is_error_even_with_child_exit_zero(self):
        result, summary = self.invoke(child='pass')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(summary['retentionStatus'], 1)
        self.assertTrue(summary['retained'])

    def test_active_original_owner_refuses_recovery(self):
        receipt = L.create(self.parent, 'delivery', 'development')
        result = subprocess.run([sys.executable, str(SCRIPT), 'recover', receipt['stateDirectory'],
                                 '--', sys.executable, '-c', 'raise Exception("must not run")'],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('still active', result.stderr)

    def test_exclusive_lock_refuses_second_cleanup_owner(self):
        receipt = L.create(self.parent, 'delivery', 'development')
        fd = L.lock(receipt['rootDirectory'])
        try:
            with self.assertRaisesRegex(ValueError, 'active'):
                L.lock(receipt['rootDirectory'])
        finally:
            os.close(fd)

    def test_private_symlink_and_replaced_root_are_rejected(self):
        receipt = L.create(self.parent, 'delivery', 'development')
        private = Path(receipt['privateDirectory'])
        private.rmdir()
        private.symlink_to(self.parent, target_is_directory=True)
        with self.assertRaises(ValueError):
            L.inspect(receipt['stateDirectory'])

    def test_collection_and_retirement_never_follow_directory_links(self):
        receipt = L.create(self.parent, 'delivery', 'development')
        state = Path(receipt['stateDirectory'])
        foreign = self.parent / 'foreign'
        foreign.mkdir()
        (foreign / 'sentinel').write_text('must survive')
        (state / 'external').symlink_to(foreign, target_is_directory=True)
        (state / '.resources-retired').touch()
        L.write_new(state / 'finalization.json', {'cleanupStatus': 0, 'retentionStatus': 0})
        L.sizes(receipt['rootDirectory'])
        L.retire(receipt)
        self.assertEqual((foreign / 'sentinel').read_text(), 'must survive')

    def test_oversized_scratch_stops_child_and_keeps_recovery_without_archiving(self):
        child = '''
import os,pathlib,time
s=pathlib.Path(os.environ['GP_RUN_STATE'])
with open(s/'large','wb') as f:f.truncate(8*1024**3+1)
time.sleep(30)
'''
        result, summary = self.invoke(child=child)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('byte limit', summary.get('error', '') + result.stderr)
        self.assertTrue(summary['retained'])
        self.assertFalse(list(self.parent.rglob('*.tar.gz')))

    def test_final_scan_rejects_a_short_lived_oversized_producer(self):
        child = CHILD.replace("(s/'functional.json').write_text", "with open(s/'large','wb') as f:f.truncate(8*1024**3+1)\n(s/'functional.json').write_text")
        result, summary = self.invoke(child=child)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(summary['retained'])
        self.assertIn('byte limit', summary.get('error', '') + result.stderr)

    def test_killed_supervisor_cannot_leave_live_producer_unlocked_for_recovery(self):
        with tempfile.TemporaryFile() as output:
            supervisor = subprocess.Popen([sys.executable, str(SCRIPT), 'supervise', '--parent', str(self.parent),
                                           '--kind', 'delivery', '--mode', 'development', '--',
                                           sys.executable, '-c', 'import time;time.sleep(30)'], stdout=output, stderr=output)
            producer = None
            try:
                until = time.monotonic() + 5
                while time.monotonic() < until:
                    records = list(self.parent.glob('delivery-*/producer.json'))
                    if records:
                        producer = L.regular_json(records[0]); break
                    time.sleep(0.02)
                self.assertIsNotNone(producer)
                supervisor.kill(); supervisor.wait(timeout=5)
                state = next(self.parent.glob('delivery-*/evidence/raw/delivery-*'))
                retry = subprocess.run([sys.executable, str(SCRIPT), 'recover', str(state), '--',
                                        sys.executable, '-c', CHILD, '0', '0'], capture_output=True, text=True, timeout=5)
                self.assertNotEqual(retry.returncode, 0)
                self.assertRegex(retry.stderr, 'active|live')
                os.killpg(producer['processGroup'], signal.SIGKILL)
                until = time.monotonic() + 5
                while L.group_members(producer['processGroup']) and time.monotonic() < until:
                    time.sleep(0.02)
                retry = subprocess.run([sys.executable, str(SCRIPT), 'recover', str(state), '--',
                                        sys.executable, '-c', CHILD, '17', '0'], capture_output=True, text=True, timeout=5)
                self.assertEqual(retry.returncode, 17, retry.stderr + retry.stdout)
                self.assertFalse(state.exists())
            finally:
                if supervisor.poll() is None:
                    supervisor.kill(); supervisor.wait(timeout=5)
                if producer:
                    try:os.killpg(producer['processGroup'], signal.SIGKILL)
                    except ProcessLookupError:pass


if __name__ == '__main__':
    unittest.main()
