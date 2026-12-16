// Synthetic unit fixtures exercise binding/orchestration, not cryptographic validity.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash, generateKeyPairSync} from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {readDeliveryState, prepareDelivery, prepareEnvelopeAuthorization, validateCatalog, EVIDENCE_TYPES} from '../../../src/envelope-authorization.mjs';
import {CHECKS} from '../../../src/contracts.mjs';

const sha = value => createHash('sha256').update(value).digest('hex');
const repository='https://github.com/example/source', commit='a'.repeat(40);
const digest='b'.repeat(64), image=`registry.invalid/service@sha256:${digest}`;
const producer='implementacion/scripts/deliver.sh';
const publicKey=generateKeyPairSync('ec',{namedCurve:'prime256v1'}).publicKey.export({type:'spki',format:'pem'});
const component={type:'application',name:'synthetic-fixture'};
const predicates={
  signature:{},
  sbom:{bomFormat:'CycloneDX',specVersion:'1.7',version:1,metadata:{component},components:[component]},
  provenance:{buildDefinition:{buildType:'https://tfm-goldenpath.dev/buildtypes/local/v1',externalParameters:{workflow:{repository,path:producer}},resolvedDependencies:[{digest:{gitCommit:commit}}]},runDetails:{builder:{id:'https://tfm-goldenpath.dev/builders/local-development'}}},
  results:{policyVersion:'golden-path-v1',source:{repository,commit},result:'PASS',checks:Object.fromEntries(CHECKS.map(k=>[k,'PASS']))},
};
function fixture(t) {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'gp-envelope-unit-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  fs.writeFileSync(path.join(dir,'key.pub'),publicKey);
  fs.writeFileSync(path.join(dir,'root.json'),'{}');
  const configuration={schema:'experimental-envelope-preparation/v1',authority:{name:'local',mode:'local-key',publicKey:'key.pub',trustedRoot:'root.json'},policyVersion:'golden-path-v1',admission:{namespace:'tfm-experimental',context:'unit-fixture'},images:[{image,source:{repository,commit},producer}]};
  const associations={images:[{image,evidence:{}}]};
  const statements={};
  for(const [kind,type] of Object.entries(EVIDENCE_TYPES)) {
    statements[kind]={_type:'https://in-toto.io/Statement/v1',subject:[{name:'synthetic',digest:{sha256:digest}}],predicateType:type,predicate:structuredClone(predicates[kind])};
    const envelope={payloadType:'application/vnd.in-toto+json',payload:Buffer.from(JSON.stringify(statements[kind])).toString('base64'),signatures:[{sig:'c3ludGhldGlj',keyid:''}]};
    fs.writeFileSync(path.join(dir,kind+'.envelope'),JSON.stringify(envelope));
    fs.writeFileSync(path.join(dir,kind+'.bundle'),JSON.stringify({mediaType:'application/vnd.dev.sigstore.bundle.v0.3+json',verificationMaterial:{publicKey:{hint:'synthetic-unit-fixture'}},dsseEnvelope:envelope}));
    associations.images[0].evidence[kind]={bundle:kind+'.bundle',envelope:kind+'.envelope'};
  }
  const cosign=path.join(dir,'synthetic-cosign');
  fs.writeFileSync(cosign,`#!${process.execPath}
import fs from 'node:fs';
const a=process.argv.slice(2);
if(a[0]==='version'){console.log(JSON.stringify({gitVersion:'v3.1.6'}));process.exit(0)}
fs.appendFileSync(${JSON.stringify(path.join(dir,'calls'))},JSON.stringify(a)+'\\n');
process.exit(fs.existsSync(${JSON.stringify(path.join(dir,'verifier-fails'))})?19:0);
`);
  fs.chmodSync(cosign,0o700);
  const options={baseDirectory:dir,workDirectory:dir,cosign};
  return {dir,configuration,associations,statements,options,prepare:()=>prepareEnvelopeAuthorization(Buffer.from(JSON.stringify(configuration)),associations,options)};
}
function changeStatement(f,kind,change) {
  const statement=f.statements[kind];change(statement);
  const bundle=JSON.parse(fs.readFileSync(path.join(f.dir,kind+'.bundle')));
  bundle.dsseEnvelope.payload=Buffer.from(JSON.stringify(statement)).toString('base64');
  fs.writeFileSync(path.join(f.dir,kind+'.bundle'),JSON.stringify(bundle));
  fs.writeFileSync(path.join(f.dir,kind+'.envelope'),JSON.stringify(bundle.dsseEnvelope));
}
const failure = (category,reason) => error => error.category===category && (!reason||error.reason===reason);

