// Synthetic independent records for one A1 grant and the D7 delivery.
// Tokens designate originals. Nothing here signs, grants or authenticates.
import {trial} from './reassessment-fixture.mjs';
import {sha} from './reassessment-inputs.mjs';

export const id = name => sha('synthetic/' + name);
export const copy = structuredClone;

export function scenario(operation = 'deploy') {
  const review = trial();
  const {anchor} = review;
  const {image, sbomSha256, contextSha256} = anchor.decision.subject;
  const authorizationId = id('A1'), deliveryId = id('D7');
  Object.assign(anchor.decision,{authorizationId,deliveryId});
  const original = copy({decision:anchor.decision,targets:anchor.targets});
  const intent = {consumer:'quotes', source:'lab/quotes', commit:'c1', engine:'engine1', config:'config1',
    environment:'stage', cluster:'cluster1', namespace:'lab', namespaceUid:'n1',
    workload:'quotes', workloadUid:'w1', serviceAccount:'runner', accountUid:'s1',
    image, command:'serve', replicas:1, extraImages:[]};
  const scope = {actor:'deployer', controller:'deployment-controller', rights:'r1', trust:'k1', policy:'p1'};
  const selection = ['sign/v1','cyclonedx','slsa','results'].map(type => ({
    type, statement:id(type), representation:id(type+'/bytes'), signature:id(type+'/sig'), bundle:id(type+'/bundle')
  }));
  const grant = {original,authorizationId, deliveryId, scope, intent, selection, contextSha256, sbomSha256,
    reuse:true, maxReplicas:3, operations:['deploy','retry','reconcile','spawn','replace','scale','rollback'],
    from:anchor.decision.decidedAt, until:'2026-01-05T00:00:00Z'};
  const prior = {deliveryId, intent:copy(intent), generation:7};
  const old = {deliveryId:id('D6'), intent:copy(intent), generation:6};
  const retry = operation === 'retry';
  const next = ['deploy','scale','rollback'].includes(operation);
  const request = {authorizationId, operation, deliveryId:next ? id('D8') : deliveryId,
    attemptId:id(retry ? 'T2' : 'T3'), intent:copy(intent)};
  const facts = {
    security:securityState(anchor), authorizationId, operation, scope:copy(scope), effective:copy(intent), now:anchor.verifiedAt,
    authorization:'current', key:'current', cache:'fresh', registry:'complete', verifier:'ready',
    rights:'allowed', destination:'allowed', lineage:'current', podUid:'pod1', originalPodUid:'pod1',
    attempts:[id('T1')], deliveries:[old.deliveryId,deliveryId], previous:old, expected:prior,
    response:retry ? 'timeout' : 'acknowledged', live:copy(retry ? old : prior),
    selected:copy(selection), proofs:selection.map(identity => ({...identity, image, contextSha256,
      sbomSha256, authorizationId, scanSha256:anchor.decision.scanSha256, verdict:'verified'}))
  };
  return {grant,request,facts,review};
}

function securityState({subsequent,required,advisoryAt}) {
  return copy({subsequent,required,advisoryAt});
}

// Model an independent change in trusted observations. Never called by the evaluator.
export function observe(x, change) {
  change(x.review);
  x.facts.now = x.review.anchor.verifiedAt;
  x.facts.security = securityState(x.review.anchor);
}
