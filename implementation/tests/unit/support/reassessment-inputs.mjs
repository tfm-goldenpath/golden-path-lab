// Strict in-memory subset for one synthetic Node/Alpine image. These checks do
// not establish origin, scanner execution, inventory completeness or permission.
import {createHash} from 'node:crypto';
import {isDeepStrictEqual as same} from 'node:util';

export const sha = bytes => createHash('sha256').update(bytes).digest('hex');
export const fingerprint = value => sha(JSON.stringify(value));
export const hex = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
export const tools = Object.freeze({trivy:'0.76.1', conftest:'0.71.1',
  regoSha256:'7dd38c5a0493fd100c834cc78427097901e79a699e00068f261fba21b9543987'});

export function check(ok, cause = 'INCOMPLETE') {
  if (!ok) throw new RangeError(cause);
}

// Only compact JSON.stringify bytes are in this fixture profile. Reject
// duplicate keys, alternate encodings and truncation even with a matching hash.
function document(bytes, hash, cause) {
  check(typeof bytes === 'string' && hex(hash) && sha(bytes) === hash, cause);
  const data = JSON.parse(bytes);
  check(JSON.stringify(data) === bytes, cause);
  return data;
}

export function inventory(subject, evidence) {
  const {image, platform, contextSha256, configDigest, sbomSha256} = subject;
  check(typeof image === 'string' && /^registry\.invalid\/[a-z0-9-]+(?:\/[a-z0-9-]+)*@sha256:[a-f0-9]{64}$/.test(image)
    && platform === 'linux/amd64' && hex(contextSha256), 'SUBJECT');
  const digest = image.split('@')[1];
  check(same(evidence.runtime, {image, imageID:image, platform, contextSha256}), 'RUNTIME');
  const manifest = document(evidence.manifest, digest.slice(7), 'MANIFEST');
  check(manifest.mediaType === 'application/vnd.oci.image.manifest.v1+json'
    && manifest.schemaVersion === 2 && !('manifests' in manifest), 'UNSUPPORTED_INDEX');
  check(manifest.config.mediaType === 'application/vnd.oci.image.config.v1+json'
    && manifest.config.digest === configDigest && typeof configDigest === 'string'
    && configDigest.startsWith('sha256:') && configDigest !== digest
    && manifest.config.size === Buffer.byteLength(evidence.config), 'CONFIG');
  const config = document(evidence.config, configDigest.slice(7), 'CONFIG');
  check(config.os === 'linux' && config.architecture === 'amd64' && !('variant' in config), 'CONFIG');

  const sbom = document(evidence.sbom, sbomSha256, 'SBOM');
  const root = sbom.metadata.component;
  const property = (key, value) => same(root.properties.filter(p => p.name === 'aquasecurity:trivy:' + key)
    .map(p => p.value), [value]);
  check(sbom.bomFormat === 'CycloneDX' && sbom.specVersion === '1.7' && sbom.version === 1
    && root.type === 'container' && root.name === image
    && property('RepoDigest', image) && property('ImageID', configDigest)
    && same(sbom.metadata.tools.components.map(t => [t.name,t.version]), [['trivy', tools.trivy]]), 'SBOM');
  const refs = [root,...sbom.components].map(c => c['bom-ref']);
  check(refs.every(token) && new Set(refs).size === refs.length
    && sbom.components.every(c => ['operating-system','library'].includes(c.type)), 'SBOM');
  const os = sbom.components.filter(c => c.type === 'operating-system');
  check(os.length === 1 && os[0].name === 'alpine' && token(os[0].version), 'SBOM');
  const packages = new Set(), kinds = new Set();
  for (const c of sbom.components.filter(c => c.type === 'library')) {
    check(token(c.name) && token(c.version), 'SBOM');
    const kind = c.purl.startsWith('pkg:npm/') ? 'lang-pkgs' : 'os-pkgs';
    const prefix = kind === 'lang-pkgs' ? 'pkg:npm/' : 'pkg:apk/alpine/';
    const id = JSON.stringify([kind,c.name,c.version]);
    check(!packages.has(id) && c.purl === prefix + c.name + '@' + c.version, 'SBOM');
    packages.add(id);
    kinds.add(kind);
  }
  check(kinds.size === 2, 'SBOM');
  return {os:{Family:'alpine', Name:os[0].version}, packages};
}

