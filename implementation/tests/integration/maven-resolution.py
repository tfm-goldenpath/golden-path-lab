"""Loopback-only Maven transport probes. No build or code from a consumer."""
import collections
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import runpy
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from email.utils import formatdate

RUNNER = runpy.run_path(str(Path(__file__).resolve().parents[3] / 'src/java-tests.py'))
CAPS = {'-Daether.connector.basic.downstreamThreads=2', '-Daether.dependencyCollector.bf.threads=2'}
PARENT = '/lab/parent/1/parent-1.pom'
MODEL = '<project><modelVersion>4.0.0</modelVersion>'
COORDINATES = '<groupId>lab</groupId><artifactId>{}</artifactId><version>{}</version>'
CHILD = (MODEL + '<parent>' + COORDINATES.format('parent', '1') +
         '<relativePath/></parent><artifactId>child</artifactId><packaging>pom</packaging></project>')
FILES = {PARENT: (MODEL + COORDINATES.format('parent', '1') + '<packaging>pom</packaging></project>').encode()}


def require(condition, reason):
    if not condition:
        raise SystemExit('Maven loopback probe failed: ' + reason)


def graph():
    """An empty extension and eight version ranges exercise metadata, POM and JAR dispatch."""
    project = (MODEL + COORDINATES.format('child', '1') + '<packaging>pom</packaging>'
               '<build><extensions><extension>' + COORDINATES.format('probe', '1') +
               '</extension></extensions></build></project>')
    files, dependencies = {}, ''
    for name in [f'item{i}' for i in range(8)] + ['probe']:
        prefix = f'/lab/{name}/1/{name}-1'
        files[prefix + '.jar'] = b'PK\x05\x06' + bytes(18)  # Empty JAR, no executable entries.
        pom = MODEL + COORDINATES.format(name, '1')
        if name == 'probe':
            pom += f'<dependencies>{dependencies}</dependencies>'
        else:
            dependencies += '<dependency>' + COORDINATES.format(name, '[1,2)') + '</dependency>'
            files[f'/lab/{name}/maven-metadata.xml'] = (
                f'<metadata><groupId>lab</groupId><artifactId>{name}</artifactId>'
                '<versioning><versions><version>1</version></versions></versioning></metadata>').encode()
        files[prefix + '.pom'] = (pom + '</project>').encode()
    return project, files


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *_):
        pass

    def parse_request(self):
        parsed = super().parse_request()
        if parsed and self.command != 'GET':
            self.server.other_method = True
        return parsed

    def do_GET(self):
        site = self.server
        kind = self.path.rsplit('.', 1)[-1]
        with site.lock:
            site.requests.append((self.path, time.monotonic()))
            site.active += 1
            site.peak = max(site.peak, site.active)
            site.current[kind] += 1
            site.peaks[kind] = max(site.peaks[kind], site.current[kind])
            request = len(site.requests)
            gate = site.gates.get(kind) if self.path.startswith('/lab/item') else None
            if gate and site.current[kind] >= site.batch:
                gate.set()
        try:
            if site.name == 'timeout':
                time.sleep(1)  # Socket inactivity, not a slow external server.
                return
            if site.name.startswith('graph-'):
                # The extension descriptor itself is serial. Hold only the first
                # independent batch of each kind, then simulate identical latency.
                if gate and not gate.wait(timeout=2):
                    site.inconclusive = True
                    gate.set()
                time.sleep(.06)
            data = site.files.get(self.path)
            if self.path.endswith('.sha1') and self.path[:-5] in site.files:
                data = hashlib.sha1(site.files[self.path[:-5]]).hexdigest().encode()
                if site.name == 'mismatch':
                    data = b'0' * 40
                if site.name == 'missing':
                    data = None
            status = 200 if data is not None else 404
            if self.path == PARENT and request <= len(site.errors):
                status, data = site.errors[request - 1], None
        finally:
            # Stop counting before the response can trigger the next request.
            with site.lock:
                site.active -= 1
                site.current[kind] -= 1
        self.send_response(status)
        if status >= 400 and site.after:
            header = formatdate(time.time() + 6, usegmt=True) if site.after == 'date' else site.after
            self.send_header('Retry-After', header)
        self.send_header('Content-Length', str(len(data or b'')))
        self.end_headers()
        if data:
            self.wfile.write(data)


