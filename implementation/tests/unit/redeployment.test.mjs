// Synthetic decision checks. These are not API calls.
import test from 'node:test';
import assert from 'node:assert/strict';
import {evaluate} from './support/redeployment.mjs';
import {scenario, id, copy} from './support/redeployment-fixture.mjs';

test('read the committed state after either transport ambiguity before considering T2', () => {
  for (const response of ['timeout','lost']) {
    const x = scenario('retry');
    x.facts.response = response;
    assert.equal(evaluate(x).action, 'RETRY_AFTER_REVERIFY');
    x.facts.live = copy(x.facts.expected);
    assert.equal(evaluate(x).action, 'OBSERVE_ONLY');
    for (const mutate of [s => s.generation++, s => s.deliveryId = id('D4'),
      s => s.intent.workloadUid = 'w2', s => s.intent.command = 'other']) {
      const bad = copy(x);
      mutate(bad.facts.live);
      assert.equal(evaluate(bad).action, 'RECONCILE_FIRST');
    }
  }
});

test('authorization, delivery and attempt tokens cannot stand in for one another', () => {
  for (const [operation, mutate] of [
    ['retry', x => x.request.attemptId = id('T1')],
    ['retry', x => x.request.deliveryId = id('D8')],
    ['retry', x => x.request.intent.config = x.facts.effective.config = 'other'],
    ['deploy', x => x.request.deliveryId = id('D7')],
    ['deploy', x => x.request.authorizationId = id('A2')],
    ['deploy', x => x.request.attemptId = x.request.deliveryId],
    ['deploy', x => x.request.operation = 'restart']
  ]) {
    const x = scenario(operation);
    mutate(x);
    assert.equal(evaluate(x).proposal, 'DENY');
  }
  const x = scenario();
  assert.equal(evaluate(x).proposal, 'REVERIFY');
  x.grant.reuse = false;
  assert.equal(evaluate(x).proposal, 'REAUTHORIZE');
  delete x.grant.reuse;
  assert.equal(evaluate(x).proposal, 'OWNER_DECISION_REQUIRED');
});

test('exact four typed originals, independent of order and never replaced by a favorable neighbor', () => {
  const x = scenario();
  x.facts.proofs.reverse();
  x.facts.selected.reverse();
  assert.deepEqual(evaluate(x), evaluate(scenario()));
  for (const field of ['type','statement','representation','signature','bundle','image','contextSha256','sbomSha256','authorizationId']) {
    const y = copy(x);
    y.facts.proofs[0][field] = id('substitute');
    assert.equal(evaluate(y).action, 'STOP', field);
  }
  x.facts.proofs[0].verdict = 'rejected';
  x.facts.proofs.push({...x.facts.proofs[0],verdict:'verified'});
  assert.ok(evaluate(x).reasons.includes('PROOF_REJECTED'));
  assert.equal(evaluate(x).proposal, 'DENY');
});

test('absence requires a complete inventory and changed selection needs new authority', () => {
  const x = scenario();
  x.facts.proofs.pop();
  assert.equal(evaluate(x).proposal, 'DENY');
  x.facts.registry = 'unavailable';
  assert.equal(evaluate(x).proposal, 'OPERATIONAL_ERROR');
  const y = scenario();
  y.facts.selected[1].statement = y.facts.proofs[1].statement = id('different');
  assert.equal(evaluate(y).proposal, 'REAUTHORIZE');
  y.facts.selected.push(y.facts.selected[1]);
  assert.equal(evaluate(y).action, 'INVESTIGATE');
});

test('violations survive concurrent outages, changed scope and a previous success', () => {
  const x = scenario();
  x.facts.scope.policy = 'p2';
  x.facts.key = 'revoked';
  x.facts.authorization = 'revoked';
  x.facts.verifier = 'unavailable';
  const review = evaluate(x);
  assert.equal(review.proposal, 'DENY');
  assert.equal(review.newAuthority,true);
  for (const reason of ['POLICY_CHANGED','REVOKED_KEY','REVOKED_GRANT','VERIFIER_UNAVAILABLE']) {
    assert.ok(review.reasons.includes(reason),reason);
  }
  assert.equal(review.write,false);
  assert.equal(review.origin,'SYNTHETIC_ONLY');
});

test('closed synthetic input shapes fail safely and do not echo private data', () => {
  for (const mutate of [x => delete x.facts.now, x => delete x.facts.rights,
    x => x.facts.scope.policy = null, x => x.facts.attempts = [], x => x.facts.authorization = 'PASS',
    x => x.request.granted = 'PRIVATE', x => x.grant.operations.push('deploy'),
    x => x.facts.proofs[1].verdict = 'unknown', x => x.facts.proofs.push(copy(x.facts.proofs[1])),
    x => x.facts.proofs = null, x => x.facts.selected = [null], x => x.facts.live = null,
    x => x.facts.attempts.push(id('T1')), x => x.facts.operation = x.request.operation = 'magic']) {
    const x = scenario();
    mutate(x);
    assert.equal(evaluate(x).proposal, 'OPERATIONAL_ERROR',String(mutate));
    assert.doesNotMatch(JSON.stringify(evaluate(x)), /PRIVATE/);
  }
  assert.equal(evaluate(null).action, 'INVESTIGATE');
});