const token = s => typeof s === 'string' && /^[a-zA-Z0-9._+-]{1,100}$/.test(s);
export const severities = Object.freeze(['UNKNOWN','LOW','MEDIUM','HIGH','CRITICAL']);
export const severe = level => level === 'HIGH' || level === 'CRITICAL';

// Conftest deduplicates messages. Different targets can still identify distinct risks.
function policy(scan, expected) {
  const rows = document(scan.policy, scan.policySha256, 'POLICY_ERROR');
  check(Array.isArray(rows) && rows.length === 1 && scan.stderr === '', 'POLICY_ERROR');
  const [row] = rows;
  const failures = row.failures === undefined ? [] : row.failures;
  check(row.namespace === 'trivy' && row.filename === '' && Array.isArray(failures)
    && ['warnings','errors','exceptions'].every(k => !(k in row) || same(row[k], []))
    && row.successes === Math.max(0, 4 - expected.size)
    && same(failures.map(f => f.msg).sort(), [...expected].sort())
    && scan.exitCode === (expected.size ? 1 : 0), 'POLICY_ERROR');
}

export function findings(scan, inventory, targets) {
  const raw = document(scan.report, scan.reportSha256, 'REPORT');
  const {image, configDigest} = scan.subject;
  check(raw.SchemaVersion === 2 && raw.ArtifactType === 'cyclonedx' && raw.ArtifactName === 'sbom.cdx.json'
    && same(raw.Trivy, {Version:tools.trivy}) && raw.Metadata.Reference === image
    && same(raw.Metadata.RepoDigests, [image]) && raw.Metadata.ImageID === configDigest
    && same(raw.Metadata.OS, inventory.os), 'REPORT');
  check(Array.isArray(raw.Results) && raw.Results.length > 0, 'COVERAGE');
  const scopes = raw.Results.map(r => [r.Class,r.Type,r.Target]);
  const keys = scopes.map(s => JSON.stringify(s));
  check(new Set(keys).size === keys.length && same([...keys].sort(), targets.map(t => JSON.stringify(t)).sort())
    && scopes.some(([c,t]) => c === 'os-pkgs' && t === 'alpine')
    && scopes.some(([c,t]) => c === 'lang-pkgs' && t === 'node-pkg')
    && scopes.every(([c,t,name]) => typeof name === 'string' && name.trim()
      && (c === 'os-pkgs' ? t === 'alpine' : c === 'lang-pkgs' && ['node-pkg','npm'].includes(t))), 'COVERAGE');

  const found = new Map(), expected = new Set();
  for (const [index,result] of raw.Results.entries()) {
    const rows = result.Vulnerabilities ?? [];
    check(Array.isArray(rows), 'FINDING');
    for (const row of rows) {
      const {VulnerabilityID:id, PkgName:name, InstalledVersion:version, Severity:level, FixedVersion:fix = ''} = row;
      check(token(id) && token(name) && token(version) && severities.includes(level) && typeof fix === 'string'
        && inventory.packages.has(JSON.stringify([result.Class,name,version])), 'FINDING');
      const key = JSON.stringify([...scopes[index],id,name,version]);
      check(!found.has(key) || same(found.get(key), {level,fix}), 'CONFLICT');
      found.set(key, {level,fix});
      if (severe(level)) expected.add('VULNERABILITY_BLOCK: ' + id + ' ' + name + ' ' + level
        + ' (whether or not a fix is available)');
    }
  }
  policy(scan, expected);
  return found;
}
