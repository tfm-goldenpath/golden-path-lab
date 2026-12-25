"""Semantic checks for the committed Java fixtures, after public quality verification."""
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('quality', ROOT/'src/java-quality-runner.py')
Q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(Q)
C = Q.C

# Only this laboratory knows the intended inputs and outcomes.
CASES = {
    'pass': ('PASS', 'quality-satisfied'),
    'threshold': ('FAIL', 'coverage-threshold'),
    'assertion': ('FAIL', 'junit-assertion'),
    'unexercised': ('FAIL', 'uncovered-class'),
    'evidence-error': ('ERROR', 'execution-data-directory'),
    'unsafe-output': ('ERROR', 'report-symlink'),
    'premature-exit': ('ERROR', 'fork-terminated'),
}
REJECTIONS = {'execution-data-directory': 'service/target/jacoco.exec',
              'report-symlink': 'service/target/surefire-reports/external-link'}
CONTROLLED = {'assertion': 'controlledAssertion', 'evidence-error': 'replaceExecutionData',
              'unsafe-output': 'createReportLink'}


def require(condition):
    if not condition:
        raise ValueError('Inconsistent Java quality evidence')


def unique(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def read(path):
    return json.loads(Q.safe_read(path), object_pairs_hook=unique)


def phase(directory, run_id, work, limits, previous, expected_exit=0):
    command = read(directory/'command.json')
    require(command['limits'] == limits)
    if directory.name == 'report':
        require(command['argv'][:2] == ['sh','-c'] and len(command['argv']) == 3)
    else:
        goal = {'compile':'test-compile','tests':'surefire:test'}[directory.name]
        require(command['argv'] == ['mvn','-f','/work/service/pom.xml',*Q.J.MAVEN_ARGS,goal])
    receipt = read(directory/'exit.json')
    C.keys(receipt, ('runId', 'phase', 'producerRetired', 'startedNs', 'finishedNs', 'exitCode'))
    state = read(directory/'process-state.json')
    start, end = receipt['startedNs'], receipt['finishedNs']
    require(receipt['runId'] == run_id and receipt['phase'] == directory.name
            and receipt['producerRetired'] is True and type(start) is type(end) is int
            and previous <= start <= end and type(receipt['exitCode']) is int and receipt['exitCode'] == expected_exit
            and state['Running'] is state['OOMKilled'] is False and state['Error'] == ''
            and type(state['ExitCode']) is int and state['ExitCode'] == expected_exit)
    container = read(directory/'java-test-container.json')
    require(container['owner'] == str(directory) and container['reference'] == Q.J.PIN['builderImage']
            and re.fullmatch('[a-f0-9]{64}', container['id'])
            and Q.safe_read(directory/'java-test-container.id', 128).decode().strip() == container['id']
            and read(directory/'java-test-work.json') == work)
    return start, end


def check_tests(out, start, end, name):
    reports = Q.test_reports(out, start, end)
    tests = C.surefire(reports)
    elements = [case for report in reports for case in C.xml(report, 'testsuite').findall('testcase')]
    cases = [(case.get('classname'), case.get('name').removesuffix('()'), case.find('failure') is not None)
             for case in elements]
    expected = [('trial.AgentTest', 'actualAgentAndLimits', False),
                ('trial.ServerTest', 'realHttpReadinessIdentityAndGreeting', False),
                ('trial.ServerTest', 'rejectsMissingBuildIdentity', False)]
    if name in CONTROLLED:
        expected.append(('trial.NegativeTest', CONTROLLED[name], name == 'assertion'))
    require(sorted(cases) == sorted(expected))
    if name == 'assertion':
        failure, = [case.find('failure') for case in elements if case.find('failure') is not None]
        require('HTTP 429' in failure.get('message', ''))
    return tests


def coverage(out, scope, config, run_id, tests, start, end, result):
    execution = Q.safe_read(out/'tests/java-quality-files/service/target/jacoco.exec')
    require(execution and execution == Q.safe_read(out/'report/java-quality-files/report-input/jacoco.exec'))
    evaluated = Q.evaluate(out, scope, config, run_id, tests, start, end)
    metrics = evaluated['metrics']
    require(result['metrics'] == metrics and result['tests'] == tests)
    unmet = [k for k, m in metrics.items() if C.below_threshold(m)]
    require(len(result['diagnostics']) == len(unmet) + tests['failures'])
    if tests['failures']:
        require(not unmet)
        cause = 'junit-assertion'
    elif 'src/main/java/trial/Never.java' in scope:
        report = C.xml(Q.safe_read(out/'report/java-quality-files/report/jacoco.xml'), 'report')
        never, = report.findall("./package/class[@name='trial/Never']")
        counters = C.counters(never)
        require(never.get('sourcefilename') == 'Never.java' and counters['CLASS'] == (1, 0)
                and all(covered == 0 for missed, covered in counters.values()) and unmet)
        # Re-evaluate the exact same validated report without the additional source.
        baseline = [p for p in scope if p != 'src/main/java/trial/Never.java']
        require(baseline and not Q.evaluate(out, baseline, config, run_id, tests, start, end)['failures'])
        cause = 'uncovered-class'
    else:
        cause = 'coverage-threshold' if unmet else 'quality-satisfied'
    counts = {k: {field: m[field] for field in ('covered', 'total', 'threshold')} for k, m in metrics.items()}
    return cause, counts


def accept(request, progress):
    out, name = Path(request['output']), request['name']
    status, wanted = CASES[name]
    halted = name == 'premature-exit'
    code = {'PASS': 0, 'FAIL': 1, 'ERROR': 2}[status]
    verification = request['verification']
    run_id = verification['runId']
    require(verification['status'] == 'HASHES_VERIFIED' and read(out/'checksums.json')['runId'] == run_id)
    progress['stage'] = 'preparation'
    if verification['result'] == 'ERROR':
        for step in ('compile','tests','report'):
            if (out/step/'errors.json').exists():
                progress['stage'] = step
                error = read(out/step/'errors.json')[0]
                container = Q.J.reports.project_container(error.get('container'))
                if container:
                    progress['container'] = container
                symptom = Q.J.reports.project_resolution(error.get('resolution', {}))
                if symptom:
                    progress['resolution'] = symptom
                require(step == 'tests' and error['stage'] == ('execution' if halted else 'collection'))
        require((out/'transformation.json').exists())
    progress['stage'] = 'product-outcome'
    require(verification['result'] == status)
    progress['stage'] = 'identity'
    result, execution = read(out/'result.json'), read(out/'execution-result.json')
    inputs, config = request['inputs'], C.validate_config(request['config'])
    config_hash = Q.digest(Q.safe_read(out/'quality-gate.json'))
    require(read(out/'inputs.json') == inputs and inputs['commit'] == request['consumerCommit']
            and inputs['binding']['engineCommit'] == request['engineCommit']
            and read(out/'quality-gate.json') == config == read(out/'effective-config.json')
            and result['binding'] == dict(inputs['binding'], runId=run_id, consumerCommit=inputs['commit'],
                qualityConfigurationSha256=config_hash, effectiveConfigurationSha256=config_hash)
            and result['output'] == str(out) and result['runId'] == run_id == read(out/'transformation.json')['runId'])
    pom = (ROOT/'templates/java-http/service/pom.xml').read_bytes()
    require(Q.safe_read(out/'effective-pom.xml') == C.derive_pom(pom,run_id)
            and Q.safe_read(out/'original-pom.xml') == pom)
    scope = C.expected_files(config, inputs['source']['files'])
    require(read(out/'scope.json') == scope and read(out/'toolchain.json') == {'java': Q.J.PIN, 'jacoco': Q.PIN})
    progress['stage'] = 'execution'
    require(result['status'] == status and type(request['exitCode']) is type(result['exitCode']) is type(execution['exitCode']) is int
            and request['exitCode'] == result['exitCode'] == code
            and set(execution) == {'status','exitCode','metrics','diagnostics','cleanup'} |
                ({'tests'} if status != 'ERROR' else set())
            and set(result) == set(execution) | {'schema','binding','output','runId','startedAt','finishedAt'}
            and all(result[k] == v for k, v in execution.items())
            and isinstance(result['diagnostics'], list) and result['cleanup'] == 'complete'
            and 'recoveryWork' not in result and 'recoveryTools' not in result)
    work = read(out/'work.json')
    progress['stage'] = 'compile'
    _, compiled = phase(out/'compile', run_id, work, config['limits'], request['started']*1_000_000)
    require(not (out/'compile/errors.json').exists())
    progress['stage'] = 'tests'
    start, end = phase(out/'tests', run_id, work, config['limits'], compiled, expected_exit=int(halted))
    Q.verify_test_inputs(out, Q.inventory(out/'compile'))
    proof = out/'tests/java-test-reports/fork-proof'
    require(start <= proof.lstat().st_mtime_ns <= end
            and Q.safe_read(proof, 128) == f'{run_id} 2 {128 * 1024**2}\n'.encode())
    fork = dict(activeProcessors=2, maxHeapBytes=128 * 1024**2, jacocoSessionVerified=True)
    errors = out/'tests/errors.json'
    if halted:
        # A controlled fork exit is distinct from Maven failing before it launched tests.
        log = Q.safe_read(out/'tests/unit-tests.log', config['limits']['maxOutputBytes'])
        require(b'The forked VM terminated without properly saying goodbye.' in log
                and set(re.findall(rb'Process Exit Code: (\S+)', log)) == {b'73'}
                and read(errors) == [dict(stage='execution', type='ValueError',
                                          message='Java test process failed with exit status 1')]
                and not (out/'report').exists() and result['metrics'] is None
                and result['diagnostics'] == ['ValueError: Java test process failed with exit status 1'])
        return dict(observedPhase='tests', observedCause=wanted, forkExitCode=73, fork=fork,
                    collection='complete', producerRetired=True, cleanup=result['cleanup'])
    tests = check_tests(out, start, end, name)
    if errors.exists():
        progress['stage'] = 'collection'
        error, = read(errors)
        C.keys(error, ('stage','type','message','rejection'))
        rejection = error['rejection']
        cause = rejection['kind']
        require(error['stage'] == 'collection' and error['type'] == 'RejectedQualityEntry'
                and rejection == {'kind':cause, 'pathSha256':Q.digest(REJECTIONS[cause].encode()),
                                  'runId':run_id, 'phase':'tests'}
                and not (out/'report').exists() and result['metrics'] is None
                and len(result['diagnostics']) == 1 and not tests['failures'])
        rejected = REJECTIONS[cause]
        require(rejected not in Q.inventory(out/'tests')
                and not (out/'tests/java-quality-files'/rejected).exists()
                and not (out/'tests/java-test-reports'/Path(rejected).name).exists())
        counts = None
    else:
        progress['stage'] = 'report'
        phase(out/'report', run_id, work, config['limits'], end)
        require(not (out/'report/errors.json').exists())
        progress['stage'] = 'evaluation'
        cause, counts = coverage(out, scope, config, run_id, tests, start, end, result)
    require(cause == wanted)
    return dict(observedPhase=progress['stage'], observedCause=cause, tests=tests['tests'], fork=fork,
                collection='rejected' if cause in REJECTIONS else 'complete',
                metrics=counts, producerRetired=True, cleanup=result['cleanup'])


if __name__ == '__main__':
    progress = {'stage':'integrity'}
    try:
        observation = accept(json.load(sys.stdin, object_pairs_hook=unique), progress)
    except Exception:
        # Never forward an exception, log text or producer-selected identifier.
        observation = {'rejectedAt':progress['stage']}
        if 'resolution' in progress:
            observation['resolution'] = progress['resolution']
        if 'container' in progress:
            observation['container'] = progress['container']
    print(json.dumps(observation))
