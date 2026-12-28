// Cross the real HTTP boundary with both clients' inputs. This test exercises
// the presentation model. Browser layout and keyboard checks run separately.
import assert from 'node:assert/strict';
import {spawn, spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {mkdtempSync, readdirSync, rmdirSync, readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createInterface} from 'node:readline';
import test from 'node:test';
import {fileURLToPath} from 'node:url';
import {matrix} from './support/redeployment-matrix.mjs';
import {catalog, link, present} from '../integration/redeployment-view/state.mjs';
import {copy} from '../integration/redeployment-view/copy.mjs';

const root = fileURLToPath(new URL('../../../',import.meta.url));
const cli = 'implementation/tests/integration/redeployment-view.mjs';
const demo = 'implementation/tests/integration/redeployment-decisions.mjs';

test('both local guides use the same commands and the guided links match the client', () => {
  for (const lang of ['en','es']) {
    const guide = readFileSync(join(root,'docs',lang.toUpperCase(),'maintainers/attestation-selection-contract.md'),'utf8');
    for (const command of [cli,demo]) assert.ok(guide.split('\n').includes('node '+command),command);
    for (const [a,b] of [['8','8a'],['20','21']])
      assert.ok(guide.includes(link({id:a,other:b,lang})));
  }
});

test('the read-only CLI and #179 run from an empty directory without leaving output', async t => {
  const cwd = mkdtempSync(join(tmpdir(),'gp-redeployment-view-'));
  t.after(() => rmdirSync(cwd));
  const options = {cwd, env:{HOME:cwd,TMPDIR:cwd}, timeout:15000, killSignal:'SIGKILL'};
  const original = spawnSync(process.execPath,[join(root,demo)],{...options,encoding:'utf8'});
  assert.equal(original.status,0);
  const summary = JSON.parse(original.stdout.trim().split('\n').at(-1));

  const child = spawn(process.execPath,[join(root,cli)],options);
  const exit = once(child,'exit');
  try {
    const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
    const url = (await lines.next()).value;
    assert.match(url,/^http:\/\/127\.0\.0\.1:\d+\/$/);
    const response = await fetch(url+'data.json',{signal:AbortSignal.timeout(5000)});
    assert.equal(response.status,200);
    const snapshot = await response.json();
    const rows = catalog(snapshot);
    assert.deepEqual([snapshot.origin,snapshot.write,snapshot.admissions,rows.size],
      [summary.origin,summary.write,summary.admissions,summary.modeled]);
    for (const [id,expected] of matrix()) {
      const row = rows.get(id);
      for (const lang of ['es','en']) {
        const item = present(row,lang), labels = copy[lang];
        assert.deepEqual([item.action,item.proposal,item.decision,item.renewal,row.blockers,row.reasons],
          [labels.action[expected.action],labels.result[expected.proposal],labels.result[expected.decision],
            labels.renew[expected.newAuthority],expected.blockers,expected.reasons],id+' '+lang);
      }
    }
  } finally {
    child.kill('SIGINT');
    assert.deepEqual(await exit,[0,null]);
  }
  assert.deepEqual(readdirSync(cwd),[]);
});
