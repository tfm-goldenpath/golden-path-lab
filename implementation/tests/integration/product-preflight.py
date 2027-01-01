#!/usr/bin/env python3
"""Internal, incomplete Git projections. Requires real pinned tools, npm and a local daemon."""
import ctypes
import io
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
SELECTIONS = """
import {posix} from 'node:path';
import {deliverySources} from './src/delivery-source.mjs';
import {engineSources, ENGINE_REPOSITORY} from './src/consumer.mjs';
console.log(JSON.stringify({fixed: deliverySources.map(p => posix.join('implementation', p)),
                            engine: engineSources, origin: ENGINE_REPOSITORY}));
"""


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def git(repo, *args, data=b''):
    # Source checkout can be owned by the runner outside the development container.
    trust = ['-c', 'safe.directory=' + str(ROOT)] if repo == ROOT else []
    return subprocess.run(['git', *trust, '--no-replace-objects', '--literal-pathspecs', *args],
                          cwd=repo, input=data, capture_output=True, check=True, timeout=60).stdout


def init(repo, origin):
    git(repo, 'init', '-q', '--template=', '--object-format=sha1')
    git(repo, 'config', '--local', 'remote.origin.url', origin)
    git(repo, 'config', '--local', 'remote.origin.pushurl', 'disabled')


def project(repo, selection, commit, origin):
    # Keep HEAD and the trees needed to traverse selected paths. No parent history,
    # alternates, index, checkout filters or blobs outside the runtime inventory.
    repo.mkdir()
    init(repo, origin)
    tree = git(ROOT, 'rev-parse', commit + '^{tree}').decode().strip()
    objects = {commit: 'commit', tree: 'tree'}
    files = {}
    listing = git(ROOT, 'ls-tree', '-r', '-t', '-z', '--full-tree', commit, '--', *selection)
    for record in listing.decode().split('\0')[:-1]:
        meta, name = record.split('\t', 1)
        mode, kind, oid = meta.split()
        path = Path(name)
        require(not path.is_absolute() and not {'.git', '..'}.intersection(path.parts), 'unsafe path')
        if kind == 'tree':
            objects[oid] = kind
            continue
        if '__pycache__' in path.parts:
            continue
        require(kind == 'blob' and mode in ('100644', '100755'), 'nonregular source')
        require(any(name == s or name.startswith(s + '/') for s in selection), 'unexpected path')
        objects[oid] = kind
        files[path] = (oid, int(mode[-3:], 8))

    batch = io.BytesIO(git(ROOT, 'cat-file', '--batch', data=''.join(o + '\n' for o in objects).encode()))
    blobs = {}
    for oid, kind in objects.items():
        seen, typ, size = batch.readline().decode().split()
        content = batch.read(int(size))
        require((seen, typ, batch.read(1)) == (oid, kind, b'\n'), 'wrong batch object')
        actual = git(repo, 'hash-object', '-t', kind, '-w', '--stdin', data=content)
        require(actual.decode().strip() == oid, 'object changed in transit')
        if kind == 'blob':
            blobs[oid] = content
    git(repo, 'update-ref', 'HEAD', commit)
    for name, (oid, mode) in files.items():
        dest = repo / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as f:
            f.write(blobs[oid])
        dest.chmod(mode)
    require(git(repo, 'rev-parse', 'HEAD').decode().strip() == commit, 'wrong engine revision')
    require(not (repo / '.git/objects/info/alternates').exists(), 'shared object store')
    require(all((repo / name).is_file() for name in ('src/github-attestation.mjs',
            'src/ci-verification-gate.mjs', 'src/bundle-envelope.mjs', 'implementation/schemas/cyclonedx-1.7/LICENSE')),
            'missing engine input')
    require(not (repo / 'implementation/tests').exists() and not (repo / 'implementation/Makefile').exists(),
            'maintainer inputs in product')
    return set(files)


def inventory(root):
    return {p.relative_to(root): (s.st_mode, s.st_size, s.st_mtime_ns)
            for p in root.rglob('*') if '.git' not in p.relative_to(root).parts
            and not stat.S_ISDIR((s := p.lstat()).st_mode)}


def invoke(command, cwd, env, timeout):
    """Run one isolated CLI. Own the session even when only the harness is interrupted."""
    # The standalone Linux test adopts orphans so a minimal container init
    # does not have to reap grandchildren. Wait only for this owned group.
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), 'Cannot supervise preflight descendants')
    interrupted = []

    def interrupt(signum, _frame):
        interrupted.append(signum)

    handlers = {sig: signal.signal(sig, interrupt) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        with subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, start_new_session=True) as child:
            deadline = time.monotonic() + timeout
            try:
                while not interrupted:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    try:
                        stdout, stderr = child.communicate(timeout=min(remaining, 0.25))
                    except subprocess.TimeoutExpired:
                        continue
                    if not interrupted:
                        return subprocess.CompletedProcess(command, child.returncode, stdout, stderr)
                raise InterruptedError('Preflight interrupted by signal ' + str(interrupted[0]))
            except BaseException:
                # Do not release the session leader's PID between signals. Its
                # exit alone cannot rule out an installer still using the tree.
                if child.returncode is None:
                    for sig in (signal.SIGTERM, signal.SIGKILL):
                        try:
                            os.killpg(child.pid, sig)
                        except ProcessLookupError:
                            break
                        if sig == signal.SIGTERM:
                            time.sleep(1)
                    child.wait()
                while True:
                    try:
                        os.waitpid(-child.pid, 0)
                    except ChildProcessError:
                        break
                raise
    finally:
        for sig, previous in handlers.items():
            signal.signal(sig, previous)


