// Kubernetes performs the workload and exact-reference checks. The Sigstore
// webhook independently authenticates the selected evidence in the same scope.
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {validateCatalog} from './envelope-authorization.mjs';

const apiVersion = 'admissionregistration.k8s.io/v1';
const containerFields = ['containers','initContainers','ephemeralContainers'];
const restricted = [
  'has(c.securityContext)',
  ...['privileged','allowPrivilegeEscalation','readOnlyRootFilesystem','runAsNonRoot'].map(
    field => 'has(c.securityContext.' + field + ')'),
  '!c.securityContext.privileged', '!c.securityContext.allowPrivilegeEscalation',
  'c.securityContext.runAsNonRoot', 'c.securityContext.readOnlyRootFilesystem',
  'has(c.securityContext.capabilities)', 'has(c.securityContext.capabilities.drop)',
  '"ALL" in c.securityContext.capabilities.drop', '!has(c.securityContext.capabilities.add)',
].join(' && ');

function everyContainer(test) {
  return containerFields.map(f => `(!has(variables.p.${f}) || variables.p.${f}.all(c, ${test}))`).join(' && ');
}

export function renderRuntime(catalogBytes, expectedHash) {
  const catalog = validateCatalog(catalogBytes, expectedHash);
  const namespace = catalog.admission.namespace;
  const namespaceSelector = {matchLabels:{'kubernetes.io/metadata.name':namespace}};
  const images = JSON.stringify(catalog.images.map(entry => entry.image));
  const items = [];
  for (const [resource,group,path] of [['pods','','object.spec'],
    ['deployments','apps','object.spec.template.spec'],['pods/ephemeralcontainers','',null]]) {
    const name = 'gp-envelope-' + resource.replace('/','-');
    const validations = path ? [
      {expression:['hostNetwork','hostPID','hostIPC'].map(k => `(!has(variables.p.${k}) || !variables.p.${k})`).join(' && ') +
        ' && has(variables.p.securityContext) && has(variables.p.securityContext.seccompProfile) && variables.p.securityContext.seccompProfile.type == "RuntimeDefault"',
        message:'RUNTIME: restricted namespaces and RuntimeDefault seccomp required'},
      {expression:everyContainer(restricted),message:'RUNTIME: restricted container security context required'},
      {expression:everyContainer(`c.image in ${images}`),message:'IMAGE_REPOSITORY: trusted preparation must authorize this immutable reference'},
      {expression:'!has(variables.p.volumes) || variables.p.volumes.all(v, !has(v.hostPath))',message:'HOST_PATH: hostPath is outside the protected workload profile'},
    ] : [{expression:'false',message:'EPHEMERAL: the protected namespace excludes debug containers'}];
    const spec = {failurePolicy:'Fail', matchConstraints:{matchPolicy:'Exact',namespaceSelector,
      resourceRules:[{apiGroups:[group],apiVersions:['v1'],operations:['CREATE','UPDATE'],resources:[resource]}]},validations};
    if (path) spec.variables=[{name:'p',expression:path}];
    items.push({apiVersion,kind:'ValidatingAdmissionPolicy',metadata:{name},spec},
      {apiVersion,kind:'ValidatingAdmissionPolicyBinding',metadata:{name},spec:{policyName:name,
        validationActions:['Deny'],matchResources:{namespaceSelector}}});
  }
  return {apiVersion:'v1',kind:'List',items};
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    if (process.argv.length!==4) throw new Error('Usage: envelope-runtime.mjs CATALOG TRUSTED_SHA256');
    console.log(JSON.stringify(renderRuntime(readFileSync(process.argv[2]),process.argv[3]),null,2));
  } catch (error) {
    console.error(error.message);
    process.exitCode=2;
  }
}
