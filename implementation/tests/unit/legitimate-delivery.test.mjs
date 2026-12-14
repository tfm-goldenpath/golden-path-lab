// Synthetic orchestration and source-boundary tests, not live admission or crypto.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync, rmSync, readFileSync, writeFileSync, mkdirSync, cpSync, existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve, dirname} from 'node:path';
const root=resolve(import.meta.dirname,'../..');

test('legitimate coordinator documents its supported invocation without starting work',()=>{
 const result=spawnSync('bash',['scripts/deliver.sh','--help'],{cwd:root,encoding:'utf8'});
 assert.equal(result.status,0,result.stderr);
 assert.match(result.stdout,/local/);
 assert.match(result.stdout,/cleanup/);
});

import {DELIVERY_STEPS, CHECKS, RESULT_EVIDENCE, validateDeliveryChecks, validateProvenance} from '../../scripts/lab-contracts.mjs';
import {captureDeliverySource, deliverySources} from '../../scripts/delivery-source.mjs';
import {createHash} from 'node:crypto';
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
function directory(t) {
 const d=mkdtempSync(join(tmpdir(),'legitimate-delivery-'));
 t.after(()=>rmSync(d,{recursive:true,force:true}));return d;
}
const stubs=String.raw`
context_init() {
  contract="$P03_REAL/scripts/lab-contracts.mjs"
  engine_root="$root/../src"; evidence_root="$root/evidence"
  state_dir=; private=; cluster=; registry=; builder=; port_pid=
}
create_delivery_state() {
 state_dir="$GP_RUN_STATE"; private="$GP_RUN_PRIVATE"
 evidence_root="$GP_RUN_ROOT/evidence"; evidence_mode="$GP_RUN_MODE"
 mkdir -p "$state_dir" "$private"
 printf '%s' "$state_dir" > "$root/state-path"
 echo '{"profile":"delivery-v1","mode":"local"}' > "$state_dir/state.json"
 node "$contract" delivery-init "$state_dir"
}
perform() {
 echo "$1" >> "$root/events"
 if [[ "$1" == "$P03_FAIL" ]]; then false; fi
 echo "$1-completed" >> "$root/events"
}
capture_delivery_source() {
 perform source
 put sourceCommit aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
 put sourceSnapshot synthetic
 put sourceRepository https://example.invalid/synthetic
}
environment_check() { perform environment; }
delivery_service_tests() { perform unitTests; echo synthetic > "$state_dir/unit-tests.log"; }
delivery_workflow_policy() { perform workflowPolicy; echo '[]' > "$state_dir/workflow-policy.json"; }
delivery_versions() { perform versions; }
environment_create() { perform environmentCreate; }
delivery_source_recheck() {
 local step
 step=$(jq -r 'to_entries[] | select(.value.status=="RUNNING") | .key' "$state_dir/delivery-steps.json")
 perform "$step"
}
delivery_build() { perform build; put imageRepository registry.invalid/quotes; put digest "sha256:$(printf 'b%.0s' {1..64})"; }
environment_capacity() { [[ "$1" != after-build ]] || perform storageAfterBuild; }
environment_namespaces() { perform namespaces; }
delivery_render_manifests() { perform manifest; [[ "$*" == tfm-golden ]]; }
delivery_check_manifest() { perform manifestPolicy; echo '[]' > "$state_dir/manifest-policy.json"; }
delivery_analyze() { perform vulnerabilityPolicy; echo '[]' > "$state_dir/vulnerability-policy.json"; }
attestations_verify_delivery() {
 perform evidence
 for file in signature sbom provenance; do echo '{}' > "$state_dir/verified-$file.json"; done
}
attestations_authorize_results() { perform authorization; }
environment_admission() { perform admission; }
workload_deploy() { perform deploy; }
workload_rollout() { perform rollout; }
workload_image() { perform deployedDigest; }
workload_http() { perform http; }
environment_cleanup() { echo cleanup >> "$root/events"; [[ "$P03_CLEANUP" != 0 ]] || touch "$state_dir/.resources-retired"; return "$P03_CLEANUP"; }
`;
function orchestration(t, fail='', cleanup=0, packageStatus=0, evidenceMode='candidate') {
 const d=directory(t), implementation=join(d,'implementation');
 mkdirSync(join(implementation,'scripts/lib'),{recursive:true});
 cpSync(join(root,'../src'),join(d,'src'),{recursive:true});
 cpSync(join(root,'../bin'),join(d,'bin'),{recursive:true});
 for(const file of ['deliver.sh',...['context','admission','lab','delivery','attestations','workload','local-delivery'].map(n=>'lib/'+n+'.sh')]) cpSync(join(root,'scripts',file),join(implementation,'scripts',file));
 cpSync(join(root,'versions.env'),join(implementation,'versions.env'));
 writeFileSync(join(d,'src/lib/local-delivery.sh'),readFileSync(join(root,'../src/lib/local-delivery.sh'))+'\n'+stubs+(packageStatus?'\ndelivery_package() { return '+packageStatus+'; }\n':''));
 // Package with the real helper; no scenario/fixture/measurement/presentation tree exists.
 cpSync(join(root,'scripts/package-evidence.py'),join(implementation,'scripts/package-evidence.py'));
 const r=spawnSync('bash',['scripts/deliver.sh','local','--evidence-mode',evidenceMode],{cwd:implementation,encoding:'utf8',env:{...process.env,BASH_ENV:'',GP_STATE_DIR:'',P03_REAL:root,P03_FAIL:fail,P03_CLEANUP:String(cleanup)}});
 const state=readFileSync(join(implementation,'state-path'),'utf8');
 return {...r,implementation,state,events:readFileSync(join(implementation,'events'),'utf8'),result:existsSync(join(state,'result.json'))?JSON.parse(readFileSync(join(state,'result.json'))):null};
}
test('isolated candidate coordinator retains original decisions without packaging or laboratory execution',t=>{
 const r=orchestration(t);assert.equal(r.status,0,r.stderr);
 assert.equal(r.result.status,'PASS');
 assert.deepEqual(Object.keys(r.result.stages),DELIVERY_STEPS);
 assert.equal(JSON.parse(readFileSync(join(r.state,'evidence-lifecycle.json'))).mode,'candidate');
 assert.equal(existsSync(join(r.state,'execution-summary.json')),false);
 assert.equal(existsSync(join(dirname(dirname(r.state)),'packages')),false);
 assert.doesNotMatch(r.events,/reference|scenario|measurement/);
});
for(const step of DELIVERY_STEPS) test(`substituted failure at ${step} prevents every subsequent protected stage`,t=>{
 const r=orchestration(t,step,23);
 assert.notEqual(r.status,0,r.stderr);
 assert.equal(r.result.stages[step].status,'ERROR');
 for(const later of DELIVERY_STEPS.slice(DELIVERY_STEPS.indexOf(step)+1)) assert.equal(r.result.stages[later].status,'NOT_REACHED');
 assert.doesNotMatch(r.events,new RegExp('^'+step+'-completed$','m'));
 assert.match(r.events,/cleanup/);
 assert.equal(r.status,1,'first stage error survives cleanup failure');
});
test('cleanup failure cannot produce global PASS after all stages pass',t=>{
 const r=orchestration(t,'',23);assert.equal(r.status,23);assert.equal(r.result.status,'ERROR');
});
test('new entry rejects prior state instead of resuming a laboratory',()=>{
 const r=spawnSync('bash',['scripts/deliver.sh','local'],{cwd:root,encoding:'utf8',env:{...process.env,GP_STATE_DIR:'/previous/laboratory'}});
 assert.notEqual(r.status,0);assert.match(r.stderr,/resume is unsupported/);
});
test('unsupported mutable snapshot or measurement controls fail before lifecycle allocation',()=>{
 for(const setting of [{GP_VULNERABILITY_SNAPSHOT_ROOT:'/tmp'},{DELIVERY_CACHE_FROM:'/tmp'}]) {
  const r=spawnSync('bash',['scripts/deliver.sh','local'],{cwd:root,encoding:'utf8',env:{...process.env,...setting}});
  assert.notEqual(r.status,0);assert.doesNotMatch(r.stdout,/evidence-lifecycle-summary/);
  assert.match(r.stderr,/incompatible|cache controls/);
 }
});

