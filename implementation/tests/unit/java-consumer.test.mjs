// Synthetic Git/evidence fixtures. No Docker, admission or runtime claims.
import {test} from 'node:test';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {execFileSync,spawnSync} from 'node:child_process';
import {initialize,captureConsumer,engineSources,ENGINE_REPOSITORY,validateConfig} from '../../../src/consumer.mjs';
import {JAVA_PROFILE,consumerProfile} from '../../../src/consumer-profiles.mjs';
import {validateConsumerBinding,validateProvenance,validateResults,CHECKS,checkStatements} from '../../../src/contracts.mjs';
const engine=resolve(import.meta.dirname,'../../..');
const run=(c,a,cwd)=>execFileSync(c,a,{cwd,encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
function commit(root) {run('git',['add','.'],root);run('git',['-c','user.name=Synthetic','-c','user.email=fixture@example.invalid','commit','-qm','Synthetic fixture'],root);return run('git',['rev-parse','HEAD'],root);}
function fixture(t) {
 const d=fs.mkdtempSync(join(tmpdir(),'java consumer with spaces '));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 const e=join(d,'engine'),c=join(d,'consumer');fs.mkdirSync(e);
 for(const name of engineSources) {fs.mkdirSync(resolve(e,name,'..'),{recursive:true});fs.cpSync(join(engine,name),join(e,name),{recursive:true,filter:p=>!p.includes('/__pycache__')});}
 run('git',['init','-q'],e);run('git',['remote','add','origin',ENGINE_REPOSITORY],e);const sha=commit(e);
 run('bash',[join(e,'bin/deliver'),'init',c,'--profile',JAVA_PROFILE,'--repository','https://example.invalid/java-trial','--engine-commit',sha],'/tmp');
 run('git',['init','-q'],c);commit(c);return {e,c,sha};
}
test('Java initialization selects only Java and captures main, tests, resources and binary resources',t=>{
 const {e,c,sha}=fixture(t),r=captureConsumer(e,c);
 assert.equal(r.binding.profile,JAVA_PROFILE);assert.equal(r.binding.producer,consumerProfile(JAVA_PROFILE).producer);assert.equal(r.binding.engineCommit,sha);
 assert.equal(fs.existsSync(join(c,'service/package.json')),false);
 const resource=join(c,'service/src/main/resources');fs.mkdirSync(resource);fs.writeFileSync(join(resource,'binary.dat'),Buffer.from([255,0,128]));commit(c);
 fs.mkdirSync(join(c,'service/target'));fs.writeFileSync(join(c,'service/target/host.jar'),'must never be input');
 captureConsumer(e,c);
 const capture=JSON.parse(run('node',[join(e,'src/capture-build-inputs.mjs'),join(c,'service'),'base','a'.repeat(40),'','','consumer-v1',c],'/tmp'));
 assert.ok(capture.files.some(f=>f.path==='src/test/java/trial/ServerTest.java'));
 assert.ok(capture.files.some(f=>f.path==='src/test/resources/greeting.json'));
 assert.ok(!capture.files.some(f=>f.path.startsWith('target/')));
 assert.equal(capture.files.find(f=>f.path.endsWith('binary.dat')).encoding,'base64');
 fs.writeFileSync(join(c,'capture.json'),JSON.stringify(capture));
 run('python3',[join(e,'src/materialize-build-inputs.py'),join(c,'capture.json'),join(c,'build copy')],'/tmp');
 assert.deepEqual(fs.readFileSync(join(c,'build copy/src/main/resources/binary.dat')),Buffer.from([255,0,128]));
 assert.equal(fs.existsSync(join(c,'build copy/target')),false);
});
for(const staged of [true,false]) test(`Java immutable inventory rejects ${staged?'staged':'unstaged'} deletion`,t=>{
 const {e,c}=fixture(t),file='service/src/test/java/trial/ServerTest.java';
 const before=run('git',['rev-parse','HEAD'],c);
 if(staged) run('git',['rm',file],c);else fs.rmSync(join(c,file));
 assert.equal(run('git',['rev-parse','HEAD'],c),before);
 assert.throws(()=>captureConsumer(e,c),/missing/);
});
test('Java consumer must commit the refreshed Dockerfile with the engine pin', t => {
  const {e,c,sha} = fixture(t);
  const current = fs.readFileSync(join(e,'templates/java-http/service/Dockerfile'),'utf8');
  const file = join(c,'service/Dockerfile');
  const old = current.replace(/^shadow_snapshot=.*\n/m,'')
    .replace(/^update_pinned_packages shadow [\s\S]*?(?=^UBUNTU_SNAPSHOT$)/m,'');
  assert.notEqual(old,current);
  fs.writeFileSync(file,old);
  commit(c);
  assert.throws(() => captureConsumer(e,c), /Unsupported build context Dockerfile/);
  fs.writeFileSync(file,current);
  const refreshed = commit(c);
  const receipt = captureConsumer(e,c);
  assert.equal(receipt.binding.engineCommit,sha);
  assert.equal(receipt.commit,refreshed);
});
for (const component of ['junit-jupiter','maven-surefire-plugin']) test(`Java consumer must migrate the reviewed POM with the engine pin for ${component}`, t => {
  const {e,c} = fixture(t);
  const template = join(e,'templates/java-http/service/pom.xml');
  const original = fs.readFileSync(template,'utf8');
  const candidate = original.replace(new RegExp(`(<artifactId>${component}</artifactId>\\s*<version>\\d+\\.\\d+\\.)(\\d+)`),
    (_, prefix, patch) => prefix + (Number(patch) + 1));
  assert.notEqual(candidate, original);
  fs.writeFileSync(template,candidate);
  const next = commit(e);
  const path = join(c,'golden-path.json'), config = JSON.parse(fs.readFileSync(path));
  config.engine.commit = next;
  fs.writeFileSync(path,JSON.stringify(config));
  commit(c);
  assert.throws(() => captureConsumer(e,c), /Unsupported build context pom\.xml.*service\/pom\.xml.*engine\.commit/);
  fs.copyFileSync(template,join(c,'service/pom.xml'));
  const migrated = commit(c), receipt = captureConsumer(e,c);
  assert.equal(receipt.binding.engineCommit,next);
  assert.equal(receipt.commit,migrated);
});
test('Java fixed configuration rejects mutable POMs, added Maven settings and generated input contamination',t=>{
 const {e,c}=fixture(t),pom=join(c,'service/pom.xml'),bytes=fs.readFileSync(pom,'utf8');
 for(const candidate of [
  ...['1.0-SNAPSHOT','LATEST','[1,2)'].map(version=>bytes.replace('<version>1.0.0</version>',`<version>${version}</version>`)),
  bytes.replace('</plugins>','<plugin><artifactId>extra-plugin</artifactId></plugin></plugins>'),
  bytes.replace('</project>','<repositories><repository><id>extra</id><url>https://example.invalid</url></repository></repositories></project>'),
  bytes.replace('<argLine>','<argLine>-javaagent:extra.jar '),
  bytes.replace('<failIfNoTests>true','<failIfNoTests>false'),
 ]) {
  assert.notEqual(candidate,bytes);
  fs.writeFileSync(pom,candidate);commit(c);
  assert.throws(()=>captureConsumer(e,c),/build context/);
  fs.writeFileSync(pom,bytes);commit(c);
 }
 fs.mkdirSync(join(c,'service/.mvn'));fs.writeFileSync(join(c,'service/.mvn/maven.config'),'-DskipTests');commit(c);
 assert.throws(()=>captureConsumer(e,c),/configuration/);
 fs.rmSync(join(c,'service/.mvn'),{recursive:true});commit(c);
 fs.writeFileSync(join(c,'service/src/main/java/trial/generated.class'),'generated');
 assert.throws(()=>captureConsumer(e,c),/committed source/);commit(c);
 assert.throws(()=>captureConsumer(e,c),/Unsupported Java source/);
 const config=JSON.parse(fs.readFileSync(join(c,'golden-path.json')));
 for(const change of [{schema:'other/v1'},{schema:'__proto__'},{extra:'bad'},{engine:{...config.engine,commit:'main'}}]) assert.throws(()=>validateConfig({...config,...change}));
});
test('exact Java profile/producer bindings cannot authorize Node and all source fields remain required',()=>{
 const binding={profile:JAVA_PROFILE,producer:consumerProfile(JAVA_PROFILE).producer,engineRepository:ENGINE_REPOSITORY,engineCommit:'b'.repeat(40),engineSnapshot:'c'.repeat(64),configurationSha256:'d'.repeat(64),consumerSnapshot:'e'.repeat(64)};
 const repository='https://example.invalid/java',commit='a'.repeat(40);
 const predicate={buildDefinition:{buildType:'https://tfm-goldenpath.dev/buildtypes/local/v1',externalParameters:{workflow:{repository,path:binding.producer},goldenPath:binding},resolvedDependencies:[{digest:{gitCommit:commit}}]},runDetails:{builder:{id:'https://tfm-goldenpath.dev/builders/local-development'}}};
 const options={repository,commit,mode:'local',producer:binding.producer,binding};
 const results={policyVersion:'golden-path-v1',source:{repository,commit},result:'PASS',checks:Object.fromEntries(CHECKS.map(k=>[k,'PASS'])),goldenPath:binding};
 validateProvenance(predicate,options);validateResults(results,repository,commit,binding);
 for(const key of Object.keys(binding)) assert.throws(()=>validateConsumerBinding({...binding,[key]:'wrong'},binding));
 const node={...binding,profile:'node-http-consumer/v1',producer:'bin/deliver:node-http-consumer/v1'};
 assert.throws(()=>validateResults(results,repository,commit,node),/binding/);
 assert.throws(()=>validateProvenance(predicate,{...options,producer:node.producer,binding:node}),/binding/);
 assert.throws(()=>validateProvenance(predicate,{...options,binding:undefined}),/explicit/);
 assert.throws(()=>validateConsumerBinding(binding,{...binding,producer:node.producer}));
 for(const type of ['https://cyclonedx.org/bom','https://tfm-goldenpath.dev/attestations/verification-results/v1']) assert.throws(()=>checkStatements(JSON.stringify({predicateType:type,subject:[{digest:{sha256:'a'.repeat(64)}}],predicate:results}),'a'.repeat(64),'https://sigstore.dev/cosign/sign/v1',()=>{}));
});
test('Python report, database and lifecycle regressions',()=>{
 const result=spawnSync('python3',['-I','-S',join(import.meta.dirname,'test_java_consumer.py')],{encoding:'utf8'});
 assert.equal(result.status,0,result.stdout+result.stderr);
});
test('Java source content, executable modes and symlink escapes remain protected',t=>{
 const {e,c}=fixture(t),file=join(c,'service/src/main/java/trial/Server.java'),bytes=fs.readFileSync(file);
 fs.appendFileSync(file,'\n// changed');assert.throws(()=>captureConsumer(e,c),/committed source/);fs.writeFileSync(file,bytes);
 fs.chmodSync(file,0o755);assert.throws(()=>captureConsumer(e,c),/committed source/);fs.chmodSync(file,0o644);
 fs.rmSync(file);fs.symlinkSync('/etc/passwd',file);assert.throws(()=>captureConsumer(e,c),/Symlink/);
});
test('Java archive preserves original XML reports and verifies all internal hashes',t=>{
 const d=fs.mkdtempSync(join(tmpdir(),'java package synthetic '));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 const raw=join(d,'delivery-synthetic'),out=join(d,'packages');fs.mkdirSync(raw);
 fs.writeFileSync(join(raw,'state.json'),JSON.stringify({profile:'consumer-v1',consumerBinding:{profile:JAVA_PROFILE}}));
 fs.writeFileSync(join(raw,'consumer-binding.json'),JSON.stringify({profile:JAVA_PROFILE}));
 fs.mkdirSync(join(raw,'java-test-reports'));
 fs.writeFileSync(join(raw,'java-test-reports/TEST-synthetic.xml'),'<synthetic>not real test evidence</synthetic>');
 fs.symlinkSync('/etc/passwd',join(raw,'java-test-reports/TEST-foreign.xml'));
 run('node',[join(engine,'src/contracts.mjs'),'delivery-init',raw],'/tmp');
 run('node',[join(engine,'src/contracts.mjs'),'delivery-result',raw,'1','0'],'/tmp');
 run('python3',[join(engine,'src/package_evidence.py'),raw,out,'ERROR'],'/tmp');
 const result=JSON.parse(run('python3',[join(engine,'src/verify_package.py'),join(out,'delivery-synthetic.tar.gz')],'/tmp'));
 assert.ok(result.internalHashes>0);
 const entries=run('tar',['-tzf',join(out,'delivery-synthetic.tar.gz')],'/tmp');
 assert.match(entries,/java-test-reports\/TEST-synthetic.xml/);assert.doesNotMatch(entries,/TEST-foreign|state.json/);
 assert.match(fs.readFileSync(join(raw,'execution-summary.json'),'utf8'),/independent Java consumer/);
});
test('Java build adapter records its own pinned images and materializes captured test/source bytes',t=>{
 const {e,c}=fixture(t),state=join(c,'observations'),priv=join(c,'private');fs.mkdirSync(state);fs.mkdirSync(priv);
 fs.writeFileSync(join(state,'state.json'),'{}');fs.writeFileSync(join(state,'consumer-inputs.json'),JSON.stringify(captureConsumer(e,c),null,2)+'\n');
 const script=`set -Eeuo pipefail
source "$1/src/lib/context.sh"
source "$1/src/lib/delivery.sh"
source "$1/implementation/versions.env"
root="$1/implementation"; engine_root="$1/src"; repository_root="$1"; consumer_root="$2"; service_root="$2/service"
state_dir="$3"; private="$4"; execution_profile=consumer-v1; consumer_profile=java-http-consumer/v1
commit=$(git -C "$consumer_root" rev-parse HEAD); id=synthetic; builder=synthetic; image_repo=registry.invalid/synthetic
# Synthetic Docker boundary only; all source capture/materialization remains real.
docker() {
 printf '%s\\n' "$@" > "$state_dir/docker-args.txt"
 printf '{"containerimage.digest":"sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}' > "$state_dir/build-metadata.json"
}
delivery_build "$service_root" '' '' '' consumer-v1
`;
 run('bash',['-c',script,'synthetic',e,c,state,priv],'/tmp');
 const pins=JSON.parse(fs.readFileSync(join(e,'src/java-toolchain.json'))),saved=JSON.parse(fs.readFileSync(join(state,'state.json')));
 assert.equal(saved.javaRuntimeImage,pins.runtimeImage);assert.equal(saved.javaBuilderImage,pins.builderImage);assert.equal(saved.nodeImage,undefined);
 const args=fs.readFileSync(join(state,'docker-args.txt'),'utf8');
 assert.match(args,/JAVA_BUILDER_IMAGE=maven:.*@sha256:/);assert.match(args,/JAVA_RUNTIME_IMAGE=eclipse-temurin:.*@sha256:/);
 assert.equal(args.trim().split('\n').at(-1),join(priv,'java-build-context'));
 assert.ok(fs.existsSync(join(priv,'java-build-context/src/test/resources/greeting.json')));
 assert.equal(fs.existsSync(join(priv,'java-build-context/target')),false);
});

test('Java runtime bootstrap retries only transient snapshot acquisition with fresh lists', t => {
  const temp = fs.mkdtempSync(join(tmpdir(), 'java-apt-synthetic-'));
  t.after(() => fs.rmSync(temp, {recursive:true, force:true}));
  const dockerfile = fs.readFileSync(join(engine, 'templates/java-http/service/Dockerfile'), 'utf8');
  const script = dockerfile.match(/^RUN <<'UBUNTU_SNAPSHOT'\n([\s\S]+?)^UBUNTU_SNAPSHOT$/m)[1];
  const calls = join(temp, 'apt-calls');
  fs.writeFileSync(join(temp, 'apt-get'), [
    '#!/bin/sh', 'printf "%s\\n" "$*" >> "$CALLS"',
    'case "$MODE:$*" in packages:*update|missing:*) exit 0 ;; esac',
    'printf "%s\\n" "$DIAGNOSTIC" >&2', 'exit 100',
  ].join('\n'), {mode:0o700});
  for (const [diagnostic, attempts, cause] of [
    ['E: Failed to fetch mirror+file:/fixture  502  Bad Gateway\nE: The repository does not have a Release file', 2, 'http-502'],
    ['E: Hash Sum mismatch after 503  Service Unavailable', 1, 'checksum'],
    ['W: GPG error: NO_PUBKEY with 503  Service Unavailable', 1, 'signature'],
    ['E: The repository is not signed', 1, 'repository-metadata'],
    ['E: Version xyz for apt was not found', 1, 'version-unavailable'],
    ['E: Certificate verification failed', 1, 'tls'],
    ['E: unknown repository error\n::warning::PRIVATE_CANARY', 1, 'unattributed'],
  ]) {
    fs.writeFileSync(calls, '');
    const proc = spawnSync('sh', ['-s'], {input:script, encoding:'utf8', env:{
      ...process.env, PATH:temp + ':' + process.env.PATH, TMPDIR:temp, CALLS:calls, DIAGNOSTIC:diagnostic,
    }});
    assert.equal(proc.status, 100, proc.stderr);
    const commands = fs.readFileSync(calls, 'utf8').trim().split('\n');
    assert.equal(commands.length, attempts);
    const summaries = proc.stderr.trim().split('\n');
    assert.equal(summaries.length, attempts);
    for (const [index, command] of commands.entries()) {
      assert.match(command, /Acquire::Retries=0/);
      assert.match(command, /--error-on=any update$/);
      assert.ok(command.includes('/attempt-' + (index + 1) + '/lists'));
      assert.equal(summaries[index], 'Java APT diagnostic phase=index exit=100 cause=' + cause + ' attempt=' + (index + 1) + '/2 material=apt');
    }
    assert.deepEqual(fs.readdirSync(temp).sort(), ['apt-calls', 'apt-get']);
  }
  for (const [mode, phase, cause, exit] of [
    ['packages', 'packages', 'version-unavailable', 100],
    ['missing', 'verify-payload', 'missing-deb', 66],
  ]) {
    fs.writeFileSync(calls, '');
    const proc = spawnSync('sh', ['-s'], {input:script, encoding:'utf8', env:{
      ...process.env, PATH:temp + ':' + process.env.PATH, TMPDIR:temp, CALLS:calls,
      DIAGNOSTIC:'E: Version xyz for apt was not found', MODE:mode,
    }});
    assert.equal(proc.status, exit, proc.stderr);
    assert.equal(proc.stderr.trim(), 'Java APT diagnostic phase=' + phase + ' exit=' + exit + ' cause=' + cause + ' attempt=1/2 material=apt');
    assert.doesNotMatch(fs.readFileSync(calls, 'utf8'), /--no-download/);
  }
});

test('Java runtime installs only the pinned APT, glibc and shadow groups from separate dated indices', t => {
  const temp = fs.mkdtempSync(join(tmpdir(), 'java-pinned-groups-'));
  t.after(() => fs.rmSync(temp, {recursive:true, force:true}));
  const dockerfile = fs.readFileSync(join(engine, 'templates/java-http/service/Dockerfile'), 'utf8');
  const script = dockerfile.match(/^RUN <<'UBUNTU_SNAPSHOT'\n([\s\S]+?)^UBUNTU_SNAPSHOT$/m)[1];
  // The downloaded APT cache path encodes the epoch. The install argument keeps the colon.
  assert.deepEqual(script.split('\n').filter(line => /  (login|passwd)_/.test(line)), [
    '6b746d6b5a1181d3b966edcaa7c7fa7cdeda5049153ba6f41cfeedae973616b0  login_1%3a4.13+dfsg1-4ubuntu3.4_amd64.deb',
    '58a25490f051a4e0d40407d908d619c60c0dfecf23fa6bc1fb8af3c93227a892  passwd_1%3a4.13+dfsg1-4ubuntu3.4_amd64.deb',
  ]);
  // The fake payloads exercise the complete shell flow. Their hashes stay local to this fixture.
  const fixtureScript = script.replace(/^([0-9a-f]{64})  (\S+\.deb)$/gm, (_, hash, filename) =>
    createHash('sha256').update(filename).digest('hex') + '  ' + filename);
  fs.writeFileSync(join(temp, 'apt-get'), [
    '#!/bin/sh', 'set -eu',
    'for arg do case "$arg" in',
    '  Dir::Cache::archives=*) cache=${arg#*=} ;;',
    '  Dir::Etc::sourcelist=*) source=${arg#*=} ;;',
    'esac; done',
    'mirrors=${source%/*}/mirrors',
    'grep -Fxq "deb [arch=amd64 target=Packages signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] mirror+file:$mirrors noble-security main" "$source"',
    'read -r mirror _ < "$mirrors"',
    'printf "%s %s\\n" "$mirror" "$*" >> "$CALLS"',
    'case "$MODE:$cache:$*" in',
    '  signature:*/shadow/*:*update) echo "BADSIG PRIVATE_CANARY"; exit 100 ;;',
    '  unavailable:*/shadow/*:*--download-only*) echo "E: Unable to locate package login"; exit 100 ;;',
    '  retry:*/shadow/attempt-1/*:*--download-only*)',
    '    touch "$cache/partial-download.deb"; echo "E: 503 Service Unavailable"; exit 100 ;;',
    'esac',
    'case "$*" in *--download-only*) ;; *) exit 0 ;; esac',
    'for arg do case "$arg" in apt=*|libapt-pkg6.0t64=*|libc6=*|libc-bin=*|locales=*|login=*|passwd=*)',
    '  pkg=${arg%%=*}; arch=amd64; [ "$pkg" != locales ] || arch=all',
    '  version=${arg#*=}; case "$version" in 1:*) version=1%3a${version#1:} ;; esac',
    '  case "$MODE:$pkg" in',
    '    missing-login:login|missing-passwd:passwd) continue ;;',
    '    stale:login) version=1%3a4.13+dfsg1-4ubuntu3.2 ;;',
    '    extra:libc6|dependency:passwd) touch "$cache/extra.deb" ;;',
    '  esac',
    '  file="${pkg}_${version}_${arch}.deb"; printf %s "$file" > "$cache/$file"',
    '  case "$MODE:$pkg" in tampered:libc6|corrupt:login) echo bad >> "$cache/$file" ;; esac',
    'esac; done',
  ].join('\n'), {mode:0o700});
  fs.writeFileSync(join(temp, 'dpkg-query'), [
    '#!/bin/sh', 'case "$3" in apt|libapt-pkg6.0t64) version=2.8.4ubuntu0.1 ;;',
    'libc6|libc-bin|locales) version=2.39-0ubuntu8.14 ;;',
    'login|passwd) version=1:4.13+dfsg1-4ubuntu3.4 ;; *) exit 2 ;; esac',
    'case "$MODE:$3" in',
    '  wrong:locales) version=2.39-0ubuntu8.9 ;;',
    '  installed-login:login|installed-passwd:passwd) version=1:4.13+dfsg1-4ubuntu3.2 ;;',
    'esac',
    'echo "install ok installed $version"',
  ].join('\n'), {mode:0o700});
  const calls = join(temp, 'apt-calls');
  const groups = [
    ['apt','20261109T000000Z','apt=2.8.4ubuntu0.1 libapt-pkg6.0t64=2.8.4ubuntu0.1'],
    ['glibc','20261224T232803Z','libc-bin=2.39-0ubuntu8.14 libc6=2.39-0ubuntu8.14 locales=2.39-0ubuntu8.14'],
    ['shadow','20261217T100000Z','login=1:4.13+dfsg1-4ubuntu3.4 passwd=1:4.13+dfsg1-4ubuntu3.4'],
  ];
  for (const [mode, expectedStatus, reason, failedGroup='shadow'] of [
    ['success', 0], ['retry', 0],
    ['extra', 67, 'unexpected-deb', 'glibc'], ['tampered', 1, 'checksum', 'glibc'],
    ['wrong', 65, 'wrong-installed-version', 'glibc'],
    ['missing-login', 66, 'missing-deb'], ['missing-passwd', 66, 'missing-deb'],
    ['stale', 66, 'missing-deb'], ['dependency', 67, 'unexpected-deb'],
    ['corrupt', 1, 'checksum'], ['bad-hash', 1, 'checksum'],
    ['signature', 100, 'signature'], ['unavailable', 100, 'version-unavailable'],
    ['installed-login', 65, 'wrong-installed-version'], ['installed-passwd', 65, 'wrong-installed-version'],
  ]) {
    fs.writeFileSync(calls, '');
    const input = mode === 'bad-hash' ? fixtureScript.replace(/^[a-f0-9]{64}(?=  passwd_)/m, '0'.repeat(64)) : fixtureScript;
    const proc = spawnSync('sh', ['-s'], {input, encoding:'utf8', env:{
      ...process.env, PATH:temp + ':' + process.env.PATH, TMPDIR:temp, CALLS:calls, MODE:mode,
    }});
    assert.equal(proc.status, expectedStatus, mode + ' ' + proc.stderr);
    assert.doesNotMatch(proc.stdout + proc.stderr, /PRIVATE_CANARY/);
    const commands = fs.readFileSync(calls, 'utf8').trim().split('\n');
    for (const [material, snapshot, pins] of groups) {
      const failed = expectedStatus !== 0 && material === failedGroup;
      const attempts = mode === 'retry' && material === 'shadow' ? 2 : 1;
      for (let attempt=1; attempt<=attempts; attempt++) {
        const next = () => {
          const command = commands.shift();
          assert.ok(command?.startsWith('https://snapshot.ubuntu.com/ubuntu/' + snapshot + '/ '), command);
          assert.ok(command.includes('/' + material + '/attempt-' + attempt + '/lists'), command);
          return command;
        };
        assert.ok(proc.stdout.includes('snapshot ' + snapshot + ' noble-security/main amd64 acquisition ' + attempt + '/2'));
        assert.match(next(), /--error-on=any update$/);
        if (failed && reason === 'signature') break;
        const download = next();
        assert.match(download, /--no-remove --download-only --reinstall --only-upgrade/);
        assert.ok(download.endsWith('install ' + pins));
        if (attempt < attempts || (failed && reason !== 'wrong-installed-version')) continue;
        const install = next();
        assert.match(install, /--no-download --no-remove --only-upgrade/);
        assert.ok(install.endsWith('install ' + pins));
      }
      assert.equal(proc.stdout.includes('Java APT verified material=' + material), !failed);
      if (failed) {
        assert.ok(proc.stderr.trim().endsWith('cause=' + reason + ' attempt=1/2 material=' + material));
        break;
      }
    }
    if (mode === 'retry') assert.equal(proc.stderr.trim(), 'Java APT diagnostic phase=packages exit=100 cause=http-503 attempt=1/2 material=shadow');
    assert.deepEqual(commands, []);
    assert.deepEqual(fs.readdirSync(temp).sort(), ['apt-calls', 'apt-get', 'dpkg-query']);
  }
});
