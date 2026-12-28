// Closed projection for the synthetic exercise only. No Kubernetes equivalence.
import {isDeepStrictEqual as same} from 'node:util';
import {hex} from './reassessment-inputs.mjs';

export const controllers = ['reconcile','spawn','replace'];
export const operations = [...controllers,'deploy','retry','rollback','scale'];
const types = ['sign/v1','cyclonedx','slsa','results'];
const ids = ['statement','representation','signature','bundle'];
export const scopeKeys = ['actor','controller','rights','trust','policy'];
export const fields = ['consumer','source','commit','engine','config','environment','cluster',
  'namespace','namespaceUid','workload','workloadUid','serviceAccount','accountUid','command'];
export const token = s => typeof s === 'string' && /^[a-zA-Z0-9._/-]{1,128}$/.test(s);
export const positive = n => Number.isSafeInteger(n) && n > 0;
export const unique = a => Array.isArray(a) && a.length > 0 && new Set(a).size === a.length;
export const exact = (obj,keys) => obj && Object.getPrototypeOf(obj) === Object.prototype
  && same(Object.keys(obj).sort(),[...keys].sort());
const one = (v,...opts) => opts.includes(v);
export const validTime = s => typeof s === 'string' && /^[1-9]\d{3}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s)
  && Number.isFinite(Date.parse(s)) && new Date(s).toISOString() === s.slice(0,-1)+'.000Z';

export const image = v => typeof v === 'string'
  && /^registry\.invalid\/[a-z0-9-]+(?:\/[a-z0-9-]+)*@sha256:[0-9a-f]{64}$/.test(v);
export const extras = v => Array.isArray(v) && v.every(s => typeof s === 'string' && s.length > 0);
function intent(i) {
  return exact(i,[...fields,'image','replicas','extraImages']) && fields.every(k => token(i[k]))
    && image(i.image) && positive(i.replicas) && extras(i.extraImages);
}
const state = s => exact(s,['deliveryId','generation','intent']) && hex(s.deliveryId)
  && positive(s.generation) && intent(s.intent);
const scope = s => exact(s,scopeKeys) && scopeKeys.every(k => token(s[k]));

// Independent of write rights. Both identities and both states must be
// present and valid. Two absent values comparing equal prove nothing.
export function samePodRestart(g,r,f) {
  return r?.operation === 'restart' && f?.operation === 'restart'
    && token(f.podUid) && f.originalPodUid === f.podUid
    && f.lineage === 'current' && f.response === 'acknowledged'
    && state(f.expected) && same(f.live,f.expected)
    && f.expected.deliveryId === g?.deliveryId && r.deliveryId === g.deliveryId
    && same(f.expected.intent,g.intent) && same(r.intent,g.intent) && same(f.effective,r.intent);
}

export function validContext(g,r,f) {
  return exact(g,['original','authorizationId','deliveryId','scope','intent','selection','contextSha256','sbomSha256',
    'maxReplicas','operations','from','until',...('reuse' in g ? ['reuse'] : [])])
    && (!('reuse' in g) || typeof g.reuse === 'boolean') && positive(g.maxReplicas)
    && unique(g.operations) && g.operations.every(o => operations.includes(o))
    && exact(r,['authorizationId','deliveryId','attemptId','operation','intent'])
    && exact(f,['security','authorizationId','operation','scope','effective','now','authorization','key','cache',
      'registry','verifier','rights','destination','lineage','podUid','originalPodUid','attempts','deliveries',
      'previous','expected','response','live','selected','proofs'])
    && [g.authorizationId,g.deliveryId,g.contextSha256,g.sbomSha256,r.authorizationId,r.deliveryId,
      r.attemptId,f.authorizationId].every(hex)
    && [r.operation,f.operation].every(o => one(o,...operations,'restart'))
    && [g.intent,r.intent,f.effective].every(intent) && !g.intent.extraImages.length
    && g.intent.replicas <= g.maxReplicas && [f.expected,f.previous,f.live].every(state)
    && [g.scope,f.scope].every(scope) && [f.now,g.from,g.until].every(validTime) && g.from < g.until
    && [f.attempts,f.deliveries].every(a => unique(a) && a.every(hex))
    && unique([g.authorizationId,...f.attempts,...f.deliveries])
    && f.deliveries.includes(g.deliveryId) && f.deliveries.includes(f.previous.deliveryId)
    && ['environment','cluster','namespace','namespaceUid','workload','workloadUid']
      .every(k => f.previous.intent[k] === g.intent[k])
    && f.previous.deliveryId !== g.deliveryId && f.expected.deliveryId === g.deliveryId
    && f.expected.generation === f.previous.generation + 1 && same(f.expected.intent,g.intent)
    && [f.authorization,f.key].every(v => one(v,'current','revoked','unknown'))
    && one(f.cache,'fresh','stale') && one(f.registry,'complete','unavailable','partial')
    && one(f.verifier,'ready','unavailable') && [f.rights,f.destination].every(v => one(v,'allowed','denied','unknown'))
    && one(f.lineage,'current','foreign','unknown') && [f.podUid,f.originalPodUid].every(token)
    && one(f.response,'timeout','lost','acknowledged');
}

function identities(list, proof = false) {
  const keys = proof ? ['image','contextSha256','sbomSha256','authorizationId','scanSha256','verdict'] : [];
  return Array.isArray(list) && list.length === types.length
    && types.every(t => list.some(p => p?.type === t))
    && list.every(p => exact(p,['type',...ids,...keys]) && ids.every(k => hex(p[k])))
    && unique(list.flatMap(p => ids.map(k => p[k])));
}

// A complete inventory here means a complete lookup of the four selected
// entries. A registry outage cannot establish absence. Never sort by recency.
export function checkSelection(g,f,result) {
  const {deny,error,renew} = result;
  if (f.registry !== 'complete') error('REGISTRY_UNAVAILABLE');
  if (!Array.isArray(f.proofs)) return error('INVALID_INVENTORY');
  if (![g.authorizationId,g.sbomSha256,g.contextSha256,g.original?.decision?.scanSha256].every(hex)
      || !image(g.intent?.image)) return error('UNKNOWN_BINDING');
  const bound = p => p.image === g.intent.image && p.contextSha256 === g.contextSha256
    && p.sbomSha256 === g.sbomSha256 && p.authorizationId === g.authorizationId
    && hex(p.scanSha256) && p.scanSha256 === g.original?.decision?.scanSha256;
  const matches = (p,s) => p.type === s.type && ids.every(k => p[k] === s[k]);
  const selections = [g.selection,f.selected].filter(list => identities(list));
  for (const p of f.proofs) {
    if (p?.verdict === 'rejected' && bound(p) && selections.some(list => list.some(s => matches(p,s))))
      deny('PROOF_REJECTED');
  }
  if (selections.length !== 2) return error('SELECTION_AMBIGUOUS');
  if (f.registry !== 'complete') return;
  if (f.proofs.length < types.length) return deny('MISSING_PROOF');
  if (f.proofs.length > types.length) return error('AMBIGUOUS_PROOFS');
  if (!identities(f.proofs,true)) return deny('CORRUPT_PROOF');
  for (const type of types) {
    const original = g.selection.find(p => p.type === type);
    const chosen = f.selected.find(p => p.type === type);
    const proof = f.proofs.find(p => p.type === type);
    if (!same(original,chosen)) renew('SELECTION_CHANGED');
    if (!matches(proof,chosen) || !bound(proof)) deny('PROOF_BINDING');
    if (!one(proof.verdict,'verified','rejected')) error('UNKNOWN_PROOF');
  }
}