test('preparation binds four complete raw envelopes to the same verified bundles and cleans scratch',t=>{
  const f=fixture(t), catalog=f.prepare(), bytes=Buffer.from(JSON.stringify(catalog));
  assert.deepEqual(validateCatalog(bytes,sha(bytes)),catalog);
  assert.equal(catalog.authority.publicKey,publicKey);
  assert.equal(catalog.authority.mode,'local-key');
  for(const kind of Object.keys(EVIDENCE_TYPES)) {
    const e=catalog.images[0].evidence[kind];
    assert.equal(e.envelopeSha256,sha(fs.readFileSync(path.join(f.dir,kind+'.envelope'))));
    assert.equal(e.bundleSha256,sha(fs.readFileSync(path.join(f.dir,kind+'.bundle'))));
    assert.equal(e.statementSha256,sha(Buffer.from(JSON.stringify(f.statements[kind]))));
    assert.equal(e.predicateType,EVIDENCE_TYPES[kind]);
  }
  const calls=fs.readFileSync(path.join(f.dir,'calls'),'utf8').trim().split('\n').map(JSON.parse);
  assert.equal(calls.length,4);
  for(const a of calls) {
    assert.equal(a[0],'verify-blob-attestation');
    assert.equal(a[a.indexOf('--digest')+1],digest);
    assert.equal(a[a.indexOf('--digestAlg')+1],'sha256');
    assert.ok(Object.values(EVIDENCE_TYPES).includes(a[a.indexOf('--type')+1]));
    assert.ok(a.includes('--trusted-root'));
    assert.ok(a.includes('--key'));
    assert.ok(!fs.existsSync(a[a.indexOf('--bundle')+1]));
  }
  assert.ok(!fs.readdirSync(f.dir).some(n=>n.startsWith('.envelope-auth-')));
});

test('repacking changes E while preserving authenticated statement and signatures',t=>{
  const f=fixture(t), first=f.prepare();
  const file=path.join(f.dir,'results.envelope');
  fs.writeFileSync(file,JSON.stringify(JSON.parse(fs.readFileSync(file)),null,2)+'\n');
  const second=f.prepare();
  assert.notEqual(first.images[0].evidence.results.envelopeSha256,second.images[0].evidence.results.envelopeSha256);
  assert.equal(first.images[0].evidence.results.statementSha256,second.images[0].evidence.results.statementSha256);
  const changed=Buffer.from(JSON.stringify(second));
  assert.throws(()=>validateCatalog(changed,sha(JSON.stringify(first))),failure('CONFIGURATION_ERROR','CATALOG_DIGEST_MISMATCH'));
});

for(const field of ['payload','payloadType','signatures']) test(`envelope ${field} must match its canonical bundle`,t=>{
  const f=fixture(t), file=path.join(f.dir,'results.envelope'), envelope=JSON.parse(fs.readFileSync(file));
  envelope[field]=field==='signatures'?[{sig:'b3RoZXI=',keyid:''}]:field==='payload'?Buffer.from('{}').toString('base64'):'text/plain';
  fs.writeFileSync(file,JSON.stringify(envelope));
  assert.throws(f.prepare,failure('POLICY_REJECTED'));
});

test('unsigned extra envelope fields cannot carry alternate identity claims',t=>{
  const f=fixture(t), file=path.join(f.dir,'results.envelope'), e=JSON.parse(fs.readFileSync(file));
  e.declaredDigest=sha('unrelated');fs.writeFileSync(file,JSON.stringify(e));
  assert.throws(f.prepare,failure('POLICY_REJECTED'));
});

for(const kind of Object.keys(predicates)) test(`each independent ${kind} association is mandatory`,t=>{
  const f=fixture(t);delete f.associations.images[0].evidence[kind];
  assert.throws(f.prepare,failure('CONFIGURATION_ERROR'));
  assert.ok(!fs.existsSync(path.join(f.dir,'calls')));
});

