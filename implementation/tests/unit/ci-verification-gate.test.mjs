// Synthetic registry/crypto responses exercise the real gate. Real Cosign and
// admission evidence is recorded separately; these tests make no trust claims.
import test from 'node:test';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, writeFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {verifyDelivery} from '../../scripts/ci-verification-gate.mjs';
import {fixture} from '../helpers/registry-fixture.mjs';
const signature = 'https://sigstore.dev/cosign/sign/v1';
const sbom = 'https://cyclonedx.org/bom', provenance = 'https://slsa.dev/provenance/v1';
const results = 'https://tfm-goldenpath.dev/attestations/verification-results/v1';
function setup(t, types = [signature, sbom, provenance]) {
  const directory = mkdtempSync(join(tmpdir(), 'ci-gate-'));
  t.after(() => rmSync(directory, {recursive:true, force:true}));
  const f = fixture({types});
  const calls = [];
  const options = {mode:'local', directory, prefix:'fresh', image:f.image};
  const dependencies = {download:() => f.run(), authenticate:async (_o, b, type) => { calls.push(type); return b; }};
  const run = () => verifyDelivery(options, dependencies);
  const report = () => JSON.parse(readFileSync(join(directory, 'fresh.result.json')));
  return {f, options, dependencies, calls, run, report, directory};
}
test('fresh complete signed candidate passes; each current bundle is authenticated', async t => {
  const f = setup(t);
  assert.equal((await f.run()).status, 'VERIFIED');
  assert.deepEqual([...f.calls].sort(), [signature, sbom, provenance].sort());
  assert.ok(f.f.calls.length > 3);
  await assert.rejects(f.run(), /EEXIST/);
});
for (const authorized of [false, true]) test(`only signature missing, valid attestations cannot substitute (authorized=${authorized})`, async t => {
  const f = setup(t, [sbom, provenance, ...(authorized ? [results] : [])]);
  f.options.phase = authorized ? 'authorized' : 'before-results';
  writeFileSync(join(f.directory, 'image.bundle.json'), 'stale signed artifact');
  writeFileSync(join(f.directory, 'verified-signature.json'), '{"status":"PASS"}');
  writeFileSync(join(f.directory, 'CI-delivery.result.json'), '{"status":"VERIFIED"}');
  assert.equal((await f.run()).status, 'MISSING_IMAGE_SIGNATURE');
  assert.equal(f.report().inventoryComplete, true);
  assert.deepEqual([...f.calls].sort(), [sbom, provenance, ...(authorized ? [results] : [])].sort());
});
for (const fault of ['registry', 'transport', 'malformed', 'digest', 'trust', 'missing-provenance', 'premature-results']) {
  test(`${fault} is an integration failure, never attributable absence`, async t => {
    const f = setup(t, fault === 'missing-provenance' ? [sbom] : fault === 'premature-results' ? [sbom, provenance, results] : [sbom, provenance]);
    if (['registry', 'transport'].includes(fault)) f.dependencies.download = async () => { throw new Error(fault); };
    if (fault === 'malformed') f.f.contents.set(f.f.layerPaths[0], {body:Buffer.from('{}'), type:'application/json'});
    if (fault === 'digest') f.options.image = f.options.image.replace(/a{64}$/, 'b'.repeat(64));
    if (fault === 'trust') f.dependencies.authenticate = () => { throw new Error('unauthorized key'); };
    await assert.rejects(f.run());
    assert.equal(f.report().status, 'INTEGRATION_FAILURE');
  });
}
test('restoration requires a new fetch and new authentication, not a saved acceptance', async t => {
  const f = setup(t);
  await f.run();
  const target = f.f.descriptors.shift();
  f.options.prefix = 'negative';
  assert.equal((await f.run()).status, 'MISSING_IMAGE_SIGNATURE');
  f.f.descriptors.unshift(target);
  f.options.prefix = 'restored';
  assert.equal((await f.run()).status, 'VERIFIED');
  assert.equal(f.calls.length, 8);
});