class Site(http.server.ThreadingHTTPServer):
    daemon_threads = False  # server_close waits for handlers, including the deliberate timeout.

    def __init__(self, name, files, errors, after):
        super().__init__(('127.0.0.1', 0), Handler, bind_and_activate=False)
        self.name, self.files, self.errors, self.after = name, files, errors, after
        self.requests, self.lock = [], threading.Lock()
        self.active = self.peak = 0
        self.current, self.peaks = collections.Counter(), collections.Counter()
        self.other_method = False
        self.gates = {kind: threading.Event() for kind in ('pom', 'xml', 'jar')} if name.startswith('graph-') else {}
        self.batch = 3 if name == 'graph-original' else 2
        self.inconclusive = False
        self.sleeps = []

    def get_request(self):
        connection, address = super().get_request()
        if self.name == 'tls':
            connection.settimeout(5)
            connection = self.context.wrap_socket(connection, server_side=True)
        return connection, address

    def start(self, root):
        self.server_bind()
        if self.name == 'refused':
            return None  # Hold the port without listening, so it cannot be reused.
        if self.name == 'tls':
            subprocess.run(['openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-x509', '-days', '1',
                            '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1',
                            '-keyout', 'key.pem', '-out', 'cert.pem'], cwd=root, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(root / 'cert.pem', root / 'key.pem')
        self.server_activate()
        thread = threading.Thread(target=self.serve_forever, args=(.02,))
        thread.start()
        return thread


def validate(root, site, deadline):
    scheme = 'https' if site.name == 'tls' else 'http'
    (root / 'empty.xml').write_text('<settings/>')
    (root / 'settings.xml').write_text(
        '<settings><mirrors><mirror><id>fixture</id><mirrorOf>*</mirrorOf>'
        f'<url>{scheme}://127.0.0.1:{site.server_port}</url></mirror></mirrors></settings>')
    env = {'PATH': os.environ['PATH'], 'HOME': str(root), 'MAVEN_SKIP_RC': 'true', 'MAVEN_BASEDIR': str(root),
           'TMPDIR': str(root),
           'MAVEN_OPTS': '-Xmx256m -XX:ActiveProcessorCount=2 -XX:TieredStopAtLevel=1 -Duser.home=. -Djava.io.tmpdir=.'}
    if 'JAVA_HOME' in os.environ:
        env['JAVA_HOME'] = os.environ['JAVA_HOME']
    if site.errors:
        # HttpClient 4.5.14 logs only positive delays immediately before sleeping.
        env['MAVEN_OPTS'] += ' -Dorg.slf4j.simpleLogger.log.org.apache.http.impl.execchain.ServiceUnavailableRetryExec=trace'
    args = ['mvn', '-gs', 'empty.xml', '-s', 'settings.xml']
    for arg in RUNNER['MAVEN_ARGS']:
        if site.name == 'graph-original' and arg in CAPS:
            continue
        if site.name == 'timeout' and arg == '-Daether.transport.http.requestTimeout=60000':
            arg = '-Daether.transport.http.requestTimeout=300'  # Test-only shortened inactivity window.
        args.append(arg.replace('/work/repository', str(root / 'repository')))
    if site.name == 'immediate':
        args.append('-X')
    with (root / 'probe.log').open('w+b') as log:
        start = time.monotonic()
        result = subprocess.run([*args, 'validate'], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT,
                                timeout=min(35, deadline - start))
        elapsed = round(1000 * (time.monotonic() - start))
        if site.errors:
            log.seek(0)
            site.sleeps = [int(n) for n in re.findall(rb'(?m)^\[TRACE\] Wait for ([0-9]{1,6})$', log.read(262144))]
        if site.name == 'immediate':
            log.seek(0)
            output = log.read(262144).decode(errors='replace')
            require('Apache Maven ' + RUNNER['PIN']['maven'] + ' ' in output, 'Maven version')
            require('Using transporter ApacheTransporter ' in output, 'transport')
            home = next(line[12:] for line in output.splitlines() if line.startswith('Maven home: '))
            require((Path(home) / 'lib/maven-resolver-transport-apache-2.0.24.jar').is_file(), 'Resolver version')
        if result.returncode:
            diagnosis = RUNNER['reports'].process_diagnostic([], 0, log.fileno())
            require(result.returncode == 1 and diagnosis['phase'] == 'download' and
                    diagnosis['category'] == 'dependency-resolution', site.name + ' classification')
            return diagnosis['diagnostic'], elapsed
    return {}, elapsed


def check_waits(name, delays, waits, sleeps):
    require(len(delays) == len(waits), name + ' retry count')
    if name == 'date':
        # HTTP dates truncate fractional seconds. Keep this range separate
        # from both default backoffs and the explicit three-second case.
        require(len(sleeps) == 1 and waits[0] - 1100 <= sleeps[0] <= waits[0], 'HTTP date schedule')
        waits = sleeps
    require(sleeps == [ms for ms in waits if ms], name + ' programmed waits')
    for actual, expected in zip(delays, waits):
        require(actual >= expected - 100, name + ' early retry')
        if not expected and actual >= 1900:
            raise SystemExit('Maven loopback INCONCLUSIVE: ' + name + ' zero delay indistinguishable from backoff')


def probe(deadline, name, errors=(), *, after=None, waits=(), expected=None):
    project, files = graph() if name.startswith('graph-') else (CHILD, FILES)
    with tempfile.TemporaryDirectory(prefix='maven-probe-') as folder:
        root = Path(folder)
        (root / 'pom.xml').write_text(project)
        with Site(name, files, errors, after) as site:
            thread = site.start(root)
            try:
                diagnostic, elapsed = validate(root, site, deadline)
            finally:
                if thread:
                    site.shutdown()
                    thread.join()
    require(not root.exists() and not site.active, name + ' cleanup')
    if site.inconclusive:
        raise SystemExit('Maven loopback INCONCLUSIVE: ' + name + ' first batch timed out')
    require(not site.other_method, name + ' unexpected method')
    require(bool(diagnostic) == bool(expected) and diagnostic.get('failureKind') == expected,
            name + ' failure kind')
    if expected:
        require(diagnostic.get('resolutionScope') == 'parent-pom', name + ' scope')
        if expected.startswith('http-'):
            require(diagnostic.get('httpStatus') == errors[-1], name + ' status')
    paths = collections.Counter(path for path, _ in site.requests)
    times = [stamp for path, stamp in site.requests if path == PARENT]
    delays = [round((b - a) * 1000) for a, b in zip(times, times[1:])]
    if not expected:
        require(set(paths) == files.keys() | {path + '.sha1' for path in files}, name + ' transfer set')
        require(len(site.requests) == 2 * len(files) + len(errors), name + ' request count')
    elif name == 'missing':
        require(set(paths) == {PARENT, PARENT + '.sha1', PARENT + '.md5'} and len(site.requests) == 3, name)
    elif name == 'mismatch':
        require(paths == {PARENT: 2, PARENT + '.sha1': 2}, name + ' checksum re-read')
    elif name in ('refused', 'tls'):
        require(not paths, name + ' unexpected HTTP')
    else:
        require(paths == {PARENT: len(errors) or 1}, name + ' failure request count')
    if errors:
        check_waits(name, delays, waits, site.sleeps)
    counts = collections.Counter(path.rsplit('.', 1)[-1] for path, _ in site.requests)
    return dict(case=name, result=expected or 'success', requests=len(site.requests), peak=site.peak,
                repeated=len(site.requests)-len(paths), statusRetries=len(delays) if errors else 0,
                waitsMs=delays if errors else [], durationMs=elapsed, types=counts, peakByType=site.peaks)


def main():
    require(CAPS.issubset(RUNNER['MAVEN_ARGS']), 'concurrency configuration')
    require('-Dmaven.repo.local=/work/repository' in RUNNER['MAVEN_ARGS'], 'private repository')
    deadline = time.monotonic() + 210
    cases = [
        probe(deadline, 'immediate'),
        probe(deadline, 'recover', (429,), waits=(2000,)),
        probe(deadline, 'persistent', (429, 429, 429), waits=(2000, 4000), expected='http-rate-limit'),
        probe(deadline, 'seconds', (429,), after='3', waits=(3000,)),
        probe(deadline, 'date', (429,), after='date', waits=(6000,)),
        probe(deadline, 'excessive', (429,), after='11', expected='http-rate-limit'),
        probe(deadline, 'invalid', (429,), after='invalid', waits=(2000,)),
        *(probe(deadline, str(code), (code,), after='0', waits=(0,)) for code in (502, 503, 504)),
        *(probe(deadline, str(code), (code,), expected='http-access-denied') for code in (401, 403)),
        probe(deadline, '404', (404,), expected='unresolved-artifact'),
        probe(deadline, 'missing', expected='missing-checksum'),
        probe(deadline, 'mismatch', expected='checksum-mismatch'),
        probe(deadline, 'timeout', expected='read-timeout'),
        probe(deadline, 'refused', expected='connection-refused'),
        probe(deadline, 'tls', expected='tls-validation'),
    ]
    baseline = probe(deadline, 'graph-original')
    final = probe(deadline, 'graph-final')
    require(final['peak'] == 2, 'effective parallelism')
    for kind in ('pom', 'xml', 'jar'):
        require(baseline['peakByType'][kind] > 2 and final['peakByType'][kind] == 2, kind + ' parallelism')
    summary = dict(passed=len(cases), transport='ApacheTransporter', resolver='2.0.24',
                   waitsMs={case['case']: case['waitsMs'] for case in cases if case['waitsMs']},
                   original=baseline, final=final)
    for case in cases:
        print(json.dumps(case, separators=(',', ':')))
    return summary


def copy_tools(tools):
    """Only the Docker client writes host files. The pinned container never starts."""
    docker, image = RUNNER['docker'], RUNNER['PIN']['builderImage']
    require(not json.loads(docker('image', 'inspect', image))[0]['Config'].get('Volumes'),
            'unexpected builder volumes')
    owner = Path(tempfile.mkdtemp(prefix='maven-owner-')).resolve()
    receipt = owner / 'java-test-container.id'
    cid = None
    try:
        cid = docker('create', '--pull=never', '--network=none', '--platform=linux/amd64',
                     '--cidfile', str(receipt), '--label', 'goldenpath.java-test=' + str(owner),
                     '--entrypoint', '/bin/false', image)
        require(re.fullmatch('[a-f0-9]{64}', cid) and not receipt.is_symlink()
                and receipt.read_text().strip() == cid, 'builder receipt')
        info, = json.loads(docker('inspect', cid))
        require(info['Id'] == cid and info['Config']['Image'] == image
                and info['Config']['Labels'].get('goldenpath.java-test') == str(owner), 'builder identity')
        docker('cp', cid + ':/opt/java/openjdk', str(tools / 'jdk'))
        docker('cp', cid + ':/usr/share/maven', str(tools / 'maven'))
    finally:
        try:
            RUNNER['cleanup'](owner, cid)
            # An interrupted create can finish after a label lookup returned empty.
            if (cid is None and not receipt.exists()
                    and isinstance(sys.exception(), (subprocess.TimeoutExpired, InterruptedError))):
                raise ValueError('Unconfirmed builder creation')
            receipt.unlink(missing_ok=True)
            owner.rmdir()
        except Exception:
            print('Builder recovery required in temporary directory ' + owner.name, file=sys.stderr)
            raise


def from_builder():
    """Reuse the pinned image already pulled for the real service, without another download."""
    with tempfile.TemporaryDirectory(prefix='maven-tools-') as tools:
        RUNNER['capacity'](Path(tools))
        copy_tools(Path(tools))
        require(os.access(tools + '/jdk/bin/java', os.X_OK)
                and os.access(tools + '/maven/bin/mvn', os.X_OK), 'missing builder tools')
        os.environ['JAVA_HOME'] = tools + '/jdk'
        os.environ['PATH'] = tools + '/maven/bin:' + tools + '/jdk/bin:' + os.environ['PATH']
        return main()


def cli():
    try:
        require(sys.argv[1:] in ([], ['--from-builder']), 'unexpected arguments')
        summary = from_builder() if sys.argv[1:] else main()
    except Exception as error:
        # Preserve both failure classes without exposing Docker output or private paths.
        failures = []
        while error is not None:
            failures.append(type(error).__name__)
            error = error.__context__
        raise SystemExit('Maven loopback environment failure: ' + ' then '.join(reversed(failures))) from None
    prefix = '::notice title=Maven loopback::' if os.getenv('GITHUB_ACTIONS') == 'true' else ''
    print(prefix + json.dumps(dict(summary, cleanup='complete'), separators=(',', ':')))


if __name__ == '__main__':
    def interrupted(signum, frame):
        raise InterruptedError()

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    cli()