for(const [label,kind,mutate] of [
  ['wrong image','signature',s=>s.subject[0].digest.sha256='c'.repeat(64)],
  ['mixed image subjects','results',s=>s.subject.push({digest:{sha256:'c'.repeat(64)}})],
  ['other predicate cannot replace sign/v1','signature',s=>s.predicateType=EVIDENCE_TYPES.results],
  ['results FAIL','results',s=>s.predicate.result='FAIL'],
  ['missing seventh check','results',s=>delete s.predicate.checks.provenance],
  ['wrong source','results',s=>s.predicate.source.commit='d'.repeat(40)],
  ['wrong provenance builder','provenance',s=>s.predicate.runDetails.builder.id='https://example.invalid/builder'],
  ['wrong provenance producer','provenance',s=>s.predicate.buildDefinition.externalParameters.workflow.path='other'],
  ['incomplete SBOM','sbom',s=>s.predicate.components=[]],
]) test(label+' is rejected from the selected object',t=>{
  const f=fixture(t);changeStatement(f,kind,mutate);
  assert.throws(f.prepare,failure('POLICY_REJECTED'));
});

test('official verification failure preserves integration-error classification and retires scratch',t=>{
  const f=fixture(t);fs.writeFileSync(path.join(f.dir,'verifier-fails'),'');
  assert.throws(f.prepare,failure('INTEGRATION_ERROR','AUTHENTICATION_NOT_ESTABLISHED'));
  assert.ok(!fs.readdirSync(f.dir).some(n=>n.startsWith('.envelope-auth-')));
});

for(const mutate of [c=>delete c.admission.context,c=>c.authority.mode='github',c=>c.policyVersion='other',c=>c.images.push(structuredClone(c.images[0])),c=>c.workloadSelectedHashes={}]) test('incomplete or unsupported trusted configuration fails before authentication',t=>{
  const f=fixture(t);mutate(f.configuration);
  assert.throws(f.prepare,failure('CONFIGURATION_ERROR'));
  assert.ok(!fs.existsSync(path.join(f.dir,'calls')));
});

test('catalog requires its independent expected digest and validates schema after digest',t=>{
  const f=fixture(t),catalog=f.prepare();
  assert.throws(()=>validateCatalog(JSON.stringify(catalog)),failure('CONFIGURATION_ERROR'));
  catalog.images[0].evidence.signature.predicateType=EVIDENCE_TYPES.sbom;
  const bytes=JSON.stringify(catalog);
  assert.throws(()=>validateCatalog(bytes,sha(bytes)),failure('CONFIGURATION_ERROR'));
});

test('symlinks and oversized functional inputs fail closed',t=>{
  const f=fixture(t), target=path.join(f.dir,'results.bundle');
  fs.renameSync(target,target+'.original');fs.symlinkSync(target+'.original',target);
  assert.throws(f.prepare,failure('INTEGRATION_ERROR'));
  fs.unlinkSync(target);fs.writeFileSync(target,Buffer.alloc(16*1024*1024+1));
  assert.throws(f.prepare,failure('INTEGRATION_ERROR'));
});

test('CLI refuses output overwrite and emits only a safe error summary',t=>{
  const f=fixture(t), script=fileURLToPath(new URL('../../../src/envelope-authorization.mjs',import.meta.url));
  for(const [name,value] of [['config.json',f.configuration],['associations.json',f.associations]]) fs.writeFileSync(path.join(f.dir,name),JSON.stringify(value));
  fs.writeFileSync(path.join(f.dir,'catalog.json'),'keep');
  const run=spawnSync(process.execPath,[script,'prepare','config.json','associations.json','catalog.json'],{cwd:f.dir,env:{...process.env,COSIGN_BIN:f.options.cosign},encoding:'utf8'});
  assert.equal(run.status,1);assert.equal(fs.readFileSync(path.join(f.dir,'catalog.json'),'utf8'),'keep');
  assert.match(run.stderr,/CONFIGURATION_ERROR/);assert.doesNotMatch(run.stderr,/Error:|at file:|BEGIN PUBLIC KEY/);
});

test('Node and Java consumer binding is checked inside the selected provenance and results',t=>{
  const f=fixture(t);
  for(const profile of ['node-http-consumer/v1','java-http-consumer/v1']) {
    const binding={profile,producer:'bin/deliver:'+profile,engineRepository:'https://github.com/tfm-goldenpath/golden-path-lab',engineCommit:'d'.repeat(40),engineSnapshot:'e'.repeat(64),configurationSha256:'f'.repeat(64),consumerSnapshot:'1'.repeat(64)};
    f.configuration.images[0].producer=binding.producer;f.configuration.images[0].consumerBinding=binding;
    changeStatement(f,'provenance',s=>{s.predicate.buildDefinition.externalParameters.workflow.path=binding.producer;s.predicate.buildDefinition.externalParameters.goldenPath=structuredClone(binding);});
    changeStatement(f,'results',s=>s.predicate.goldenPath=structuredClone(binding));
    assert.deepEqual(f.prepare().images[0].consumerBinding,binding);
    changeStatement(f,'results',s=>s.predicate.goldenPath.configurationSha256='2'.repeat(64));
    assert.throws(f.prepare,failure('POLICY_REJECTED'));
  }
});

