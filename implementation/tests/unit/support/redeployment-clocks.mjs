// Fixed synthetic GP26/GP28 exercise. The 12 h comparison is illustrative only.
import assert from 'node:assert/strict';
import {assess} from './reassessment.mjs';
import {nextBasis, seal, trial} from './reassessment-fixture.mjs';
import {fingerprint} from './reassessment-inputs.mjs';

function boundary(x, origin, hours = 24) {
  const instant = seconds => new Date(Date.parse(origin) + (hours * 3600 + seconds) * 1000)
    .toISOString().replace('.000Z','Z');
  const at = instant(0), next = instant(1);
  function stale(verifiedAt) {
    const review = assess({...x, anchor:{...x.anchor, verifiedAt}});
    const {dbAgeSeconds,scanAgeSeconds} = review.attempts[0];
    const {basis,finishedAt} = x.evidence.attempts[0];
    const lag = (Date.parse(finishedAt) - Date.parse(basis.updatedAt)) / 1000;
    assert.ok(lag >= 0 && dbAgeSeconds - scanAgeSeconds === lag);
    assert.equal(dbAgeSeconds, review.requiredDbAgeSeconds);
    if (hours === 12) {
      assert.deepEqual(review.causes, []);
      return scanAgeSeconds > hours * 3600 ? ['STALE_SCAN'] : [];
    }
    return review.causes;
  }
  return {at, next, staleAt:stale(at), staleNext:stale(next)};
}

export function clocks() {
  const x = trial(), scan = x.evidence.attempts[0];
  const db24h = boundary(x, scan.basis.updatedAt);
  const scan24h = boundary(x, scan.finishedAt);
  const illustrativeScan12h = boundary(x, scan.finishedAt, 12);

  // One-second precision also admits simultaneous publication, start and finish.
  const tied = trial(), receipt = tied.evidence.attempts[0];
  const time = receipt.basis.updatedAt;
  receipt.startedAt = receipt.finishedAt = receipt.database.metadata.DownloadedAt = time;
  receipt.database.sha256['metadata.json'] = fingerprint(receipt.database.metadata);
  seal(tied);
  const tied24h = boundary(tied, time);

  const early = trial();
  early.anchor.advisoryAt = early.anchor.verifiedAt = '2026-01-02T06:55:00Z';
  const {causes,redeploy} = assess(early);
  nextBasis(x);
  x.anchor.verifiedAt = db24h.next;
  const changed = assess(x);
  return {db24h, scan24h, tied24h, illustrativeScan12h, advisory:{at:early.anchor.advisoryAt, causes, redeploy},
    replacement:{usedDbSeconds:changed.attempts[0].dbAgeSeconds,
      requiredDbSeconds:changed.requiredDbAgeSeconds, causes:changed.causes}};
}