def deliver(repo, *args, failure=None, timeout=180, **env):
    result = invoke(['bash', repo / 'bin/deliver', *args], repo.parent / 'caller', {**os.environ, **env}, timeout)
    label = f'{repo.name} {args[0]}'
    if '--tools-only' in args:
        label += ' --tools-only'
    require('OUTSIDE_CONTEXT_SENTINEL' not in result.stdout + result.stderr, 'decoy disclosed')
    if failure:
        require(result.returncode == 1 and failure in result.stderr and
                'PASS product preflight' not in result.stdout, f'{label} did not reject {failure}')
    else:
        if result.returncode:
            # Identify the stage without echoing paths, npm output or credentials.
            causes = ('Missing helm', 'Missing tar', 'Buildx:', 'Missing or linked local schema dependency',
                      'Docker engine is not responding', 'Docker-server:', 'Docker-platform:',
                      'npm ci stopped', 'Invalid or ambiguous versions.env', 'Engine checkout repository',
                      'Expected a canonical Git repository', 'Selected input differs', 'Symlink in selected input')
            cause = next((name for name in causes if name in result.stderr), 'check isolated prerequisites')
            raise RuntimeError(f'{label} exited {result.returncode} ({cause})')
    return result.stdout


def prepare(repo, selection, commit, origin):
    files = project(repo, selection, commit, origin)
    require(files == inventory(repo).keys(), 'inexact extraction')
    print(f'{repo.name} projection at {commit}: {len(files)} regular inputs', flush=True)
    decoys = [repo / 'package.json', repo / 'implementation/tooling/.npmrc']
    for path in decoys:
        with path.open('x') as out:
            out.write('{"name":"OUTSIDE_CONTEXT_SENTINEL"}')
        os.utime(path, ns=(0, 0))
    deliver(repo, 'setup')
    for path in decoys:
        require(path.stat().st_atime_ns == 0, 'ancestor npm input read')
        path.unlink()
    modules = repo / 'implementation/tooling/node_modules'
    require((modules / 'ajv/package.json').is_file() and not (modules / '@devcontainers/cli').exists(),
            'unexpected validator installation')
    require({p for p in inventory(repo) if modules not in (repo / p).parents} == files, 'setup residue')
    return modules


def verify(repo, commit, profile, consumer=None):
    before = inventory(repo)
    options = ['--consumer', consumer] if consumer else []
    if consumer:
        clean = inventory(consumer)
        head = git(consumer, 'rev-parse', 'HEAD').decode().strip()
    for flags in (['--tools-only'], []):
        output = deliver(repo, 'preflight', *flags, *options)
        require(f'PASS committed inputs for {profile} at engine {commit}' in output, 'wrong engine')
        if consumer:
            require(f'Consumer commit {head}.' in output, 'wrong consumer')
        if flags:
            require('Docker daemon NOT_CHECKED' in output and 'PASS product preflight' not in output,
                    'tools-only misreported')
        else:
            require('PASS product tools and Docker server' in output and 'PASS local Ajv ' in output
                    and f'PASS product preflight for {profile}.' in output, 'missing full checks')
    if consumer:
        output = deliver(repo, 'check', *options)
        capture, _ = json.JSONDecoder().raw_decode(output)
        require('PASS diagnostics.' in output and capture['binding']['engineCommit'] == commit and
                capture['schema'] == profile and capture['commit'] == head, 'legacy check failed')
        require(clean == inventory(consumer), 'consumer changed')
    require(before == inventory(repo), 'product changed')
    print(f'PASS {profile} at {commit}: tool probes, daemon and validators' +
          (f', legacy check at {head}' if consumer else ''))