test('a different pinned-tool version is an integration error before authentication',t=>{
  const f=fixture(t);fs.writeFileSync(f.options.cosign,fs.readFileSync(f.options.cosign,'utf8').replace('v3.1.6','v9.0.0'));
  assert.throws(f.prepare,failure('INTEGRATION_ERROR','PINNED_COSIGN_UNAVAILABLE'));
  assert.ok(!fs.existsSync(path.join(f.dir,'calls')));
});

test('canonical source replacement during authentication cannot alter selected snapshot',t=>{
  const f=fixture(t), before=f.prepare(), original=path.join(f.dir,'results.bundle');
  const script=fs.readFileSync(f.options.cosign,'utf8');
  fs.writeFileSync(f.options.cosign,script.replace("const a=process.argv.slice(2);",`const a=process.argv.slice(2);if(a[0]==='verify-blob-attestation')fs.writeFileSync(${JSON.stringify(original)},'{}');`));
  const after=f.prepare();
  assert.deepEqual(after.images[0].evidence,before.images[0].evidence);
});

// A receipt fixture is deliberately synthetic: it tests reuse of the production
// receipt contract, never claims real checks, cryptography or a delivery run.
function deliveryFixture(t) {
  const f=fixture(t), privateDirectory=path.join(f.dir,'private');fs.mkdirSync(privateDirectory,{mode:0o700});
  const files=[{path:'synthetic-input',mode:'644',sha256:'1'.repeat(64)}];
  const sourceSnapshot=sha(JSON.stringify(files));
  const source={repository,commit,snapshot:sourceSnapshot};
  const configuration={schema:'legitimate-delivery/v1',profile:'delivery-v1',mode:'local',producer,source};
  const configurationBytes=JSON.stringify(configuration);
  const state={profile:'delivery-v1',mode:'local',identity:'local-development-key',private:privateDirectory,sourceRepository:repository,sourceCommit:commit,sourceSnapshot,producer,imageRepository:image.split('@')[0],digest:'sha256:'+digest,configurationSha256:sha(configurationBytes),trustPublicKeySha256:sha(publicKey)};
  const steps={};
  const originals={unitTests:'unit-tests.log',manifestPolicy:'manifest-policy.json',workflowPolicy:'workflow-policy.json',vulnerabilityPolicy:'vulnerability-policy.json',signature:'verified-signature.json',sbom:'verified-sbom.json',provenance:'verified-provenance.json'};
  const receipt={status:'PASS',sourceCommit:commit,sourceSnapshot,image,evidence:{}};
  for(const [check,file] of Object.entries(originals)) {
    fs.writeFileSync(path.join(f.dir,file),'synthetic-unit-fixture');
    const stage=['signature','sbom','provenance'].includes(check)?'evidence':check;
    steps[stage]??=structuredClone(receipt);steps[stage].evidence[check]=sha('synthetic-unit-fixture');
  }
  steps.sourceRecheck=structuredClone(receipt);steps.authorization=structuredClone(receipt);
  for(const [name,value] of [['state.json',state],['source-inputs.json',{schema:'legitimate-delivery-source/v1',sha256:sourceSnapshot,files}],['delivery-steps.json',steps],['CI-authorization.result.json',{status:'VERIFIED',image,phase:'before-results'}],['evidence-lifecycle.json',{schema:'evidence-lifecycle/v1',mode:'development',stateDirectory:f.dir,privateDirectory}]]) fs.writeFileSync(path.join(f.dir,name),JSON.stringify(value));
  fs.writeFileSync(path.join(f.dir,'delivery-config.json'),configurationBytes);
  fs.copyFileSync(path.join(f.dir,'key.pub'),path.join(f.dir,'development-public-key.pem'));
  fs.copyFileSync(path.join(f.dir,'root.json'),path.join(f.dir,'local-trusted-root.json'));
  for(const kind of Object.keys(EVIDENCE_TYPES)) fs.copyFileSync(path.join(f.dir,kind+'.bundle'),path.join(f.dir,(kind==='signature'?'image':kind)+'.bundle.json'));
  return {...f,state,steps,workPrivate:path.join(privateDirectory,'preparation'),output:path.join(f.dir,'catalog.json')};
}