test('controller ownership, actual rights and final template are checked independently', () => {
  for (const change of [f => f.lineage = 'foreign', f => f.rights = 'denied', f => f.destination = 'denied',
    f => f.effective.command = 'other', f => f.effective.extraImages.push('sidecar')]) {
    const x = scenario('spawn');
    change(x.facts);
    assert.equal(evaluate(x).action,'STOP');
  }
  const x = scenario('restart');
  assert.equal(evaluate(x).proposal,'NOT_APPLICABLE');
  x.facts.podUid = 'new';
  assert.equal(evaluate(x).action,'STOP');
});

test('a matching predecessor on a different resource cannot justify retrying', () => {
  for (const key of ['environment','cluster','namespace','namespaceUid','workload','workloadUid']) {
    const x = scenario('retry');
    x.facts.previous.intent[key] = x.facts.live.intent[key] = 'foreign';
    assert.equal(evaluate(x).proposal,'OPERATIONAL_ERROR',key);
  }
});

test('attribute verified rejection only to selected identities even during partial retrieval', () => {
  const x = scenario();
  const foreign = {...x.facts.proofs[0],statement:id('unrelated'),verdict:'rejected'};
  x.facts.proofs.push(foreign);
  assert.equal(evaluate(x).proposal,'OPERATIONAL_ERROR');
  x.facts.proofs.pop();
  x.facts.proofs.pop();
  x.facts.registry = 'partial';
  x.facts.proofs[1].verdict = 'rejected';
  const review = evaluate(x);
  assert.deepEqual(review.reasons.slice(0,2),['PROOF_REJECTED','REGISTRY_UNAVAILABLE']);
  assert.equal(review.proposal,'DENY');
  const y = scenario();
  for (const list of [y.grant.selection,y.facts.selected,y.facts.proofs]) list[0].statement = list[1].bundle;
  assert.equal(evaluate(y).proposal,'OPERATIONAL_ERROR');
});

test('known violations take priority even with unrelated missing data', () => {
  for (const mutate of [x => x.request.attemptId = id('T1'),
    x => x.facts.effective.extraImages.push('registry.invalid/other@sha256:'+id('side')),
    x => x.facts.effective.command = 'mutated', x => x.facts.lineage = 'foreign']) {
    const x = scenario('spawn');
    delete x.facts.podUid;
    mutate(x);
    assert.equal(evaluate(x).proposal,'DENY');
    assert.ok(evaluate(x).reasons.includes('INVALID_CONTEXT'));
  }
});

test('only the fields proving a violation are needed to retain it beside a separate error', () => {
  for (const [op,code,change,breakProof] of [
    ['deploy','DELIVERY_CONFLICT',x => x.request.deliveryId = id('D7'),x => delete x.facts.deliveries],
    ['spawn','FOREIGN_CONTROLLER',x => x.facts.scope.controller = 'other',x => x.grant.scope.controller = ''],
    ['deploy','REQUEST_BINDING',x => x.request.operation = 'retry',x => x.facts.operation = 'unknown'],
    ['deploy','REQUEST_BINDING',x => x.request.authorizationId = id('A2'),x => delete x.grant.authorizationId],
    ['retry','ATTEMPT_REPLAY',x => x.request.attemptId = id('T1'),x => x.facts.attempts.push(null)],
    ['deploy','REPLICA_LIMIT',x => x.request.intent.replicas = x.facts.effective.replicas = 9,
      x => delete x.grant.maxReplicas]
  ]) {
    const x = scenario(op);
    change(x);
    delete x.facts.podUid;
    const review = evaluate(x);
    assert.equal(review.decision,'DENY',code);
    assert.ok(review.reasons.includes(code) && review.reasons.includes('INVALID_CONTEXT'),code);
    breakProof(x);
    const uncertain = evaluate(x);
    assert.ok(!uncertain.reasons.includes(code),code);
    assert.equal(uncertain.decision,'OPERATIONAL_ERROR',code);
  }
});

test('unrelated omissions neither mask template violations nor attribute foreign revocation', () => {
  for (const [field,value,reason] of [['extraImages',['extra'],'ADDITIONAL_IMAGE'],['command','other','MUTATED_TEMPLATE']]) {
    const x = scenario('spawn');
    x.facts.effective[field] = value;
    delete x.facts.effective.config;
    assert.ok(evaluate(x).reasons.includes(reason));
  }
  for (const observed of [undefined,id('A2')]) {
    const x = scenario();
    x.facts.authorizationId = observed;
    x.facts.authorization = 'revoked';
    assert.ok(!evaluate(x).reasons.includes('REVOKED_GRANT'));
    assert.equal(evaluate(x).decision,observed ? 'DENY' : 'OPERATIONAL_ERROR');
  }
  const x = scenario();
  delete x.request;
  assert.ok(!evaluate(x).reasons.includes('OWN_SCAN_REQUIRED'));
});
