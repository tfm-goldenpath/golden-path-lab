"""Interrupt the owned controller trial and recover it using M1's normal entry point."""
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PARENT = REPO / 'implementation/.tmp/runs'
validate_retirement = runpy.run_path(str(HERE / 'experimental-envelope-observations.py'))['validate_retirement']


def revision():
    return subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', '--verify', 'HEAD^{commit}'],
                                   text=True).strip()


def observe(command, operation):
    receipt = {}
    armed = None
    summaries = 0
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        for line in process.stdout:
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
            if line.startswith(b'Controller retirement drill armed '):
                armed = line.decode().strip().split()[-1]
            if line.startswith(b'{') and b'evidence-lifecycle-summary/' in line:
                summaries += 1
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get('operation') == operation and row.get('mode') == 'development':
                    receipt = row
        # A duplicate fails the drill after the normal M1 recovery has run.
        return process.wait(), receipt, armed, summaries


def drill():
    command = [sys.executable, str(REPO / 'src/evidence-lifecycle.py'), 'supervise',
               '--kind', 'delivery', '--mode', 'development', '--parent', str(PARENT),
               '--', 'bash', str(HERE / 'experimental-controller-trial.sh'), '--retirement-drill']
    candidate = revision()
    status, original, armed, first_count = observe(command, 'run')
    run_id = original.get('runId', '')
    if not re.fullmatch(r'delivery-[0-9a-f]{32}', run_id) or not original.get('retained'):
        raise ValueError('Interrupted installation did not retain an M1 recovery receipt')
    state = PARENT / run_id / 'evidence/raw' / run_id
    if original.get('recoveryDirectory') != str(state) or state.resolve(strict=True) != state:
        raise ValueError('Recovery path differs from the M1 receipt')
    # The recovery command rechecks ownership, exact IDs, volumes and producer
    # retirement. Even an unexpected functional outcome deserves owned cleanup.
    observed = json.loads((state / 'state.json').read_text())
    containers = list(observed['ownedContainers'].values())
    volumes = list(observed.get('ownedVolumes', {}))
    code, recovered, _, recovery_count = observe(['bash', str(REPO / 'bin/deliver'), 'cleanup', str(state)], 'recovery')
    if (armed != run_id or status != 143 or code != 143 or first_count != 1 or recovery_count != 1
            or (PARENT / run_id).exists() or revision() != candidate):
        raise ValueError('Original interruption or recovery outcome differed from the oracle')
    if len(containers) != 3 or len(set(containers)) != 3 or not all(re.fullmatch('[a-f0-9]{64}', c) for c in containers):
        raise ValueError('Expected immutable kind, registry and builder IDs')
    for identifier in containers:
        if subprocess.check_output(['docker','ps','-aq','--filter','id=' + identifier]).strip():
            raise ValueError('Run container remains after retirement')
    existing_volumes = subprocess.check_output(['docker','volume','ls','-q'], text=True).splitlines()
    if any(volume in existing_volumes for volume in volumes):
        raise ValueError('Run volume remains after retirement')
    result = {'schema':'experimental-envelope-retirement/v1', 'status':'OBSERVED',
              'runId':run_id, 'revision':candidate, 'functionalExitStatus':status,
              'firstCleanupStatus':original['cleanupStatus'], 'firstRetentionStatus':original['retentionStatus'],
              'recoveredCleanupStatus':recovered['cleanupStatus'], 'recoveredRetentionStatus':recovered['retentionStatus'],
              'retained':recovered['retained'], 'containersRetired':len(containers), 'volumesRetired':len(volumes)}
    validate_retirement(result, candidate, original, recovered)
    print(json.dumps(result, separators=(',', ':')))


if __name__ == '__main__':
    try:
        drill()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit('Controller retirement drill failed: ' + str(error))
