import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import test from 'node:test';
import {CHECKS, RESULTS_TYPE} from '../../../src/contracts.mjs';
import {authenticationManifests, corruptSignature, syntheticFail} from '../integration/experimental-envelope-authentication.mjs';

const digest = value => createHash('sha256').update(value).digest('hex');
test('synthetic conflict retains the original subject, source, and six independent check values', () => {
  const checks = Object.fromEntries(CHECKS.map(name => [name,'PASS']));
  const original = {subject:[{name:'unit-fixture'}], predicateType:RESULTS_TYPE, predicate:{result:'PASS',source:{commit:'test'},checks}};
  const text = JSON.stringify(original);
  const changed = JSON.parse(syntheticFail(Buffer.from(text)));
  assert.deepEqual(changed, {...original, predicate:{...original.predicate, result:'FAIL', checks:{...checks, unitTests:'FAIL'}}});
  assert.equal(JSON.stringify(original), text);
  delete checks.sbom;
  assert.throws(() => syntheticFail(JSON.stringify(original)), /seven authorized checks/);
});

test('corrupt signature changes exactly one bit and preserves the payload bytes', () => {
  const bytes = Buffer.from([8,1,7,33]);
  const envelope = {payload:Buffer.from('fixture').toString('base64'), payloadType:'application/vnd.in-toto+json',
    signatures:[{sig:bytes.toString('base64')}]};
  const next = corruptSignature(envelope);
  assert.deepEqual(next, {...envelope, signatures:[{sig:Buffer.from([8,1,7,32]).toString('base64')}]});
  assert.equal(envelope.signatures[0].sig, bytes.toString('base64'));
});

test('only both conflict inventories preserve the authorized results with the same four original descriptors', () => {
  const layers = ['sign','sbom','provenance','PASS'].map(value => ({digest:'sha256:' + digest(value), size:value.length}));
  const manifest = {config:{digest:'sha256:' + digest('{}')}, layers};
  const original = Buffer.from(JSON.stringify(manifest,null,2));
  const inputs = {corrupt:Buffer.from('altered'),foreign:Buffer.from('foreign'),'synthetic-fail':Buffer.from('conflict')};
  const choices = authenticationManifests(original,digest('PASS'),inputs);
  assert.ok(choices.get('restore').equals(original));
  for (const [mode, bytes] of choices) {
    const result = JSON.parse(bytes);
    assert.deepEqual(result.config,manifest.config);
    assert.deepEqual(result.layers.slice(0,3),layers.slice(0,3));
    const digests = result.layers.slice(3).map(layer => layer.digest);
    if (mode === 'restore') assert.deepEqual(digests,[layers[3].digest]);
    else if (mode === 'unselected-fail') assert.deepEqual(digests,[layers[3].digest,'sha256:' + digest(inputs['synthetic-fail'])]);
    else if (mode === 'unselected-fail-first') assert.deepEqual(digests,['sha256:' + digest(inputs['synthetic-fail']),layers[3].digest]);
    else assert.deepEqual(digests,['sha256:' + digest(inputs[mode.split('-')[0]])]);
  }
});