// Exercise the actual verifier adapter with a synthetic process boundary. This
// checks exact command arguments and content binding, not cryptographic validity.
import {authenticateBundle} from '../../scripts/ci-verification-gate.mjs';
test('gate verifier binds exact bundle, digest and local trust without issuance',t=>{
  const mode='local';
  const f=setup(t);
  const bundle=f.f.bundles[0];
  const options={...f.options,mode,repository:'https://github.com/example/lab',commit:'b'.repeat(40),
    identity:'https://github.com/example/lab/.github/workflows/golden-path.yml@refs/heads/main',ref:'refs/heads/main'};
  writeFileSync(join(f.directory,'fresh.bundle.json'),JSON.stringify(bundle));
  let observed;
  const runner=(command,args)=>{observed={command,args}; return {status:0};};
  const result=authenticateBundle(options,bundle,signature,join(f.directory,'fresh.bundle.json'),join(f.directory,'adapter'),runner);
  assert.equal(result.predicateType,signature);
  assert.equal(observed.command,'cosign');
  const args=observed.args;
  assert.equal(args[0],'verify-blob-attestation');
  assert.equal(args[args.indexOf('--bundle')+1],join(f.directory,'fresh.bundle.json'));
  assert.equal(args[args.indexOf('--digest')+1],f.options.image.split('@sha256:')[1]);
  assert.equal(args[args.indexOf('--type')+1],signature);
  assert.equal(args.includes('--insecure-ignore-tlog'),mode==='local');
  assert.equal(args.includes('--key'),mode==='local');
  assert.throws(()=>authenticateBundle(options,bundle,signature,'fresh',join(f.directory,'rejected'),()=>({status:19})),/Cryptographic verification failed/);
  const wrong={...options,image:options.image.replace(/a{64}$/,'b'.repeat(64))};
  assert.throws(()=>authenticateBundle(wrong,bundle,signature,join(f.directory,'fresh.bundle.json'),join(f.directory,'wrong'),runner),/required digest and type/);
});
test('hosted selection joins the OCI manifest rather than the position of a referrer', async t=>{
  const f=setup(t);
  const snapshot=await f.f.run();
  const expected=snapshot.inventory.artifacts.map(row=>row.bundleDigest);
  snapshot.inventory.artifacts.unshift({kind:'non-sigstore',manifestDigest:'sha256:'+'5'.repeat(64)});
  const observed=[];
  f.options.mode='github';
  f.dependencies.download=()=>snapshot;
  f.dependencies.authenticate=async (options,bundle)=>{observed.push(options.selectedBundleDigest);return bundle;};
  await f.run();
  assert.deepEqual(observed, expected);
  snapshot.inventory.artifacts.push(snapshot.inventory.artifacts[1]);
  f.options.prefix='ambiguous';
  await assert.rejects(f.run(),/manifest/);
});
test('hosted adapter rejects a valid verifier row for an unselected provenance bundle',t=>{
  const f=setup(t), repository='https://github.com/example/lab', ref='refs/heads/main', commit='a'.repeat(40);
  const identity=repository+'/.github/workflows/golden-path.yml@'+ref;
  const name='ghcr.io/example/lab-quotes-node', digest='sha256:'+'c'.repeat(64);
  const options={...f.options,mode:'github',image:name+'@'+digest,repository,commit,identity,ref};
  const file=join(f.directory,'selected.json'), selected=f.f.bundles[0];
  const bytes=Buffer.from(JSON.stringify(selected));writeFileSync(file,bytes);
  options.selectedBundleDigest='sha256:'+createHash('sha256').update(bytes).digest('hex');
  // Synthetic response from a different native attestation; a scoped lookup
  // must not use that row, even though its statement and identity are valid.
  const row={attestation:{bundle:{other:true}},verificationResult:{statement:{
    _type:'https://in-toto.io/Statement/v1',subject:[{name,digest:{sha256:digest.slice(7)}}],
    predicateType:provenance,predicate:{buildDefinition:{buildType:'https://actions.github.io/buildtypes/workflow/v1',
      externalParameters:{workflow:{repository,path:'.github/workflows/golden-path.yml',ref}},
      resolvedDependencies:[{digest:{gitCommit:commit}}]},runDetails:{builder:{id:identity}}}},
    signature:{certificate:{subjectAlternativeName:identity,issuer:'https://token.actions.githubusercontent.com',
      sourceRepositoryURI:repository,sourceRepositoryDigest:commit,sourceRepositoryRef:ref,runnerEnvironment:'github-hosted'}},
    verifiedTimestamps:[{type:'Tlog',timestamp:'2026-09-28T00:00:00Z'}]}};
  const runner=(cmd,args,{stdio})=>{if(cmd==='gh')writeFileSync(stdio[1],JSON.stringify([row]));return {status:0};};
  assert.throws(()=>authenticateBundle(options,selected,provenance,file,join(f.directory,'other-row'),runner));
});
import {spawnSync} from 'node:child_process';
import {resolve} from 'node:path';
test('normal results authorization stops at a failed real gate without invoking signing or promotion',t=>{
  const f=setup(t);
  // Invalid lane forces a deterministic real gate failure before network access.
  writeFileSync(join(f.directory,'state.json'),JSON.stringify({mode:'invalid',imageRepository:'invalid',digest:'sha256:'+'a'.repeat(64)}));
  const source=resolve(import.meta.dirname,'../..');
  const result=spawnSync('bash',['--noprofile','--norc','-c',`
set -Eeuo pipefail
source scripts/lib/attestations.sh
state_dir="$GP_STATE"
cosign() { echo forbidden-signing; return 91; }
attestations_authorize_results
echo forbidden-deployment
`],{cwd:source,env:{...process.env,GP_STATE:f.directory,BASH_ENV:''},encoding:'utf8'});
  assert.equal(result.status,1,result.stderr);
  assert.doesNotMatch(result.stdout,/forbidden/);
  assert.equal(JSON.parse(readFileSync(join(f.directory,'CI-authorization.result.json'))).status,'INTEGRATION_FAILURE');
});

