// Synthetic receipts and registry responses; none is an execution of F13.
import assert from 'node:assert/strict';
import test from 'node:test';
import {EVIDENCE_TYPES} from '../../../src/envelope-authorization.mjs';
import {checkGate, checkStableInventory, checkClassicAbsent} from '../integration/experimental-envelope-f13.mjs';

const image = '127.0.0.1:5000/trial@sha256:' + '1'.repeat(64);
const digest = image.split('@')[1];
const types = Object.values(EVIDENCE_TYPES).filter(type => type !== EVIDENCE_TYPES.results);
const missing = {image, digest, phase:'authorized', status:'MISSING_RESULTS', predicate:EVIDENCE_TYPES.results,
  inventoryComplete:true, authenticatedPredicates:types};
const inventory = {image, source:'referrers-api', descriptors:types.map((_, i) => ({
  digest:'sha256:' + String(i + 1).repeat(64), mediaType:'application/vnd.oci.image.manifest.v1+json', size:150
}))};

test('F13 requires both the exact missing-results exit and three authenticated predicates for this digest', () => {
  checkGate(missing, image, 'authorized', true, 42);
  for (const [invalid, exit] of [[missing, 1],[missing, 0],[{...missing, status:'INTEGRATION_FAILURE'},42],
      [{...missing, digest:'sha256:' + '2'.repeat(64)},42],[{...missing, inventoryComplete:false},42],
      [{...missing, predicate:EVIDENCE_TYPES.sbom},42],[{...missing, authenticatedPredicates:[...types,types[0]]},42],
      [{...missing, authenticatedPredicates:[...types.slice(1),EVIDENCE_TYPES.results]},42]]) {
    assert.throws(() => checkGate(invalid,image,'authorized',true,exit));
  }
  const clean = {image,digest,phase:'before-results',status:'VERIFIED',inventoryComplete:true,authenticatedPredicates:types};
  checkGate(clean, image, 'before-results', false, 0);
  assert.throws(() => checkGate(clean, image, 'authorized', false, 0));
  checkGate({...clean, phase:'authorized', authenticatedPredicates:Object.values(EVIDENCE_TYPES)}, image, 'authorized', false, 0);
});

test('inventory bracketing rejects a changed descriptor or discovery mechanism', () => {
  checkStableInventory(inventory, {...inventory, descriptors:[...inventory.descriptors].reverse()}, image);
  assert.throws(() => checkStableInventory(inventory, {...inventory, source:'referrers-tag'}, image));
  assert.throws(() => checkStableInventory(inventory, {...inventory, descriptors:inventory.descriptors.slice(1)}, image));
  assert.throws(() => checkStableInventory(inventory, {...inventory, descriptors:[{...inventory.descriptors[0], size:200}, ...inventory.descriptors.slice(1)]}, image));
});

test('only the registry manifest-unknown response at the selected classic tag establishes its absence', async () => {
  const target = {origin:'http://127.0.0.1:5000', repository:'trial', digest};
  const get = (status, body) => async (url, opts) => {
    assert.equal(url, target.origin + '/v2/trial/manifests/' + digest.replace(':','-') + '.att');
    assert.equal(opts.redirect,'error');
    return Response.json(body,{status});
  };
  await checkClassicAbsent(target, get(404,{errors:[{code:'MANIFEST_UNKNOWN'}]}));
  for (const [status, error] of [[200,''],[401,'UNAUTHORIZED'],[503,'UNAVAILABLE'],[404,'NAME_UNKNOWN']]) {
    await assert.rejects(checkClassicAbsent(target, get(status,{errors:[{code:error}]})));
  }
  await assert.rejects(checkClassicAbsent(target, async () => { throw new Error('test transport unavailable'); }));
});
