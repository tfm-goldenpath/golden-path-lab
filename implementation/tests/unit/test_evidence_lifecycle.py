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
from unittest.mock import patch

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

    def expired_fixture(self, mode='development', safe=True):
        # A synthetic receipt created by a finished process; no real control result.
        code = "import importlib.util,json;from pathlib import Path;s=importlib.util.spec_from_file_location('l'," + repr(str(SCRIPT)) + ");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);print(json.dumps(m.create(Path(" + repr(str(self.parent)) + "),'delivery'," + repr(mode) + ")))"
        receipt = json.loads(subprocess.check_output([sys.executable, '-c', code]))
        state = Path(receipt['stateDirectory'])
        if safe:
            (state / '.resources-retired').touch()
            L.write_new(state / 'finalization.json', {'cleanupStatus': 0, 'retentionStatus': 0})
        return receipt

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
        self.assertEqual(L.regular_json(state / 'lifecycle-summary.json'), summary)
        self.assertFalse(list(self.parent.rglob('*.tar.gz')))

    def test_candidate_outer_failure_is_preserved_and_recovery_cannot_overwrite_it(self):
        result, first = self.invoke(mode='candidate', cleanup=23)
        state = Path(first['recoveryDirectory'])
        self.assertEqual(result.returncode, 23)
        original = (state / 'lifecycle-summary.json').read_bytes()
        self.assertEqual(json.loads(original), first)
        self.assertEqual(first['retentionStatus'], 1)
        recovery = subprocess.run([sys.executable, str(SCRIPT), 'recover', str(state), '--',
                                   sys.executable, '-c', CHILD, '0', '0'], capture_output=True, text=True, timeout=5)
        self.assertEqual(recovery.returncode, 0, recovery.stderr + recovery.stdout)
        self.assertEqual((state / 'lifecycle-summary.json').read_bytes(), original)
        latest = json.loads(recovery.stdout.splitlines()[-1])
        self.assertEqual(latest['operation'], 'recovery')
        self.assertEqual(L.regular_json(next(state.glob('lifecycle-recovery-*.json'))), latest)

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

    def test_quota_recovery_retires_old_oversized_files_and_preserves_failure(self):
        for name, size in (('large', 8*1024**3+1), ('large.log', 16*1024**2+1)):
            with self.subTest(name=name):
                child = CHILD.replace("(s/'functional.json').write_text", "with open(s/"+repr(name)+",'wb') as f:f.truncate("+str(size)+")\n(s/'functional.json').write_text")
                result, first = self.invoke(child=child)
                self.assertNotEqual(result.returncode, 0)
                state = Path(first['recoveryDirectory'])
                recovery = subprocess.run([sys.executable, str(SCRIPT), 'recover', str(state), '--',
                                           sys.executable, '-c', CHILD, '0', '0'], capture_output=True, text=True, timeout=5)
                self.assertTrue(recovery.stdout.strip(), recovery.stderr)
                summary = json.loads(recovery.stdout.splitlines()[-1])
                self.assertEqual(recovery.returncode, 1, recovery.stderr + recovery.stdout)
                self.assertEqual(summary['exitStatus'], 1)
                self.assertEqual(summary['cleanupStatus'], 0)
                self.assertEqual(summary['retentionStatus'], 0, recovery.stderr + recovery.stdout)
                self.assertFalse(summary['retained'])
                self.assertFalse(state.exists())

    def test_recovery_still_rejects_excess_new_output(self):
        result, first = self.invoke(cleanup=23)
        state = Path(first['recoveryDirectory'])
        child = CHILD.replace("(s/'functional.json').write_text", "with open(s/'new','wb') as f:f.truncate(64*1024**2+1)\n(s/'functional.json').write_text")
        recovery = subprocess.run([sys.executable, str(SCRIPT), 'recover', str(state), '--',
                                   sys.executable, '-c', child, '0', '0'], capture_output=True, text=True, timeout=5)
        summary = json.loads(recovery.stdout.splitlines()[-1])
        self.assertNotEqual(recovery.returncode, 0)
        self.assertIn('recovery growth limit', summary['error'])
        self.assertTrue(summary['retained'])

    def test_successful_recovery_preserves_original_functional_failure(self):
        result, first = self.invoke(functional=17, cleanup=23)
        state = Path(first['recoveryDirectory'])
        child = CHILD.replace('sys.exit(int(sys.argv[1]) or int(sys.argv[2]))', 'sys.exit(0)')
        recovery = subprocess.run([sys.executable, str(SCRIPT), 'recover', str(state), '--',
                                   sys.executable, '-c', child, '17', '0'], capture_output=True, text=True, timeout=5)
        summary = json.loads(recovery.stdout.splitlines()[-1])
        self.assertEqual(recovery.returncode, 17, recovery.stderr + recovery.stdout)
        self.assertEqual(summary['exitStatus'], 17)
        self.assertEqual(summary['functionalExitStatus'], 17)
        self.assertEqual(summary['cleanupStatus'], 0)
        self.assertFalse(summary['retained'])

    def test_signal_exit_and_printed_summary_use_the_same_shell_status(self):
        result, summary = self.invoke(child='import os,signal;os.kill(os.getpid(),signal.SIGTERM)')
        self.assertEqual(result.returncode, 143)
        self.assertEqual(summary['exitStatus'], 143)
        self.assertEqual(summary['retentionStatus'], 1)

    def test_retirement_scans_allow_process_disappearance_but_not_permission_failure(self):
        # /proc can raise ESRCH after listing a process whose stat file existed.
        # Both ordinary ENOENT and this read race prove that process disappeared;
        # permission failures do not prove retirement and must remain errors.
        for operation in (lambda: L.group_members(424242), L.retire_adopted):
            for error in (FileNotFoundError, ProcessLookupError, PermissionError):
                with self.subTest(operation=operation, error=error), \
                     patch.object(Path, 'iterdir', return_value=iter([Path('/proc/424242')])), \
                     patch.object(Path, 'read_text', side_effect=error('synthetic proc read')), \
                     patch.object(L.os, 'waitpid', side_effect=ChildProcessError):
                    if error is PermissionError:
                        with self.assertRaises(PermissionError): operation()
                    else:
                        operation()

    def test_retirement_leader_identity_allows_disappearance_but_not_permission_failure(self):
        for error in (FileNotFoundError, ProcessLookupError, PermissionError):
            with self.subTest(error=error), \
                 patch.object(L, 'identity', side_effect=error('synthetic proc read')), \
                 patch.object(L, 'group_members', return_value=[]):
                if error is PermissionError:
                    with self.assertRaises(PermissionError): L.retire_group({'pid':424242})
                else:
                    L.retire_group({'pid':424242})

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
                self.assertNotEqual(retry.returncode, 0)
                self.assertIn('retirement is unconfirmed', retry.stderr)
                self.assertTrue(state.exists())
            finally:
                if supervisor.poll() is None:
                    supervisor.kill(); supervisor.wait(timeout=5)
                if producer:
                    try:os.killpg(producer['processGroup'], signal.SIGKILL)
                    except ProcessLookupError:pass

    def test_detached_descendant_is_retired_before_development_files_are_removed(self):
        pid_file = self.parent / 'detached.pid'
        child = '''
import subprocess,sys,pathlib
p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
pathlib.Path(sys.argv[3]).write_text(str(p.pid))
''' + CHILD
        result = subprocess.run([sys.executable, str(SCRIPT), 'supervise', '--parent', str(self.parent),
                                 '--kind', 'delivery', '--mode', 'development', '--', sys.executable,
                                 '-c', child, '0', '0', str(pid_file)], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid_file.read_text()), 0)

    def test_expiry_sweep_retires_only_safe_inactive_development(self):
        receipt = self.expired_fixture()
        self.assertEqual(L.sweep(self.parent, 'delivery'), [])
        outcomes = L.sweep(self.parent, 'delivery', current=L.now()+L.dt.timedelta(hours=25))
        self.assertEqual(outcomes, [{'runId': receipt['runId'], 'status': 'retired'}])
        self.assertFalse(Path(receipt['rootDirectory']).exists())

    def test_expiry_sweep_preserves_active_unsafe_and_candidate_runs(self):
        active = L.create(self.parent, 'delivery', 'development')
        unsafe = self.expired_fixture(safe=False)
        candidate = self.expired_fixture(mode='candidate')
        outcomes = L.sweep(self.parent, 'delivery', current=L.now()+L.dt.timedelta(hours=25))
        self.assertEqual({item['runId'] for item in outcomes}, {active['runId'], unsafe['runId']})
        self.assertTrue(all(item['status']=='blocked' for item in outcomes))
        self.assertTrue(all(Path(item['rootDirectory']).exists() for item in (active,unsafe,candidate)))

    def test_expiry_sweep_is_bounded_and_refuses_a_locked_run(self):
        first = self.expired_fixture()
        second = self.expired_fixture()
        fd = L.lock(first['rootDirectory'])
        second_fd = L.lock(second['rootDirectory'])
        try:
            outcomes = L.sweep(self.parent, 'delivery', current=L.now()+L.dt.timedelta(hours=25), limit=1)
            self.assertEqual(outcomes[-1]['status'], 'bounded')
            self.assertTrue(Path(first['rootDirectory']).exists())
            self.assertTrue(Path(second['rootDirectory']).exists())
        finally:
            os.close(fd)
            os.close(second_fd)


if __name__ == '__main__':
    unittest.main()
