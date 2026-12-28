// Bind GP28 to the protected D7 decision and the current independent view.
// No summary provided by a requester can select a successful scan.
import {isDeepStrictEqual as same} from 'node:util';
import {exact, image} from './redeployment-inputs.mjs';
import {assess} from './reassessment.mjs';

export function checkAnalysis({grant:g, request:r, facts:f, review}, {deny,error,renew,refresh,note}) {
  const {decision,targets} = g.original;
  const {subject} = decision;
  const {required,subsequent,advisoryAt} = f.security;
  const anchor = {decision,targets,verifiedAt:f.now,required,subsequent,advisoryAt};
  if (decision.authorizationId !== g.authorizationId || decision.deliveryId !== g.deliveryId ||
      subject.image !== g.intent.image ||
      subject.contextSha256 !== g.contextSha256 || subject.sbomSha256 !== g.sbomSha256)
    return error('UNBOUND_ANALYSIS');
  if (decision.decidedAt !== g.from || !same(review?.anchor,anchor) ||
      !exact(g.original,['decision','targets']) || !exact(review,['anchor','evidence']) ||
      !exact(review?.evidence,['manifest','config','sbom','runtime','attempts']) ||
      !exact(decision,['kind','authorizationId','deliveryId','decidedAt','subject','scanSha256']) ||
      !exact(subject,['image','platform','contextSha256','configDigest','sbomSha256']) ||
      !exact(required,['dbSha256','updatedAt','policyRevision','securityRevision','effectiveAt']) ||
      !exact(f.security,['advisoryAt','required','subsequent']))
    error('ASSESSMENT_SUBSTITUTION');

  const result = assess({anchor,evidence:review?.evidence});
  if (result.redeploy === 'HOLD_RISK') deny('CONFIRMED_SEVERE');
  if (result.history !== 'ORDERED' || result.redeploy === 'HOLD_ERROR') error('ANALYSIS_ERROR');
  for (const reason of result.causes) {
    if (['STALE_DB','STALE_SCAN','ADVISORY','BASIS_CHANGED'].includes(reason)) refresh(reason);
    else note(reason);
  }
  if (result.needsNewAuthority) renew('REPLACE_ANALYSIS');
  if (image(r?.intent?.image) && r.intent.image !== subject.image) renew('OWN_SCAN_REQUIRED');
  if (required && f.scope?.policy !== 'p'+required.policyRevision) error('POLICY_BASIS_MISMATCH');
}