test('delivery adapter reuses issued originals and receipts without signing or issuing results',async t=>{
  const {prepareDelivery}=await import('../../../src/envelope-authorization.mjs');
  const f=deliveryFixture(t), before=fs.readFileSync(path.join(f.dir,'results.bundle.json'));
  const summary=prepareDelivery(f.dir,f.workPrivate,f.output,'tfm-experimental','fixture-delivery',{cosign:f.options.cosign});
  const catalog=validateCatalog(fs.readFileSync(f.output),summary.catalogSha256);
  assert.equal(catalog.images[0].deliveryConfigurationSha256,f.state.configurationSha256);
  assert.equal(catalog.images[0].source.snapshot,f.state.sourceSnapshot);
  assert.deepEqual(fs.readFileSync(path.join(f.dir,'results.bundle.json')),before);
  for(const kind of Object.keys(EVIDENCE_TYPES)) assert.equal(sha(fs.readFileSync(summary.envelopes[kind])),catalog.images[0].evidence[kind].envelopeSha256);
  assert.deepEqual(fs.readdirSync(f.workPrivate).sort(),Object.keys(EVIDENCE_TYPES).map(k=>k+'.envelope.json').sort());
});

for(const [label,mutate] of [
  ['failed check',f=>{f.steps.unitTests.status='ERROR';fs.writeFileSync(path.join(f.dir,'delivery-steps.json'),JSON.stringify(f.steps));}],
  ['unfinished authorization',f=>{f.steps.authorization.status='RUNNING';fs.writeFileSync(path.join(f.dir,'delivery-steps.json'),JSON.stringify(f.steps));}],
  ['changed source',f=>fs.writeFileSync(path.join(f.dir,'source-inputs.json'),'{}')],
  ['changed configuration',f=>fs.appendFileSync(path.join(f.dir,'delivery-config.json'),' ')],
  ['wrong authority',f=>{f.state.trustPublicKeySha256='2'.repeat(64);fs.writeFileSync(path.join(f.dir,'state.json'),JSON.stringify(f.state));}],
  ['candidate mode',f=>{const p=path.join(f.dir,'evidence-lifecycle.json'),v=JSON.parse(fs.readFileSync(p));v.mode='candidate';fs.writeFileSync(p,JSON.stringify(v));}],
]) test('delivery adapter refuses '+label,async t=>{
  const {prepareDelivery}=await import('../../../src/envelope-authorization.mjs');
  const f=deliveryFixture(t);mutate(f);
  assert.throws(()=>prepareDelivery(f.dir,f.workPrivate,f.output,'tfm-experimental','fixture-delivery',{cosign:f.options.cosign}),failure('CONFIGURATION_ERROR'));
  assert.ok(!fs.existsSync(f.workPrivate));assert.ok(!fs.existsSync(f.output));
});

test('delivery authentication failure leaves no prepared catalog or derived envelopes',async t=>{
  const {prepareDelivery}=await import('../../../src/envelope-authorization.mjs');
  const f=deliveryFixture(t);fs.writeFileSync(path.join(f.dir,'verifier-fails'),'');
  assert.throws(()=>prepareDelivery(f.dir,f.workPrivate,f.output,'tfm-experimental','fixture-delivery',{cosign:f.options.cosign}),failure('INTEGRATION_ERROR'));
  assert.ok(!fs.existsSync(f.workPrivate));assert.ok(!fs.existsSync(f.output));
  assert.ok(fs.existsSync(path.join(f.dir,'results.bundle.json')));
});

test('parent symlink and missing bundle are input errors, not evidence absence',t=>{
  const f=fixture(t), link=path.join(f.dir,'alias');fs.symlinkSync(f.dir,link);
  f.associations.images[0].evidence.signature.bundle='alias/signature.bundle';
  assert.throws(f.prepare,failure('INTEGRATION_ERROR','INPUT_SYMLINK_PARENT'));
  f.associations.images[0].evidence.signature.bundle='missing.bundle';
  assert.throws(f.prepare,failure('INTEGRATION_ERROR','INPUT_UNAVAILABLE'));
});