for (const [label,result,kind] of [
  ['rejection',{status:1},'VERIFIER_REJECTION'],
  ['spawn error',{status:null,error:new Error('ENOENT')},'VERIFIER_ERROR'],
  ['signal',{status:null,signal:'SIGTERM'},'VERIFIER_ERROR'],
  ['unexpected exit',{status:2},'VERIFIER_ERROR'],
]) test(`gate retains ${label} diagnostics without classifying F08`,async t=>{
  const f=setup(t);
  f.dependencies.authenticate=(options,bundle,type,file,prefix)=>type===signature ? authenticateBundle(options,bundle,type,file,prefix,()=>result) : bundle;
  await assert.rejects(f.run(),/Cryptographic verification failed/);
  assert.equal(f.report().status,'INTEGRATION_FAILURE');
  assert.deepEqual(f.report().verificationFailure,{predicate:signature,exitStatus:result.status,kind});
  assert.ok(!readFileSync(join(f.directory,'fresh.result.json'),'utf8').includes('CRYPTOGRAPHIC_ALTERATION'));
});
for (const authorized of [false,true]) test(`F05 absence requires authentication of every non-target (${authorized})`,async t=>{
  const f=setup(t,[signature,provenance,...(authorized?[results]:[])]);
  f.options.phase=authorized?'authorized':'before-results';
  writeFileSync(join(f.directory,'sbom.cdx.json'),'original file cannot replace attestation');
  writeFileSync(join(f.directory,'verified-sbom.json'),'{"stale":true}');
  assert.equal((await f.run()).status,'MISSING_SBOM');
  assert.deepEqual([...f.calls].sort(),[signature,provenance,...(authorized?[results]:[])].sort());
});
test('missing SBOM plus another requirement or failed non-target authentication is not F05',async t=>{
  for(const types of [[provenance],[signature]]) {
    const f=setup(t,types); await assert.rejects(f.run()); assert.equal(f.report().status,'INTEGRATION_FAILURE');
  }
  const f=setup(t,[signature,provenance]); f.dependencies.authenticate=()=>{throw new Error('bad key');};
  await assert.rejects(f.run()); assert.equal(f.report().status,'INTEGRATION_FAILURE');
});
test('F06 stops at retrieval mismatch, retaining exact received bytes without reaching target Cosign',async t=>{
  const f=setup(t);
  const foreign=fixture({transform:b=>{
    const s=JSON.parse(Buffer.from(b.dsseEnvelope.payload,'base64'));
    if(s.predicateType===sbom) {s.subject[0].digest.sha256='b'.repeat(64);b.dsseEnvelope.payload=Buffer.from(JSON.stringify(s)).toString('base64');}
    return b;
  }});
  f.dependencies.download=()=>foreign.run();
  await assert.rejects(f.run(),/subject differs/);
  assert.equal(f.calls.length,0);
  const report=f.report(); assert.equal(report.subjectMismatch.predicate,sbom);
  assert.equal(report.subjectMismatch.inventoryComplete,false);
  const received=JSON.parse(readFileSync(join(f.directory,'fresh.subject-mismatch.json')));
  assert.ok(received.received.bundle);assert.equal(received.boundary,'registry-inventory');
});
test('F05 retrieval failure cannot be classified as missing SBOM',async t=>{
  const f=setup(t,[signature,provenance]);f.dependencies.download=()=>{throw new Error('unreadable registry artifact');};
  await assert.rejects(f.run());assert.equal(f.report().status,'INTEGRATION_FAILURE');
});

for (const authorized of [false,true]) test(`F09 only provenance absent with all unrelated evidence authenticated (${authorized})`,async t=>{
  const f=setup(t,[signature,sbom,...(authorized?[results]:[])]);
  f.options.phase=authorized?'authorized':'before-results';
  assert.equal((await f.run()).status,'MISSING_PROVENANCE');
  assert.equal(f.report().predicate,provenance);
  assert.equal(f.report().inventoryComplete,true);
  assert.deepEqual([...f.calls].sort(),[signature,sbom,...(authorized?[results]:[])].sort());
});

for(const fault of ['repository','trust','revision','multiple','malformed','missing-sbom','unrelated-trust']) test(`F10 classification requires isolated authenticated repository mismatch: ${fault}`,async t=>{
  const f=setup(t,fault==='missing-sbom'?[signature,provenance]:undefined);
  f.dependencies.authenticate=(_o,_b,type)=>{
    f.calls.push(type);
    if(fault==='unrelated-trust' && type===sbom) throw new Error('untrusted SBOM');
    if(type===provenance) {
      const e=new Error('synthetic authentication/content failure');
      if(!['trust','malformed'].includes(fault)) e.provenanceFailure={violations:fault==='revision'?['PROVENANCE_REVISION']:fault==='multiple'?['PROVENANCE_REPOSITORY','PROVENANCE_BUILDER']:['PROVENANCE_REPOSITORY']};
      throw e;
    }
    return {};
  };
  if(fault==='repository') {
    assert.equal((await f.run()).status,'PROVENANCE_REPOSITORY_UNAUTHORIZED');
    assert.equal(f.report().provenanceAuthenticated,true);
    assert.deepEqual([...f.calls].sort(),[signature,sbom,provenance].sort());
  } else {
    await assert.rejects(f.run());assert.equal(f.report().status,'INTEGRATION_FAILURE');
  }
});
