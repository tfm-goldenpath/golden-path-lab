"""Synthetic temporary runs: no Docker, real delivery, or historical archives."""
import importlib.util
import contextlib
import io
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

    def invoke(self, mode='development', functional=0, cleanup=0, child=CHILD, launcher=None):
        result = subprocess.run([*(launcher or [sys.executable, str(SCRIPT)]), 'supervise', '--parent', str(self.parent),
                                 '--kind', 'delivery', '--mode', mode, '--', sys.executable,
                                 '-c', child, str(functional), str(cleanup)], capture_output=True, text=True, timeout=10)
        return result, json.loads(result.stdout.splitlines()[-1])

    def limited_launcher(self, entries=32, growth=16, *, capacity='stable'):
        # Reduced constants only in this synthetic process, never production
        # configuration. Keep real CLI/process/fd operations, but isolate the
        # modeled statvfs counters from unrelated jobs on the shared CI disk.
        # The pressure case charges actual owned data entries to those counters;
        # the production available_capacity/check_limits functions still run.
        self.assertIn(capacity, ('stable', 'owned-data'))
        code = f'''
import importlib.util,sys,types
from pathlib import Path
s=importlib.util.spec_from_file_location("l",sys.argv[1])
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
m.MAX_ENTRIES={entries};m.MAX_RECOVERY_ENTRIES={growth}
def capacity(root):
    allocated = 0
    if {capacity!r} == 'owned-data':
        allocated = sum(1 for _ in (Path(root)/'data').iterdir())
    return types.SimpleNamespace(f_bavail=1024**3, f_frsize=4096, f_favail=1000000-allocated)
m.os.statvfs=capacity
sys.exit(m.main(sys.argv[2:]))
'''
        return [sys.executable, '-c', code, str(SCRIPT)]

    def recover(self, state, *, child=CHILD, functional=0, cleanup=0, launcher=None):
        result = subprocess.run([*(launcher or [sys.executable, str(SCRIPT)]), 'recover', str(state), '--',
                                 sys.executable, '-c', child, str(functional), str(cleanup)],
                                capture_output=True, text=True, timeout=10)
        self.assertTrue(result.stdout.strip(), result.stderr)
        return result, json.loads(result.stdout.splitlines()[-1])

    def overflowing_child(self, count):
        # Prepare the small owned fixture before the supervisor runs. Publish
        # the complete tree atomically after recording finalization, so quota
        # interruption cannot leave an accidental partial/unsaturated setup.
        staged = Path(tempfile.mkdtemp(prefix='entry-input-', dir=self.parent))
        for i in range(count):(staged/('entry-'+str(i))).touch()
        return CHILD.replace('sys.exit(',
                             f"os.rename({str(staged)!r},s/'fixture-entries')\n"
                             "import time;time.sleep(0.5)\nsys.exit(")

    def expired_fixture(self, mode='development', safe=True):
        # A synthetic receipt created by a finished process; no real control result.
        code = "import importlib.util,json;from pathlib import Path;s=importlib.util.spec_from_file_location('l'," + repr(str(SCRIPT)) + ");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);print(json.dumps(m.create(Path(" + repr(str(self.parent)) + "),'delivery'," + repr(mode) + ")))"
        receipt = json.loads(subprocess.check_output([sys.executable, '-c', code]))
        state = Path(receipt['stateDirectory'])
        if safe:
            (state / '.resources-retired').touch()
            L.write_new(state / 'finalization.json', {'cleanupStatus': 0, 'retentionStatus': 0})
        return receipt

    def test_publication_refuses_fifo_in_either_supervised_state_before_registry_access(self):
        for replacement in (False, True):
            receipt = L.create(self.parent, 'delivery', 'development')
            state = Path(receipt['stateDirectory'])
            run = receipt['runId']
            registry = 'tfm-zot-' + run
            env = dict(os.environ, GP_RUN_STATE=str(state), GP_RUN_ROOT=receipt['rootDirectory'],
                       GP_RUN_PRIVATE=receipt['privateDirectory'], GP_RUN_MODE='development',
                       GP_RUN_SUPERVISOR_PID=str(os.getpid()), GP_RUN_RECOVERY='0')
            directory = state
            if replacement:
                L.write_new(state / 'state.json', dict(profile='consumer-v1', mode='local', identity='local-development-key',
                            private=receipt['privateDirectory'], imageRepository='fixture', digest='sha256:' + 'b'*64,
                            cluster='tfm-' + run, registry=registry, ownedContainers={registry: 'a'*64}))
                directory = state / 'replacement'
                directory.mkdir()
            os.mkfifo(directory / 'state.json')
            result = subprocess.run(['node', str(SCRIPT.parent/'envelope-publication.mjs'), str(state),
                                     'tfm-golden', 'tfm-' + run, '--replacement'],
                                    env=env, capture_output=True, timeout=5, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('INPUT_SIZE_OR_TYPE', result.stderr)
            self.assertEqual(result.stdout, '')
            self.assertFalse((state / 'envelope-catalog.json').exists())

    def test_interrupt_replacement_and_retry_failed_retirement_preserves_initial_failure(self):
        # Real Bash stage, signal and M1 supervision. The inputs and the failing
        # resource adapter are synthetic. No registry or cluster is contacted.
        foreign = self.parent / 'other'
        foreign.touch()
        stage = """
set -Eeuo pipefail
engine_root=$1
source "$engine_root/run-delivery.sh"
source "$engine_root/lib/context.sh"
contract="$engine_root/contracts.mjs"
state_dir=$GP_RUN_STATE
id=${state_dir##*/}
digest=sha256:unused
admission_backend=experimental-envelope
consumer_profile=node-http-consumer/v1
evidence_mode=development
delivery_source_recheck() { :; }
environment_capacity() { :; }
delivery_step() {
  [[ "$1" == source ]]
  kill -TERM "$BASHPID"
}
delivery_prepare_replacement "$GP_RUN_PRIVATE"
touch "$state_dir/unreachable"
"""
        child = f"""
import json, os, pathlib, subprocess, sys
s = pathlib.Path(os.environ['GP_RUN_STATE'])
registry = 'tfm-zot-' + s.name
(s/'database-identity.json').write_text('{{}}')
(s/'state.json').write_text(json.dumps(dict(profile='consumer-v1', mode='local', identity='local-development-key',
    cluster='tfm-' + s.name, private=os.environ['GP_RUN_PRIVATE'], registry=registry,
    ownedContainers={{registry:'a'*64}}, consumerBinding=dict(profile='node-http-consumer/v1'),
    imageRepository='fixture', digest='sha256:'+'1'*64)))
code = subprocess.run(['bash','-c',{stage!r},'bash',{str(SCRIPT.parent)!r}]).returncode
sys.argv[1] = str(code if code >= 0 else 128-code)
""" + CHILD
        result, first = self.invoke(child=child, cleanup=1)
        self.assertEqual(result.returncode, 143, result.stderr)
        self.assertEqual(first['functionalExitStatus'], 143)
        self.assertTrue(first['retained'])
        state = Path(first['recoveryDirectory'])
        self.assertTrue((state / 'replacement/delivery-steps.json').is_file())
        for name in ('unreachable', 'envelope-catalog.json', 'envelope-publication.json'):
            self.assertFalse((state / name).exists())
        # Read the original outcome once, before writing the new cleanup status.
        recover = CHILD.replace("s=pathlib.Path(os.environ['GP_RUN_STATE'])",
                                "s=pathlib.Path(os.environ['GP_RUN_STATE'])\nsys.argv[1]=str(json.loads((s/'finalization.json').read_text())['functionalExitStatus'])")
        failed, retry = self.recover(state, cleanup=1, child=recover)
        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(retry['retained'])
        self.assertEqual(retry['cleanupStatus'], 1)
        result, recovered = self.recover(state, child=recover)
        self.assertEqual(result.returncode, 143, result.stderr)
        self.assertEqual(recovered['functionalExitStatus'], 143)
        self.assertEqual(recovered['cleanupStatus'], 0)
        self.assertFalse(recovered['retained'])
        self.assertEqual(list(self.parent.iterdir()), [foreign])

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

    def test_saturated_entry_prefix_allows_cleanup_then_retires_entire_owned_tree(self):
        launcher = self.limited_launcher()
        foreign = self.parent / 'foreign'
        foreign.mkdir()
        (foreign / 'sentinel').write_text('must survive')
        resource = self.parent / 'owned-resource'
        resource.touch()
        child = self.overflowing_child(160).replace("(s/'.resources-retired').touch()",
                     "(s/'external').symlink_to(" + repr(str(foreign)) + ",target_is_directory=True)\n(s/'.resources-retired').touch()")
        result, first = self.invoke(functional=17, cleanup=23, child=child, launcher=launcher)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('entry limit', first['error'])
        state = Path(first['recoveryDirectory'])
        # This child only closes its synthetic external resource and records
        # cleanup. The supervisor must remove all 160 raw entries itself.
        cleanup = CHILD.replace("(s/'functional.json').write_text",
                    'pathlib.Path(' + repr(str(resource)) + ").unlink()\n(s/'functional.json').write_text")
        result, recovered = self.recover(state, child=cleanup, functional=17, launcher=launcher)
        self.assertEqual(result.returncode, 17, result.stderr + result.stdout)
        self.assertEqual(recovered['functionalExitStatus'], 17)
        self.assertEqual(recovered['cleanupStatus'], 0)
        self.assertEqual(recovered['retentionStatus'], 1)
        self.assertIn('quota compliance is unconfirmed', recovered['error'])
        self.assertFalse(recovered['retained'])
        self.assertFalse(state.exists())
        self.assertFalse(resource.exists())
        self.assertEqual((foreign / 'sentinel').read_text(), 'must survive')
        self.assertFalse(list(self.parent.rglob('*.tar.gz')))

    def test_saturated_entry_recovery_keeps_pending_resources_then_can_retry(self):
        launcher = self.limited_launcher()
        _, first = self.invoke(cleanup=23, child=self.overflowing_child(160), launcher=launcher)
        state = Path(first['recoveryDirectory'])
        self.assertEqual(len(list((state/'fixture-entries').iterdir())), 160)
        self.assertEqual(L.regular_json(state/'finalization.json')['cleanupStatus'], 23)
        result, failed = self.recover(state, cleanup=23, launcher=launcher)
        self.assertEqual(result.returncode, 23)
        self.assertTrue(failed['retained'])
        self.assertEqual(failed['cleanupStatus'], 23)
        self.assertIn('retirement blocked', failed['error'])
        self.assertTrue(state.exists())
        result, recovered = self.recover(state, launcher=launcher)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(recovered['retained'])
        self.assertFalse(state.exists())

    def test_saturated_candidate_recovery_preserves_initial_failure_and_originals(self):
        launcher = self.limited_launcher()
        _, first = self.invoke(mode='candidate', cleanup=23, child=self.overflowing_child(160), launcher=launcher)
        state = Path(first['recoveryDirectory'])
        original = (state / 'lifecycle-summary.json').read_bytes()
        result, recovered = self.recover(state, launcher=launcher)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(recovered['retained'])
        self.assertEqual(recovered['retentionStatus'], 1)
        self.assertEqual((state / 'lifecycle-summary.json').read_bytes(), original)
        self.assertEqual(len(list((state/'fixture-entries').glob('entry-*'))), 160)
        self.assertEqual(L.regular_json(next(state.glob('lifecycle-recovery-*.json'))), recovered)

    def test_entry_recovery_with_complete_census_preserves_quota_error(self):
        launcher = self.limited_launcher()
        _, first = self.invoke(child=self.overflowing_child(24), launcher=launcher)
        state = Path(first['recoveryDirectory'])
        result, recovered = self.recover(state, launcher=launcher)
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        self.assertEqual(recovered['retentionStatus'], 0)
        self.assertFalse(recovered['retained'])
        self.assertFalse(state.exists())

    def test_recovery_rejects_excess_new_entries_with_complete_baseline(self):
        launcher = self.limited_launcher(entries=128, growth=16)
        _, first = self.invoke(cleanup=23, launcher=launcher)
        state = Path(first['recoveryDirectory'])
        result, recovered = self.recover(state, child=self.overflowing_child(20), launcher=launcher)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(recovered['retained'])
        self.assertIn('recovery entry growth limit', recovered['error'])

    def test_saturated_recovery_interrupts_new_files_outside_prefix_and_remains_recoverable(self):
        launcher = self.limited_launcher(capacity='owned-data')
        _, first = self.invoke(cleanup=23, child=self.overflowing_child(160), launcher=launcher)
        state = Path(first['recoveryDirectory'])
        # The full raw fixture saturates the census. Charge real new data files
        # to isolated statvfs counters; the real guard must stop the producer.
        child = '''
import os,pathlib,time
data=pathlib.Path(os.environ['GP_RUN_ROOT'])/'data'
for i in range(32):(data/('new-'+str(i))).touch()
time.sleep(30)
'''
        started = time.monotonic()
        result, failed = self.recover(state, child=child, launcher=launcher)
        self.assertLess(time.monotonic()-started, 5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Filesystem recovery pressure limit exceeded (entries)', failed['error'])
        self.assertIn('external activity may contribute', failed['error'])
        self.assertTrue(failed['retained'])
        created = list((Path(L.inspect(state)['rootDirectory'])/'data').glob('new-*'))
        self.assertGreater(len(created), 16)
        self.assertLessEqual(len(created), 32)
        result, recovered = self.recover(state, launcher=launcher)
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        self.assertFalse(recovered['retained'])
        self.assertFalse(state.exists())

    def test_saturated_recovery_capacity_guard_covers_blocks_without_normal_run_dependency(self):
        receipt = self.expired_fixture()
        with patch.object(L.os, 'statvfs', side_effect=AssertionError('normal quota must not use statvfs')):
            L.check_limits(receipt)
            complete = L.recovery_baseline(receipt)
            self.assertTrue(complete['complete'])
            L.check_limits(receipt, complete)
        state = Path(receipt['stateDirectory'])
        for i in range(160): (state / str(i)).touch()
        initial = {'bytes': 128*1024**2, 'entries': 1000}
        pressured = dict(initial, bytes=initial['bytes']-L.MAX_RECOVERY_GROWTH-1)
        with patch.object(L, 'MAX_ENTRIES', 32), patch.object(L, 'MAX_RECOVERY_ENTRIES', 16), \
             patch.object(L, 'available_capacity', side_effect=[initial, pressured]):
            baseline = L.recovery_baseline(receipt)
            with self.assertRaisesRegex(ValueError, r'Filesystem recovery pressure limit exceeded \(bytes\)'):
                L.check_limits(receipt, baseline)

    def test_recovery_census_is_bounded_and_permission_io_identity_errors_remain_visible(self):
        receipt = self.expired_fixture()
        state = Path(receipt['stateDirectory'])
        for i in range(160): (state / str(i)).touch()
        with patch.object(L, 'MAX_ENTRIES', 32), patch.object(L, 'MAX_RECOVERY_ENTRIES', 16):
            baseline = L.recovery_baseline(receipt)
            self.assertFalse(baseline['complete'])
            self.assertEqual(baseline['entries'], 49)
            self.assertTrue(baseline['exceeded'])
        for error in (PermissionError('synthetic permission failure'), OSError(5, 'synthetic IO failure')):
            with self.subTest(error=error), patch.object(L.os, 'scandir', side_effect=error):
                with self.assertRaises(type(error)): L.recovery_baseline(receipt)
        changed = dict(receipt, rootIdentity={'device': 0, 'inode': 0})
        with self.assertRaisesRegex(ValueError, 'changed before recovery'):
            L.recovery_baseline(changed)

    def test_recovery_refuses_physically_replaced_root_before_running_cleanup(self):
        launcher = self.limited_launcher()
        _, first = self.invoke(cleanup=23, child=self.overflowing_child(160), launcher=launcher)
        state = Path(first['recoveryDirectory'])
        receipt = L.inspect(state)
        root = Path(receipt['rootDirectory'])
        original = (state / 'evidence-lifecycle.json').read_bytes()
        moved = self.parent / 'retained-original-root'
        root.rename(moved)
        root.mkdir(mode=0o700)
        state.mkdir(parents=True)
        Path(receipt['privateDirectory']).mkdir(parents=True)
        (state / 'evidence-lifecycle.json').write_bytes(original)
        sentinel = root / 'foreign-sentinel'
        sentinel.touch()
        invoked = self.parent / 'cleanup-must-not-run'
        result = subprocess.run([*launcher, 'recover', str(state), '--', sys.executable, '-c',
                                 'from pathlib import Path;Path(' + repr(str(invoked)) + ').touch()'],
                                capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Lifecycle root identity changed', result.stderr)
        self.assertFalse(invoked.exists())
        self.assertTrue(sentinel.exists())
        self.assertEqual(len(list((moved / 'evidence/raw' / receipt['runId'] / 'fixture-entries').glob('entry-*'))), 160)

    def test_explicit_and_sweep_retirement_refuse_root_replacement_before_open(self):
        for operation in ('recover', 'sweep'):
            with self.subTest(operation=operation):
                receipt = self.expired_fixture()
                root = Path(receipt['rootDirectory'])
                state = Path(receipt['stateDirectory'])
                original = (state / 'evidence-lifecycle.json').read_bytes()
                moved = self.parent / ('retained-' + root.name)
                real_open = L.os.open
                swapped = False
                def replace_root(path, flags, *args, **kwargs):
                    nonlocal swapped
                    if (path == root.name and flags & os.O_DIRECTORY and not swapped
                            and os.path.samestat(os.fstat(kwargs['dir_fd']), self.parent.stat())):
                        swapped = True
                        root.rename(moved)
                        root.mkdir(mode=0o700)
                        (root / 'foreign-sentinel').write_text('must survive')
                    return real_open(path, flags, *args, **kwargs)
                with patch.object(L.os, 'open', side_effect=replace_root), contextlib.redirect_stdout(io.StringIO()) as output:
                    if operation == 'recover':
                        code = L.main(['recover', str(state), '--', sys.executable, '-c', CHILD, '17', '0'])
                        self.assertEqual(code, 17)
                        self.assertIn('root identity changed', json.loads(output.getvalue())['error'])
                    else:
                        outcomes = L.sweep(self.parent, 'delivery', current=L.now()+L.dt.timedelta(hours=25))
                        outcome = next(x for x in outcomes if x['runId'] == receipt['runId'])
                        self.assertEqual(outcome['status'], 'blocked')
                        self.assertIn('root identity changed', outcome['reason'])
                self.assertTrue(swapped)
                self.assertEqual((root / 'foreign-sentinel').read_text(), 'must survive')
                self.assertEqual((moved / 'evidence/raw' / receipt['runId'] / 'evidence-lifecycle.json').read_bytes(), original)

    def test_open_root_anchor_never_unlinks_a_replacement_tree(self):
        receipt = self.expired_fixture()
        root = Path(receipt['rootDirectory'])
        state = Path(receipt['stateDirectory'])
        (state / 'payload').write_text('owned')
        moved = self.parent / 'retained-open-root'
        real_unlink = L.os.unlink
        swapped = False
        def replace_root(path, *args, **kwargs):
            nonlocal swapped
            if path == 'payload' and not swapped:
                swapped = True
                root.rename(moved)
                root.mkdir(mode=0o700)
                (root / 'payload').write_text('foreign must survive')
            return real_unlink(path, *args, **kwargs)
        with patch.object(L.os, 'unlink', side_effect=replace_root):
            with self.assertRaisesRegex(ValueError, 'identity changed'):L.retire(receipt)
        self.assertTrue(swapped)
        self.assertEqual((root / 'payload').read_text(), 'foreign must survive')
        self.assertTrue((moved / 'evidence/raw' / receipt['runId'] / 'evidence-lifecycle.json').exists())

    def test_partial_payload_failure_preserves_control_originals_and_allows_retry(self):
        receipt = self.expired_fixture()
        state = Path(receipt['stateDirectory'])
        L.write_new(state / 'state.json', {'ownedResources': 'synthetic'})
        L.write_new(state / 'result.json', {'status': 'ERROR', 'exitStatus': 17})
        originals = {path.name: path.read_bytes() for path in state.iterdir()}
        for i in range(3): (state / ('payload-' + str(i))).touch()
        fd = L.lock(receipt['rootDirectory'])
        real_unlink = L.os.unlink
        deleted = 0
        def partial_failure(path, *args, **kwargs):
            nonlocal deleted
            if path.startswith('payload-'):
                deleted += 1
                if deleted == 2:raise PermissionError('synthetic partial deletion failure')
            return real_unlink(path, *args, **kwargs)
        try:
            with patch.object(L.os, 'unlink', side_effect=partial_failure):
                with self.assertRaises(PermissionError):L.retire(receipt)
            self.assertEqual(deleted, 2)
            self.assertEqual(L.inspect(state), receipt)
            self.assertEqual(os.stat(Path(receipt['rootDirectory']) / '.run.lock').st_ino, os.fstat(fd).st_ino)
            for name, value in originals.items():self.assertEqual((state/name).read_bytes(), value)
        finally:os.close(fd)
        result, recovered = self.recover(state, functional=17)
        self.assertEqual(result.returncode, 17)
        self.assertFalse(recovered['retained'])

    def test_final_rmdir_io_failure_restores_exact_controls_and_allows_retry(self):
        receipt = self.expired_fixture()
        root = Path(receipt['rootDirectory'])
        state = Path(receipt['stateDirectory'])
        L.write_new(state / 'state.json', {'ownedResources': 'synthetic'})
        L.write_new(state / 'result.json', {'status': 'ERROR', 'exitStatus': 17})
        originals = {path.name: path.read_bytes() for path in state.iterdir()}
        fd = L.lock(root)
        real_rmdir = L.os.rmdir
        def final_failure(path, *args, **kwargs):
            if path == root.name:raise OSError(5, 'synthetic final rmdir IO failure')
            return real_rmdir(path, *args, **kwargs)
        try:
            with patch.object(L.os, 'rmdir', side_effect=final_failure):
                with self.assertRaisesRegex(OSError, 'synthetic final rmdir'):L.retire(receipt)
            self.assertEqual(L.inspect(state), receipt)
            self.assertTrue((root / '.run.lock').is_file())
            for name, value in originals.items():self.assertEqual((state/name).read_bytes(), value)
            L.retirement_ready(receipt)
        finally:os.close(fd)
        result, recovered = self.recover(state, functional=17)
        self.assertEqual(result.returncode, 17)
        self.assertFalse(recovered['retained'])

    def test_inactive_producer_scan_bounds_nonmatching_metadata_entries(self):
        receipt = self.expired_fixture()
        root = Path(receipt['rootDirectory'])
        for i in range(32):(root / ('unrecognized-' + str(i))).touch()
        original_scandir = L.os.scandir
        observed = 0
        @contextlib.contextmanager
        def counted_scandir(path):
            nonlocal observed
            with original_scandir(path) as entries:
                def counted():
                    nonlocal observed
                    for entry in entries:
                        observed += 1
                        yield entry
                yield counted()
        with patch.object(L, 'MAX_ROOT_ENTRIES', 16), patch.object(L.os, 'scandir', side_effect=counted_scandir):
            with self.assertRaisesRegex(ValueError, 'metadata root inspection limit'):
                L.inactive_producers(receipt)
        self.assertEqual(observed, 17)
        self.assertEqual(L.inspect(receipt['stateDirectory']), receipt)

    def test_expired_sweep_separately_retires_over_entry_tree_only_with_resource_proof(self):
        safe = self.expired_fixture()
        unsafe = self.expired_fixture(safe=False)
        foreign = self.parent / 'foreign'
        foreign.mkdir()
        (foreign / 'sentinel').touch()
        for receipt in (safe, unsafe):
            state = Path(receipt['stateDirectory'])
            for i in range(160): (state / str(i)).touch()
            (state / 'foreign').symlink_to(foreign, target_is_directory=True)
        with patch.object(L, 'MAX_ENTRIES', 32), patch.object(L, 'MAX_RECOVERY_ENTRIES', 16):
            outcomes = L.sweep(self.parent, 'delivery', current=L.now()+L.dt.timedelta(hours=25))
        self.assertEqual({x['runId']: x['status'] for x in outcomes},
                         {safe['runId']: 'retired', unsafe['runId']: 'blocked'})
        self.assertFalse(Path(safe['rootDirectory']).exists())
        self.assertTrue(Path(unsafe['rootDirectory']).exists())
        self.assertTrue((foreign / 'sentinel').exists())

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
