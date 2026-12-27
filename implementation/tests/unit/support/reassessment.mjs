// GP28 research only. Call with plain synthetic data in memory. An independent
// verifier would have to authenticate the entire anchor, timeline and clock.
import {isDeepStrictEqual as same} from 'node:util';
import {check, findings, fingerprint, hex, inventory, severe, severities, tools} from './reassessment-inputs.mjs';

const day = 86400; // Proposed D2 maximum, inclusive to the second.
function utc(value) {
  check(typeof value === 'string' && /^[1-9]\d{3}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value), 'TIME');
  const ms = Date.parse(value);
  check(Number.isFinite(ms) && new Date(ms).toISOString() === value.replace('Z','.000Z'), 'TIME');
  return ms / 1000;
}

function basisAt(basis, time, previous, publications) {
  const {dbSha256, updatedAt, policyRevision, securityRevision, effectiveAt} = basis;
  check(hex(dbSha256) && [policyRevision,securityRevision].every(v => Number.isSafeInteger(v) && v > 0), 'BASIS');
  check(utc(updatedAt) <= utc(effectiveAt) && utc(effectiveAt) <= time, 'TIME');
  check(!publications.has(dbSha256) || publications.get(dbSha256) === updatedAt, 'REGRESSION');
  if (previous && !same(previous, basis)) {
    check(policyRevision >= previous.policyRevision && securityRevision >= previous.securityRevision
      && utc(effectiveAt) > utc(previous.effectiveAt)
      && (dbSha256 === previous.dbSha256 ? updatedAt === previous.updatedAt
        : utc(updatedAt) > utc(previous.updatedAt)), 'REGRESSION');
  }
}

// Position loss never restores continuity. A valid independent receipt is
// still useful for triage even if it moved or a duplicate was injected.
function matchedReceipts(seals, supplied) {
  const matched = new Map();
  for (const scan of supplied) {
    const n = scan?.attempt;
    if (!Number.isSafeInteger(n) || n < 1 || n > seals.length) continue;
    try {
      if (hex(seals[n-1]) && fingerprint(scan) === seals[n-1]) matched.set(n, scan);
    } catch { /* An unencodable candidate cannot match a trusted receipt. */ }
  }
  return matched;
}

function inspect(scan, sequence, context, earliest, previous) {
  const {subject, now, publications, profile, targets} = context;
  check(scan && scan.attempt === sequence, 'ASSOCIATION');
  check(same(scan.subject, subject) && same(scan.tools, tools), 'ASSOCIATION');
  const start = utc(scan.startedAt), end = utc(scan.finishedAt);
  check(earliest <= start && start <= end && end <= now, 'TIME');
  basisAt(scan.basis, start, previous, publications);
  if (scan.failure !== undefined) {
    check(sequence > 1 && ['SCANNER_ERROR','NOT_EXECUTED'].includes(scan.failure)
      && Object.keys(scan).every(key => ['attempt','subject','basis','tools','startedAt','finishedAt',
        'failure','scannerExit'].includes(key))
      && scan.scannerExit === (scan.failure === 'SCANNER_ERROR' ? 1 : null), 'CONFLICT');
    return {end, observation:scan.failure};
  }
  check(scan.scannerExit === 0, 'SCANNER_ERROR');
  const {database, basis} = scan;
  check(database.schema === 1 && !('java' in database) && database.metadata.Version === 2
    && database.metadata.UpdatedAt === basis.updatedAt && database.sha256['trivy.db'] === basis.dbSha256
    && database.sha256['metadata.json'] === fingerprint(database.metadata), 'DATABASE');
  if ('DownloadedAt' in database.metadata) {
    const downloaded = utc(database.metadata.DownloadedAt);
    check(utc(basis.updatedAt) <= downloaded && downloaded <= start, 'TIME');
  }
  const rows = findings(scan, profile, targets);
  const blocking = [...rows.values()].filter(r => severe(r.level)).length;
  check(sequence > 1 || !blocking, 'HISTORY');
  const unknown = [...rows.values()].filter(r => r.level === 'UNKNOWN').length;
  return {end, start, rows, blocking, unknown, observation:blocking ? 'SEVERE' : 'NO_BLOCKER_OBSERVED'};
}

function compare(rows, prior) {
  const delta = {added:0, escalated:0, decreased:0, reclassified:0, repeated:0, unseen:0};
  for (const [key, {level}] of rows) {
    const earlier = prior.get(key);
    if (!earlier) delta.added++;
    else if (earlier.level === level) delta.repeated++;
    else if (earlier.level === 'UNKNOWN' || level === 'UNKNOWN') delta.reclassified++;
    else if (severities.indexOf(level) > severities.indexOf(earlier.level)) delta.escalated++;
    else delta.decreased++;
  }
  for (const key of prior.keys()) if (!rows.has(key)) delta.unseen++;
  return delta;
}

