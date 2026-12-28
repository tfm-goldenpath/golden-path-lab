// Offline synthetic GP26/27/33 exercise. No real admission or trust.
import test from 'node:test';
import assert from 'node:assert/strict';
import {evaluate} from './support/redeployment.mjs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {exercises, expectations, matrix} from './support/redeployment-matrix.mjs';
import {scenario, copy, id, observe} from './support/redeployment-fixture.mjs';
import {append, finding, nextBasis, seal} from './support/reassessment-fixture.mjs';

test('untrusted risk summaries and omitted assessment inputs cannot stand in for GP28', () => {
  for (const value of [undefined,null,{redeploy:'REVERIFY',unresolved:0},{status:'PASS'}]) {
    const x = scenario();
    x.review = value;
    assert.equal(evaluate(x).action,'INVESTIGATE');
  }
  const x = scenario();
  delete x.review;
  assert.equal(evaluate(x).action,'INVESTIGATE');
});

test('31 independent comparisons, with no case or order dependency', () => {
  const inputs = exercises();
  const snapshots = copy(inputs);
  const a = matrix(inputs);
  assert.equal(a.size,31);
  assert.deepEqual(inputs,snapshots);
  for (const [,x] of inputs) {
    x.facts.proofs.reverse();
    x.facts.selected.reverse();
    x.grant.selection.reverse();
  }
  assert.deepEqual(matrix(inputs.reverse(),copy(expectations).reverse()),a);
  for (const change of [rows => rows.pop(), rows => rows.push(rows[1]), rows => rows[0][0] = '99']) {
    const expected = copy(expectations);
    change(expected);
    assert.throws(() => matrix(inputs,expected));
    const broken = exercises();
    change(broken);
    assert.throws(() => matrix(broken));
  }
  for (const column of [1,2,3,4,5,6]) {
    const wrong = copy(expectations);
    wrong[0][column] = 'fabricated';
    assert.throws(() => matrix(inputs,wrong));
  }
});

test('one-field changes require a fresh scope decision, violations still stop the action', () => {
  for (const field of ['source','consumer','engine','commit','environment','workload','accountUid','command']) {
    const x = scenario();
    x.request.intent[field] = x.facts.effective[field] = 'changed';
    assert.equal(evaluate(x).action,'REQUEST_NEW_GRANT',field);
  }
  for (const field of ['rights','actor','controller','trust']) {
    const x = scenario();
    x.facts.scope[field] = 'new';
    assert.equal(evaluate(x).action,'REQUEST_NEW_GRANT');
    x.facts.rights = 'denied';
    assert.equal(evaluate(x).decision,'DENY');
    assert.equal(evaluate(x).newAuthority,true);
  }
  const x = scenario('scale');
  x.facts.effective.replicas = x.request.intent.replicas = 4;
  assert.ok(evaluate(x).reasons.includes('REPLICA_LIMIT'));
  x.grant.operations = ['deploy'];
  assert.ok(evaluate(x).reasons.includes('OPERATION_OUT_OF_SCOPE'));
});

test('controller paths require the complete GP28 association even under valid ancestry', () => {
  for (const op of ['spawn','reconcile','replace']) {
    const x = scenario(op);
    assert.equal(evaluate(x).proposal,'ALLOW');
    for (const change of [y => delete y.review, y => y.review.evidence.attempts.pop(),
      y => delete y.facts.security, y => y.facts.lineage = 'unknown',
      y => y.facts.live.generation++, y => y.review.anchor.verifiedAt = '2026-01-01T10:01:00Z']) {
      const bad = copy(x);
      change(bad);
      assert.equal(evaluate(bad).decision,'OPERATIONAL_ERROR',String(change));
    }
    observe(x,y => append(y,{findings:[finding('CRITICAL')]}));
    assert.equal(evaluate(x).decision,'DENY');
  }
  const restart = evaluate(scenario('restart'));
  assert.equal(restart.action,'NO_ADMISSION');
  assert.equal(restart.write,false);
});

test('evaluate the historical delivery, protected clock and basis, never a swapped favorable scan', () => {
  for (const change of [
    x => x.review.anchor.decision.deliveryId = x.request.deliveryId,
    x => x.review.anchor.decision.subject.image = x.request.intent.image.replace('lab','other'),
    x => x.review.anchor.decision.subject.sbomSha256 = id('other'),
    x => x.review.anchor.decision.scanSha256 = id('another'),
    x => x.facts.now = '2026-01-01T10:00:01Z',
    x => x.review.anchor.verifiedAt = '2026-01-01T09:10:00Z',
    x => x.review.anchor.required.dbSha256 = id('newer'),
    x => x.review.anchor.targets.reverse(),
    x => x.review.evidence.sbom += ' ',
    x => { x.review.evidence.attempts[0].finishedAt = '2026-01-01T09:01:00Z'; seal(x.review); }
  ]) {
    const x = scenario();
    change(x);
    assert.equal(evaluate(x).decision,'OPERATIONAL_ERROR',String(change));
  }
  const x = scenario();
  x.facts.proofs[3].scanSha256 = id('different');
  assert.equal(evaluate(x).decision,'DENY');
});

