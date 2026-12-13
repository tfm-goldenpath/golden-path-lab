import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync, writeFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {validateSelectedHostedResult} from '../../../src/github-attestation.mjs';
import {authenticateBundle} from '../../../src/ci-verification-gate.mjs';

const repository = 'https://github.com/example/lab', ref = 'refs/heads/main';
const path = '.github/workflows/golden-path.yml', commit = 'a'.repeat(40);
const identity = repository + '/' + path + '@' + ref;
const image = 'ghcr.io/example/lab-quotes-node', digest = 'sha256:' + 'b'.repeat(64);
const expected = {repository, commit, image, digest, ref, identity};
const provenance = 'https://slsa.dev/provenance/v1', signature = 'https://sigstore.dev/cosign/sign/v1';
const sbom = 'https://cyclonedx.org/bom', results = 'https://tfm-goldenpath.dev/attestations/verification-results/v1';
const b64 = text => Buffer.from(text).toString('base64');
const hash = data => 'sha256:' + createHash('sha256').update(data).digest('hex');

// Synthetic post-verifier rows and invented material: no signature is exercised here.
function fixture(type = provenance, marker = 'one', modify = () => {}) {
  const predicate = type === provenance ? {
    buildDefinition:{buildType:'https://actions.github.io/buildtypes/workflow/v1',
      externalParameters:{workflow:{repository, path, ref}}, resolvedDependencies:[{uri:'git+'+repository+'@'+ref,digest:{gitCommit:commit}}]},
    runDetails:{builder:{id:identity}},
  } : type === sbom ? {bomFormat:'CycloneDX',specVersion:'1.7',version:1,
    metadata:{component:{name:'synthetic',type:'container'}},components:[{name:'synthetic',type:'library'}]} :
    type === results ? {policyVersion:'golden-path-v1',result:'PASS',source:{repository,commit},
      checks:Object.fromEntries(['unitTests','manifestPolicy','workflowPolicy','vulnerabilityPolicy','signature','sbom','provenance'].map(c=>[c,'PASS']))} : {};
  const statement = {_type:'https://in-toto.io/Statement/v1', predicateType:type,
    subject:[{...(type === signature ? {} : {name:image}), digest:{sha256:digest.slice(7)}}], predicate};
  modify(statement);
  const bundle = {mediaType:'application/vnd.dev.sigstore.bundle.v0.3+json',
    dsseEnvelope:{payloadType:'application/vnd.in-toto+json', payload:b64(JSON.stringify(statement)), signatures:[{sig:b64(marker)}]},
    verificationMaterial:{certificate:{rawBytes:b64('synthetic certificate')}, tlogEntries:[{
      logId:{keyId:b64('id')}, kindVersion:{kind:'dsse',version:'0.0.1'}, integratedTime:'1',
      inclusionProof:{rootHash:b64('root'),treeSize:'1',checkpoint:{envelope:'synthetic checkpoint'}}}]}};
  const verificationResult = {statement,
    signature:{certificate:{subjectAlternativeName:identity, issuer:'https://token.actions.githubusercontent.com',
      sourceRepositoryURI:repository, sourceRepositoryDigest:commit, sourceRepositoryRef:ref, runnerEnvironment:'github-hosted',
      buildSignerURI:identity, buildSignerDigest:commit}},
    verifiedTimestamps:[{type:'Tlog', timestamp:'2026-09-30T00:00:00Z'}]};
  const row = {attestation:{bundle}, verificationResult};
  const bytes = Buffer.from(JSON.stringify(bundle));
  return {row, bytes, bundle, selected:hash(bytes)};
}
function check(f, rows = [f.row], type = provenance) {
  return validateSelectedHostedResult(rows, f.bytes, f.selected, type, expected);
}
test('selects by the complete input, independently of row order, preserving the original byte digest', () => {
  const selected = fixture(), other = fixture(provenance, 'two');
  assert.equal(check(selected, [other.row, selected.row]).matchedResult, 1);
  assert.equal(check(selected, [selected.row, other.row]).matchedResult, 0);
  assert.equal(check(selected).selectedBundleDigest, selected.selected);
  assert.throws(() => check(selected, [other.row]), /exactly one/);
  assert.throws(() => check(selected, [selected.row, selected.row]), /exactly one/);
  assert.throws(() => check({...selected, bytes:Buffer.from(JSON.stringify(selected.bundle, null, 2))}), /descriptor/);
  const contradiction = structuredClone(selected.row);
  contradiction.verificationResult.statement.subject[0].digest.sha256 = 'c'.repeat(64);
  assert.throws(() => check(selected, [contradiction]), /contradicts/);
});
for (const [field, value] of Object.entries({subjectAlternativeName:identity+'-else', issuer:'https://example.invalid',
  sourceRepositoryURI:repository+'-other', sourceRepositoryDigest:'c'.repeat(40), sourceRepositoryRef:'refs/heads/other',
  runnerEnvironment:'self-hosted', buildSignerDigest:'d'.repeat(40), buildSignerURI:identity+'-other'})) {
  test('unselected valid row cannot repair the selected certificate '+field, () => {
    const bad=fixture(), good=fixture(provenance,'two');
    bad.row.verificationResult.signature.certificate[field] = value;
    assert.throws(() => check(bad, [bad.row, good.row]));
    assert.throws(() => check(bad, [good.row, bad.row]));
  });
}
for (const [name, change] of [
  ['foreign subject', s => { s.subject[0].name='ghcr.io/example/something-else'; }],
  ['foreign subject digest', s => { s.subject[0].digest.sha256='f'.repeat(64); }],
  ['ambiguous subject', s => { s.subject.push(structuredClone(s.subject[0])); }],
  ['wrong type', s => { s.predicateType=signature; }],
  ['wrong workflow path', s => { s.predicate.buildDefinition.externalParameters.workflow.path='.github/workflows/other.yml'; }],
  ['wrong workflow ref', s => { s.predicate.buildDefinition.externalParameters.workflow.ref='refs/heads/other'; }],
  ['foreign dependency URI', s => { s.predicate.buildDefinition.resolvedDependencies[0].uri='git+https://github.com/unrelated/project@'+ref; }],
  ['absent dependency URI', s => { delete s.predicate.buildDefinition.resolvedDependencies[0].uri; }],
  ['contradictory dependency', s => { s.predicate.buildDefinition.resolvedDependencies.push({uri:'git+'+repository+'@'+ref,digest:{gitCommit:'c'.repeat(40)}}); }],
  ['wrong source commit', s => { s.predicate.buildDefinition.resolvedDependencies[0].digest.gitCommit='c'.repeat(40); }],
  ['wrong builder', s => { s.predicate.runDetails.builder.id='https://other.invalid/builder'; }],
]) test('rejects selected '+name, () => assert.throws(() => check(fixture(provenance, 'one', change))));
test('rejects absent transparency, local trust and non-observer time', () => {
  for (const change of [m => {delete m.tlogEntries;}, m => {m.publicKey={hint:'key'};delete m.certificate;}]) {
    const f=fixture(); change(f.bundle.verificationMaterial);
    f.bytes=Buffer.from(JSON.stringify(f.bundle)); f.selected=hash(f.bytes);
    assert.throws(() => check(f), /certificate and transparency/);
  }
  for(const time of [[], [{type:'CurrentTime',timestamp:'2026-01-01T00:00:00Z'}], [{type:'Tlog',timestamp:'bad'}]]) {
    const f=fixture(); f.row.verificationResult.verifiedTimestamps=time;
    assert.throws(() => check(f), /signing time/);
  }
});
test('the selected SBOM and results must independently satisfy their content contracts',()=>{
  const badSbom=fixture(sbom, 'one', s=>{delete s.predicate.components;});
  assert.throws(()=>check(badSbom, [fixture(sbom,'good').row,badSbom.row],sbom));
  for (const change of [s=>{delete s.predicate.checks.unitTests;},s=>{s.predicate.result='FAIL';}]) {
    const bad=fixture(results, 'one', change);
    assert.throws(()=>check(bad,[fixture(results,'good').row,bad.row],results));
  }
});
for (const type of [signature, sbom, provenance, results]) test('both official verifiers are required on one selected file: '+type,t => {
  const f=fixture(type), dir=mkdtempSync(join(tmpdir(),'hosted-selection-')); t.after(()=>rmSync(dir,{recursive:true}));
  const file=join(dir,'input.json');writeFileSync(file,f.bytes);
  const calls=[];
  const run=(cmd,args,{stdio})=>{
    calls.push({cmd,args});
    if (cmd==='gh') writeFileSync(stdio[1],JSON.stringify([f.row]));
    return {status:0};
  };
  const options={...expected, mode:'github', image:image+'@'+digest, directory:dir, selectedBundleDigest:f.selected};
  const value=authenticateBundle(options, f.bundle, type, file, join(dir,'selected'),run);
  assert.equal(type===provenance ? value[0].verificationResult.statement.predicateType : value.predicateType,type);
  assert.deepEqual(calls.map(c=>c.cmd),['cosign','gh']);
  for(const c of calls) {
    assert.equal(c.args[c.args.indexOf('--bundle')+1],file);
    assert.ok(!c.args.some(flag=>flag.startsWith('--insecure-ignore') || flag==='--key'));
  }
  for(const [flag,value] of [['--trusted-root',join(dir,'sigstore-trusted-root.json')],['--digest',digest.slice(7)],
    ['--type',type],['--certificate-identity',identity],['--certificate-oidc-issuer','https://token.actions.githubusercontent.com']]) {
    assert.equal(calls[0].args[calls[0].args.indexOf(flag)+1],value);
  }
  assert.equal(calls[1].args[calls[1].args.indexOf('--predicate-type')+1],type);
  assert.ok(calls[1].args.includes('oci://'+options.image));
  assert.ok(!calls[1].args.includes('--bundle-from-oci'));
  for(const [flag,value] of [['--repo','example/lab'],['--source-ref',ref],['--source-digest',commit],
    ['--signer-digest',commit],['--cert-identity',identity],['--cert-oidc-issuer','https://token.actions.githubusercontent.com']]) {
    assert.equal(calls[1].args[calls[1].args.indexOf(flag)+1],value);
  }
  assert.ok(calls[1].args.includes('--deny-self-hosted-runners'));
  for(const failed of ['cosign','gh']) {
    assert.throws(()=>authenticateBundle(options,f.bundle,type,file,join(dir,failed),
      (cmd,args,opts)=>cmd===failed?{status:1}:run(cmd,args,opts)),/Cryptographic verification failed/);
  }
  assert.throws(()=>authenticateBundle({...options,binding:{}},f.bundle,type,file,join(dir,'consumer'),run),/hosted laboratory/);
});

test('neither a different GHCR path nor a changed input between verifiers can supply the selected digest', t => {
  const f=fixture(), dir=mkdtempSync(join(tmpdir(),'hosted-input-'));
  t.after(()=>rmSync(dir,{recursive:true}));
  const file=join(dir,'input.json');
  writeFileSync(file, f.bytes);
  const options={...expected,mode:'github',image:image+'@'+digest,directory:dir,selectedBundleDigest:f.selected};
  const calls=[];
  assert.throws(()=>authenticateBundle(options, f.bundle, provenance, file, join(dir,'changed'), (cmd,args,{stdio})=>{
    calls.push(cmd);
    if (cmd==='cosign') writeFileSync(file, fixture(provenance,'foreign').bytes);
    else {writeFileSync(file, f.bytes); writeFileSync(stdio[1],JSON.stringify([f.row]));}
    return {status:0};
  }), /changed/);
  assert.deepEqual(calls,['cosign']);
  const wrong={...expected,image:'ghcr.io/example/staging'};
  assert.throws(()=>validateSelectedHostedResult([f.row],f.bytes,f.selected,provenance,wrong),/repository/);
});
