import {validateProvenance, RESULTS_TYPE} from './contracts.mjs';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {parseEnvelopes} from './bundle-envelope.mjs';
import {statementFromVerifiedBundle} from './verified-bundle-statement.mjs';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// This checks authorisation AFTER `gh attestation verify` has succeeded.
// A JSON file is not itself cryptographic evidence. Keep the CLI output and bundle.
// Contract: https://cli.github.com/manual/gh_attestation_verify
// Certificate extensions are flattened into the certificate JSON by sigstore-go:
// https://github.com/sigstore/sigstore-go/blob/v1.3.0/pkg/fulcio/certificate/summarize.go
// https://github.com/sigstore/sigstore-go/blob/v1.3.0/pkg/fulcio/certificate/extensions.go
const predicateType = 'https://slsa.dev/provenance/v1';
const signatureType = 'https://sigstore.dev/cosign/sign/v1';
const issuer = 'https://token.actions.githubusercontent.com';
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);

function requireCondition(condition, message) {
  if (!condition) throw new Error(message);
}

function validateExpected(expected) {
  requireCondition(object(expected), 'Expected authorisation is required.');
  const { image, digest, repository, commit, identity, ref } = expected;
  requireCondition(typeof image === 'string' && /^ghcr\.io\/[a-z0-9][a-z0-9._/-]*$/.test(image), 'Invalid GHCR image name.');
  requireCondition(typeof digest === 'string' && /^sha256:[a-f0-9]{64}$/.test(digest), 'Invalid image digest.');
  requireCondition(typeof commit === 'string' && /^[a-f0-9]{40}$/.test(commit), 'Invalid source commit.');
  requireCondition(typeof repository === 'string' && /^https:\/\/github\.com\/[^/\s]+\/[^/\s]+$/.test(repository), 'Invalid source repository.');
  requireCondition(typeof ref === 'string' && /^refs\/(heads|tags)\/[^\s]+$/.test(ref), 'Invalid source ref.');
  requireCondition(typeof identity === 'string' && identity.startsWith(`${repository}/.github/workflows/`) && identity.endsWith(`@${ref}`), 'Workflow identity must belong to the expected repository and ref.');
  requireCondition(/^[.]github\/workflows\/[a-zA-Z0-9._-]+[.]ya?ml$/.test(identity.slice(repository.length + 1, -(ref.length + 1))), 'Workflow identity must name one workflow file.');
}
function checkCertificate(verification, expected) {
  const {identity, repository, commit, ref} = expected;
  const certificate = verification.signature?.certificate;
  requireCondition(object(certificate), 'Missing verified certificate.');
  requireCondition(certificate.subjectAlternativeName === identity, 'Workflow identity mismatch.');
  requireCondition(certificate.issuer === issuer, 'OIDC issuer mismatch.');
  requireCondition(certificate.sourceRepositoryURI === repository, 'Source repository mismatch.');
  requireCondition(certificate.sourceRepositoryDigest === commit, 'Source commit mismatch.');
  requireCondition(certificate.sourceRepositoryRef === ref, 'Source ref mismatch.');
  requireCondition(certificate.runnerEnvironment === 'github-hosted', 'The laboratory requires a GitHub-hosted runner.');
}
// The legacy CLI checks an already verified GitHub provenance search. A caller
// that supplied an individual registry bundle must use the selected-object check.
export function validateGithubVerificationResults(results, expected) {
  validateExpected(expected);
  const {image, digest, repository, commit, identity, ref} = expected;
  requireCondition(Array.isArray(results) && results.length > 0, 'No verified GitHub attestations.');

  const rejected = [];
  for (let index = 0; index < results.length; index += 1) {
    try {
      const verification = results[index]?.verificationResult;
      requireCondition(object(verification), 'Missing verificationResult.');
      const statement = verification.statement;
      requireCondition(object(statement) && statement._type === 'https://in-toto.io/Statement/v1', 'Expected an in-toto v1 statement.');
      requireCondition(statement.predicateType === predicateType, 'Unexpected predicate type.');
      requireCondition(object(statement.predicate), 'Missing provenance predicate.');
      requireCondition(Array.isArray(statement.subject) && statement.subject.some(subject =>
        subject?.name === image && subject?.digest?.sha256 === digest.slice('sha256:'.length)), 'Subject does not match the requested image and digest.');

      checkCertificate(verification, expected);
      requireCondition(Array.isArray(verification.verifiedTimestamps) && verification.verifiedTimestamps.some(timestamp =>
        typeof timestamp?.timestamp === 'string' && Number.isFinite(Date.parse(timestamp.timestamp))), 'Missing verified signing timestamp.');

      validateProvenance(statement.predicate, {...expected, mode:'github'});

      return {
        authorised: true,
        matchedResult: index,
        image,
        digest,
        repository,
        commit,
        identity,
        ref,
        predicateType,
        prerequisite: 'successful-gh-attestation-verify',
      };
    } catch (error) {
      rejected.push(`result ${index}: ${error.message}`);
    }
  }
  throw new Error(`No verified attestation satisfies the authorisation policy (${rejected.join('; ')}).`);
}

