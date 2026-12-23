"""Real Conftest scenarios and explicitly synthetic classifier responses."""
import importlib.util
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import shutil
import signal
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

E = module('workflow_evaluation', ROOT / 'scripts/workflow-evaluation.py')
S = module('workflow_scenarios', ROOT / 'tests/scenarios/workflows.py')

class WorkflowTests(unittest.TestCase):
    def test_make_default_retires_verified_real_workflow_results(self):
        # Real inert Conftest checks, not a workflow execution or lab delivery.
        with tempfile.TemporaryDirectory(prefix='workflow-cli-test-') as temporary:
            parent = Path(temporary)
            checkout, scratch = parent/'checkout', parent/'scratch'
            scratch.mkdir()
            root = checkout/'implementation'
            for name in ('Makefile', 'tests/scenarios/workflows.py',
                         'tests/scenarios/fixtures/workflows/original.yaml',
                         'scripts/workflow-evaluation.py', 'policies/conftest/workflow.rego', 'tools.lock.json'):
                target = root/name; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT/name, target)
            (checkout/'.gitignore').write_text('__pycache__/\n')
            for arguments in (['init', '-q'], ['add', '.'],
                              ['-c', 'user.name=Synthetic fixture', '-c', 'user.email=fixture@example.invalid',
                               'commit', '-qm', 'Synthetic static workflow checkout']):
                subprocess.run(['git', '-C', str(checkout), *arguments], check=True, capture_output=True)
            result = subprocess.run(['/usr/bin/make', '-C', str(root), 'test-workflows'],
                                    env={**os.environ, 'TMPDIR': str(scratch)},
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertFalse((root/'evidence/raw').exists(), result.stdout)
            self.assertEqual(list(scratch.iterdir()), [])
            summary = next(json.loads(line) for line in result.stdout.splitlines()
                           if line.startswith('{'))
            self.assertEqual(summary['verificationStatus'], 'PASS')
            self.assertEqual(summary['retentionStatus'], 'RETIRED')
            self.assertFalse(summary['workingTreeDirty'])
            self.assertNotIn('output', summary)
            self.assertEqual(summary['cases'], {'L01':'WORKFLOW_ACCEPTED',
                                              'F01':'STATIC_REJECTION_CONFIRMED',
                                              'F02':'STATIC_REJECTION_CONFIRMED'})
            # The existing CI/historical caller still selects a fresh retained path.
            explicit = scratch/'workflow ci'
            retained = subprocess.run(['/usr/bin/make', '-C', str(root), 'test-workflows',
                                       'WORKFLOW_EVIDENCE=' + str(explicit)],
                                      env={**os.environ, 'TMPDIR':str(scratch)},
                                      capture_output=True, text=True, timeout=30)
            self.assertEqual(retained.returncode, 0, retained.stderr + retained.stdout)
            summary = next(json.loads(line) for line in retained.stdout.splitlines() if line.startswith('{'))
            self.assertEqual(summary['verificationStatus'], 'PASS')
            self.assertEqual(summary['retentionStatus'], 'RETAINED')
            self.assertTrue((explicit/'hashes.json').is_file())
            self.assertFalse((root/'evidence/raw').exists())

    def invoke(self, parent, arguments=()):
        output = io.StringIO()
        with patch.object(S.tempfile, 'tempdir', str(parent)), contextlib.redirect_stdout(output):
            code = S.main(list(arguments))
        return code, json.loads(output.getvalue().splitlines()[-1])

    def test_explicit_ci_output_is_verified_retained_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary); output = parent/'workflow-ci'
            code, summary = self.invoke(parent, ['--output', str(output)])
            self.assertEqual(code, 0, summary)
            self.assertEqual(summary['verificationStatus'], 'PASS')
            self.assertEqual(summary['retentionStatus'], 'RETAINED')
            self.assertEqual(summary['output'], str(output))
            original = (output/'hashes.json').read_bytes()
            code, refused = self.invoke(parent, ['--output', str(output)])
            self.assertNotEqual(code, 0)
            self.assertEqual(refused['retentionStatus'], 'NOT_CREATED')
            self.assertEqual((output/'hashes.json').read_bytes(), original)

    def test_preparation_and_evaluation_errors_retire_temporary_output(self):
        for operation, failure in ((S, 'original_text'), (S.E, 'evaluate')):
            with self.subTest(operation=failure), tempfile.TemporaryDirectory() as temporary, \
                 patch.object(operation, failure, side_effect=OSError('synthetic IO failure')):
                parent = Path(temporary)
                code, summary = self.invoke(parent)
                self.assertNotEqual(code, 0)
                self.assertEqual(summary['error'], 'PREPARATION_FAILURE')
                self.assertEqual(summary['verificationStatus'], 'PASS')
                self.assertEqual(summary['retentionStatus'], 'RETIRED')
                self.assertEqual(list(parent.iterdir()), [])

    def test_missing_tool_retires_partial_results(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(S.E, 'prerequisite', return_value={'error':'MISSING_TOOL'}):
            parent = Path(temporary)
            code, summary = self.invoke(parent)
            self.assertNotEqual(code, 0)
            self.assertEqual(summary['error'], 'MISSING_TOOL')
            self.assertEqual(summary['retentionStatus'], 'RETIRED')
            self.assertEqual(list(parent.iterdir()), [])

    def test_synthetic_unexpected_acceptance_and_timeout_are_verified_failures(self):
        evaluate = S.E.evaluate
        for error in ('UNEXPECTED_ACCEPTANCE', 'TIMEOUT'):
            def response(path, *args):
                result = evaluate(path, *args)
                if path.name == 'F01.yaml':
                    if error == 'TIMEOUT':
                        result.update(processError='TIMEOUT', exitStatus=None, stdout='synthetic partial output',
                                      stderr='synthetic timeout', classification='TIMEOUT', diagnostics=[])
                    else:
                        result.update(exitStatus=0, stdout=json.dumps([{'filename':str(path),
                            'namespace':'workflow', 'successes':8, 'failures':[]}]),
                            stderr='', classification='ACCEPT', diagnostics=[])
                return result
            with self.subTest(error=error), tempfile.TemporaryDirectory() as temporary, \
                 patch.object(S.E, 'evaluate', side_effect=response):
                parent = Path(temporary)
                code, summary = self.invoke(parent)
                self.assertNotEqual(code, 0)
                self.assertEqual(summary['error'], error)
                self.assertEqual(summary['verificationStatus'], 'PASS')
                self.assertEqual(summary['retentionStatus'], 'RETIRED')
                self.assertEqual(summary['cases']['F01'], 'FAIL')
                self.assertEqual(summary['cases']['F02'], 'NOT_EXECUTED')
                self.assertEqual(list(parent.iterdir()), [])

    def test_symlinked_explicit_parent_is_refused_without_touching_foreign_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary); foreign = parent/'foreign'; foreign.mkdir()
            (foreign/'sentinel').write_text('keep')
            link = parent/'link'; link.symlink_to(foreign, target_is_directory=True)
            code, summary = self.invoke(parent, ['--output', str(link/'trial')])
            self.assertNotEqual(code, 0)
            self.assertEqual(summary['retentionStatus'], 'NOT_CREATED')
            self.assertEqual(list(foreign.iterdir()), [foreign/'sentinel'])

    def test_verification_and_cleanup_failures_never_report_pass(self):
        for operation, retained, error in (('verify', False, PermissionError),
                                            ('verify', False, RuntimeError), ('retire', True, PermissionError)):
            with self.subTest(operation=operation, error=error), tempfile.TemporaryDirectory() as temporary, \
                 patch.object(S, operation, side_effect=error('synthetic permission failure')):
                parent = Path(temporary)
                code, summary = self.invoke(parent)
                self.assertNotEqual(code, 0)
                self.assertEqual(summary['status'], 'FAIL')
                self.assertEqual(summary['functionalExitStatus'], 0)
                self.assertEqual(bool(list(parent.iterdir())), retained)
                if retained:
                    self.assertEqual(summary['retentionStatus'], 'ERROR')
                    self.assertIn('permission failure', summary['cleanupError'])
                else:
                    self.assertEqual(summary['verificationStatus'], 'ERROR')
                    self.assertEqual(summary['retentionStatus'], 'RETIRED')

    def test_verification_rejects_hash_changes_and_replays_original_decisions(self):
        for change in ('hash', 'decision', 'extra', 'link'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                parent = Path(temporary); output = parent/'trial'
                S.run(output)
                if change == 'hash':
                    (output/'F01-stdout.log').write_text('tampered')
                elif change == 'decision':
                    result = json.loads((output/'result.json').read_text())
                    result['cases'][1]['classification'] = 'ACCEPT'
                    S.write_json(output/'result.json', result)
                    S.write_json(output/'F01-evaluation.json', result['cases'][1])
                    S.write_json(output/'hashes.json', {file.name:hashlib.sha256(file.read_bytes()).hexdigest()
                        for file in output.iterdir() if file.name != 'hashes.json'})
                elif change == 'extra':
                    (output/'unexpected').write_text('unaccounted')
                else:
                    sentinel = parent/'foreign'; sentinel.write_text('must survive')
                    (output/'F01-stdout.log').unlink(); (output/'F01-stdout.log').symlink_to(sentinel)
                with self.assertRaises((ValueError, OSError)):
                    S.verify(output)

    def test_retirement_refuses_replaced_roots_and_does_not_follow_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary); owned = parent/'owned'; owned.mkdir()
            info = owned.stat(); identity = (info.st_dev, info.st_ino)
            foreign = parent/'foreign'; foreign.mkdir(); (foreign/'sentinel').write_text('keep')
            (owned/'child-link').symlink_to(foreign, target_is_directory=True)
            S.retire(owned, identity)
            self.assertEqual((foreign/'sentinel').read_text(), 'keep')
            owned.mkdir(); info = owned.stat(); identity = (info.st_dev, info.st_ino)
            owned.rename(parent/'original')
            owned.symlink_to(foreign, target_is_directory=True)
            with self.assertRaises(ValueError): S.retire(owned, identity)
            self.assertEqual((foreign/'sentinel').read_text(), 'keep')
            owned.unlink(); owned.mkdir()
            with self.assertRaises(ValueError): S.retire(owned, identity)
            self.assertTrue((parent/'original').is_dir())

    def test_retirement_stays_on_owned_descriptor_when_root_name_is_replaced(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary); owned = parent/'owned'; owned.mkdir()
            trial = owned/'trial'; trial.mkdir(); (trial/'report').write_text('owned')
            info = owned.stat(); identity = (info.st_dev, info.st_ino)
            original = parent/'original'
            remove = shutil.rmtree
            replaced = False
            def replace_before_traversal(*args, **kwargs):
                nonlocal replaced
                if not replaced:
                    replaced = True
                    owned.rename(original)
                    owned.mkdir()
                    (owned/'foreign').write_text('must survive')
                return remove(*args, **kwargs)
            with patch.object(S.shutil, 'rmtree', side_effect=replace_before_traversal):
                with self.assertRaisesRegex(ValueError, 'identity changed'):
                    S.retire(owned, identity)
            self.assertEqual((owned/'foreign').read_text(), 'must survive')
            self.assertTrue(original.is_dir())
            self.assertFalse((original/'trial').exists())

    def test_signal_during_temporary_allocation_cannot_lose_its_ownership(self):
        with tempfile.TemporaryDirectory() as temporary:
            allocate = tempfile.mkdtemp
            def interrupted_allocation(*args, **kwargs):
                result = allocate(*args, **kwargs)
                os.kill(os.getpid(), signal.SIGTERM)
                return result
            parent = Path(temporary)
            with patch.object(S.tempfile, 'mkdtemp', side_effect=interrupted_allocation):
                code, summary = self.invoke(parent)
            self.assertEqual(code, 143)
            self.assertEqual(summary['retentionStatus'], 'RETIRED')
            self.assertEqual(list(parent.iterdir()), [])

    def test_handled_signals_stop_the_evaluator_before_retiring_output(self):
        # A labelled synthetic executable stalls at the real subprocess boundary.
        for sig, retain in ((signal.SIGINT, False), (signal.SIGTERM, False), (signal.SIGTERM, True)):
            with self.subTest(signal=sig, retain=retain), tempfile.TemporaryDirectory() as temporary:
                parent = Path(temporary); tools = parent/'bin'; tools.mkdir()
                scratch = parent/'scratch'; scratch.mkdir(); ready = parent/'producer.pid'
                tool = tools/'conftest'
                tool.write_text('#!' + sys.executable + '\nimport os,sys,time,pathlib\n'
                    'if sys.argv[1:] == ["--version"]: print("Conftest: 0.71.1"); sys.exit(0)\n'
                    # The reader treats existence as readiness, so publish only a complete PID.
                    'ready = pathlib.Path(os.environ["SYNTHETIC_PRODUCER_PID"])\n'
                    'pending = ready.with_suffix(".tmp")\n'
                    'pending.write_text(str(os.getpid()))\n'
                    'pending.replace(ready)\n'
                    'time.sleep(30)\n')
                tool.chmod(0o755)
                arguments = ['--output', str(parent/'explicit')] if retain else []
                process = subprocess.Popen([sys.executable, str(ROOT/'tests/scenarios/workflows.py'), *arguments],
                    env={**os.environ, 'PATH':str(tools)+os.pathsep+os.environ['PATH'], 'TMPDIR':str(scratch),
                         'SYNTHETIC_PRODUCER_PID':str(ready)}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    until = time.monotonic() + 10
                    while not ready.exists() and process.poll() is None and time.monotonic() < until:
                        time.sleep(0.02)
                    self.assertTrue(ready.exists(), 'Synthetic evaluator did not start')
                    producer = int(ready.read_text())
                    process.send_signal(sig)
                    stdout, stderr = process.communicate(timeout=10)
                    self.assertEqual(process.returncode, 128 + sig, stderr + stdout)
                    summary = json.loads(stdout.splitlines()[-1])
                    self.assertEqual(summary['error'], 'INTERRUPTED')
                    self.assertEqual(summary['retentionStatus'], 'RETAINED' if retain else 'RETIRED')
                    if retain:
                        self.assertTrue((parent/'explicit/result.json').is_file())
                    self.assertEqual(list(scratch.iterdir()), [])
                    with self.assertRaises(ProcessLookupError): os.kill(producer, 0)
                finally:
                    if process.poll() is None:
                        process.kill(); process.communicate(timeout=5)

    def test_real_family(self):
        with tempfile.TemporaryDirectory() as directory:
            result = S.run(Path(directory) / 'trial')
            self.assertEqual(result['status'], 'PASS', result)
            self.assertEqual([v['classification'] for v in result['cases']], ['ACCEPT', 'DENY', 'DENY'])

    def test_synthetic_classifier(self):
        def report(messages):
            return json.dumps([{'filename': 'input.yaml', 'namespace': 'workflow', 'successes': 8,
                                'failures': [{'msg': m} for m in messages]}])
        for messages, code, expected in [([], 0, 'ACCEPT'), (['ACTION_SHA: x'], 1, 'DENY'),
                                         ([], 1, 'COMMAND_FAILURE'), (['x'], 0, 'INVALID_OUTPUT')]:
            self.assertEqual(E.classify(code, report(messages), '', 'input.yaml')['classification'], expected)
        for bad in ['not json', '{}', '[]', '[{}]',
                    report(['x', 'x']), report([]).replace('workflow', 'other'),
                    report([]).replace('8', 'true'), report([]).replace('input.yaml', 'other.yaml')]:
            self.assertEqual(E.classify(0, bad, '', 'input.yaml')['classification'], 'INVALID_OUTPUT')
        self.assertEqual(E.classify(2, '', 'process failure', 'input.yaml')['classification'], 'COMMAND_FAILURE')
        self.assertEqual(E.classify(1, '', 'Error: parse configurations: broken', 'input.yaml')['classification'], 'MALFORMED_INPUT')
        self.assertEqual(E.classify(1, '', 'rego_parse_error: bad policy', 'input.yaml')['classification'], 'POLICY_ERROR')

    def test_real_variants_and_errors(self):
        original = S.original_text()
        variants = S.variants(original)
        inputs = [
            (original, 'ACCEPT', []),
            (variants['F01'], 'DENY', [S.F01]),
            (variants['F01'].replace('on:', '"on":', 1), 'DENY', [S.F01]),
            (original.replace('on:\n  workflow_dispatch:', 'on: pull_request_target'), 'DENY', [S.F01]),
            (original.replace('on:\n  workflow_dispatch:', 'on: [pull_request_target]'), 'DENY', [S.F01]),
            (original + '\n"on": pull_request_target\n', 'DENY', [S.F01]),
            (variants['F02'], 'DENY', [S.F02]),
            (variants['F01'].replace(S.SHA, 'v7.0.1'), 'DENY', sorted([S.F01, S.F02])),
            (original.replace('actions/checkout@' + S.SHA, './local'), 'ACCEPT', []),
            (original.replace(S.SHA, S.SHA[:12]), 'DENY', None),
            ('on: [broken', 'MALFORMED_INPUT', []),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, (content, classification, messages) in enumerate(inputs):
                path = Path(directory) / f'input-{index}.yaml'
                path.write_text(content)
                value = E.evaluate(path, S.POLICY)
                self.assertEqual(value['classification'], classification, value)
                if messages is not None:
                    self.assertEqual(value['diagnostics'], messages)
            policy = Path(directory) / 'broken.rego'
            policy.write_text('package workflow\nthis is invalid')
            path.write_text(original)
            self.assertEqual(E.evaluate(path, policy)['classification'], 'POLICY_ERROR')

    def test_exact_oracle(self):
        self.assertTrue(S.matches({'classification': 'DENY', 'diagnostics': [S.F01]}, [S.F01]))
        self.assertFalse(S.matches({'classification': 'DENY', 'diagnostics': [S.F01, S.F02]}, [S.F01]))
        self.assertFalse(S.matches({'classification': 'ACCEPT', 'diagnostics': []}, [S.F01]))

    def test_reference_scope_real(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input.yaml'
            for reference, accepted in [('owner/repo/.github/workflows/build.yml@' + S.SHA, True),
                                        ('owner/repo/.github/workflows/build.yml@main', False),
                                        ('./.github/workflows/local.yml', True),
                                        ('docker://alpine:3', False),
                                        ('actions/checkout@' + S.SHA.upper(), False)]:
                path.write_text(json.dumps({'on': 'workflow_dispatch', 'permissions': {},
                                            'jobs': {'delivery': {'uses': reference}}}))
                self.assertEqual(E.evaluate(path, S.POLICY)['classification'], 'ACCEPT' if accepted else 'DENY')

    def test_synthetic_process_errors(self):
        with patch.object(E.subprocess, 'run', side_effect=subprocess.TimeoutExpired(['conftest'], 1, b'partial', b'diagnostic')):
            result = E.evaluate('/tmp/input.yaml', S.POLICY)
            self.assertEqual(result['classification'], 'TIMEOUT')
            self.assertEqual(result['stdout'], 'partial')
        with patch.object(E.subprocess, 'run', side_effect=PermissionError('denied')):
            self.assertEqual(E.evaluate('/tmp/input.yaml', S.POLICY)['classification'], 'COMMAND_FAILURE')
        with patch.object(E, 'command', return_value={'stdout': 'Conftest: 0.1.0', 'stderr': '', 'exitStatus': 0, 'processError': None}):
            self.assertEqual(E.prerequisite()['error'], 'VERSION_MISMATCH')

    def test_synthetic_scenario_failures_are_retained(self):
        for classification, messages, expected in [('ACCEPT', [], 'UNEXPECTED_ACCEPTANCE'),
                                                    ('DENY', [S.F01, S.F02], 'UNEXPECTED_DENIAL'),
                                                    ('TIMEOUT', [], 'TIMEOUT')]:
            responses = [{'classification': 'ACCEPT', 'diagnostics': [], 'stdout': '', 'stderr': ''},
                         {'classification': classification, 'diagnostics': messages, 'stdout': '', 'stderr': ''}]
            with tempfile.TemporaryDirectory() as directory, patch.object(S.E, 'evaluate', side_effect=responses):
                output = Path(directory) / 'trial'
                result = S.run(output)
                self.assertEqual(result['status'], 'FAIL')
                self.assertEqual(result['error'], expected)
                self.assertTrue((output / 'hashes.json').is_file())

    def test_inert_path_and_no_overwrite(self):
        with self.assertRaises(ValueError):
            S.run(ROOT.parent / '.github/workflows')
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileExistsError):
                S.run(directory)

    def test_make_wrong_tool_version_propagates(self):
        # Synthetic executable response; this does not claim Conftest behavior.
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            for name, executable in [('git', '/usr/bin/git'), ('python3', sys.executable)]:
                os.symlink(executable, directory / name)
            tool = directory / 'conftest'
            tool.write_text('#!/bin/sh\nprintf "Conftest: 0.0.0\\n"\n')
            tool.chmod(0o755)
            output = directory / 'trial'
            result = subprocess.run(['/usr/bin/make', '-C', str(ROOT), 'test-workflows',
                                     'WORKFLOW_EVIDENCE=' + str(output)],
                                    env={**os.environ, 'PATH': str(directory)}, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads((output / 'result.json').read_text())['error'], 'VERSION_MISMATCH')

    def test_cli_missing_tool_propagates(self):
        with tempfile.TemporaryDirectory() as directory:
            os.symlink('/usr/bin/git', Path(directory) / 'git')
            result = subprocess.run(['/usr/bin/python3', str(ROOT / 'tests/scenarios/workflows.py'),
                                     '--output', str(Path(directory) / 'trial')],
                                    env={**os.environ, 'PATH': directory}, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            saved = json.loads((Path(directory) / 'trial/result.json').read_text())
            self.assertEqual(saved['status'], 'FAIL')
            self.assertEqual(saved['error'], 'MISSING_TOOL')

if __name__ == '__main__':
    unittest.main()
