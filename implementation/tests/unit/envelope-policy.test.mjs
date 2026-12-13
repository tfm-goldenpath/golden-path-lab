import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash, generateKeyPairSync} from 'node:crypto';
import {mkdtempSync, writeFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import {CHECKS} from '../../../src/contracts.mjs';
import {EVIDENCE_TYPES} from '../../../src/envelope-authorization.mjs';
import {renderEnvelopePolicy} from '../../../src/envelope-policy.mjs';

const hash = data => createHash('sha256').update(data).digest('hex');
const digest = '3'.repeat(64);
const image = '127.0.0.1:5000/example@sha256:' + digest;
const source = {repository:'https://example.invalid/fixture', commit:'a'.repeat(40)};
const producer = 'implementacion/scripts/deliver.sh';
const evidence = Object.fromEntries(Object.entries(EVIDENCE_TYPES).map(([kind, predicateType]) =>
  [kind, {predicateType, envelopeSha256:hash(kind), bundleSha256:hash(kind+'-bundle'), statementSha256:hash(kind+'-statement')}]));
const publicKey = generateKeyPairSync('ec', {namedCurve:'prime256v1'}).publicKey.export({format:'pem', type:'spki'});
const catalog = Buffer.from(JSON.stringify({
  schema:'experimental-envelope-authorization/v1', representation:'oci-dsse-envelope-blob/v1',
  policyVersion:'golden-path-v1', configurationSha256:hash('synthetic configuration'),
  authority:{name:'local', mode:'local-key', publicKey, publicKeySha256:hash(publicKey),
    trustedRootSha256:hash('synthetic root'), transparency:'not-required-local-experimental'},
  admission:{namespace:'tfm-experimental', context:'fixture'}, images:[{image, source, producer, evidence}],
}));
const policy = renderEnvelopePolicy(catalog, hash(catalog), image).spec;

// Execute the generated Rego on typed synthetic inputs. These are policy tests,
// with no signatures, registry or admission claims.
function evaluate(t, program, accept, reject) {
  const dir = mkdtempSync(join(tmpdir(), 'gp-envelope-rego-'));
  t.after(() => rmSync(dir, {recursive:true, force:true}));
  writeFileSync(join(dir,'policy.rego'), program);
  const assertions = ['package sigstore', ...[...accept, ...reject].map((input,i) =>
    `test_case_${i} { ${i < accept.length ? '' : 'not '}isCompliant with input as ${JSON.stringify(input)} }`)];
  writeFileSync(join(dir,'policy_test.rego'), assertions.join('\n') + '\n');
  execFileSync('conftest', ['verify','--rego-version','v0','--policy',dir], {stdio:'pipe'});
}

test('only the prepared image and catalog digest may select a policy', () => {
  assert.deepEqual(policy.images,[{glob:image}]);
  assert.throws(() => renderEnvelopePolicy(catalog,hash(catalog),image.replace(digest,'9'.repeat(64))), /absent/);
  assert.throws(() => renderEnvelopePolicy(catalog,'0'.repeat(64),image), /CATALOG_DIGEST/);
  assert.equal(policy.mode,'enforce');
  assert.equal(policy.authorities[0].key.data,publicKey);
});

test('each internal policy evaluates one complete statement from its own predicate type', t => {
  const component = {name:'fixture',type:'application'};
  const predicates = {
    signature:{},
    sbom:{bomFormat:'CycloneDX',specVersion:'1.7',version:1,metadata:{component},components:[component]},
    provenance:{buildDefinition:{buildType:'https://tfm-goldenpath.dev/buildtypes/local/v1',
      externalParameters:{workflow:{repository:source.repository,path:producer}},resolvedDependencies:[{digest:{gitCommit:source.commit}}]},
      runDetails:{builder:{id:'https://tfm-goldenpath.dev/builders/local-development'}}},
    results:{source,result:'PASS',policyVersion:'golden-path-v1',checks:Object.fromEntries(CHECKS.map(k=>[k,'PASS']))},
  };
  for (const {name,predicateType,policy:inner} of policy.authorities[0].attestations) {
    const statement={subject:[{digest:{sha256:digest}}],predicateType,predicate:predicates[name]};
    const invalid=[{...statement,predicateType:'https://example.invalid/other'},
      {...statement,subject:[...statement.subject, {digest:{sha256:'5'.repeat(64)}}]}];
    if (name==='sbom') invalid.push({...statement,predicate:{...statement.predicate,components:[{}]}});
    if (name==='provenance') invalid.push({...statement,predicate:{...statement.predicate,runDetails:{builder:{id:'other'}}}});
    if (name==='results') for (const k of CHECKS) {
      invalid.push({...statement,predicate:{...statement.predicate,checks:{...statement.predicate.checks,[k]:'FAIL'}}});
    }
    evaluate(t,inner.data,[statement],invalid);
  }
});

test('outer policy requires the four independently authorized blob digests', t => {
  const candidates = Object.fromEntries(Object.entries(evidence).map(([kind,e]) => [kind,[{digest:'sha256:'+e.envelopeSha256}]]));
  const result = attestations => ({authorityMatches:{trusted:{attestations}}});
  evaluate(t,policy.policy.data,[result(candidates),result({...candidates,results:[{digest:'sha256:'+hash('unselected')},...candidates.results]})],
    Object.keys(candidates).map(kind => result({...candidates,[kind]:[{digest:'sha256:'+hash('another')}]})));
});
