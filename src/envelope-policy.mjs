// Render a policy for one prepared image. Only the trusted coordinator supplies
// the catalog digest. The workload is never an input to policy generation.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {CHECKS, RESULTS_POLICY_VERSION} from './contracts.mjs';
import {validateCatalog} from './envelope-authorization.mjs';

const quote = JSON.stringify;
const rego = rules => ['package sigstore', 'default isCompliant = false', 'isCompliant {',
  ...rules.map(rule => '  ' + rule), '}', ''].join('\n');

function predicateRules(kind, entry) {
  const repository = quote(entry.source.repository);
  const commit = quote(entry.source.commit);
  switch (kind) {
    case 'signature':
      return ['is_object(input.predicate)'];
    case 'sbom':
      return [
        'p := input.predicate', 'p.bomFormat == "CycloneDX"', 'p.specVersion == "1.7"',
        'is_number(p.version)', 'p.version >= 1', 'round(p.version) == p.version',
        'is_array(p.components)', 'count(p.components) > 0',
        'trim_space(p.metadata.component.name) != ""', 'trim_space(p.metadata.component.type) != ""',
        'valid := [i | c := p.components[i]; trim_space(c.name) != ""; trim_space(c.type) != ""]',
        'count(valid) == count(p.components)',
      ];
    case 'provenance':
      return [
        'b := input.predicate.buildDefinition',
        'b.buildType == "https://tfm-goldenpath.dev/buildtypes/local/v1"',
        'input.predicate.runDetails.builder.id == "https://tfm-goldenpath.dev/builders/local-development"',
        `b.externalParameters.workflow.repository == ${repository}`,
        `b.externalParameters.workflow.path == ${quote(entry.producer)}`,
        `b.resolvedDependencies[0].digest.gitCommit == ${commit}`,
        ...(entry.consumerBinding ? [`b.externalParameters.goldenPath == ${quote(entry.consumerBinding)}`] : []),
      ];
    case 'results':
      return [
        'p := input.predicate', 'p.result == "PASS"', `p.policyVersion == ${quote(RESULTS_POLICY_VERSION)}`,
        `p.source.repository == ${repository}`, `p.source.commit == ${commit}`,
        ...CHECKS.map(check => `p.checks[${quote(check)}] == "PASS"`),
        ...(entry.consumerBinding ? [`p.goldenPath == ${quote(entry.consumerBinding)}`] : []),
      ];
    default:
      throw new Error('Unrecognized envelope requirement');
  }
}

export function renderEnvelopePolicy(catalogBytes, expectedCatalogHash, image) {
  const catalog = validateCatalog(catalogBytes, expectedCatalogHash);
  const entry = catalog.images.find(item => item.image === image);
  if (!entry) throw new Error('CONFIGURATION_ERROR: image absent from trusted preparation');
  const digest = image.split('@sha256:')[1];
  const selection = [];
  const attestations = [];
  for (const [kind, evidence] of Object.entries(entry.evidence)) {
    const rules = [
      `input.predicateType == ${quote(evidence.predicateType)}`,
      'is_array(input.subject)', 'count(input.subject) > 0',
      `count([i | input.subject[i].digest.sha256 == ${quote(digest)}]) == count(input.subject)`,
      ...predicateRules(kind, entry),
    ];
    attestations.push({name:kind, predicateType:evidence.predicateType, policy:{type:'rego', data:rego(rules)}});
    selection.push(`input.authorityMatches.trusted.attestations.${kind}[_].digest == ${quote('sha256:' + evidence.envelopeSha256)}`);
  }
  // The name stays stable across E1 -> E2 for this image. The admission
  // installer owns namespace opt-in and fail-closed handling of unmatched images.
  const key = createHash('sha256').update(image).digest('hex').slice(0,40);
  return {
    apiVersion:'policy.sigstore.dev/v1beta1', kind:'ClusterImagePolicy',
    metadata:{name:'gp-envelope-' + key},
    spec:{mode:'enforce', images:[{glob:image}],
      authorities:[{name:'trusted', key:{data:catalog.authority.publicKey}, signatureFormat:'legacy', attestations}],
      policy:{type:'rego', data:rego(selection)}},
  };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const [file, hash, image] = process.argv.slice(2);
    if (process.argv.length !== 5) throw new Error('Usage: envelope-policy.mjs CATALOG TRUSTED_SHA256 IMAGE');
    console.log(JSON.stringify(renderEnvelopePolicy(readFileSync(file), hash, image), null, 2));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 2;
  }
}