test('advisory triggers analysis, severe finding survives gaps, errors, favorable scans and authority changes', () => {
  const x = scenario();
  observe(x,y => { y.anchor.advisoryAt = '2026-01-01T09:55:00Z'; });
  assert.equal(evaluate(x).action,'REFRESH_AND_RESCAN');
  observe(x,y => { nextBasis(y); append(y,{findings:[finding('HIGH')]}); });
  const held = evaluate(x);
  assert.deepEqual([held.proposal,held.decision,held.action],['REVERIFY','DENY','STOP']);
  for (const failure of ['SCANNER_ERROR','NOT_EXECUTED',undefined]) {
    observe(x,y => append(y,{failure}));
    assert.ok(evaluate(x).reasons.includes('UNRESOLVED_SEVERE'));
  }
  x.review.evidence.attempts[2].scannerExit = 77;
  x.facts.registry = 'unavailable';
  x.facts.key = 'revoked';
  x.facts.scope.trust = 'k2';
  const review = evaluate(x);
  for (const reason of ['ANALYSIS_ERROR','CONFIRMED_SEVERE','REGISTRY_UNAVAILABLE','REVOKED_KEY','TRUST_CHANGED'])
    assert.ok(review.reasons.includes(reason),reason);
  assert.equal(review.decision,'DENY');
  x.review = scenario().review;
  assert.equal(evaluate(x).reasons.includes('ASSESSMENT_SUBSTITUTION'),true);
});

test('refresh stale inputs before renewal, even with no blocker in a newer analysis', () => {
  const x = scenario();
  observe(x,y => { y.anchor.verifiedAt = '2026-01-02T09:00:01Z'; });
  assert.deepEqual(evaluate(x).blockers,['STALE_DB','STALE_SCAN']);
  observe(x,y => { nextBasis(y); y.anchor.verifiedAt = '2026-01-02T09:00:01Z'; });
  assert.ok(evaluate(x).reasons.includes('STALE_DB'));
  assert.equal(evaluate(x).action,'REFRESH_AND_RESCAN');
  observe(x,y => append(y,{start:'2026-01-02T08:55:00Z'}));
  assert.equal(evaluate(x).action,'REQUEST_NEW_GRANT');
  const z = scenario();
  observe(z,y => append(y,{failure:'SCANNER_ERROR'}));
  assert.equal(evaluate(z).action,'INVESTIGATE');
  observe(z,y => append(y));
  assert.equal(evaluate(z).newAuthority,true);
});

test('fresh cache never outranks current authority, including the grant expiry second', () => {
  const x = scenario();
  x.grant.until = x.facts.now;
  assert.equal(evaluate(x).action,'REQUEST_NEW_GRANT');
  x.facts.cache = 'stale';
  x.facts.authorization = 'unknown';
  assert.equal(evaluate(x).action,'INVESTIGATE');
  x.facts.authorization = 'revoked';
  assert.equal(evaluate(x).action,'STOP');
  x.facts.cache = 'fresh';
  assert.equal(evaluate(x).action,'STOP');
});

test('the offline command checks all oracles, emits no permission and fails on unexpected input', async () => {
  const {validateResults} = await import('../../../src/contracts.mjs');
  const path = fileURLToPath(new URL('../integration/redeployment-decisions.mjs',import.meta.url));
  const run = (...args) => spawnSync(process.execPath,[path,...args],{env:{},encoding:'utf8',timeout:12000,maxBuffer:16384});
  const first = run();
  assert.equal(first.status,0,first.stderr);
  assert.equal(first.stderr,'');
  assert.equal(run().stdout,first.stdout);
  const summary = JSON.parse(first.stdout.trimEnd().split('\n').at(-1));
  assert.deepEqual([summary.origin,summary.write,summary.modeled,summary.admissions],['SYNTHETIC_ONLY',false,31,0]);
  assert.match(first.stdout,/D7\/T1.*T2.*RETRY_AFTER_REVERIFY/);
  assert.match(first.stdout,/D8.*REVERIFY/);
  assert.match(first.stdout,/D9.*REQUEST_NEW_GRANT/);
  assert.match(first.stdout,/D10.*REQUEST_NEW_GRANT/);
  assert.match(first.stdout,/CRITICAL.*STOP/);
  assert.equal(summary.outcomes.D8,'REVERIFY');
  assert.doesNotMatch(first.stdout,/golden-path-v1|PASS|::|https?:|\/workspace/);
  for (const result of [summary,...matrix().values()]) {
    assert.throws(() => validateResults(result,'https://example.invalid/lab', 'a'.repeat(40)),/RESULTS/);
  }
  const rejected = run('unexpected');
  assert.equal(rejected.status,1);
  assert.equal(rejected.stdout,'');
});