test('no-infrastructure lifecycle cleanup skips daemon storage accounting but keeps preflight',t=>{
 const d=directory(t);
 const created=spawnSync('python3',['-c',`import importlib.util,json;from pathlib import Path;s=importlib.util.spec_from_file_location('l',${JSON.stringify(join(root,'../src/evidence-lifecycle.py'))});m=importlib.util.module_from_spec(s);s.loader.exec_module(m);print(json.dumps(m.create(Path(${JSON.stringify(d)}),'delivery','development')))`],{encoding:'utf8'});
 assert.equal(created.status,0,created.stderr);
 const receipt=JSON.parse(created.stdout),state=receipt.stateDirectory;
 writeFileSync(join(state,'state.json'),JSON.stringify({ownedContainers:{}}));
 const r=spawnSync('bash',['-c',String.raw`
set -euo pipefail
source "$REAL/../src/lib/local-delivery.sh"
state_dir="$STATE"; engine_root="$REAL/../src"
docker() { echo called-docker >> "$STATE/docker-calls"; return 77; }
environment_capacity after-cleanup
if environment_capacity before-infrastructure; then exit 90; else [[ $? == 77 ]]; fi
`],{encoding:'utf8',env:{...process.env,REAL:root,STATE:state}});
 assert.equal(r.status,0,r.stderr);
 assert.equal(readFileSync(join(state,'docker-calls'),'utf8').trim(),'called-docker');
});
test('function-only imports perform no commands or writes',t=>{
 const d=directory(t);
 const r=spawnSync('bash',['-c',String.raw`
set -euo pipefail
for tool in docker kind kubectl curl node python3 jq mktemp git; do eval "$tool() { echo forbidden-$tool; return 99; }"; done
for module in context admission lab delivery attestations workload local-delivery; do source "$REAL/scripts/lib/$module.sh"; done
`],{cwd:d,encoding:'utf8',env:{...process.env,REAL:root}});
 assert.equal(r.status,0,r.stderr);assert.equal(r.stdout,'');
});
test('source capture retains service tests/build controls but reads no laboratory inputs',()=>{
 const captured=captureDeliverySource(root);
 const paths=captured.files.map(f=>f.path);
 assert.ok(paths.includes('implementation/services/quotes-node/test/http.test.js'));
 assert.ok(paths.includes('implementation/services/quotes-node/.dockerignore'));
 assert.ok(paths.includes('src/lib/attestations.sh'));
 assert.ok(paths.includes('.github/workflows/golden-path.yml'));
 assert.ok(paths.every(p=>!/^implementation\/(tests|demo|evidence)\//.test(p) && !p.includes('/defense-demo/')));
});
test('delivery build input profile refuses fault fixtures before reading them',()=>{
 const r=spawnSync('node',['scripts/capture-build-inputs.mjs','tests/fixtures/l03','base','a'.repeat(40),'','','delivery-v1'],{cwd:root,encoding:'utf8'});
 assert.notEqual(r.status,0);assert.match(r.stderr,/requires the quotes-node build context/);
});
test('provenance names the real coordinator and rejects an unrecognized producer',t=>{
 const d=directory(t), out=join(d,'provenance.json'), repo='https://example.invalid/source', commit='a'.repeat(40);
 for(const producer of ['implementacion/scripts/deliver.sh','implementacion/scripts/demo.sh']) {
  const r=spawnSync('node',['scripts/lab-contracts.mjs','provenance',repo,commit,'b'.repeat(64),'synthetic',out,producer],{cwd:root,encoding:'utf8'});
  assert.equal(r.status,0,r.stderr);const p=JSON.parse(readFileSync(out));
  assert.equal(p.buildDefinition.externalParameters.workflow.path,producer);
  assert.doesNotThrow(()=>validateProvenance(p,{repository:repo,commit,mode:'local',producer}));
  if(producer.endsWith('demo.sh')) assert.throws(()=>validateProvenance(p,{repository:repo,commit,mode:'local',producer:'implementacion/scripts/deliver.sh'}),/PROVENANCE_PRODUCER/);
 }
 const r=spawnSync('node',['scripts/lab-contracts.mjs','provenance',repo,commit,'b'.repeat(64),'synthetic',out,'arbitrary.sh'],{cwd:root,encoding:'utf8'});
 assert.notEqual(r.status,0);
});
test('a real failing service test cannot create a successful receipt or continue',t=>{
 const d=directory(t);mkdirSync(join(d,'services/quotes-node/test'),{recursive:true});
 writeFileSync(join(d,'services/quotes-node/test/fail.test.js'),"require('node:test')('failure',()=>{throw new Error('intentional synthetic failure')})");
 writeFileSync(join(d,'state.json'),'{"profile":"delivery-v1"}');
 const r=spawnSync('bash',['-c',String.raw`
set -Eeuo pipefail
source "$REAL/scripts/lib/context.sh"
source "$REAL/scripts/lib/delivery.sh"
state_dir="$PWD"; contract="$REAL/scripts/lab-contracts.mjs"; execution_profile=delivery-v1
node "$contract" delivery-init "$state_dir"
delivery_step unitTests delivery_service_tests
echo forbidden-authorization
`],{cwd:d,encoding:'utf8',env:{...process.env,NODE_TEST_CONTEXT:'',REAL:root}});
 assert.notEqual(r.status,0,JSON.stringify({stdout:r.stdout,stderr:r.stderr,log:readFileSync(join(d,'unit-tests.log'),'utf8')}));assert.doesNotMatch(r.stdout,/forbidden/);
 assert.match(readFileSync(join(d,'unit-tests.log'),'utf8'),/intentional synthetic failure/);
 assert.equal(JSON.parse(readFileSync(join(d,'delivery-steps.json'))).unitTests.status,'RUNNING');
});
test('nonempty or stale logs cannot authorize the seven canonical checks',t=>{
 const d=directory(t), repository='https://example.invalid/source', commit='a'.repeat(40), image='registry.invalid/quotes@sha256:'+'b'.repeat(64);
 writeFileSync(join(d,'delivery-config.json'),'{}');
 const state={profile:'delivery-v1',sourceRepository:repository,sourceCommit:commit,sourceSnapshot:'snapshot',imageRepository:image.split('@')[0],digest:image.split('@')[1],configurationSha256:hash('{}')};
 writeFileSync(join(d,'state.json'),JSON.stringify(state));
 const steps={};
 for(const check of CHECKS) {
  writeFileSync(join(d,RESULT_EVIDENCE[check]),'synthetic');
  const stage=['signature','sbom','provenance'].includes(check)?'evidence':check;
  steps[stage]??={status:'PASS',sourceSnapshot:'snapshot',sourceCommit:commit,image,evidence:{}};
  steps[stage].evidence[check]=hash('synthetic');
 }
 writeFileSync(join(d,'CI-authorization.result.json'),JSON.stringify({status:'VERIFIED',phase:'before-results',image}));
 const save=()=>writeFileSync(join(d,'delivery-steps.json'),JSON.stringify(steps));save();
 assert.doesNotThrow(()=>validateDeliveryChecks(d,repository,commit));
 for(const check of CHECKS) {
  const stage=['signature','sbom','provenance'].includes(check)?'evidence':check;
  steps[stage].status='RUNNING';save();assert.throws(()=>validateDeliveryChecks(d,repository,commit),/Mandatory/);steps[stage].status='PASS';save();
 }
 steps.evidence.image=image.replace(/b/g,'c');save();assert.throws(()=>validateDeliveryChecks(d,repository,commit),/Mandatory/);
});

test('Java validates the exact guarded summary once without reopening its path',t=>{
 const d=directory(t), repository='https://example.invalid/java', commit='a'.repeat(40);
 const binding={profile:'java-http-consumer/v1',producer:'bin/deliver:java-http-consumer/v1',
  engineRepository:'https://github.com/tfm-goldenpath/golden-path-lab',engineCommit:'b'.repeat(40),
  engineSnapshot:'c'.repeat(64),configurationSha256:'d'.repeat(64),consumerSnapshot:'e'.repeat(64)};
 const config=JSON.stringify({binding});
 const state={profile:'consumer-v1',consumerBinding:binding,sourceRepository:repository,sourceCommit:commit,
  sourceSnapshot:binding.consumerSnapshot,imageRepository:'registry.invalid/java',digest:'sha256:'+'f'.repeat(64),
  configurationSha256:hash(config)};
 const image=state.imageRepository+'@'+state.digest;
 const xml='<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="pass" classname="Example"/></testsuite>';
 mkdirSync(join(d,'java-test-reports'));
 writeFileSync(join(d,'java-test-reports/TEST-example.xml'),xml);
 writeFileSync(join(d,'java-test-exit.txt'),'0');
 writeFileSync(join(d,'unit-tests.log'),'synthetic');
 writeFileSync(join(d,'java-build-artifacts.json'),'{}');
 const summary=JSON.stringify({schema:'java-test-results/v1',tests:1,exitStatus:0,startedNs:1,
  reports:{'TEST-example.xml':hash(xml)},logSha256:hash('synthetic'),artifactsSha256:hash('{}'),
  toolchain:JSON.parse(readFileSync(join(root,'../src/java-toolchain.json')))});
 const steps={};
 for(const check of CHECKS) {
  const stage=['signature','sbom','provenance'].includes(check)?'evidence':check;
  steps[stage]??={status:'PASS',sourceSnapshot:state.sourceSnapshot,sourceCommit:commit,image,evidence:{}};
  steps[stage].evidence[check]=hash(check==='unitTests'?summary:'synthetic');
 }
 const files={'state.json':JSON.stringify(state),'delivery-config.json':config,'delivery-steps.json':JSON.stringify(steps),
  'CI-authorization.result.json':JSON.stringify({status:'VERIFIED',phase:'before-results',image})};
 const verify=readSummary=>validateDeliveryChecks(d,repository,commit,name=>
  Buffer.from(name==='java-tests.json'?readSummary():files[name]??'synthetic'));
 // No summary exists on disk. A rejected read must stop before Python checks the XML.
 assert.throws(()=>verify(()=>{throw new Error('unsafe Java summary');}),/unsafe Java summary/);
 let reads=0;
 assert.doesNotThrow(()=>verify(()=>{reads++;return summary;}));
 assert.equal(reads,1);
 assert.throws(()=>verify(()=>summary+' '),/Mandatory delivery check/);
 writeFileSync(join(d,'java-test-reports/TEST-example.xml'),xml+' ');
 assert.throws(()=>verify(()=>summary),/Java test evidence changed/);
});

test('cleanup validates immutable IDs, is repeatable and preserves the first diagnostics',t=>{
 for(const changed of [false,true]) {
 const d=directory(t), owned='a'.repeat(64), actual=(changed?'b':'a').repeat(64);
 writeFileSync(join(d,'state.json'),JSON.stringify({ownedContainers:{'tfm-zot-delivery-synthetic':owned}}));
 const r=spawnSync('bash',['-c',String.raw`
set -Eeuo pipefail
source "$REAL/scripts/lib/context.sh"
source "$REAL/scripts/lib/lab.sh"
source "$REAL/scripts/lib/local-delivery.sh"
state_dir="$PWD"; private="$PWD/private"; registry=tfm-zot-delivery-synthetic; port_pid=
docker() {
 echo "$*" >> "$PWD/docker-commands"
 case "$1" in
   logs) echo first-diagnostic ;;
   inspect) echo "$ACTUAL" ;;
   rm) touch "$PWD/removed" ;;
   *) return 92 ;;
 esac
}
environment_cleanup
echo completed >> "$PWD/events"
environment_cleanup
`],{cwd:d,encoding:'utf8',env:{...process.env,REAL:root,ACTUAL:actual}});
 const commands=readFileSync(join(d,'docker-commands'),'utf8');
 if(changed) {assert.notEqual(r.status,0);assert.doesNotMatch(commands,/^rm /m);}
 else {assert.equal(r.status,0,r.stderr);assert.equal(commands.split('\n').filter(l=>l.startsWith('rm ')).length,1);}
 assert.equal(readFileSync(join(d,'registry.log'),'utf8'),'first-diagnostic\n');
 }
});
test('a partially created unreceipted container retains recovery and is never deleted by name',t=>{
 const d=directory(t);
 writeFileSync(join(d,'state.json'),JSON.stringify({ownedContainers:{},infrastructureAttempted:'true'}));
 const r=spawnSync('bash',['-c',String.raw`
set -Eeuo pipefail
source "$REAL/../src/lib/context.sh"
source "$REAL/../src/lib/local-delivery.sh"
state_dir="$PWD"; private="$PWD/private"; registry=tfm-zot-delivery-synthetic; cluster=tfm-delivery-synthetic; builder=tfm-build-delivery-synthetic; port_pid=
docker() {
 echo "$*" >> "$PWD/docker-commands"
 case "$*" in
  *'name=^/tfm-delivery-synthetic-control-plane$'*) printf 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n' ;;
  'ps '*|'volume ls '*) return 0 ;;
  *) return 92 ;;
 esac
}
environment_cleanup
`],{cwd:d,encoding:'utf8',env:{...process.env,REAL:root}});
 assert.notEqual(r.status,0);assert.match(r.stderr,/unreceipted possible run resource/);
 assert.doesNotMatch(readFileSync(join(d,'docker-commands'),'utf8'),/^rm /m);
 assert.equal(existsSync(join(d,'.resources-retired')),false);
});
test('delivery packaging excludes credentials and preserves its first archive',t=>{
 const d=directory(t), raw=join(d,'delivery-synthetic'), output=join(d,'packages');mkdirSync(raw);
 writeFileSync(join(raw,'result.json'),JSON.stringify({schema:'legitimate-delivery-result/v1',status:'ERROR'}));
 writeFileSync(join(raw,'state.json'),'private configuration');writeFileSync(join(raw,'cosign.key'),'secret');
 writeFileSync(join(raw,'leaked.log'),'-----BEGIN PRIVATE KEY-----\nsecret\n');
 const args=['scripts/package-evidence.py',raw,output,'ERROR','delivery-v1'];
 const first=spawnSync('python3',args,{cwd:root,encoding:'utf8'});assert.equal(first.status,0,first.stderr);
 const archive=join(output,'delivery-synthetic.tar.gz'), before=hash(readFileSync(archive));
 const verify=spawnSync('python3',['-c','from lane_a_evidence import verify_package; import sys; verify_package(sys.argv[1])',archive],{cwd:join(root,'scripts'),encoding:'utf8'});
 assert.equal(verify.status,0,verify.stderr);
 const list=spawnSync('tar',['-tzf',archive],{encoding:'utf8'});assert.doesNotMatch(list.stdout,/state.json|cosign.key|leaked.log/);
 const repeat=spawnSync('python3',args,{cwd:root,encoding:'utf8'});assert.notEqual(repeat.status,0);assert.equal(hash(readFileSync(archive)),before);
});

test('TAP service evidence rejects empty, skipped and non-executed summaries',t=>{
 const d=directory(t), log=join(d,'unit-tests.log');
 for(const text of ['nonempty log', '# tests 0\n# pass 0\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n', '# tests 1\n# pass 0\n# fail 0\n# cancelled 0\n# skipped 1\n# todo 0\n']) {
  writeFileSync(log,text);
  const r=spawnSync('node',['scripts/lab-contracts.mjs','service-tests',log],{cwd:root,encoding:'utf8'});
  assert.notEqual(r.status,0);
 }
});
test('actual Conftest rejects a prohibited manifest and stops the stage',t=>{
 const d=directory(t);
 writeFileSync(join(d,'state.json'),'{"profile":"delivery-v1"}');
 const image='registry.invalid/quotes@sha256:'+'a'.repeat(64);
 const rendered=spawnSync('node',['scripts/lab-contracts.mjs','manifest',image,'tfm-golden',join(d,'tfm-golden.json'),'local'],{cwd:root,encoding:'utf8'});
 assert.equal(rendered.status,0,rendered.stderr);
 const manifest=JSON.parse(readFileSync(join(d,'tfm-golden.json')));manifest.spec.template.spec.containers[0].securityContext.privileged=true;
 writeFileSync(join(d,'tfm-golden.json'),JSON.stringify(manifest));
 const r=spawnSync('bash',['-c',String.raw`
set -Eeuo pipefail
source scripts/lib/context.sh
source scripts/lib/delivery.sh
state_dir="$STATE"; contract="$PWD/scripts/lab-contracts.mjs"
node "$contract" delivery-init "$state_dir"
delivery_step manifestPolicy delivery_check_manifest
echo forbidden-authorization
`],{cwd:root,encoding:'utf8',env:{...process.env,STATE:d}});
 assert.notEqual(r.status,0);assert.doesNotMatch(r.stdout,/forbidden/);
 assert.match(readFileSync(join(d,'manifest-policy.json'),'utf8'),/privileged|PRIVILEGED/i);
 const report=spawnSync('node',['scripts/lab-contracts.mjs','delivery-result',d,'1','0'],{cwd:root,encoding:'utf8'});
 assert.equal(report.status,0,report.stderr);
 assert.equal(JSON.parse(readFileSync(join(d,'result.json'))).status,'POLICY_REJECTED');
});

test('real source capture succeeds with all laboratory trees absent',t=>{
 const d=directory(t), isolated=join(d,'implementation');mkdirSync(isolated);
 for(const name of deliverySources) {
   const target=resolve(isolated,name);mkdirSync(dirname(target),{recursive:true});
   cpSync(resolve(root,name),target,{recursive:true});
 }
 assert.equal(captureDeliverySource(isolated).sha256,captureDeliverySource(root).sha256);
});

test('candidate lifecycle never calls legacy automatic packaging',t=>{
 const r=orchestration(t,'',0,37);assert.equal(r.status,0,r.stderr);
 const final=JSON.parse(readFileSync(join(r.state,'finalization.json')));
 assert.equal(final.status,'PASS');assert.equal(final.cleanupStatus,0);
 assert.equal(existsSync(join(r.state,'package-failure.json')),false);
});

test('development coordinator executes the identical stage sequence then removes owned originals',t=>{
 const r=orchestration(t,'',0,37,'development');
 assert.equal(r.status,0,r.stderr);assert.equal(existsSync(r.state),false);
 assert.deepEqual(r.events.split('\n').filter(x=>DELIVERY_STEPS.includes(x)),DELIVERY_STEPS);
 assert.match(r.stdout,/"retained": false/);
});

test('development stage failure preserves the failing status and retires outputs after cleanup',t=>{
 const r=orchestration(t,'manifestPolicy',0,37,'development');
 assert.equal(r.status,1,r.stderr);assert.equal(existsSync(r.state),false);
 assert.doesNotMatch(r.events,/^authorization$/m);
 assert.match(r.stdout,/"functionalExitStatus": 1/);
});

for(const profile of ['delivery-v1','consumer-v1']) test(`result and compatible archive describe ${profile} execution accurately`,t=>{
 const d=directory(t),raw=join(d,'delivery-scope'),output=join(d,'packages');mkdirSync(raw);
 writeFileSync(join(raw,'state.json'),JSON.stringify({profile}));
 for(const args of [['delivery-init',raw],['delivery-result',raw,'1','0']]) {
  const r=spawnSync('node',['scripts/lab-contracts.mjs',...args],{cwd:root,encoding:'utf8'});
  assert.equal(r.status,0,r.stderr);
 }
 const result=JSON.parse(readFileSync(join(raw,'result.json')));
 const scope=profile==='consumer-v1'?'independent Node consumer':'quotes-node';
 assert.equal(result.profile,profile);assert.match(result.scope,new RegExp(scope));
 const r=spawnSync('python3',['scripts/package-evidence.py',raw,output,'ERROR','delivery-v1'],{cwd:root,encoding:'utf8'});
 assert.equal(r.status,0,r.stderr);
 const summary=JSON.parse(readFileSync(join(raw,'execution-summary.json')));
 assert.equal(summary.schema,'legitimate-delivery-package/v1');assert.equal(summary.profile,'delivery-v1');
 assert.equal(summary.executionProfile,profile);assert.equal(summary.scope,result.scope);
 const verify=spawnSync('python3',[join(root,'../src/verify_package.py'),join(output,'delivery-scope.tar.gz')],{encoding:'utf8'});
 assert.equal(verify.status,0,verify.stderr);
});

test('second policy failure prevents opt-in and cleanup attempts every owned container without removing a changed ID',t=>{
 const d=directory(t), registry='tfm-zot-delivery-fixture';
 mkdirSync(join(d,'replacement'));
 const ownedContainers={[registry]:'a'.repeat(64),'tfm-delivery-fixture-control-plane':'b'.repeat(64),buildx_buildkit_fixture0:'c'.repeat(64)};
 writeFileSync(join(d,'state.json'),JSON.stringify({ownedContainers}));
 const result=spawnSync('bash',['-c',String.raw`
set -Eeuo pipefail
engine_root=$REAL/../src
source "$engine_root/lib/context.sh"
source "$engine_root/lib/local-delivery.sh"
mode=local evidence_mode=development id=delivery-fixture cluster=tfm-delivery-fixture
registry=tfm-zot-delivery-fixture builder=fixture private=$PWD state_dir=$PWD image=initial
touch .diagnostics-retained
echo '{"admission":{"namespace":"tfm-golden","context":"tfm-delivery-fixture"},"images":[{"image":"initial"},{"image":"second"}]}' > envelope-catalog.json
node() {
 case "$1" in
   */envelope-publication.mjs) jq -n --arg catalog "$PWD/envelope-catalog.json" '{catalog:$catalog,catalogSha256:"fixture",image:"initial",replacement:{image:"second"}}' ;;
   */envelope-policy.mjs) echo '{"metadata":{"name":"fixture"}}' ;;
   */envelope-runtime.mjs) echo '{}' ;;
   *) return 91 ;;
 esac
}
python3() {
 echo "$*" >> events
 if [[ "$*" == *--replacement* ]]; then return 37; fi
}
k() { echo "$*" >> events; }
docker() {
 echo "$*" >> events
 case "$1" in
   inspect) if [[ "$4" == "$registry" ]]; then printf '%064d\n' 0
            else jq -r --arg name "$4" '.ownedContainers[$name]' state.json; fi ;;
   rm) return 0 ;;
   *) return 98 ;;
 esac
}
finish() {
 local functional=$? cleanup=0
 environment_cleanup || cleanup=$?
 echo "functional=$functional cleanup=$cleanup" >> events
 exit "$functional"
}
trap finish EXIT
local_install_envelope_admission replacement
`],{cwd:d,encoding:'utf8',env:{...process.env,REAL:root}});
 const events=readFileSync(join(d,'events'),'utf8');
 assert.equal(result.status,37,result.stderr+events);
 assert.match(events,/install-selected-policy .*--replacement/);
 assert.doesNotMatch(events,/label namespace/);
 assert.match(events,/functional=37 cleanup=1/);
 for(const id of Object.values(ownedContainers).slice(1)) assert.ok(events.includes('rm -f '+id));
 assert.ok(!events.includes('rm -f '+ownedContainers[registry]));
 assert.ok(!existsSync(join(d,'.resources-retired')));
});
