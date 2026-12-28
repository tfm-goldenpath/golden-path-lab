// Fixed scenarios only. Successful execution means the exercise matched its
// proposed oracles, never that an operation is authorized.
import {matrix} from '../unit/support/redeployment-matrix.mjs';
import {clocks} from '../unit/support/redeployment-clocks.mjs';

function demonstrate() {
  const rows = matrix();
  const {db24h,scan24h,tied24h,illustrativeScan12h,advisory,replacement} = clocks();
  const action = key => rows.get(key).action;
  console.log('SYNTHETIC ONLY | 31 modeled operations | 0 admissions | no writes');
  console.log('D7/T1 timed out. Read live state first. Unchanged predecessor, T2',action('1'));
  console.log('D7 response lost, exact intent already present',action('2'));
  console.log('D8 same scope with explicit reuse',action('8'),'| without reuse',action('8a'));
  console.log('D9 changed configuration',action('9'),'| D10 rollback',action('17'));
  console.log('A1 revoked',action('18a'),'| unknown status',action('24a'),'| same Pod restart',action('5'));
  console.log('Early advisory',advisory.at,advisory.redeploy,'| confirmed CRITICAL',action('20'));
  console.log('D2 inclusive 24 h. First stale DB',db24h.next,'| scan',scan24h.next);
  console.log('Equal timestamps expire together at',tied24h.next,'| illustrative 12 h scan',illustrativeScan12h.next);
  console.log('At first DB expiry, used and newly required DB ages in seconds',
    replacement.usedDbSeconds,replacement.requiredDbSeconds);
  console.log(JSON.stringify({origin:'SYNTHETIC_ONLY',write:false,modeled:rows.size,admissions:0,
    outcomes:{T2:action('1'),lost:action('2'),D8:action('8'),D9:action('9'),D10:action('17'),
      revoked:action('18a'),advisory:advisory.redeploy,critical:action('20'),stale:action('21')}}));
}

try {
  if (process.argv.length !== 2) throw new Error();
  demonstrate();
} catch {
  console.error('Offline synthetic exercise failed. Run the redeployment unit tests for details.');
  process.exitCode = 1;
}
