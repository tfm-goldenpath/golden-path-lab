import test from 'node:test';
import assert from 'node:assert/strict';
import {fixtures,log} from './support/admission-observation-fixture.mjs';
import {readJob} from '../integration/admission-observations/reader.mjs';
import {report} from '../integration/admission-observations.mjs';

const sha = 'a'.repeat(40);
const read = (input, expected) => readJob([input],expected);
const change = edit => {
  const values = fixtures();
  edit(...values);
  return log(values);
};

test('one framed job, two separate deliveries, 12 observations and an explicit coverage gap', async () => {
  const bytes = log();
  const data = await read(bytes,sha);
  assert.deepEqual(await readJob([...bytes].map(byte => Buffer.from([byte]))),data);
  assert.deepEqual([data.state,data.engine,data.fixed],['READ',sha,'PARTIAL']);
  assert.deepEqual(data.f13.steps.map(x=>x.observed),['MISSING_RESULTS','NOT_EXECUTED','ACCEPT']);
  assert.equal(data.pair.steps.filter(x=>x.observed === 'POLICY_REJECTED').length,4);
  assert.equal(data.pair.steps.length,9);
  assert.notEqual(data.pair.digest,data.pair.replacement);
  assert.notEqual(data.f13.runId,data.pair.runId);
  assert.ok([...data.f13.steps,...data.pair.steps].every(x=>x.matched));
  const output = report(data);
  for (const word of ['NOT_EXECUTED','MISSING_RESULTS','PARTIAL','dry-run','UPDATE','HTTP','3','4'])
    assert.ok(output.includes(word),word);
});

test('reject job, revision, receipt, digest and case identity substitution', async () => {
  await assert.rejects(read(log(),'b'.repeat(40)));
  const text = log().toString();
  for (const input of ['',text+text,text.replace('name: admission','name: producer'),
    text.replace('##[notice]{','##[notice]{"profile":"f13",'),
    text.replace('"observed":','"obser\\u0076ed":"ACCEPT","observed":')])
    await assert.rejects(read(Buffer.from(input)));
  for (const edit of [
    (_,f) => f.observations['f13-ci'].revision = 'b'.repeat(40),
    (_,f) => f.observations['f13-admission'].runId = 'delivery-'+'d'.repeat(32),
    (_,f) => f.observations['f13-recovery'].deployedDigest = 'sha256:'+'5'.repeat(64),
    (_,f) => f.observations['f13-admission'].profile = 'pair',
    (_,f) => f.observations['f13-ci'].case = 'f13-recovery',
    (_,f,o,p) => p.preparedImages[1] = p.imageDigest,
    (_,f,o,p) => p.preparedImages[1] = 'sha256:'+'3'.repeat(64),
    (_,f,o,p) => p['experimental-envelope-profile'].fixture = 'f13',
    (_,f,o,p) => p.engineSha = 'b'.repeat(40)
  ]) await assert.rejects(read(change(edit)));
});

test('never turn operational failure, missing observations or failed retirement into a complete reading', async () => {
  for (const edit of [
    (_,f) => delete f.observations['f13-recovery'],
    (_,f) => delete f.observations['f13-ci'].discovery,
    (_,f) => f.observations['f13-ci'].authenticatedPredicates.pop(),
    (_,f) => f.observations['f13-admission'].requestSent = true,
    (_,f,o) => o.integrity = 'ERROR',
    (_,f,o,p) => p['evidence-lifecycle-summary'].cleanupStatus = 1,
    (_,f,o,p) => p['evidence-lifecycle-summary'].retained = true,
    (_,f,o,p) => p['experimental-envelope-profile'].matrixComplete = false,
    (_,f,o,p,c) => c.cases['l01-update'][0] = 'POLICY_REJECTED',
    (_,f,o,p,c) => c.cases['l01-initial-i3-update'][0] = 'INTEGRATION_ERROR',
    (_,f,o,p,c) => delete c.cases['l01-replacement-intact']
  ]) assert.equal((await read(change(edit))).state,'PARTIAL',String(edit));
});