test('re-signing the same payload changes envelope identity without changing statement identity',t=>{
  const f=fixture(t), before=f.prepare(), file=path.join(f.dir,'signature.bundle'), bundle=JSON.parse(fs.readFileSync(file));
  bundle.dsseEnvelope.signatures[0].sig='YW5vdGhlci1zeW50aGV0aWMtc2lnbmF0dXJl';
  fs.writeFileSync(file,JSON.stringify(bundle));fs.writeFileSync(path.join(f.dir,'signature.envelope'),JSON.stringify(bundle.dsseEnvelope));
  const after=f.prepare();
  assert.equal(after.images[0].evidence.signature.statementSha256,before.images[0].evidence.signature.statementSha256);
  assert.notEqual(after.images[0].evidence.signature.envelopeSha256,before.images[0].evidence.signature.envelopeSha256);
});

function consumerDelivery(t) {
  const f=deliveryFixture(t), engineFiles=[{path:'synthetic-engine-input',mode:'644',sha256:'3'.repeat(64)}];
  const consumerConfig='{"synthetic":"consumer configuration fixture"}';
  const binding={profile:'node-http-consumer/v1',producer:'bin/deliver:node-http-consumer/v1',engineRepository:'https://github.com/tfm-goldenpath/golden-path-lab',engineCommit:'d'.repeat(40),engineSnapshot:sha(JSON.stringify(engineFiles)),configurationSha256:sha(consumerConfig),consumerSnapshot:f.state.sourceSnapshot};
  const delivery={schema:'legitimate-consumer-delivery/v1',profile:'consumer-v1',binding};
  Object.assign(f.state,{profile:'consumer-v1',producer:binding.producer,consumerBinding:binding,configurationSha256:sha(JSON.stringify(delivery))});
  for(const [name,value] of [['state.json',f.state],['delivery-config.json',delivery],['engine-inputs.json',{sha256:binding.engineSnapshot,files:engineFiles}]]) fs.writeFileSync(path.join(f.dir,name),JSON.stringify(value));
  fs.writeFileSync(path.join(f.dir,'consumer-config.json'),consumerConfig);
  changeStatement(f,'provenance',s=>{s.predicate.buildDefinition.externalParameters.workflow.path=binding.producer;s.predicate.buildDefinition.externalParameters.goldenPath=binding;});
  changeStatement(f,'results',s=>s.predicate.goldenPath=binding);
  for(const kind of ['provenance','results']) fs.copyFileSync(path.join(f.dir,kind+'.bundle'),path.join(f.dir,kind+'.bundle.json'));
  return f;
}

test('delivery adapter preserves the existing independent Node configuration binding', t => {
  const f = consumerDelivery(t);
  const binding = f.state.consumerBinding;
  const summary=prepareDelivery(f.dir,f.workPrivate,f.output,'tfm-experimental','fixture-consumer',{cosign:f.options.cosign});
  const catalog=validateCatalog(fs.readFileSync(f.output),summary.catalogSha256);
  assert.deepEqual(catalog.images[0].consumerBinding,binding);
});


test('native admission applies the prepared references and restricted runtime to the exact namespace',async t=>{
  const {renderRuntime}=await import('../../../src/envelope-runtime.mjs');
  const prepared=fixture(t).prepare(),bytes=Buffer.from(JSON.stringify(prepared));
  const {items}=renderRuntime(bytes,sha(bytes));
  assert.equal(items.length,6);
  for (const resource of ['pods','deployments','pods/ephemeralcontainers']) {
    const policy=items.find(item=>item.spec.matchConstraints?.resourceRules[0].resources.includes(resource));
    const binding=items.find(item=>item.spec.policyName===policy.metadata.name);
    assert.deepEqual(binding.spec.validationActions,['Deny']);
    assert.equal(policy.spec.failurePolicy,'Fail');
    assert.deepEqual(policy.spec.matchConstraints.namespaceSelector,binding.spec.matchResources.namespaceSelector);
    assert.equal(binding.spec.matchResources.namespaceSelector.matchLabels['kubernetes.io/metadata.name'],prepared.admission.namespace);
    const rules=policy.spec.validations.map(r=>r.expression).join(' ');
    if (resource.includes('/')) assert.equal(rules,'false');
    else {
      assert.ok(rules.includes(prepared.images[0].image));
      for(const field of ['hostPID','hostIPC','hostNetwork','initContainers','ephemeralContainers','hostPath','seccompProfile','capabilities','readOnlyRootFilesystem']) assert.ok(rules.includes(field),field);
    }
  }
  assert.throws(()=>renderRuntime(bytes,'0'.repeat(64)),failure('CONFIGURATION_ERROR','CATALOG_DIGEST_MISMATCH'));
});