def exercise(work):
    caller = work / 'caller'
    caller.mkdir()
    decoy = caller / 'decoy'
    decoy.write_text('OUTSIDE_CONTEXT_SENTINEL')
    os.utime(decoy, ns=(0, 0))
    commit = git(ROOT, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
    paths = json.loads(subprocess.check_output(['node', '--input-type=module', '-e', SELECTIONS], cwd=ROOT))
    require(set(paths['engine']) == {
        'bin', 'src', 'templates/node-http', 'templates/java-http', 'implementation/policies',
        'implementation/schemas', 'implementation/tools.lock.json', 'implementation/versions.env',
        'implementation/tooling/package.json', 'implementation/tooling/package-lock.json'
    }, 'unexpected engine boundary')
    require(set(paths['fixed']) - set(paths['engine']) == {
        '.github/workflows', 'implementation/services/quotes-node', 'implementation/scripts/deliver.sh'
    } and set(paths['engine']) < set(paths['fixed']), 'unexpected product boundary')
    fixed, engine = work / 'fixed', work / 'engine'
    modules = prepare(fixed, paths['fixed'], commit, paths['origin'])
    require(len(list((fixed / '.github/workflows').glob('*.yml'))) == 7, 'review changed policy inputs')
    generated = fixed / 'implementation/services/quotes-node/node_modules'
    generated.mkdir()
    (generated / '.package-lock.json').write_text('{}')
    verify(fixed, commit, 'quotes-node')
    clean = inventory(fixed)
    deliver(fixed, 'preflight', DOCKER_HOST='unix://' + str(work / 'absent.sock'),
            failure='Docker engine is not responding')
    require(clean == inventory(fixed), 'failed probe changed product')
    # A perfectly good Ajv in a Node ancestor must not rescue a missing local install.
    (fixed / 'node_modules').mkdir()
    (modules / 'ajv').rename(fixed / 'node_modules/ajv')
    deliver(fixed, 'preflight', failure='Missing or linked local schema dependency: ajv')
    service = fixed / 'implementation/services/quotes-node'
    package = service / 'package.json'
    data = package.read_bytes()
    package.write_bytes(data + b'\n')
    deliver(fixed, 'preflight', '--tools-only', failure='Selected input differs')
    package.write_bytes(data)
    package.chmod(0o755)
    deliver(fixed, 'preflight', '--tools-only', failure='Selected input differs')
    package.unlink()
    package.symlink_to(decoy)
    deliver(fixed, 'preflight', '--tools-only', failure='Symlink in selected input')
    package.unlink()
    package.write_bytes(data)
    (fixed / '.github/workflows/ci.yml').unlink()
    deliver(fixed, 'preflight', '--tools-only', failure='Selected committed input is missing')

    prepare(engine, paths['engine'], commit, paths['origin'])
    require(not (engine / '.github').exists() and not (engine / 'implementation/services').exists(),
            'consumer engine depends on fixed files')
    for language in ('node', 'java'):
        profile = language + '-http-consumer/v1'
        origin = 'https://example.invalid/' + language
        consumer = work / language
        deliver(engine, 'init', consumer, '--profile', profile, '--repository', origin, '--engine-commit', commit)
        template = engine / 'templates' / (language + '-http')
        require(len(inventory(template)) == (10 if language == 'node' else 9), 'review changed template')
        require(inventory(consumer).keys() == inventory(template).keys() | {Path('golden-path.json')},
                'incomplete initialized template')
        init(consumer, origin)
        git(consumer, 'add', '-f', '--', '.')
        git(consumer, '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
            'commit', '-qm', 'Isolated consumer')
        verify(engine, commit, profile, consumer)
        config = consumer / 'golden-path.json'
        config.write_text(config.read_text().replace(commit, '0' * 40))
        git(consumer, '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
            'commit', '-qam', 'Wrong engine pin')
        deliver(engine, 'preflight', '--consumer', consumer, failure='Engine checkout repository or commit mismatch')
    (engine / 'templates/node-http/service/.dockerignore').unlink()
    deliver(engine, 'init', work / 'rejected', '--repository', origin, '--engine-commit', commit,
            failure='Selected committed input is missing')
    require(not (work / 'rejected').exists() and list(caller.iterdir()) == [decoy], 'unexpected output')
    require(decoy.stat().st_atime_ns == 0, 'caller decoy read')


def main():
    scratch = tempfile.TemporaryDirectory(prefix='product-preflight-', dir='/tmp')
    try:
        with scratch as name:
            work = Path(name)
            # Do not inherit checkout, credential, Git, npm or Node overrides.
            path = os.pathsep.join(p for p in os.get_exec_path()
                                   if Path(p).is_absolute() and not Path(p).resolve().is_relative_to(ROOT))
            network = {k: os.environ[k] for k in ('http_proxy', 'https_proxy', 'no_proxy', 'HTTP_PROXY',
                       'HTTPS_PROXY', 'NO_PROXY', 'NODE_EXTRA_CA_CERTS', 'SSL_CERT_FILE') if k in os.environ}
            os.environ.clear()
            os.environ.update(network)
            os.environ.update(PATH=path, HOME=name, TMPDIR=name, LANG='C.UTF-8', GIT_ALLOW_PROTOCOL='',
                              GIT_NO_LAZY_FETCH='1', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
                              npm_config_update_notifier='false', npm_config_logs_max='0')
            exercise(work)
            require(not (work / 'implementation').exists(), 'unexpected caller state')
    finally:
        require(not os.path.lexists(scratch.name), 'scratch cleanup failed')
    print('PASS isolated product projections, adverse cases and cleanup')


if __name__ == '__main__':
    main()
