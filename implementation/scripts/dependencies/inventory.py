"""Read the supported container declarations as data, without sourcing or building them."""
import ast
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess

ENV = 'implementation/versions.env'
FIXED = 'implementation/services/quotes-node/Dockerfile'
NODE = 'templates/node-http/service/Dockerfile'
JAVA = 'templates/java-http/service/Dockerfile'
TOOLCHAIN = 'src/java-toolchain.json'
OBS = 'implementation/tests/integration/experimental-envelope-observations.py'
SOURCES = (ENV, FIXED, NODE, JAVA, TOOLCHAIN, OBS)
APK = {'busybox': ['busybox', 'busybox-binsh', 'ssl_client'], 'openssl': ['libcrypto3', 'libssl3']}
DEB = {'apt': ['apt', 'libapt-pkg6.0t64'], 'glibc': ['libc-bin', 'libc6', 'locales'],
       'shadow': ['login', 'passwd']}


def _require(ok, label):
    if not ok:
        raise ValueError(f'Invalid or conflicting dependency declaration in {label}')


def read_source(root: Path, name: str) -> bytes:
    """Read one bounded, repo-relative regular file without following links."""
    _require(not Path(name).is_absolute() and '..' not in Path(name).parts, 'source path')
    path = root.absolute() / name
    try:
        _require(path.resolve() == path and path.is_file() and path.stat().st_size <= 1024 * 1024, name)
        return path.read_bytes()
    except (OSError, RuntimeError):
        raise ValueError(f'Cannot read {name}') from None


def _unique(items, label):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'Duplicate dependency declaration in {label}')
        result[key] = value
    return result


def _json(root, name):
    try:
        result = json.loads(read_source(root, name), object_pairs_hook=lambda pairs: _unique(pairs, name))
    except ValueError:
        raise ValueError(f'Invalid or duplicate JSON declaration in {name}') from None
    _require(isinstance(result, dict), name)
    return result


def _pins(words, label):
    _require(all(word.count('=') == 1 for word in words), label)
    return _unique((word.split('=') for word in words), label)


def _contract(text):
    """Parse literal entries separately so a repeated dict key cannot silently win."""
    try:
        module = ast.parse(text)
    except SyntaxError:
        raise ValueError(f'Cannot parse {OBS}') from None
    result = {}
    for field, argument in [('NODE_APK', 'installedApk'), ('JAVA_DEB', 'installedDeb')]:
        assignments = [stmt for stmt in module.body if isinstance(stmt, ast.Assign)
                       and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                       and stmt.targets[0].id == field]
        _require(len(assignments) == 1 and isinstance(assignments[0].value, ast.Dict), OBS)
        # The checked contracts are passed directly as keyword arguments,
        # never re-bound, unpacked or edited after their declaration.
        uses = {node for node in ast.walk(module) if isinstance(node, ast.Name) and node.id == field}
        passed = {node.value for node in ast.walk(module)
                  if isinstance(node, ast.keyword) and node.arg == argument and node.value in uses}
        _require(passed and uses == passed | {assignments[0].targets[0]}, OBS)
        literal = assignments[0].value
        _require(all(isinstance(x, ast.Constant) and isinstance(x.value, str)
                     for x in literal.keys + literal.values), OBS)
        result[field] = _unique(((k.value, v.value) for k, v in zip(literal.keys, literal.values)), OBS)
    return result


def image_contract(node, java, maven):
    """Canonical service tags and archive URLs for both inventory and static review."""
    major = java.split('.')[0]
    build = java.replace('+', '_')
    tags = {'node': f'node:{node}-alpine3.23', 'builder': f'maven:{maven}-eclipse-temurin-{major}-noble',
            'runtime': f'eclipse-temurin:{build}-jre-noble'}
    jdk_url = (f'https://github.com/adoptium/temurin{major}-binaries/releases/'
               f'download/jdk-{java.replace("+", "%2B")}/OpenJDK{major}U-jdk_x64_linux_hotspot_{build}.tar.gz')
    maven_url = (f'https://dlcdn.apache.org/maven/maven-{maven.split(".")[0]}/'
                 f'{maven}/binaries/apache-maven-{maven}-bin.tar.gz')
    return tags, {'jdk': jdk_url, 'maven': maven_url}