// Two synthetic deliveries under one supervisor. The second state has no
// independent cleanup rights and reuses neither signatures nor check receipts.
function pair(t) {
  const f = consumerDelivery(t);
  const second = path.join(f.dir, 'replacement');
  const write = (dir, name, value) => fs.writeFileSync(path.join(dir, name), JSON.stringify(value));
  const read = (dir, name) => JSON.parse(fs.readFileSync(path.join(dir, name)));
  const context = 'tfm-delivery-' + '1'.repeat(32);
  const registry = 'tfm-zot-' + context.slice(4);
  Object.assign(f.state, {cluster:context, registry, registryNetwork:'kind', ownedContainers:{[registry]:'2'.repeat(64)},
    vulnerabilityDatabase:path.join(f.dir, 'database')});
  write(f.dir, 'state.json', f.state);
  write(f.dir, 'database-identity.json', {sha256:{'trivy.db':sha('database')}});
  write(f.dir, 'evidence-lifecycle.json', {...read(f.dir, 'evidence-lifecycle.json'), runId:context.slice(4)});
  fs.mkdirSync(second, {mode:0o700});
  const newCommit = '9'.repeat(40);
  const newDigest = '8'.repeat(64);
  const files = [{path:'synthetic-input',mode:'644',sha256:sha('new revision')}];
  const snapshot = sha(JSON.stringify(files));
  const binding = {...f.state.consumerBinding, consumerSnapshot:snapshot};
  const delivery = {...read(f.dir,'delivery-config.json'), binding};
  write(second,'delivery-config.json',delivery);
  write(second,'source-inputs.json',{files,sha256:snapshot});
  const state = {...f.state, sourceCommit:newCommit, sourceSnapshot:snapshot, consumerBinding:binding,
    digest:'sha256:'+newDigest, configurationSha256:sha(JSON.stringify(delivery))};
  write(second,'state.json',state);
  const updatedImage = state.imageRepository + '@' + state.digest;
  for (const step of Object.values(f.steps)) Object.assign(step,{image:updatedImage,sourceCommit:newCommit,sourceSnapshot:snapshot});
  write(second,'delivery-steps.json',f.steps);
  write(second,'CI-authorization.result.json',{status:'VERIFIED',image:updatedImage,phase:'before-results'});
  for (const name of ['engine-inputs.json','consumer-config.json','development-public-key.pem','local-trusted-root.json',
    'database-identity.json','unit-tests.log','workflow-policy.json','vulnerability-policy.json','manifest-policy.json',
    'verified-signature.json','verified-sbom.json','verified-provenance.json']) {
    fs.copyFileSync(path.join(f.dir,name),path.join(second,name));
  }
  for (const kind of Object.keys(EVIDENCE_TYPES)) {
    const name = (kind === 'signature' ? 'image' : kind) + '.bundle.json';
    const bundle = read(f.dir,name);
    const statement = JSON.parse(Buffer.from(bundle.dsseEnvelope.payload,'base64'));
    statement.subject[0].digest.sha256 = newDigest;
    if (kind === 'provenance') {
      statement.predicate.buildDefinition.resolvedDependencies[0].digest.gitCommit = newCommit;
      statement.predicate.buildDefinition.externalParameters.goldenPath = binding;
    }
    if (kind === 'results') Object.assign(statement.predicate, {source:{repository,commit:newCommit}, goldenPath:binding});
    bundle.dsseEnvelope.payload = Buffer.from(JSON.stringify(statement)).toString('base64');
    write(second,name,bundle);
  }
  return {...f,second,updatedImage,secondState:state,
    preparePair:()=>prepareDelivery(f.dir,f.workPrivate,f.output,'tfm-golden',context,{cosign:f.options.cosign,replacement:true})};
}

test('two authorized revisions produce one complete catalog with eight independent envelopes', t => {
  const f = pair(t);
  const summary = f.preparePair();
  const catalog = validateCatalog(fs.readFileSync(f.output),summary.catalogSha256);
  assert.deepEqual(catalog.images.map(e=>e.image),[image,f.updatedImage]);
  assert.equal(new Set(catalog.images.flatMap(e=>Object.values(e.evidence).map(v=>v.envelopeSha256))).size,8);
  assert.equal(catalog.images[1].source.commit,f.secondState.sourceCommit);
});