test('closed assessment inputs, with independently bound risk surviving unrelated invalidity', () => {
  for (const select of [x => x.grant.original, x => x.review, x => x.review.evidence,
    x => x.facts.security, x => x.review.anchor, x => x.review.anchor.decision]) {
    const x = scenario('spawn');
    select(x).unexpected = 'extra';
    assert.equal(evaluate(x).decision,'OPERATIONAL_ERROR');
  }
  for (const change of [x => delete x.grant.from, x => delete x.facts.podUid,
    x => x.review.anchor.verifiedAt = 'invalid', x => delete x.request]) {
    const x = scenario('spawn');
    observe(x,y => append(y,{findings:[finding('CRITICAL')]}));
    change(x);
    const review = evaluate(x);
    assert.ok(review.reasons.includes('CONFIRMED_SEVERE'));
    assert.equal(review.decision,'DENY');
  }
});

test('restart has no admission request, even when a future write must stop', () => {
  for (const reason of ['REVOKED_KEY','CONFIRMED_SEVERE']) {
    const x = scenario('restart');
    if (reason === 'REVOKED_KEY') x.facts.key = 'revoked';
    else observe(x,y => append(y,{findings:[finding('CRITICAL')]}));
    const review = evaluate(x);
    assert.equal(review.proposal,'NOT_APPLICABLE');
    assert.equal(review.action,'STOP');
    assert.ok(review.reasons.includes('SAME_POD') && review.blockers.includes(reason));
    assert.equal(review.write,false);
  }
  for (const change of [f => f.podUid = 'different', f => f.live.generation++]) {
    const x = scenario('restart');
    change(x.facts);
    assert.ok(!evaluate(x).reasons.includes('SAME_POD'));
  }
  const y = scenario('spawn');
  y.facts.scope.controller = 'other';
  assert.ok(!evaluate(y).reasons.includes('CURRENT_SPAWN'));
});

test('a selected rejection depends on proof bindings, not the workload command', () => {
  const x = scenario('spawn');
  x.facts.proofs[0].verdict = 'rejected';
  delete x.grant.intent.command;
  const review = evaluate(x);
  assert.deepEqual([review.decision,review.action],['DENY','STOP']);
  assert.ok(review.reasons.includes('PROOF_REJECTED') && review.reasons.includes('INVALID_CONTEXT'));
  for (const change of [
    y => delete y.grant.intent.image, y => y.grant.intent.image = y.facts.proofs[0].image = 'tag',
    y => delete y.grant.sbomSha256, y => delete y.grant.contextSha256,
    y => delete y.grant.authorizationId, y => delete y.grant.original.decision.scanSha256,
    y => delete y.facts.proofs[0].signature, y => y.facts.proofs[0].type = 'slsa'
  ]) {
    const bad = copy(x);
    change(bad);
    assert.ok(!evaluate(bad).reasons.includes('PROOF_REJECTED'),String(change));
  }
});

test('missing rights block writes without obscuring a proven same-Pod restart', () => {
  const x = scenario('restart');
  delete x.facts.rights;
  assert.equal(evaluate(x).decision,'OPERATIONAL_ERROR');
  x.facts.key = 'revoked';
  const review = evaluate(x);
  assert.deepEqual([review.proposal,review.decision,review.action],['NOT_APPLICABLE','DENY','STOP']);
  for (const cause of ['REVOKED_KEY','INVALID_CONTEXT','SAME_POD']) assert.ok(review.reasons.includes(cause));
  for (const change of [
    y => y.facts.podUid = 'another', y => delete y.facts.originalPodUid,
    y => y.facts.originalPodUid = y.facts.podUid = null,
    y => y.facts.live.generation++, y => delete y.facts.expected,
    y => y.facts.live.intent.workloadUid = 'new', y => y.facts.lineage = 'unknown',
    y => y.request.operation = 'deploy', y => y.facts.effective.image = 'tag',
    y => y.facts.response = 'lost', y => y.request.deliveryId = id('D8')
  ]) {
    const bad = copy(x);
    change(bad);
    const result = evaluate(bad);
    assert.ok(!result.reasons.includes('SAME_POD'),String(change));
    assert.notEqual(result.proposal,'NOT_APPLICABLE');
    assert.equal(result.action,'STOP');
  }
});
