// GP26/27/33. Plain synthetic inputs only. No permissions or state changes.
import {isDeepStrictEqual as same} from 'node:util';
import {hex} from './reassessment-inputs.mjs';
import {checkSelection, controllers, fields, intent, scopeKeys, validContext} from './redeployment-inputs.mjs';

function constraints() {
  const groups = {deny:[],error:[],pending:[],refresh:[],renew:[],verify:[],note:[]};
  const add = Object.fromEntries(Object.entries(groups).map(([name,list]) => [name, reason => list.push(reason)]));
  return {...add,groups};
}

function trust(f, {deny,error,renew,verify}) {
  for (const [status,name] of [[f.key,'KEY'],[f.authorization,'GRANT']]) {
    if (status === 'revoked') {
      deny('REVOKED_'+name);
      renew('REPLACE_'+name);
    }
    if (status === 'unknown') error('UNKNOWN_'+name);
  }
  for (const [status,name] of [[f.rights,'RIGHTS'],[f.destination,'DESTINATION']]) {
    if (status === 'denied') deny(name+'_DENIED');
    if (status === 'unknown') error('UNKNOWN_'+name);
  }
  if (f.verifier === 'unavailable') error('VERIFIER_UNAVAILABLE');
  if (f.cache === 'stale') verify('BYPASS_CACHE');
}

// Evaluate attributable violations even when a different observation is missing.
function violations(g,r,f,{deny}) {
  if (!r || !f || !g) return;
  if (hex(r.attemptId) && ([g.authorizationId,r.deliveryId].includes(r.attemptId)
      || [f.deliveries,f.attempts].some(a => Array.isArray(a) && a.includes(r.attemptId)))) deny('ATTEMPT_REPLAY');
  if (intent(f.effective) && intent(r.intent) && !same(f.effective,r.intent)) deny('MUTATED_TEMPLATE');
  if ([f.effective,r.intent].some(v => Array.isArray(v?.extraImages) && v.extraImages.length)) deny('ADDITIONAL_IMAGE');
  if ((controllers.includes(f.operation) || f.operation === 'restart') && f.lineage === 'foreign') deny('FOREIGN_OWNER');
}

function operation(g,r,f,checks) {
  const {deny,error,pending,renew,note} = checks;
  const op = f.operation;
  const controller = controllers.includes(op);
  const fresh = ['deploy','scale','rollback'].includes(op);
  if (r.operation !== op || r.authorizationId !== g.authorizationId || f.authorizationId !== g.authorizationId)
    deny('REQUEST_BINDING');
  if (fresh ? [g.authorizationId,...f.deliveries,...f.attempts].includes(r.deliveryId)
            : r.deliveryId !== g.deliveryId) deny('DELIVERY_CONFLICT');
  if (op !== 'restart' && !g.operations.includes(op)) deny('OPERATION_OUT_OF_SCOPE');
  if (f.now < g.from) deny('NOT_YET_VALID');
  if (f.now >= g.until) renew('GRANT_EXPIRED');
  if (r.intent.replicas > g.maxReplicas) deny('REPLICA_LIMIT');
  if (!fresh && !same(g.intent,r.intent)) deny('INTENT_CONFLICT');
  if (controller || op === 'restart') {
    if (f.lineage === 'unknown') error('UNKNOWN_OWNER');
    if (!same(f.live,f.expected) || f.response !== 'acknowledged') error('PARENT_UNCONFIRMED');
    if (op === 'restart' && f.podUid !== f.originalPodUid) deny('POD_CHANGED');
    if (controller && f.scope.controller !== g.scope.controller) deny('FOREIGN_CONTROLLER');
  }
  for (const k of scopeKeys) if (f.scope[k] !== g.scope[k]) renew(k.toUpperCase()+'_CHANGED');
  if (fresh) {
    if (f.response !== 'acknowledged' || !same(f.live,f.expected)) error('RECONCILE_FIRST');
    if (g.reuse === false) renew('SINGLE_DELIVERY');
    if (g.reuse === undefined) pending('REUSE_UNSPECIFIED');
    for (const k of fields) if (r.intent[k] !== g.intent[k]) renew(k.toUpperCase()+'_CHANGED');
    const [repo,digest] = r.intent.image.split('@');
    const [original,subject] = g.intent.image.split('@');
    if (repo !== original) renew('REPOSITORY_CHANGED');
    if (digest !== subject) renew('DIGEST_CHANGED');
    if (op === 'scale' || r.intent.replicas !== g.intent.replicas) renew('SCALE');
    if (op === 'rollback') renew('ROLLBACK');
    if (op === 'deploy' && g.reuse) note('REUSABLE_DELIVERY');
  }
  if (op === 'retry') {
    if (f.response === 'acknowledged') deny('NO_PENDING_ATTEMPT');
    else note(f.response === 'lost' ? 'LOST_RESPONSE' : 'TIMEOUT');
    if (same(f.live,f.expected)) {
      note('INTENT_ALREADY_APPLIED');
      return 'OBSERVE_ONLY';
    }
    if (!same(f.live,f.previous)) error('RECONCILE_FIRST');
    else note('PREDECESSOR_UNCHANGED');
    return 'RETRY_AFTER_REVERIFY';
  }
  if (controller) note('CURRENT_'+op.toUpperCase());
  if (op === 'restart') note('SAME_POD');
  return op === 'restart' ? 'NO_ADMISSION' : controller ? 'CHECK_CONTROLLER' : 'REVERIFY';
}

function explain({groups}, ordinary) {
  const {deny,error,pending,refresh,renew,verify} = groups;
  const reasons = [...new Set(Object.values(groups).flatMap(list => list.sort()))];
  const [proposal,action] = deny.length ? ['DENY','STOP']
    : error.length ? ['OPERATIONAL_ERROR',error.every(e => e === 'RECONCILE_FIRST') ? 'RECONCILE_FIRST' : 'INVESTIGATE']
    : pending.length ? ['OWNER_DECISION_REQUIRED','ASK_OWNER']
    : refresh.length ? ['REVERIFY','REFRESH_AND_RESCAN']
    : renew.length ? ['REAUTHORIZE','REQUEST_NEW_GRANT']
    : ordinary === 'NO_ADMISSION' ? ['NOT_APPLICABLE',ordinary]
    : ordinary === 'CHECK_CONTROLLER' && !verify.length ? ['ALLOW',ordinary]
    : ['REVERIFY',ordinary === 'CHECK_CONTROLLER' ? 'REVERIFY' : ordinary];
  return {origin:'SYNTHETIC_ONLY',write:false,proposal,action,reasons,
    newAuthority:renew.length ? true : deny.length || error.length || pending.length ? null : false};
}

export function evaluate(input) {
  const checks = constraints();
  let ordinary;
  try {
    const {grant:g, request:r, facts:f} = input;
    trust(f,checks);
    violations(g,r,f,checks);
    checkSelection(g,f,checks);
    if (!same(Object.keys(input).sort(),['facts','grant','request']) || !validContext(g,r,f))
      checks.error('INVALID_CONTEXT');
    else ordinary = operation(g,r,f,checks);
  } catch {
    checks.error('INVALID_CONTEXT');
  }
  return explain(checks,ordinary);
}
