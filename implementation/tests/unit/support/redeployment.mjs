// GP26/27/33. Plain synthetic inputs only. No permissions or state changes.
import {isDeepStrictEqual as same} from 'node:util';
import {checkAnalysis} from './redeployment-assessment.mjs';
import {hex} from './reassessment-inputs.mjs';
import {checkSelection, controllers, extras, fields, image, operations, positive, samePodRestart, scopeKeys,
  token, unique, validContext, validTime} from './redeployment-inputs.mjs';

function constraints() {
  const groups = {deny:[],error:[],pending:[],refresh:[],renew:[],verify:[],note:[]};
  const add = Object.fromEntries(Object.entries(groups).map(([name,list]) => [name, reason => list.push(reason)]));
  return {...add,groups};
}

function trust(g,f, {deny,error,renew,verify}) {
  for (const [status,name] of [[f.key,'KEY'],[f.authorization,'GRANT']]) {
    if (name === 'GRANT' && !(hex(f.authorizationId) && f.authorizationId === g?.authorizationId)) continue;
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
  const known = op => operations.includes(op) || op === 'restart';
  const recorded = (a,v) => unique(a) && a.every(hex) && a.includes(v);
  const mismatch = (a,b,valid) => valid(a) && valid(b) && a !== b;
  const op = f.operation;
  if (mismatch(r.operation,op,known) || mismatch(r.authorizationId,g.authorizationId,hex)
      || mismatch(f.authorizationId,g.authorizationId,hex)) deny('REQUEST_BINDING');
  if (hex(r.attemptId) && ([g.authorizationId,r.deliveryId].includes(r.attemptId)
      || recorded(f.deliveries,r.attemptId) || recorded(f.attempts,r.attemptId))) deny('ATTEMPT_REPLAY');
  if (known(op) && hex(r.deliveryId)) {
    const conflict = ['deploy','scale','rollback'].includes(op)
      ? r.deliveryId === g.authorizationId || recorded(f.deliveries,r.deliveryId) || recorded(f.attempts,r.deliveryId)
      : mismatch(r.deliveryId,g.deliveryId,hex);
    if (conflict) deny('DELIVERY_CONFLICT');
  }
  if (operations.includes(op) && unique(g.operations) && g.operations.every(o => operations.includes(o))
      && !g.operations.includes(op)) deny('OPERATION_OUT_OF_SCOPE');
  if (validTime(f.now) && validTime(g.from) && f.now < g.from) deny('NOT_YET_VALID');
  if (positive(r.intent?.replicas) && positive(g.maxReplicas) && r.intent.replicas > g.maxReplicas) deny('REPLICA_LIMIT');
  if (mismatchTemplate(f.effective,r.intent)) deny('MUTATED_TEMPLATE');
  if ([f.effective,r.intent].some(v => extras(v?.extraImages) && v.extraImages.length)) deny('ADDITIONAL_IMAGE');
  if ((controllers.includes(op) || op === 'restart') && f.lineage === 'foreign') deny('FOREIGN_OWNER');
  if (op === 'restart' && mismatch(f.podUid,f.originalPodUid,token)) deny('POD_CHANGED');
  if (controllers.includes(op) && mismatch(f.scope?.controller,g.scope?.controller,token)) deny('FOREIGN_CONTROLLER');
  if (op === 'retry' && f.response === 'acknowledged') deny('NO_PENDING_ATTEMPT');
  if ([...controllers,'retry','restart'].includes(op) && mismatchTemplate(g.intent,r.intent)) deny('INTENT_CONFLICT');
}

function mismatchTemplate(a,b) {
  const different = (key,valid) => valid(a?.[key]) && valid(b?.[key]) && !same(a[key],b[key]);
  return fields.some(k => different(k,token)) || different('image',image)
    || different('replicas',positive) || different('extraImages',extras);
}

function operation(g,r,f,checks) {
  const {error,pending,renew,note} = checks;
  const op = f.operation;
  const controller = controllers.includes(op);
  const fresh = ['deploy','scale','rollback'].includes(op);
  if (f.now >= g.until) renew('GRANT_EXPIRED');
  if (controller || op === 'restart') {
    if (f.lineage === 'unknown') error('UNKNOWN_OWNER');
    if (!same(f.live,f.expected) || f.response !== 'acknowledged') error('PARENT_UNCONFIRMED');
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
    if (f.response !== 'acknowledged') note(f.response === 'lost' ? 'LOST_RESPONSE' : 'TIMEOUT');
    if (same(f.live,f.expected)) {
      note('INTENT_ALREADY_APPLIED');
      return 'OBSERVE_ONLY';
    }
    if (!same(f.live,f.previous)) error('RECONCILE_FIRST');
    else note('PREDECESSOR_UNCHANGED');
    return 'RETRY_AFTER_REVERIFY';
  }
  const unchanged = r.operation === op && f.response === 'acknowledged' && f.lineage === 'current'
    && same(f.live,f.expected) && same(r.intent,g.intent) && same(f.effective,r.intent);
  if (controller && unchanged && f.scope.controller === g.scope.controller) note('CURRENT_'+op.toUpperCase());
  return controller ? 'CHECK_CONTROLLER' : 'REVERIFY';
}

function explain({groups}, ordinary) {
  const {deny,error,pending,refresh,renew,verify} = groups;
  const reasons = [...new Set(Object.values(groups).flatMap(list => list.sort()))];
  const [decision,action] = deny.length ? ['DENY','STOP']
    : error.length ? ['OPERATIONAL_ERROR',error.every(e => e === 'RECONCILE_FIRST') ? 'RECONCILE_FIRST' : 'INVESTIGATE']
    : pending.length ? ['OWNER_DECISION_REQUIRED','ASK_OWNER']
    : refresh.length ? ['REVERIFY','REFRESH_AND_RESCAN']
    : renew.length ? ['REAUTHORIZE','REQUEST_NEW_GRANT']
    : ordinary === 'NO_ADMISSION' ? ['NOT_APPLICABLE',ordinary]
    : ordinary === 'CHECK_CONTROLLER' && !verify.length ? ['ALLOW',ordinary]
    : ['REVERIFY',ordinary === 'CHECK_CONTROLLER' ? 'REVERIFY' : ordinary];
  // Row 20 asks for re-verification. Its confirmed blocker still stops
  // progress. Row 26 likewise distinguishes changed rights from lost rights.
  // A process restart creates no admission. The decision and any STOP
  // still describe the next attempted write against the observed risk.
  const proposal = ordinary === 'NO_ADMISSION' ? 'NOT_APPLICABLE'
    : deny.length === 1 && deny[0] === 'CONFIRMED_SEVERE' ? 'REVERIFY'
    : deny.length === 1 && deny[0] === 'RIGHTS_DENIED' ? 'REAUTHORIZE'
    : decision === 'REVERIFY' && renew.includes('POLICY_CHANGED') ? 'REAUTHORIZE' : decision;
  const blockers = [...new Set([...deny,...error,...pending,...refresh,...renew,...verify])];
  return {origin:'SYNTHETIC_ONLY',write:false,proposal,decision,action,reasons,blockers,
    newAuthority:renew.length ? true : deny.length || error.length || pending.length ? null : false};
}

export function evaluate(input) {
  const checks = constraints();
  let ordinary;
  try {
    const {grant:g, request:r, facts:f} = input;
    trust(g,f,checks);
    violations(g,r,f,checks);
    if (samePodRestart(g,r,f)) {
      checks.note('SAME_POD');
      ordinary = 'NO_ADMISSION';
    }
    checkSelection(g,f,checks);
    checkAnalysis(input,checks);
    if (!same(Object.keys(input).sort(),['facts','grant','request','review']) || !validContext(g,r,f))
      checks.error('INVALID_CONTEXT');
    else {
      const next = operation(g,r,f,checks);
      ordinary ??= next;
    }
  } catch {
    checks.error('INVALID_CONTEXT');
  }
  return explain(checks,ordinary);
}
