// Fixed, synthetic test inputs. Sealing models an independent source. It is
// deliberately separate from assessment and grants no authenticity.
import {sha, fingerprint, tools, severe} from './reassessment-inputs.mjs';

export const finding = (Severity, PkgName = 'demo') => ({
  VulnerabilityID:'SYNTHETIC-001', PkgName, InstalledVersion:'1.0.0', Severity, FixedVersion:''
});

function artifacts() {
  const config = JSON.stringify({os:'linux',architecture:'amd64',rootfs:{type:'layers',diff_ids:[]}});
  const configDigest = 'sha256:' + sha(config);
  const manifest = JSON.stringify({schemaVersion:2,mediaType:'application/vnd.oci.image.manifest.v1+json',
    config:{mediaType:'application/vnd.oci.image.config.v1+json',digest:configDigest,size:Buffer.byteLength(config)},
    layers:[]});
  const image = 'registry.invalid/lab/quotes-node@sha256:' + sha(manifest);
  const sbom = JSON.stringify({bomFormat:'CycloneDX',specVersion:'1.7',version:1,
    metadata:{tools:{components:[{type:'application',name:'trivy',version:tools.trivy}]},
      component:{'bom-ref':'container',type:'container',name:image,properties:[
        {name:'aquasecurity:trivy:RepoDigest',value:image},
        {name:'aquasecurity:trivy:ImageID',value:configDigest}]}},
    components:[{'bom-ref':'os',type:'operating-system',name:'alpine',version:'3.23'},
      ...['demo','other','base'].map(name => ({'bom-ref':name,type:'library',name,version:'1.0.0',
        purl:(name === 'base' ? 'pkg:apk/alpine/' : 'pkg:npm/') + name + '@1.0.0'}))]});
  const runtime = {image, imageID:image, platform:'linux/amd64', contextSha256:sha('synthetic workload A')};
  const subject = {image, platform:runtime.platform, contextSha256:runtime.contextSha256, configDigest, sbomSha256:sha(sbom)};
  return {subject, evidence:{manifest,config,sbom,runtime,attempts:[]}};
}

export function trial(evaluate, extraTarget) {
  const {subject,evidence} = artifacts();
  const updatedAt = '2026-01-01T08:00:00Z';
  const anchor = {decision:{kind:'SYNTHETIC_PRIOR_GRANT', authorizationId:sha('grant A'), deliveryId:sha('D1'),
    decidedAt:'2026-01-01T09:05:00Z',subject},
    verifiedAt:'2026-01-01T10:00:00Z', advisoryAt:null, subsequent:[],
    targets:[['os-pkgs','alpine','alpine 3.23'],['lang-pkgs','node-pkg','Node.js']],
    required:{dbSha256:sha('synthetic DB 1'),updatedAt,policyRevision:1,securityRevision:1,effectiveAt:updatedAt}};
  if (extraTarget) anchor.targets.push(extraTarget);
  const x = {anchor,evidence};
  append(x, {evaluate, start:'2026-01-01T08:59:00Z'});
  return x;
}

export function nextBasis({anchor}) {
  const updatedAt = '2026-01-02T07:00:00Z';
  anchor.required = {...anchor.required, dbSha256:sha('synthetic DB 2'), updatedAt, effectiveAt:updatedAt};
  anchor.verifiedAt = '2026-01-02T07:45:00Z';
}

export function seal({anchor,evidence}, index = evidence.attempts.length - 1) {
  const scan = evidence.attempts[index];
  if (scan.report) scan.reportSha256 = sha(scan.report);
  if (scan.policy) scan.policySha256 = sha(scan.policy);
  if (index === 0) anchor.decision.scanSha256 = fingerprint(scan);
  else anchor.subsequent[index-1] = fingerprint(scan);
}

// A deterministic stand-in for unit tests. The operational exercise injects
// actual Conftest output on the same JSON via standard input.
function simulated(report) {
  const messages = new Set(JSON.parse(report).Results.flatMap(r => r.Vulnerabilities ?? [])
    .filter(v => severe(v.Severity))
    .map(v => 'VULNERABILITY_BLOCK: ' + v.VulnerabilityID + ' ' + v.PkgName + ' ' + v.Severity
      + ' (whether or not a fix is available)'));
  const failures = [...messages].map(msg => ({msg}));
  return {exitCode:messages.size ? 1 : 0,stderr:'',
    policy:JSON.stringify([{filename:'',namespace:'trivy',successes:Math.max(0,4-messages.size),failures}])};
}

export function append(x, {findings = [], failure, start, evaluate = simulated, alter} = {}) {
  const {anchor,evidence} = x;
  const subject = structuredClone(anchor.decision.subject), basis = structuredClone(anchor.required);
  const after = value => new Date(Date.parse(value) + 60000).toISOString().replace('.000Z','Z');
  const startedAt = start ?? after([basis.effectiveAt,anchor.decision.decidedAt,
    evidence.attempts.at(-1).finishedAt].sort().at(-1));
  const scan = {attempt:evidence.attempts.length + 1, subject, basis, tools:{...tools},
    startedAt, finishedAt:after(startedAt), scannerExit:failure ? (failure === 'SCANNER_ERROR' ? 1 : null) : 0};
  if (failure) scan.failure = failure;
  else {
    const metadata = {Version:2,UpdatedAt:basis.updatedAt,DownloadedAt:startedAt};
    scan.database = {schema:1,metadata,sha256:{'trivy.db':basis.dbSha256,'metadata.json':fingerprint(metadata)}};
    const report = {SchemaVersion:2,ArtifactType:'cyclonedx',ArtifactName:'sbom.cdx.json',Trivy:{Version:tools.trivy},
      Metadata:{Reference:subject.image,RepoDigests:[subject.image],ImageID:subject.configDigest,
        OS:{Family:'alpine',Name:'3.23'}},
      Results:anchor.targets.map(([Class,Type,Target], i) => ({Class,Type,Target,Vulnerabilities:i === 1 ? findings : []}))};
    alter?.(report);
    scan.report = JSON.stringify(report);
    Object.assign(scan, evaluate(scan.report));
  }
  evidence.attempts.push(scan);
  seal(x);
  return scan;
}
