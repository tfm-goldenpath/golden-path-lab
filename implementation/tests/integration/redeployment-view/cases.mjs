// Display text for the fixed exercises in redeployment-matrix.mjs.
// Each translation gives a title, an observation and a check for the operator.
const operations = {en:'Operations', es:'Operaciones'};
const platform = {en:'Platform', es:'Plataforma'};
const policy = {en:'Policy administrator', es:'Responsable de políticas'};
const verifier = {en:'Verification', es:'Verificación'};
const trust = {en:'Trust owner', es:'Responsable de confianza'};
const security = {en:'Security', es:'Seguridad'};

const cases = {
  '1': {
    family:'retry', owner:operations,
    en:['Request timed out',
      'Attempt T1 for delivery D7 timed out. The live state still matches D6 exactly.',
      'Recheck the intent, grant and evidence before considering another attempt (T2) for D7.'],
    es:['Tiempo de espera agotado',
      'Se agotó el tiempo de espera del intento T1 de la entrega D7. El estado observado aún coincide con D6.',
      'Revisa la intención, el permiso y las evidencias antes de plantear otro intento (T2) para D7.']
  },
  '2': {
    family:'retry', owner:operations,
    en:['Lost API response',
      'The API response was lost. The live state already matches delivery D7.',
      'Compare the UID, generation, template and digest with D7. Monitor the result without repeating the write.'],
    es:['Respuesta de la API perdida',
      'Se perdió la respuesta de la API. El estado observado ya coincide con la entrega D7.',
      'Compara el UID, la generación, la plantilla y el digest con D7. Observa el resultado sin repetir la escritura.']
  },
  '3': {
    family:'workload', owner:platform,
    en:['Deployment reconciliation',
      'The same controller is reconciling the approved Deployment revision. Its template is unchanged.',
      'Verify the controller identity and compare the live revision with the approved one.'],
    es:['Reconciliación del Deployment',
      'El mismo controlador reconcilia la revisión aprobada del Deployment. La plantilla sigue intacta.',
      'Verifica la identidad del controlador y compara la revisión actual con la aprobada.']
  },
  '4': {
    family:'workload', owner:platform,
    en:['New ReplicaSet and Pods',
      'The controller requests new Pods under a ReplicaSet linked to the current Deployment.',
      'Trace the owner references back to the Deployment and check the final Pod specification.'],
    es:['Nuevo ReplicaSet y nuevos Pods',
      'El controlador solicita nuevos Pods de un ReplicaSet vinculado al Deployment actual.',
      'Sigue las referencias de propietario hasta el Deployment y revisa la especificación final del Pod.']
  },
  '5': {
    family:'workload', owner:platform,
    en:['Restart in the same Pod',
      'The process restarts with the same Pod UID and pinned image. This produces no new admission request.',
      'Check the Pod UID and image digest. Review any remaining risk before the next write.'],
    es:['Reinicio en el mismo Pod',
      'El proceso se reinicia con el mismo UID de Pod y la misma imagen fijada. No hay otra solicitud de admisión.',
      'Comprueba el UID del Pod y el digest de la imagen. Revisa los riesgos antes de la próxima escritura.']
  },
  '6': {
    family:'workload', owner:platform,
    en:['Replacing a failed Pod',
      'The controller requests a replacement Pod. The parent revision and approved template are unchanged.',
      'Check that the replacement belongs to the current ReplicaSet and matches its approved template.'],
    es:['Sustitución de un Pod fallido',
      'El controlador solicita otro Pod para sustituir al fallido. El ReplicaSet y la plantilla aprobada siguen intactos.',
      'Comprueba que el sustituto pertenece al ReplicaSet vigente y coincide con su plantilla aprobada.']
  },
  '7': {
    family:'workload', owner:platform,
    en:['Scaling from one replica to two',
      'The request changes the replica count from one to two. The grant sets an upper limit of three.',
      'Check who requested the change and which replica count the new authorization would cover.'],
    es:['De una réplica a dos',
      'Se solicita pasar de una réplica a dos. El permiso fija un máximo de tres.',
      'Comprueba quién solicita el cambio y cuántas réplicas cubriría la nueva autorización.']
  },
  '8': {
    family:'scope', owner:operations,
    en:['New delivery with a reusable grant',
      'Delivery D8 keeps the same digest and context as D7. Grant A1 explicitly permits reuse.',
      'Recheck all four original statements, scan freshness, trust and effective permissions for D8.'],
    es:['Entrega con permiso reutilizable',
      'La entrega D8 conserva el digest y el contexto de D7. El permiso A1 admite expresamente la reutilización.',
      'Revisa las cuatro declaraciones originales, la vigencia del análisis, la confianza y los permisos efectivos de D8.']
  },
  '8a': {
    family:'scope', owner:policy,
    en:['Single-delivery grant',
      'Grant A1 only covers delivery D7. The new request is for D8 with the same digest and context.',
      'Check the scope of A1 and request a separate authorization for D8.'],
    es:['Permiso para una sola entrega',
      'El permiso A1 solo cubre la entrega D7. La nueva solicitud corresponde a D8 con el mismo digest y contexto.',
      'Comprueba el alcance de A1 y solicita una autorización propia para D8.']
  },
  '9': {
    family:'scope', owner:policy,
    en:['Configuration change',
      'Delivery D9 keeps the same image and changes the configuration from config1 to config2.',
      'Compare the new configuration and template with the source commit under review.'],
    es:['Cambio de configuración',
      'La entrega D9 conserva la imagen y cambia la configuración de config1 a config2.',
      'Contrasta la nueva configuración y la plantilla con el commit de origen que se está revisando.']
  },
  '10': {
    family:'scope', owner:policy,
    en:['Different namespace',
      'The destination changes from namespace lab to blue. Its UID also changes.',
      'Compare the live namespace UID with the one recorded for the approved destination.'],
    es:['Otro espacio de nombres',
      'El espacio de nombres de destino cambia de lab a blue. También cambia su UID.',
      'Contrasta el UID actual del espacio de nombres con el registrado para el destino aprobado.']
  },
  '11': {
    family:'scope', owner:policy,
    en:['Different cluster',
      'The request targets cluster2. The existing grant names cluster1.',
      'Verify the identity and trust settings established when the destination cluster was provisioned.'],
    es:['Otro clúster',
      'La solicitud apunta a cluster2. El permiso existente identifica a cluster1.',
      'Verifica la identidad y la configuración de confianza establecidas al crear el clúster de destino.']
  },
  '12': {
    family:'scope', owner:policy,
    en:['Different service account',
      'The workload requests a service account with a different name and UID.',
      'Check the new account UID and its effective permissions in the destination namespace.'],
    es:['Otra cuenta de servicio',
      'La carga solicita una cuenta de servicio con otro nombre y otro UID.',
      'Revisa el UID de la nueva cuenta y sus permisos efectivos en el espacio de nombres de destino.']
  },
  '13': {
    family:'scope', owner:policy,
    en:['Different image repository',
      'The digest stays the same, but the image now comes from a mirror repository.',
      'Check the approved repository and verify the evidence bound to the mirror and digest.'],
    es:['Otro repositorio de imagen',
      'El digest se mantiene, pero la imagen procede ahora de un repositorio espejo.',
      'Consulta qué repositorio está aprobado y verifica las evidencias vinculadas al espejo y al digest.']
  },
  '14': {
    family:'scope', owner:verifier,
    en:['Different image digest',
      'The repository is unchanged. The requested digest identifies a different image.',
      'Verify the scan and all four original statements for the requested digest.'],
    es:['Otro digest de imagen',
      'El repositorio sigue siendo el mismo. El digest solicitado identifica otra imagen.',
      'Verifica el análisis y las cuatro declaraciones originales del digest solicitado.']
  },
  '15': {
    family:'scope', owner:operations,
    en:['Recreated Deployment',
      'The Deployment still has the name quotes, but its UID has changed from w1 to w2.',
      'Compare the live Deployment UID with the one recorded in the grant.'],
    es:['Deployment recreado',
      'El Deployment conserva el nombre quotes, pero su UID cambia de w1 a w2.',
      'Compara el UID actual del Deployment con el registrado en el permiso.']
  },
  '16': {
    family:'scope', owner:policy,
    en:['Recreated namespace',
      'The namespace still has the name lab, but its UID has changed from n1 to n2.',
      'Verify the new namespace identity against the approved destination record.'],
    es:['Espacio de nombres recreado',
      'El espacio de nombres conserva el nombre lab, pero su UID cambia de n1 a n2.',
      'Contrasta la nueva identidad del espacio de nombres con el registro del destino aprobado.']
  },
  '17': {
    family:'scope', owner:policy,
    en:['Rollback to an earlier image',
      'Delivery D10 requests an earlier image digest from the same repository.',
      'Review the earlier digest, source and configuration under the current policy and trust rules.'],
    es:['Vuelta a una imagen anterior',
      'La entrega D10 solicita el digest de una imagen anterior del mismo repositorio.',
      'Revisa el digest, el origen y la configuración anteriores con la política y las reglas de confianza vigentes.']
  },
  '18': {
    family:'trust', owner:trust,
    en:['Revoked signing key',
      'The trust record confirms that the key used to sign the evidence has been revoked.',
      'Identify which statements rely on the revoked key and request replacements signed with a trusted key.'],
    es:['Clave de firma revocada',
      'El registro de confianza confirma la revocación de la clave usada para firmar las evidencias.',
      'Identifica las declaraciones afectadas y solicita otras firmadas con una clave de confianza.']
  },
  '18a': {
    family:'trust', owner:trust,
    en:['Revoked grant',
      'Delivery D7 succeeded. The current record confirms that grant A1 has since been revoked.',
      'Check which deliveries rely on A1 and refer any new request to the trust owner.'],
    es:['Permiso revocado',
      'La entrega D7 tuvo éxito. El registro actual confirma la revocación posterior del permiso A1.',
      'Comprueba qué entregas dependen de A1 y consulta cualquier nueva solicitud con el responsable de confianza.']
  },
  '19': {
    family:'trust', owner:policy,
    en:['Policy revision changed',
      'Policy revision 2 is now required. The original scan used revision 1.',
      'Repeat the assessment under revision 2 and review the scope of the new authorization.'],
    es:['Cambio de política',
      'Ahora se exige la revisión 2 de la política. El análisis original usó la revisión 1.',
      'Repite la evaluación con la revisión 2 y revisa el alcance de la nueva autorización.']
  },
  '20': {
    family:'security', owner:security,
    en:['Critical finding confirmed',
      'A second scan with a newer vulnerability database confirms a critical finding in the same image.',
      'Assess exposure to the affected package and review a fix before the next write.'],
    es:['Hallazgo crítico confirmado',
      'Un segundo análisis con una base de vulnerabilidades más reciente confirma un hallazgo crítico en la misma imagen.',
      'Evalúa la exposición al paquete afectado y revisa la corrección antes de la próxima escritura.']
  },
  '21': {
    family:'security', owner:security,
    en:['Stale vulnerability database',
      'The Trivy database is one second past the proposed 24-hour limit. The scan is still recent.',
      'Refresh the database and rescan the original SBOM for this exact digest.'],
    es:['Base de vulnerabilidades caducada',
      'La base de datos de Trivy supera en un segundo el límite propuesto de 24 horas. El análisis sigue vigente.',
      'Actualiza la base de datos y vuelve a analizar el SBOM original de este digest.']
  },
  '22': {
    family:'security', owner:verifier,
    en:['Missing results statement',
      'A complete registry lookup finds only three of the four selected statements. The results statement is missing.',
      'Check the identity of the missing statement and locate the signed original.'],
    es:['Falta la declaración de resultados',
      'La consulta completa del registro devuelve tres de las cuatro declaraciones seleccionadas. Falta la de resultados.',
      'Comprueba la identidad de la declaración ausente y localiza el original firmado.']
  },
  '23': {
    family:'security', owner:verifier,
    en:['Registry unavailable',
      'The registry is unreachable. The lookup cannot establish whether any statements are missing.',
      'Confirm that authenticated access has recovered before repeating the lookup.'],
    es:['Registro inaccesible',
      'No se puede consultar el registro, por lo que se desconoce si falta alguna declaración.',
      'Confirma que se ha recuperado el acceso autenticado antes de repetir la consulta.']
  },
  '24': {
    family:'trust', owner:trust,
    en:['Stale grant cache',
      'The cached copy of the grant is out of date. The current record still shows A1 as active.',
      'Bypass the cache and check the scope and revocation status directly in the protected record.'],
    es:['Caché del permiso desactualizada',
      'La copia del permiso en caché está desactualizada. El registro actual aún muestra el permiso A1 como activo.',
      'Consulta el alcance y el estado de revocación en el registro protegido sin usar la caché.']
  },
  '24a': {
    family:'trust', owner:trust,
    en:['Unknown grant status',
      'The available information cannot establish whether grant A1 is still active or has been revoked.',
      'Obtain a current record of the grant scope and revocation status from the trust owner.'],
    es:['Estado del permiso desconocido',
      'Los datos disponibles no permiten saber si el permiso A1 sigue activo o se ha revocado.',
      'Pide al responsable de confianza el registro actualizado del alcance y el estado de revocación.']
  },
  '25': {
    family:'trust', owner:platform,
    en:['Admission verifier unavailable',
      'The admission verifier is unavailable. The request has no verification result.',
      'Confirm that the verifier can respond again before considering a new write.'],
    es:['Verificador de admisión caído',
      'El verificador de admisión no está disponible. La solicitud sigue sin un resultado de verificación.',
      'Confirma que el verificador vuelve a responder antes de plantear otra escritura.']
  },
  '26': {
    family:'trust', owner:operations,
    en:['Different requester',
      'The requester has changed. Their effective permissions still cover the operation.',
      'Check the requester’s effective RBAC permissions and compare their identity with the grant.'],
    es:['Cambio de solicitante',
      'La identidad del solicitante ha cambiado. Sus permisos efectivos siguen cubriendo la operación.',
      'Revisa los permisos RBAC efectivos del solicitante y contrasta su identidad con el permiso.']
  },
  '27': {
    family:'template', owner:policy,
    en:['Unexpected command change',
      'The request specifies serve. The final template contains shell instead.',
      'Compare the submitted and final templates and identify which webhook changed the command.'],
    es:['Cambio imprevisto de comando',
      'La solicitud especifica el comando serve. La plantilla final contiene shell.',
      'Compara la plantilla enviada con la final e identifica qué webhook cambió el comando.']
  },
  '28': {
    family:'template', owner:verifier,
    en:['Extra init container image',
      'The final template includes an additional init image outside the approved set.',
      'Check the extra image digest, its own evidence and how the container would run.'],
    es:['Imagen adicional de inicialización',
      'La plantilla final incluye una imagen de inicialización ajena al conjunto aprobado.',
      'Comprueba el digest de esa imagen, sus propias evidencias y cómo se ejecutaría el contenedor.']
  }
};

export function describe(id, lang) {
  if (typeof id !== 'string' || !Object.hasOwn(cases, id) || (lang !== 'en' && lang !== 'es')) {
    throw new RangeError('Unknown redeployment case or language');
  }
  const row = cases[id];
  const [title, fact, check] = row[lang];
  return {title, fact, check, owner:row.owner[lang], family:row.family};
}