def _images(root):
    env_lines = [line for line in read_source(root, ENV).decode().splitlines() if line and not line.startswith('#')]
    _require(all(re.fullmatch(r'[A-Z][A-Z0-9_]*=[a-zA-Z0-9./+@:_=-]+', line) for line in env_lines), ENV)
    env = _unique((line.split('=', 1) for line in env_lines), ENV)
    tool = _json(root, TOOLCHAIN)
    node, java, maven = env.get('NODE_VERSION', ''), tool.get('java'), tool.get('maven')
    _require(tool.get('schema') == 'java-consumer-toolchain/v1' and
             all(isinstance(v, str) for v in tool.values()), TOOLCHAIN)
    _require(re.fullmatch(r'\d+\.\d+\.\d+', node), ENV)
    _require(re.fullmatch(r'\d+\.\d+\.\d+\+\d+', java or '') and
             re.fullmatch(r'\d+\.\d+\.\d+', maven or '') and
             re.fullmatch('[a-f0-9]{64}', tool.get('jdkSha256', '')) and
             re.fullmatch('[a-f0-9]{128}', tool.get('mavenSha512', '')), TOOLCHAIN)
    tags, urls = image_contract(node, java, maven)
    _require(tool.get('jdkUrl') == urls['jdk'] and tool.get('mavenUrl') == urls['maven'], TOOLCHAIN)
    images = {'node': env.get('SERVICE_NODE_IMAGE', ''), 'builder': tool.get('builderImage', ''),
              'runtime': tool.get('runtimeImage', '')}
    for key, tag in tags.items():
        _require(re.fullmatch(re.escape(tag) + '@sha256:[a-f0-9]{64}', images[key]), key)
    return images, {'node': node, 'java': java, 'maven': maven}


def _recipe(root, name, args, stages):
    # Support the project's fixed build contexts only.
    text = read_source(root, name).decode().replace('\\\n', ' ')
    _require(re.findall(r'(?im)^\s*FROM[ \t]+(.+)$', text) == stages, name)
    declarations = re.findall(r'(?im)^\s*ARG[ \t]+(.+)$', text)
    _require(_pins(declarations, name) == dict(args, BUILD_COMMIT='unknown'), name)
    return text


def _family(pins, packages, ecosystem, name):
    versions = {pins.get(package) for package in packages}
    _require(len(versions) == 1, name)
    version = versions.pop()
    pattern = r'\d[.\da-z_]*-r\d+' if ecosystem == 'apk' else r'(?:\d+:)?\d[.\da-z+~-]*'
    _require(version and re.fullmatch(pattern, version), name)
    return {'version': version, 'ecosystem': ecosystem, 'packages': list(packages)}


def _alpine(root, image, contract):
    for name in (FIXED, NODE):
        recipe = _recipe(root, name, {'NODE_IMAGE': image}, ['${NODE_IMAGE}'])
        installs = re.findall(r'(?im)^\s*RUN[ \t]+(.*\bapk\b.*)$', recipe)
        prefix = 'apk add --no-cache --upgrade '
        _require(len(installs) == 1 and installs[0].startswith(prefix), name)
        pins = _pins(installs[0][len(prefix):].split(), name)
        _require(pins == contract and set(pins) == set().union(*APK.values()), f'{name} / {OBS}')
    return {name: _family(pins, packages, 'apk', name) for name, packages in APK.items()}


