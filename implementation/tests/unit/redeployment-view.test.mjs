import test from 'node:test';
import assert from 'node:assert/strict';
import {project} from './support/redeployment-view.mjs';
import {matrix, exercises} from './support/redeployment-matrix.mjs';
import {clocks} from './support/redeployment-clocks.mjs';
import {assess} from './support/reassessment.mjs';

test('closed synthetic projection preserves all decisions by identity in any input order', () => {
  const view = project();
  assert.deepEqual(project(exercises().reverse(), matrix()), view);
  assert.deepEqual(project(exercises(), matrix(exercises().reverse())), view);
  const {cases, ...envelope} = JSON.parse(JSON.stringify(view));
  assert.deepEqual(envelope, {origin:'SYNTHETIC_ONLY', write:false, admissions:0, clocks:clocks()});
  const ids = [...Array.from({length:28}, (_, i) => String(i+1)), '8a', '18a', '24a'];
  assert.deepEqual(cases.map(row => row.id).sort(), ids.sort());
  const inputs = new Map(exercises()), rows = matrix();
  for (const {id, analysis, sameImage, ...result} of cases) {
    const {origin, write, ...expected} = rows.get(id);
    assert.deepEqual([origin, write, result], [view.origin, view.write, expected]);
    assert.equal(sameImage, !['13','14','17'].includes(id));
    const review = assess(inputs.get(id).review);
    assert.deepEqual(analysis, {
      redeploy:review.redeploy, causes:review.causes, unresolved:review.unresolved,
      attempts:review.attempts.map(({attempt, observation, dbAgeSeconds, scanAgeSeconds}) =>
        ({attempt, observation, dbAgeSeconds, scanAgeSeconds}))
    });
  }
  assert.doesNotMatch(JSON.stringify(view), /[a-f0-9]{64}|registry\.invalid|sha256|authorizationId|evidence|manifest|\//i);
});

test('immediate action, table proposal and unresolved authority stay distinct', () => {
  const rows = new Map(project().cases.map(row => [row.id, row]));
  const actions = (...ids) => ids.map(id => rows.get(id).action);
  assert.deepEqual(actions('1','2','5'), ['RETRY_AFTER_REVERIFY','OBSERVE_ONLY','NO_ADMISSION']);
  assert.deepEqual(actions('8','8a'), ['REVERIFY','REQUEST_NEW_GRANT']);
  assert.deepEqual(actions('18','18a','24','24a'), ['STOP','STOP','REVERIFY','INVESTIGATE']);
  for (const [id, code] of [['18','REVOKED_KEY'],['18a','REVOKED_GRANT'],['24a','UNKNOWN_GRANT'],
    ['22','MISSING_PROOF'],['23','REGISTRY_UNAVAILABLE'],['25','VERIFIER_UNAVAILABLE']])
    assert.ok(rows.get(id).blockers.includes(code));
  for (const id of ['22','23','24a','25']) assert.equal(rows.get(id).newAuthority, null);
  assert.deepEqual(actions('22','23'), ['STOP','INVESTIGATE']);
  assert.equal(rows.get('23').decision, 'OPERATIONAL_ERROR');
  for (const [id, proposal, decision, action, renewal] of [
    ['19','REAUTHORIZE','REVERIFY','REFRESH_AND_RESCAN',true],
    ['20','REVERIFY','DENY','STOP',true],
    ['21','REVERIFY','REVERIFY','REFRESH_AND_RESCAN',false]
  ]) {
    const row = rows.get(id);
    assert.deepEqual([row.proposal,row.decision,row.action,row.newAuthority], [proposal,decision,action,renewal]);
  }
  assert.equal(rows.get('20').analysis.unresolved, 1);
  assert.deepEqual(rows.get('21').analysis.causes, ['STALE_DB']);
});

test('missing, duplicate, swapped, detached or unsafe data abort the entire projection', () => {
  const inputs = exercises(), rows = matrix();
  for (const edit of [
    x => x.pop(), x => x.push(x[0]), x => x[0][0] = '2',
    x => x[0][1].review = x.find(([id]) => id === '20')[1].review,
    x => x[0][1].request.attemptId = x[2][1].request.attemptId
  ]) {
    const changed = structuredClone(inputs);
    edit(changed);
    assert.throws(() => project(changed, rows));
  }
  for (const edit of [
    x => x.delete('25'), x => x.set('23', x.get('22')), x => x.get('3').write = true,
    x => x.get('8').origin = 'LIVE', x => x.get('24a').newAuthority = false,
    x => x.get('20').blockers.pop(), x => x.get('1').action = 'OBSERVE_ONLY'
  ]) {
    const changed = structuredClone(rows);
    edit(changed);
    assert.throws(() => project(inputs, changed));
  }
});