for (const [label, change] of [
  ['foreign receipt', f=>f.secondState.private='/elsewhere'],
  ['duplicate digest', f=>f.secondState.digest=f.state.digest],
  ['foreign cluster', f=>f.secondState.cluster='other'],
  ['different registry receipt', f=>f.secondState.ownedContainers={}],
  ['changed database', f=>fs.writeFileSync(path.join(f.second,'database-identity.json'),'{}')],
  ['missing signature', f=>fs.unlinkSync(path.join(f.second,'image.bundle.json'))],
  ['SBOM in signature slot', f=>fs.copyFileSync(path.join(f.second,'sbom.bundle.json'),path.join(f.second,'image.bundle.json'))],
  ['crossed results', f=>fs.copyFileSync(path.join(f.dir,'results.bundle.json'),path.join(f.second,'results.bundle.json'))],
]) test('replacement rejects ' + label + ' before catalog publication', t => {
  const f = pair(t);
  change(f);
  fs.writeFileSync(path.join(f.second,'state.json'),JSON.stringify(f.secondState));
  assert.throws(f.preparePair);
  assert.ok(!fs.existsSync(f.output) && !fs.existsSync(f.workPrivate));
});

test('both delivery states share a bounded read budget before authorization',t=>{
  const f=pair(t), budget={used:0};
  assert.deepEqual(readDeliveryState(f.dir,budget),f.state);
  assert.deepEqual(readDeliveryState(f.second,budget),f.secondState);
  const bytes=budget.used;
  assert.ok(bytes>0 && bytes<2*1024*1024);
  budget.used=128*1024*1024-bytes+1;
  assert.throws(()=>prepareDelivery(f.dir,f.workPrivate,f.output,'tfm-golden',f.state.cluster,
    {replacement:true,budget,cosign:f.options.cosign}),failure('INTEGRATION_ERROR','INPUT_BUDGET_EXCEEDED'));
  assert.ok(!fs.existsSync(f.output) && !fs.existsSync(f.workPrivate));
});

for(const [label,change] of [
  ['missing',file=>fs.unlinkSync(file)],
  ['empty',file=>fs.writeFileSync(file,'')],
  ['truncated',file=>fs.writeFileSync(file,'{"identity":')],
  ['incomplete',file=>fs.writeFileSync(file,'{}')],
  ['oversized',file=>fs.truncateSync(file,1024*1024+1)],
  ['directory',file=>{fs.unlinkSync(file);fs.mkdirSync(file);}],
  ['symlink',file=>{fs.renameSync(file,file+'.orig');fs.symlinkSync(file+'.orig',file);}],
  ['linked parent',(_,f)=>{fs.renameSync(f.second,f.second+'.orig');fs.symlinkSync(f.second+'.orig',f.second);}],
  ['hard link',file=>fs.linkSync(file,file+'.link')],
]) test('no authorization for '+label+' replacement state or implicit downgrade to one image',t=>{
  const f=pair(t);
  change(path.join(f.second,'state.json'),f);
  assert.throws(f.preparePair);
  assert.throws(()=>prepareDelivery(f.dir,f.workPrivate,f.output,'tfm-golden',f.state.cluster),
    failure('CONFIGURATION_ERROR','INCOMPLETE_REPLACEMENT'));
  assert.ok(!fs.existsSync(f.output) && !fs.existsSync(f.workPrivate) && !fs.existsSync(path.join(f.dir,'calls')));
});

test('same-byte replacement during a read closes the descriptor and invalidates the operation',t=>{
  const f=pair(t), file=path.join(f.second,'state.json');
  fs.copyFileSync(file,file+'.next');
  const read=fs.readSync;
  let descriptor;
  t.mock.method(fs,'readSync',function(fd,...args) {
    const n=read(fd,...args);
    if(descriptor===undefined) {
      descriptor=fd;
      fs.renameSync(file+'.next',file);
    }
    return n;
  });
  assert.throws(()=>readDeliveryState(f.second,{used:0}),failure('INTEGRATION_ERROR','INPUT_CHANGED'));
  assert.throws(()=>fs.fstatSync(descriptor),{code:'EBADF'});
  assert.ok(!fs.existsSync(f.output));
});

test('state replacement after selecting I1 aborts the complete catalog and retires staged files',t=>{
  const f=pair(t),file=path.join(f.second,'state.json');
  const original=fs.writeFileSync;
  t.mock.method(fs,'writeFileSync',(name,...args)=>{
    original(name,...args);
    if(name===path.join(f.workPrivate,'results.envelope.json')) {
      fs.copyFileSync(file,file+'.next');
      fs.renameSync(file+'.next',file);
    }
  });
  assert.throws(f.preparePair,failure('INTEGRATION_ERROR','INPUT_CHANGED'));
  assert.ok(!fs.existsSync(f.output) && !fs.existsSync(f.workPrivate));
});
