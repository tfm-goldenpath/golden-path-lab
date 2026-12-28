// Fixed synthetic operations. No case number or expected outcome enters evaluate.
import assert from 'node:assert/strict';
import {evaluate} from './redeployment.mjs';
import {copy, id, observe, scenario} from './redeployment-fixture.mjs';
import {append, finding, nextBasis} from './reassessment-fixture.mjs';

function target(x, patch) {
  Object.assign(x.request.intent,patch);
  x.facts.effective = copy(x.request.intent);
}
function change(operation, edit) {
  const x = scenario(operation);
  edit(x);
  return x;
}
function deployment(edit) {
  return change('deploy',edit);
}
function digest(x, label) {
  target(x,{image:x.request.intent.image.split('@')[0]+'@sha256:'+id(label)});
}

export function exercises() {
  return [
    ['1',scenario('retry')],
    ['2',change('retry', ({facts:f}) => { f.response = 'lost'; f.live = copy(f.expected); })],
    ['3',scenario('reconcile')],
    ['4',scenario('spawn')],
    ['5',scenario('restart')],
    ['6',scenario('replace')],
    ['7',change('scale', x => target(x,{replicas:2}))],
    ['8',scenario()],
    ['8a',deployment(x => { x.grant.reuse = false; })],
    ['9',deployment(x => { x.request.deliveryId = id('D9'); x.request.attemptId = id('T4'); target(x,{config:'config2'}); })],
    ['10',deployment(x => target(x,{namespace:'blue',namespaceUid:'n2'}))],
    ['11',deployment(x => target(x,{cluster:'cluster2'}))],
    ['12',deployment(x => target(x,{serviceAccount:'other',accountUid:'s2'}))],
    ['13',deployment(x => target(x,{image:x.request.intent.image.replace('/lab/','/mirror/')}))],
    ['14',deployment(x => digest(x,'new'))],
    ['15',deployment(x => target(x,{workloadUid:'w2'}))],
    ['16',deployment(x => target(x,{namespaceUid:'n2'}))],
    ['17',change('rollback', x => { x.request.deliveryId = id('D10'); x.request.attemptId = id('T5'); digest(x,'previous'); })],
    ['18',deployment(x => { x.facts.key = 'revoked'; })],
    ['18a',deployment(x => { x.facts.authorization = 'revoked'; })],
    ['19',deployment(x => {
      x.facts.scope.policy = 'p2';
      observe(x, y => Object.assign(y.anchor.required,{policyRevision:2,effectiveAt:'2026-01-01T09:30:00Z'}));
    })],
    ['20',deployment(x => observe(x, y => {
      nextBasis(y);
      append(y,{findings:[finding('CRITICAL')]});
    }))],
    ['21',deployment(x => observe(x, y => { y.anchor.verifiedAt = '2026-01-02T08:00:01Z'; }))],
    ['22',deployment(x => { x.facts.proofs.pop(); })],
    ['23',deployment(x => { x.facts.registry = 'unavailable'; x.facts.proofs = []; })],
    ['24',deployment(x => { x.facts.cache = 'stale'; })],
    ['24a',deployment(x => { x.facts.authorization = 'unknown'; })],
    ['25',deployment(x => { x.facts.verifier = 'unavailable'; })],
    ['26',deployment(x => { x.facts.scope.actor = 'other'; })],
    ['27',deployment(x => { x.facts.effective.command = 'shell'; })],
    ['28',deployment(x => { x.facts.effective.extraImages = ['registry.invalid/lab/init@sha256:'+id('init')]; })]
  ];
}

// Independent expectations transcribed from the proposed ADR. A proposal
// may have a stricter immediate outcome. No parsing the ADR at run time.
// Row, operation, proposal, next step, specific cause, renewal, decision override.
export const expectations = [
  ['1','retry','REVERIFY','RETRY_AFTER_REVERIFY','TIMEOUT',false],
  ['2','retry','REVERIFY','OBSERVE_ONLY','INTENT_ALREADY_APPLIED',false],
  ['3','reconcile','ALLOW','CHECK_CONTROLLER','CURRENT_RECONCILE',false],
  ['4','spawn','ALLOW','CHECK_CONTROLLER','CURRENT_SPAWN',false],
  ['5','restart','NOT_APPLICABLE','NO_ADMISSION','SAME_POD',false],
  ['6','replace','ALLOW','CHECK_CONTROLLER','CURRENT_REPLACE',false],
  ['7','scale','REAUTHORIZE','REQUEST_NEW_GRANT','SCALE',true],
  ['8','deploy','REVERIFY','REVERIFY','REUSABLE_DELIVERY',false],
  ['8a','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','SINGLE_DELIVERY',true],
  ['9','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','CONFIG_CHANGED',true],
  ['10','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','NAMESPACE_CHANGED',true],
  ['11','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','CLUSTER_CHANGED',true],
  ['12','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','SERVICEACCOUNT_CHANGED',true],
  ['13','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','REPOSITORY_CHANGED',true],
  ['14','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','DIGEST_CHANGED',true],
  ['15','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','WORKLOADUID_CHANGED',true],
  ['16','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','NAMESPACEUID_CHANGED',true],
  ['17','rollback','REAUTHORIZE','REQUEST_NEW_GRANT','ROLLBACK',true],
  ['18','deploy','DENY','STOP','REVOKED_KEY',true],
  ['18a','deploy','DENY','STOP','REVOKED_GRANT',true],
  ['19','deploy','REAUTHORIZE','REFRESH_AND_RESCAN','POLICY_CHANGED',true,'REVERIFY'],
  ['20','deploy','REVERIFY','STOP','CONFIRMED_SEVERE',true,'DENY'],
  ['21','deploy','REVERIFY','REFRESH_AND_RESCAN','STALE_DB',false],
  ['22','deploy','DENY','STOP','MISSING_PROOF',null],
  ['23','deploy','OPERATIONAL_ERROR','INVESTIGATE','REGISTRY_UNAVAILABLE',null],
  ['24','deploy','REVERIFY','REVERIFY','BYPASS_CACHE',false],
  ['24a','deploy','OPERATIONAL_ERROR','INVESTIGATE','UNKNOWN_GRANT',null],
  ['25','deploy','OPERATIONAL_ERROR','INVESTIGATE','VERIFIER_UNAVAILABLE',null],
  ['26','deploy','REAUTHORIZE','REQUEST_NEW_GRANT','ACTOR_CHANGED',true],
  ['27','deploy','DENY','STOP','MUTATED_TEMPLATE',null],
  ['28','deploy','DENY','STOP','ADDITIONAL_IMAGE',null]
];

export function matrix(inputs = exercises(), oracles = expectations) {
  const required = [...Array.from({length:28},(_,i) => String(i+1)),'8a','18a','24a'].sort();
  for (const list of [inputs,oracles]) assert.deepEqual(list.map(([key]) => key).sort(),required);
  const observed = new Map(inputs.map(([key,x]) => [key,{operation:x.request.operation,...evaluate(x)}]));
  for (const [key,op,proposal,action,cause,renew,decision=proposal] of oracles) {
    const row = observed.get(key);
    assert.deepEqual([row.operation,row.proposal,row.action,row.newAuthority,row.decision],
      [op,proposal,action,renew,decision], 'operation '+key);
    assert.ok(row.reasons.includes(cause),'reason '+key);
    assert.equal(row.origin,'SYNTHETIC_ONLY');
    assert.equal(row.write,false);
  }
  return observed;
}