// Called only after Cosign and gh have each verified this same local input.
// gh returns a parsed bundle and a parsed statement, never the original blob
// serialization. Only the authenticated registry descriptor binds the file bytes.
export function validateSelectedHostedResult(results, bytes, bundleDigest, type, expected, schemaReport) {
  validateExpected(expected);
  requireCondition(expected.image === 'ghcr.io/' + expected.repository.slice('https://github.com/'.length).toLowerCase() + '-quotes-node',
    'Unexpected hosted laboratory image repository.');
  requireCondition([signatureType, 'https://cyclonedx.org/bom', predicateType, RESULTS_TYPE].includes(type),
    'Unexpected hosted evidence requirement.');
  requireCondition(Buffer.isBuffer(bytes) && bytes.length > 0 && bytes.length <= 10_000_000
    && 'sha256:' + createHash('sha256').update(bytes).digest('hex') === bundleDigest, 'Selected bundle bytes differ from the registry descriptor.');
  const selected = JSON.parse(bytes.toString('utf8'));
  requireCondition(object(selected), 'Expected one selected bundle.');
  const [statement] = parseEnvelopes(bytes.toString('utf8'), {bundlesOnly:true});
  const material = selected.verificationMaterial;
  requireCondition(material.certificate && material.tlogEntries?.length > 0, 'Hosted verification requires a certificate and transparency proof.');
  requireCondition(Array.isArray(results) && results.length > 0 && results.length <= 50, 'Missing or excessive verifier rows.');
  const matches = results.filter(row => isDeepStrictEqual(row?.attestation?.bundle, selected));
  requireCondition(matches.length === 1, 'Expected exactly one verifier row for the selected bundle.');
  const row = matches[0], verified = row.verificationResult;
  requireCondition(object(verified) && isDeepStrictEqual(verified.statement, statement), 'Verified output contradicts the selected signed statement.');
  requireCondition(statement.predicateType === type && statement.subject.length === 1, 'Unexpected selected predicate type or subject count.');
  const [subject] = statement.subject;
  // Cosign sign/v1 omits the repository name. The surrounding OCI manifest's
  // subject digest and the registry origin are checked by downloadBundleInventory.
  const allowedName = subject.name === expected.image || (type === signatureType && subject.name === undefined);
  requireCondition(allowedName && subject.digest.sha256 === expected.digest.slice(7), 'Selected subject does not match the authorized image.');
  checkCertificate(verified, expected);
  const cert = verified.signature.certificate;
  requireCondition(cert.buildSignerURI === expected.identity && cert.buildSignerDigest === expected.commit,
    'Certified workflow signer or revision mismatch.');
  requireCondition(Array.isArray(verified.verifiedTimestamps) && verified.verifiedTimestamps.some(timestamp =>
    ['Tlog', 'TimestampAuthority'].includes(timestamp?.type) && typeof timestamp.timestamp === 'string'
      && Number.isFinite(Date.parse(timestamp.timestamp))), 'Missing verified signing time.');
  if (type === predicateType) {
    requireCondition(statement._type === 'https://in-toto.io/Statement/v1', 'Unexpected native provenance statement version.');
    validateProvenance(statement.predicate, {...expected, mode:'github'});
    const {externalParameters:{workflow}, resolvedDependencies} = statement.predicate.buildDefinition;
    requireCondition(Array.isArray(resolvedDependencies) && resolvedDependencies.length === 1
      && resolvedDependencies[0].uri === 'git+' + expected.repository + '@' + expected.ref,
      'Verified source revision belongs to an unexpected dependency.');
    requireCondition(workflow.path === expected.identity.slice(expected.repository.length + 1, -(expected.ref.length + 1))
      && workflow.ref === expected.ref, 'Authenticated provenance workflow path or ref mismatch.');
  } else {
    statementFromVerifiedBundle(bytes.toString('utf8'), expected.digest, type, expected.repository, expected.commit, schemaReport);
  }
  const {image, digest, repository, commit, identity, ref} = expected;
  return {authorised:true, matchedResult:results.indexOf(row), image, digest, repository, commit, identity, ref,
    predicateType:type, selectedBundleDigest:bundleDigest,
    prerequisite:'cosign-verify-blob-attestation-and-gh-attestation-verify', representation:'sigstore-bundle-v0.3'};
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const args = process.argv.slice(2);
    requireCondition(args.length === 7, 'Usage: node scripts/github-attestation.mjs <verified.json> <image> <digest> <repository> <commit> <identity> <ref>');
    const [path, image, digest, repository, commit, identity, ref] = args;
    const results = JSON.parse(readFileSync(path, 'utf8'));
    const authorised = validateGithubVerificationResults(results, { image, digest, repository, commit, identity, ref });
    process.stdout.write(`${JSON.stringify(authorised, null, 2)}\n`);
  } catch (error) {
    process.stderr.write(`GitHub provenance authorisation failed: ${error.message}\n`);
    process.exitCode = 1;
  }
}
