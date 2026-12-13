"""Interrupt the owned controller trial and recover it using M1's normal entry point."""
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PARENT = REPO / 'implementation/.tmp/runs'


def observe(command, operation):
    receipt = {}
    armed = None
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        for line in process.stdout:
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
            if line.startswith(b'Controller retirement drill armed '):
                armed = line.decode().strip().split()[-1]
            if line.startswith(b'{"schema": "evidence-lifecycle-summary/v1"'):
                row = json.loads(line)
                if row.get('operation') == operation and row.get('mode') == 'development':
                    receipt = row
        return process.wait(), receipt, armed


def drill():
    command = [sys.executable, str(REPO / 'src/evidence-lifecycle.py'), 'supervise',
               '--kind', 'delivery', '--mode', 'development', '--parent', str(PARENT),
               '--', 'bash', str(HERE / 'experimental-controller-trial.sh'), '--retirement-drill']
    status, original, armed = observe(command, 'run')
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
    code, recovered, _ = observe(['bash', str(REPO / 'bin/deliver'), 'cleanup', str(state)], 'recovery')
    if (armed != run_id or status != 143 or original.get('functionalExitStatus') != 143
            or original.get('cleanupStatus') != 1 or original.get('retentionStatus') != 1
            or recovered.get('runId') != run_id or code != 143 or recovered.get('functionalExitStatus') != 143
            or recovered.get('cleanupStatus') != 0 or recovered.get('retentionStatus') != 0
            or recovered.get('retained') is not False or (PARENT / run_id).exists()):
        raise ValueError('Original interruption or recovery outcome differed from the oracle')
    if len(containers) != 3 or not all(re.fullmatch('[a-f0-9]{64}', c) for c in containers):
        raise ValueError('Expected immutable kind, registry and builder IDs')
    for identifier in containers:
        if subprocess.check_output(['docker','ps','-aq','--filter','id=' + identifier]).strip():
            raise ValueError('Run container remains after retirement')
    existing_volumes = subprocess.check_output(['docker','volume','ls','-q'], text=True).splitlines()
    if any(volume in existing_volumes for volume in volumes):
        raise ValueError('Run volume remains after retirement')
    print(json.dumps({'schema':'experimental-envelope-retirement/v1','status':'OBSERVED',
                      'functionalExitStatus':status,'firstCleanupStatus':original['cleanupStatus'],
                      'recoveredCleanupStatus':recovered['cleanupStatus'],'retained':False,
                      'containersRetired':len(containers),'volumesRetired':len(volumes)},separators=(',',':')))


if __name__ == '__main__':
    try:
        drill()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit('Controller retirement drill failed: ' + str(error))