def _ubuntu(root, images, contract):
    recipe = _recipe(root, JAVA, {'JAVA_BUILDER_IMAGE': images['builder'], 'JAVA_RUNTIME_IMAGE': images['runtime']},
                     ['${JAVA_BUILDER_IMAGE} AS build', '${JAVA_RUNTIME_IMAGE}'])
    _require(re.findall(r'(?im)^\s*RUN[ \t]+(\S+)', recipe) == ['mvn', "<<'UBUNTU_SNAPSHOT'"], JAVA)
    _require(recipe.count('"https://snapshot.ubuntu.com/ubuntu/$snapshot/"') == 1
             and recipe.count("'https://archive.ubuntu.com/ubuntu/'") == 1
             and recipe.count('deb [arch=amd64 target=Packages signed-by=/usr/share/keyrings/'
                              'ubuntu-archive-keyring.gpg] mirror+file:%s noble-security main') == 1, JAVA)
    snapshots = _unique(re.findall(r'(?m)^\s*([a-z]+)_snapshot=(.*)$', recipe), JAVA)
    _require(set(snapshots) == set(DEB) and set(contract) == set().union(*DEB.values()), JAVA)
    _require(re.findall(r'(?m)^\s*update_pinned_packages[ \t]+(\S+)', recipe) == list(DEB), JAVA)
    families = {}
    for name, packages in DEB.items():
        snapshot = snapshots[name]
        _require(re.fullmatch(r'\d{8}T\d{6}Z', snapshot), name)
        datetime.strptime(snapshot, '%Y%m%dT%H%M%SZ')
        marker = name.upper() + '_HASHES'
        command = rf'^update_pinned_packages {name} "\${name}_snapshot" ([^\n]+) '
        match = re.search(command + rf"<<'{marker}'\n(.*?)\n^{marker}$", recipe, re.M | re.S)
        _require(match, name)
        pins = _pins(match[1].split(), JAVA)
        _require(set(pins) == set(packages) and all(contract[k] == pins[k] for k in packages), f'{JAVA} / {OBS}')
        family = _family(pins, packages, 'deb', name)
        # Match the exact cache filenames, including the escaped epoch and architecture.
        payloads = [line.split() for line in match[2].splitlines()]
        _require(all(len(pair) == 2 and re.fullmatch('[a-f0-9]{64}', pair[0]) for pair in payloads), name)
        hashes = _unique(((filename, digest) for digest, filename in payloads), name)
        version = family['version'].replace(':', '%3a')
        files = {p: f'{p}_{version}_{"all" if p == "locales" else "amd64"}.deb' for p in packages}
        _require(set(hashes) == set(files.values()) and len(set(hashes.values())) == len(packages), name)
        families[name] = dict(family, snapshot=snapshot, hashes={p: hashes[f] for p, f in files.items()})
    return families


def inventory(root: Path) -> dict:
    images, versions = _images(root)
    contract = _contract(read_source(root, OBS))
    families = _alpine(root, images['node'], contract['NODE_APK']) | _ubuntu(root, images, contract['JAVA_DEB'])
    sources = {'node': [ENV, FIXED, NODE], 'builder': [TOOLCHAIN, JAVA], 'runtime': [TOOLCHAIN, JAVA],
               **{name: [FIXED, NODE, OBS] for name in APK}, **{name: [JAVA, OBS] for name in DEB}}
    return {'images': images, 'versions': versions, 'families': families, 'sources': sources}


def consumer_profile(config):
    """The same exact configuration contract for inventory and upgrade planning."""
    engine = config.get('engine')
    schema = config.get('schema')
    repository = config.get('repository')
    _require(schema in ('node-http-consumer/v1', 'java-http-consumer/v1')
             and set(config) == {'schema', 'repository', 'service', 'engine'}
             and isinstance(repository, str) and '/../' not in repository
             and re.fullmatch(r'https://[A-Za-z0-9.-]+/[A-Za-z0-9_./-]+', repository)
             and config.get('service') == 'service' and isinstance(engine, dict)
             and set(engine) == {'repository', 'commit'}
             and engine.get('repository') == 'https://github.com/tfm-goldenpath/golden-path-lab'
             and isinstance(engine.get('commit'), str) and re.fullmatch('[a-f0-9]{40}', engine['commit']),
             'golden-path.json')
    return schema.split('-')[0]


def consumer_status(root: Path, consumer_dir: Path) -> dict:
    """Compare the engine pin and fixed consumer files. Delivery still validates the whole checkout."""
    config = _json(consumer_dir, 'golden-path.json')
    profile = consumer_profile(config)
    engine = config['engine']
    try:
        head = subprocess.check_output(['git', '--no-replace-objects', 'rev-parse', '--verify', 'HEAD^{commit}'],
                                       cwd=root, text=True, timeout=5, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        raise ValueError('Cannot resolve engine commit') from None
    paths = ['golden-path.json'] if engine['commit'] != head else []
    template = f'templates/{profile}-http/'
    _require(not (consumer_dir / 'service').is_symlink(), 'service')
    for name in ['Dockerfile', '.dockerignore'] + (['pom.xml'] if profile == 'java' else []):
        path = 'service/' + name
        source = read_source(root, template + path)
        _require(not (consumer_dir / path).is_symlink(), path)
        if not (consumer_dir / path).exists() or source != read_source(consumer_dir, path):
            paths.append(path)
    guidance = (f'After review, pin engine.commit to {head}, copy changed build files from {template}, '
                'commit these changes together and run the consumer check.')
    return {'profile': profile, 'status': 'stale' if paths else 'compatible',
            'paths': paths, 'guidance': guidance if paths else 'Run the full consumer check before delivery.'}
