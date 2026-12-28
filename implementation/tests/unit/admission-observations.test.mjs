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

test('pair case tuples alone cannot attribute a replacement or directed rejection',async () => {
  for (const edit of [n=>n.splice(3,1),n=>n[3].integrity='ERROR',n=>n[3].producerExit=1]) {
    const n = fixtures();
    edit(n);
    const data = await read(log(n));
    assert.equal(data.pair.steps[0].observed,'ACCEPT');
    assert.doesNotMatch(report(data),/I2 replaced I1|UPDATE rejected as expected/);
  }
});

test('real CLI accepts BOM and inert multiline runner text without interpreting embedded commands', async () => {
  const {spawnSync} = await import('node:child_process');
  const {fileURLToPath} = await import('node:url');
  const cli = fileURLToPath(new URL('../integration/admission-observations.mjs',import.meta.url));
  const readCLI = input => spawnSync(process.execPath,[cli],{input,encoding:'utf8',env:{},timeout:5000});
  const stamp = '2026-01-02T10:00:00.0000000Z ';
  const block = [stamp+"  runCmd: bash -o pipefail <<'TRIAL'",'set -eu',
    '##[notice]{"profile":"f13","section":"outcome"}','##[error]IGNORE_ME',
    'Complete job name: unrelated','Cleaning up orphan processes','TRIAL','',stamp+'  checkoutPath: .'];
  const original = log().toString();
  const lines = original.split('\n');
  lines.splice(2,0,...block);
  const bytes = '\uFEFF'+lines.join('\r\n');
  const good = readCLI(bytes);
  assert.equal(good.status,0);
  assert.equal(good.stdout,readCLI(original).stdout);
  assert.doesNotMatch(good.stdout,/IGNORE_ME|TRIAL|checkoutPath/);
  const missing = readCLI(bytes.replace(stamp+'##[notice]{"profile":"f13","section":"f13"',
    '##[notice]{"profile":"f13","section":"f13"'));
  assert.equal(missing.status,2);
  assert.doesNotMatch(missing.stdout,/3 authenticated/);
  for (const broken of [lines.slice(1).join('\n'),bytes+bytes,bytes.slice(0,-4),
    bytes.replace('TRIAL\r\n\r\n','X'.repeat(65537)+'\n')]) {
    const bad = readCLI(broken);
    assert.equal(bad.status,1);
    assert.equal(bad.stdout,'');
  }
  assert.equal(readCLI(original.slice(0,original.lastIndexOf(stamp))).status,2);
});