function cause(error) {
  return error instanceof RangeError && /^[A-Z_]+$/.test(error.message) ? error.message : 'INCOMPLETE';
}

// No automatic resolution. A failed, incomplete or later clean attempt cannot
// erase an earlier confirmed risk. Attempt numbers come from the trusted order.
export function assess(input) {
  const publications = new Map();
  let invalid = false, history = 'UNVERIFIED';
  const attempts = [], unresolved = new Set(), causes = [];
  let previous, last, changed = false, prior = new Map(), requiredDbAgeSeconds = null;
  try {
    const {anchor, evidence} = input;
    check(Array.isArray(evidence.attempts) && Array.isArray(anchor.targets));
    const {decision, verifiedAt, required, advisoryAt, targets, subsequent} = anchor;
    const {subject, decidedAt, scanSha256} = decision;
    const now = utc(verifiedAt), issued = utc(decidedAt);
    check(issued <= now, 'TIME');
    check(decision.kind === 'SYNTHETIC_PRIOR_GRANT' && hex(decision.authorizationId)
      && hex(decision.deliveryId) && Array.isArray(subsequent), 'HISTORY');
    const profile = inventory(subject, evidence);
    const context = {subject, now, publications, profile, targets};
    const seals = [scanSha256, ...subsequent];
    let earliest = issued;
    const receipts = matchedReceipts(seals, evidence.attempts);
    const ordered = evidence.attempts.length === seals.length
      && seals.every((_, i) => evidence.attempts[i]?.attempt === i + 1);
    history = ordered ? 'ORDERED' : 'DISCONTINUOUS';
    if (!ordered) {
      invalid = true;
      causes.push('ASSOCIATION');
    }
    for (const index of seals.keys()) {
      const row = {attempt:index + 1, observation:'ERROR'};
      attempts.push(row);
      const scan = receipts.get(index + 1);
      try {
        const result = inspect(scan, index + 1, context, index ? earliest : -Infinity, previous);
        if (!index) check(result.end <= issued, 'TIME');
        // Commit chronology only after validating this receipt. An invalid
        // entry cannot dictate the digest or clock used to check later ones.
        publications.set(scan.basis.dbSha256, scan.basis.updatedAt);
        if (index) earliest = result.end;
        row.observation = result.observation;
        if (index && !same(scan.basis, previous)) changed = true;
        if (result.rows) {
          row.dbAgeSeconds = now - utc(scan.basis.updatedAt);
          row.scanAgeSeconds = now - result.end;
          row.blocking = result.blocking;
          row.unknown = result.unknown;
          for (const [key, finding] of result.rows) if (severe(finding.level)) unresolved.add(key);
          if (!invalid && prior) row.delta = compare(result.rows, prior);
          // A newly selected completed assessment replaces part of the decision
          // basis even when the report bytes match the first scan.
          if (index) changed = true;
        }
        prior = result.rows;
        previous = scan.basis;
        last = result;
      } catch (error) {
        row.cause = cause(error);
        causes.push(row.cause);
        history = 'DISCONTINUOUS';
        invalid = true;
        last = undefined;
      }
    }
    basisAt(required, now, previous, publications);
    requiredDbAgeSeconds = now - utc(required.updatedAt);
    const advisory = advisoryAt === null ? null : utc(advisoryAt);
    check(advisory === null || advisory <= now, 'TIME');
    if (last && !last.rows) causes.push(last.observation);
    if (previous && !same(previous, required)) {
      changed = true;
      causes.push('BASIS_CHANGED');
    }
    if (advisory !== null) {
      changed = true;
      if (!last?.rows || last.start <= advisory || utc(previous.updatedAt) <= advisory) causes.push('ADVISORY');
    }
    const current = attempts.at(-1);
    if (requiredDbAgeSeconds > day || current.dbAgeSeconds > day) causes.push('STALE_DB');
    if (current.scanAgeSeconds > day) causes.push('STALE_SCAN');
  } catch (error) {
    causes.unshift(cause(error));
    invalid = true;
  }
  if (unresolved.size) causes.unshift('UNRESOLVED_SEVERE');
  const error = invalid || !last?.rows;
  const operations = unresolved.size ? 'TRIAGE' : error ? 'INVESTIGATE' : causes.length ? 'RESCAN' : 'REVIEW';
  const redeploy = unresolved.size ? 'HOLD_RISK' : error ? 'HOLD_ERROR'
    : causes.length ? 'REFRESH_AND_RESCAN' : changed ? 'NEW_AUTHORITY' : 'REVERIFY';
  const needsNewAuthority = changed || unresolved.size > 0 ? true : error ? null : false;
  return {trust:'SYNTHETIC_ONLY', history, attempts, requiredDbAgeSeconds, unresolved:unresolved.size,
    causes:[...new Set(causes)], operations, redeploy, needsNewAuthority};
}
