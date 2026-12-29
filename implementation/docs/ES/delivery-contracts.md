# Contratos de la primera entrega integrada

Para el contrato de supervisión, modos, resultados y recuperación, consulte [modos y retirada](../../../docs/ES/legitimate-delivery.md#interpretar-conservar-y-retirar).

[Documentación en español](README.md)

[Guía principal en inglés](../EN/delivery-contracts.md). Los contratos e identificadores son únicos; este documento aporta su explicación en español.

La demostración comparte inicialmente una imagen `linux/amd64` de `quotes-node`, identificada por digest, entre la referencia R y el recorrido protegido G. Después, L01 sustituye la imagen de G por otro digest del mismo commit fuente y una etiqueta de construcción distinta, con sus propios análisis y evidencias firmadas. Comprueba la sustitución conservando el comportamiento funcional; **no constituye una pareja de medición temporal**. La [guía de ejecución](cases/L01-F13/runbook.md) contiene los comandos actuales y el [TODO](../../TODO.md) separa implementación y aceptación observada.

<a id="product-baseline"></a>
## M2.7 · Seguridad mínima propuesta para GP-RC1

Una entrega local debe vincular la fuente revisada a una imagen inmutable, verificar sus cuatro evidencias y exigir admisión independiente, ejecución restringida y retirada segura. **GP-RC1 sigue bloqueada** por la selección exacta y la admisión con soporte y privilegios mínimos. Se conserva la clasificación original de la propuesta de M2.7.

[Contrato ejecutable](../../../src/contracts.mjs) · [Coordinador](../../../src/run-delivery.sh) · [Políticas](../../policies/) · [Decisiones de producto](../../../docs/ES/maintainers/cloud-execution-plan.md#owner-decisions) · [Modos](../../../docs/ES/legitimate-delivery.md)

Exigir `golden-path-v1` con PASS en `unitTests`, `manifestPolicy`, `workflowPolicy`, `vulnerabilityPolicy`, `signature`, `sbom` y `provenance`. Autenticar por separado `https://sigstore.dev/cosign/sign/v1`, SBOM CycloneDX, procedencia SLSA y `https://tfm-goldenpath.dev/attestations/verification-results/v1` para el mismo digest. La vía local usa una sola clave por ejecución para los cuatro tipos. Contrastar el hash con una referencia confiable protege la integridad. La firma autentica al firmante bajo la confianza configurada. Evaluar el contenido y autorizar el destino son decisiones adicionales.

**Cómo leer la tabla de M2.7 tras el voto del 29 de diciembre de 2026.** El propietario aprobó la orientación y los criterios. Las etiquetas originales D y Open indican dónde faltaba entonces una decisión o una capacidad. Se conservan la cobertura y los resultados de las pruebas.

- **GP21–22, GP26–27 y GP33.** D1a sigue exigiendo seleccionar por SHA-256 los bytes originales de cada declaración autenticada de forma independiente. Según D1b y D4, volver a validar confianza vigente, revocación y todo el contexto aprobado en cada solicitud. Solo una autorización expresamente reutilizable puede cubrir otra entrega en el mismo contexto. Falta demostrar estos controles en CREATE y UPDATE, incluidos fallos y reversión, en una vía oficial mantenida. Los [casos de redespliegue](../../../docs/ES/maintainers/attestation-selection-contract.md#redeployment) ejercitan las reglas sin conexión. Se aplaza la instalación única de GP34.
- **GP10 y GP15.** O2 mantiene la calidad optativa por servicio fuera de los resultados firmados. D2b fija límites independientes de 24 h para la edad de la BD y del análisis y exige reevaluación anticipada. GP15 por sí solo no demuestra esos controles.
- **GP32 y GP35.** D2a se limita a Linux AMD64 local con quotes-node fijo, Node independiente y Java acotado. La confianza alojada se trata aparte. Según O4, el [lector F13/L01](../../../docs/ES/maintainers/immutable-envelope-authorization.md#admission-observations) solo sirve para diagnóstico. La matriz fija sigue PARTIAL y la admisión F13 previa a emisión sigue NOT_EXECUTED.

C = CORE_REQUIRED, T = CONDITIONAL al aplicar el perfil, O = OPTIONAL, P = POST_RC1, L = LAB_ONLY, D = OWNER_DECISION_REQUIRED. D1–D5 identifican los ámbitos de decisión originales. Local = implementado en la vía local, Partial = cobertura parcial, Open = requisito futuro, Lab = solo ensayo. Exigir todas las filas C y las T aplicables. Incumplirlas bloquea la entrega. Si falla la infraestructura o falta información fiable, detenerse por error operativo. Una comprobación optativa configurada conserva su propio resultado fuera de las evidencias firmadas. Los datos indicados se necesitan durante la verificación y solo pasan a custodia con finalización explícita.

| ID | Clase y decisión | Estado | Riesgo | Responsable, momento y comprobación | Evidencia y límite |
| --- | --- | --- | --- | --- | --- |
| GP01 | C · D1 | Local | Sustitución de origen | Contexto inicial → registrar repositorio declarado y HEAD local | Repositorio y commit. La URL local no autentica propiedad |
| GP02 | C · D1 | Local | Deriva del código | Entrega antes de construir y firmar → revalidar entradas | Hashes de fuente. Exige host confiable |
| GP03 | T · D2 | Local | Deriva de configuración | Consumidor → exigir configuración versionada admitida | Hash de configuración. El servicio fijo usa su árbol |
| GP04 | T · D2 | Local | Consumidor incorrecto | Consumidor → cotejar repositorio, perfil y productor | Hash de fuente del consumidor. Puede faltar origin |
| GP05 | C · D1 | Local | Motor incorrecto | Contexto → vincular revisión exacta y comprobar pin en perfiles independientes | Commit e identidad de fuente. Requiere pin revisado |
| GP06 | C · D2 | Partial | Deriva de dependencias | Preparación y build → comprobar herramientas, plantillas y bases fijadas | Versiones y ficheros de bloqueo. Cobertura transitiva incompleta |
| GP07 | C · D2 | Local | Automatización insegura | Conftest antes del build → exigir YAML y reglas superadas | Informe de workflows. Alcance estático |
| GP08 | C · D2 | Local | Especificación insegura | Conftest antes de firmar → validar manifiesto generado | Manifiesto e informe. Las mutaciones requieren admisión |
| GP09 | C · D2 | Local | Servicio defectuoso | Adaptador antes del build → exigir pruebas unitarias correctas | Resultados. Depende de la cobertura |
| GP10 | O · D2 | Local | Lagunas de pruebas | Comando de calidad separado Node o Java → exigir umbrales configurados | Informe verificado o NOT_EXECUTED si falta configuración. Sin firma |
| GP11 | C · D2 | Local | Build distinto | Buildx → construir contexto revisado Linux AMD64 | Metadatos. Se confía en el constructor |
| GP12 | C · D1 | Local | Etiqueta mutable | Entrega → usar repositorio@sha256 en todas las fases | Digest de imagen. Índice y manifiesto de plataforma requieren vínculo verificado |
| GP13 | C · D2 | Local | Inventario ausente | Trivy tras construir → inventariar esa imagen | CycloneDX y hash. Puede omitir paquetes |
| GP14 | C · D2 | Local | SBOM malformado | Validador antes de firmar y tras autenticar → validar original | Resultado del esquema. Validación completa en CI y campos limitados en admisión |
| GP15 | C · D2 | Local | Fallos graves conocidos | Trivy y Conftest → analizar SBOM original y bloquear HIGH y CRITICAL | Informe e identidad de BD. Pueden aparecer hallazgos posteriores |
| GP16 | P · D2 | Open | Omisiones de inventario | Escáner independiente → cotejar paquetes antes de aceptar | Diferencias. #81 sigue como investigación aparte |
| GP17 | C · D1 | Local | Imagen sin firmar | Cosign y CI → exigir sign/v1 independiente para el digest | Bundle verificado. Persiste el riesgo de clave comprometida |
| GP18 | C · D1 | Local | SBOM sustituido | CI → verificar firmante, sujeto y contenido CycloneDX | Bundle de SBOM autenticado. Depende de GP13–14 |
| GP19 | C · D1 | Local | Origen falso | CI → verificar predicado SLSA, fuente y constructor | Bundle de procedencia. Confianza local |
| GP20 | C · D1 | Local | Éxito falso | Puerta de resultados → autenticar política, origen, digest y siete PASS | Bundle de resultados. El emisor puede equivocarse |
| GP21 | C · D1 | Partial | Entrega no autorizada | Entrega antes de desplegar → verificar cuatro originales y vínculos aprobados | Decisión. Selección exacta en admisión sin resolver |
| GP22 | C · D4 | Partial | Elusión de CI | Admisión → exigir aplicación independiente en CREATE y UPDATE | Decisión del API. Kyverno histórico carece de soporte de parches |
| GP23 | C · D4 | Local | Ejecución privilegiada | tfm-runtime en admisión → restringir Pod y denegar depuración efímera | Decisión de política. Sin inspección continua |
| GP24 | C · D4 | Partial | Exceso de permisos | RBAC antes de escribir → limitar actor y proteger políticas | Exigir permisos efectivos. Laboratorio comparte administración y permite escribir Pods |
| GP25 | C · D2 | Local | Despliegue incorrecto | Comprobación de carga → exigir disponibilidad, digest efectivo y HTTP | Estado, imageID y respuesta puntuales |
| GP26 | D · D1 | Open | Reutilización indebida | Antes de redesplegar → decidir si las evidencias siguen siendo válidas | Exige nueva decisión. Sin comando de redespliegue |
| GP27 | D · D4 | Open | Confianza revocada | Responsable antes de escribir → exigir estado vigente de clave y política | Revisión exigida. Sin servicio de revocación en vivo |
| GP28 | P · D2 | Open | CVEs nuevas en ejecución | Operaciones tras despliegue → reevaluar digest desplegado | Informe nuevo y decisión. El análisis inicial envejece |
| GP29 | C · D3 | Local | Fuga de datos | Ciclo de vida → verificar resultados y retirar originales de desarrollo | Estado de salida y conservación. Originales irrecuperables |
| GP30 | T · D3 | Partial | Lagunas de auditoría | Finalizador solo para candidato autorizado → verificar paquete y hashes | Exige comprobante de custodia. Destino pendiente |
| GP31 | C · D3 | Local | Residuos | Supervisor al salir → comprobar propiedad, retirar o recuperar | Estado separado. Limpieza fallida impide el cierre |
| GP32 | T · D1 | Partial | Emisor alojado incorrecto | Verificador alojado → exigir certificado, workflow y transparencia | Verificación alojada. Una clave local no la acredita |
| GP33 | D · D1 | Open | Reuso en otro contexto | Admisión → exigir actor, destino y configuración vigentes | Exige comparación protegida. Sin permiso de entrega activo |
| GP34 | D · D1 | Open | Segunda instalación | Autoridad de ciclo de vida → serializar permiso y persistencia | Exige historial duradero. M2.6 no superó la puerta |
| GP35 | L · D4 | Lab | Falsa confianza | E aislado, Fxx/Lxx e inyección de fallos → comparar con oráculos fijos | Observaciones por caso. Sin autorización general |

**Coste de aplazar capacidades avanzadas.** GP16 y GP28 dejarían posibles omisiones y hallazgos posteriores. Mantener esquema, análisis original y revisión previa a la reutilización. Seguridad y operaciones necesitarían escáneres mantenidos, actualización de BD, historial de hallazgos y gestión de falsas alarmas. Coste medio a alto y una dependencia de disponibilidad si bloquean entregas. Para GP27 y GP33 exigir confianza vigente y rechazar destinos no autorizados. Un estado de revocación en vivo añade distribución fiable y recuperación. GP34 solo se justifica ante una necesidad explícita de uso único. Requiere coordinación duradera y recuperación operada por plataforma, con coste alto y bloqueo ante pérdida de estado. Véase [M2.6](../../../docs/ES/maintainers/immutable-envelope-authorization.md#m26).

Los criterios son decisiones del proyecto. Las [referencias de diseño](../EN/delivery-contracts.md#product-baseline) orientan la revisión. SSDF y DORA aportan contexto de desarrollo seguro y riesgo tecnológico. Aquí no se determina aplicabilidad normativa ni se certifica conformidad.

## Perfil bundle y estado de validación

La [decisión de arquitectura CEL](../../../docs/ES/maintainers/kyverno-cel-migration.md)
revisa la exclusividad del formato para la migración propuesta: los bundles siguen
siendo canónicos para generación, verificación CI y conservación. Otras rutas
oficiales de admisión requieren demostrar autenticidad y autorización. Consultar
el formato clásico ya no bloquea por sí solo. La ruta ClusterPolicy sigue activa
durante la evaluación; sus inventarios no demuestran ausencia para CEL.

Los pins actuales configuran bundles de Cosign 3.1.6 y consumidores `SigstoreBundle` de Kyverno 1.19.2. El [registro de mantenimiento](../../../docs/EN/maintainers/security-toolchain-refresh-validation.md) separa la validación nueva de las observaciones históricas siguientes; la compatibilidad alojada queda pendiente de ejecución explícita sobre este candidato. La [ejecución local de compatibilidad `run-De88fpWy`](../../registros/cosign_bundles_validation_ES.md) pasó con recuperación estricta y la [validación alojada de `82728c5`](../../registros/pr15_review_ES.md) ejercitó OIDC, SCT y transparencia. F07 dirigido local pasó después en `run-xFGRe6X1`; F07 alojado sigue pendiente. El [registro operativo](../EN/cases/F07/record.md) conserva hashes y límites de aceptación. El intento anterior `run-De88fpWy` utilizó Docker Engine 24.0.5/cgroup v1 y `GP_CGROUP_V1_COMPAT=1` explícito; no es una medición de campaña. La base clásica v0.1.0 y sus ejecuciones conservadas no acreditan el perfil nuevo.

La firma de imagen independiente exige `https://sigstore.dev/cosign/sign/v1` para el digest esperado. Un SBOM, una procedencia o unos resultados firmados no la sustituyen. Se conservan los demás predicados, el contenido CycloneDX, el umbral de vulnerabilidades y las condiciones de autorización.

## Entradas, decisiones y evidencias

| Contrato | Comprobación implementada | Límite |
|---|---|---|
| Servicio | Salud, versión/commit y cotización sintética determinista; entradas inválidas rechazadas. | No representa un motor actuarial ni procesa datos personales. |
| Imagen | Referencia `@sha256`, misma imagen en análisis, firmas y despliegue; plataforma AMD64. | No evalúa ARM ni toda la semántica de índices multiplataforma. |
| Vulnerabilidades | Informe real de Trivy separado del SBOM; Conftest bloquea HIGH/CRITICAL aunque no exista corrección. | El resultado depende de los componentes identificados y de los datos disponibles para el analizador. |
| SBOM | CycloneDX JSON original y atestación Cosign; firma, tipo de predicado y sujeto coincidente. El validador local exige formato, versión, componente principal y una lista de componentes no vacía. | CI valida el esquema oficial CycloneDX 1.7; esto no establece la exactitud o completitud semántica del inventario. Kyverno solo comprueba campos seleccionados. |
| Firma de imagen | Verificación criptográfica, predicado independiente `https://sigstore.dev/cosign/sign/v1` y confianza definida según la vía. | Una firma válida no implica ausencia de vulnerabilidades ni de código malicioso. |
| Procedencia | Sujeto, tipo y origen esperado; contratos de construcción distintos en A y B. | No se declara SLSA Build L3 ni aislamiento frente al compromiso total del constructor. |
| Resultados | Predicado propio firmado, política `golden-path-v1`, origen y comprobaciones obligatorias con resultado PASS. | Es una declaración del proceso autorizado; no es una implementación conforme de VSA ni sustituye las verificaciones directas. |
| Admisión | Kyverno aplica reglas de ejecución, firma, SBOM, procedencia y resultados a las cargas del namespace protegido. | Se comprueban los recursos y operaciones del laboratorio; no toda la seguridad del clúster. |

## Procedencia local de desarrollo: vía A

Las verificaciones de imagen de Kyverno se ejecutan sin caché para que la secuencia F13 → emisión de resultados → rechazo/restauración F07 local → L01 → F11 → UPDATE de imagen consulte las evidencias correspondientes. Trivy puede reutilizar contenido descargado de la base y la caché, pero analiza cada digest por separado y registra versión del analizador, metadatos y hash de la base empleada. Las imágenes inicial y de sustitución tienen etiquetas de ejecución y directorios de evidencias distintos dentro del mismo constructor del laboratorio. Los resultados de pruebas del código fuente pueden reutilizarse porque este no cambia; los informes de imagen y las autorizaciones no se transfieren a otro digest. Estas condiciones sirven a la demostración funcional; la política de caché y el orden de las parejas de la campaña se fijarán según el protocolo experimental.

El script genera una declaración con forma de procedencia SLSA v1 y un `buildType` propio, `https://tfm-goldenpath.dev/buildtypes/local/v1`, y la firma con una clave efímera de desarrollo. Se conserva el repositorio declarado, el commit cuando está disponible, el identificador de ejecución y la huella de los archivos de origen seleccionados. Si no hay repositorio Git, cuarenta ceros identifican un commit no disponible y `gitCommitAvailable` es falso; la huella no transforma ese valor en un commit real.

El productor local usa una configuración explícita sin servicios públicos de firma ni transparencia y un archivo de confianza local sin CA ni registros alojados; la clave pública de desarrollo configurada es el ancla de confianza. Kyverno permite en A `keys.rekor.ignoreTlog: true` y `keys.ctlog.ignoreSCT: true` para este perfil sin sellos temporales públicos. Estas excepciones no autorizan B.

Esta vía comprueba generación, almacenamiento, recuperación, firma y consumo del contrato local. La misma administración del laboratorio controla el entorno y su clave: no aporta una identidad OIDC alojada, una garantía independiente sobre lo declarado ni SLSA Build L3. El significado de los niveles y sus requisitos se contrasta con la [especificación SLSA](https://slsa.dev/spec/v1.2/).

## Procedencia nativa de GitHub: vía B

El workflow manual construye y publica ambas imágenes candidatas en GHCR. Dos pasos de `actions/attest`, fijada por SHA, emiten procedencia nativa como **SigstoreBundle** para sus respectivos digests. GitHub CLI verifica cada firma, identidad exacta del workflow, emisor OIDC, repositorio, commit y referencia de origen. El validador posterior examina el JSON de una verificación satisfactoria; no verifica criptografía por sí solo. Kyverno recupera el bundle y aplica sus condiciones de procedencia directamente en admisión. [GitHub CLI](https://cli.github.com/manual/gh_attestation_verify), [action oficial](https://github.com/actions/attest), [Kyverno y Sigstore](https://kyverno.io/docs/policy-types/cluster-policy/verify-images/sigstore/).

Las firmas de imagen y las atestaciones de SBOM y resultados usan bundles predeterminados de Cosign y su configuración de firma alojada. Todas las políticas de evidencias usan `SigstoreBundle`, mientras la procedencia nativa conserva su verificador GitHub CLI y contrato de contenido. B mantiene material de confianza Sigstore autenticado, identidad/emisor OIDC exactos, confianza del certificado, transparencia y verificación temporal/SCT aplicable. El recorrido activo ya no modifica anotaciones clásicas `.sig`/`.att`. Compartir formato no prueba igualdad de confianza ni recuperación correcta; siguen siendo comprobaciones de integración real. Las identidades y claves de A no autorizan B. El workflow no es un constructor aislado y reutilizable que permita afirmar automáticamente SLSA Build L3.

## Resumen propio de resultados y orden de aceptación

El tipo de predicado es `https://tfm-goldenpath.dev/attestations/verification-results/v1`. Contiene `policyVersion`, `source`, `result`, `checks` y las referencias con SHA-256 de las evidencias utilizadas. El orquestador lo genera después de que terminen satisfactoriamente las comprobaciones previas y sus validadores. La creación del JSON, por sí sola, no vuelve a ejecutar esas comprobaciones; su confianza depende del proceso autorizado que lo produce y firma.

Este diseño está **inspirado en la finalidad de VSA**, pero usa un contrato propio. No se atribuye conformidad con la [especificación Verification Summary Attestation](https://slsa.dev/spec/v1.2/verification_summary). La respuesta de admisión se registra después de emitir el resumen, evitando exigir como entrada el resultado del paso que se intenta autorizar. Kyverno conserva las comprobaciones directas de firma, SBOM, procedencia y configuración, además de verificar el resultado y la política del resumen.

F13 mantiene preparadas las restantes evidencias y omite únicamente ese resumen. La comprobación previa registra su ausencia y el ensayo dirigido de admisión debe identificar `tfm-results`/`require-results` como causa del rechazo. Tras emitir el resumen, L01 inicial debe ser admitido y responder correctamente. F11 comprueba el rechazo de privilegios tanto temprano como en una actualización dirigida. Por último, la sustitución de L01 recibe su propio resumen firmado y debe superar la admisión, completar el despliegue del nuevo digest y conservar la respuesta de cotización. Estas comprobaciones no dan por cerrado el resto del catálogo ni sustituyen las futuras mediciones de campaña.

F07 local se ejecuta tras la autorización normal de resultados. Autentica el
inventario inicial completo, elimina exactamente el manifiesto de firma
independiente y exige un único rechazo `tfm-signature` con el diagnóstico esperado.
Restaura el artefacto original antes de L01. `F07/result.json` es intermedio;
`F07-completed.json` registra `DIRECTED_ACCEPTANCE_COMPLETE` solo tras superar
admisión y pruebas HTTP de L01 con el mismo digest y comprobar Deployment/Pods.
Un fallo posterior de F11 o de sustitución impide el PASS global. F07 alojado es
`NOT_EXECUTED`; la compatibilidad GHCR sigue sin demostrar. El [registro F07 CI/L04](cases/L04/record.md) describe la comprobación de sustitución previa a resultados.

El verificador bundle de Kyverno 1.19.2 puede mostrar `no matching signatures found` tanto por un predicado ausente como por fallos de confianza. Por ello, F13 exige un único rechazo identificado de `tfm-results`/`require-results` (incluida su regla generada para Deployment), inventarios válidos exclusivamente de bundles obtenidos antes y después, revalidando el original previo antes de la petición, resultados ausentes y predicados de firma/SBOM/procedencia presentes para el mismo digest. Las demás políticas deben superar la admisión y L01 debe admitir después ese mismo digest tras emitir resultados antes de considerar satisfactorio el intento completo. Analizar el inventario aporta evidencia estructural, no autentica firmas. Reglas adicionales, inventarios malformados o inaccesibles y errores de verificación ajenos hacen fallar la prueba.

El [recuperador estricto del inventario](../../scripts/download-bundle-inventory.mjs) elimina la suposición de que una descarga Cosign satisfactoria contiene todos los bundles. Recupera referencias OCI en modo de solo lectura, con paginación/alternativa acotadas; comprueba digests y tamaños de manifiestos/blobs, valida todos los bundles esperados y exige una segunda lista coincidente. Un inventario ilegible, malformado, no admitido o cambiante detiene la prueba, sin interpretar datos omitidos como resultados ausentes. HTTP queda limitado a A; GHCR utiliza permiso de lectura para el repositorio fijado. Conserva `registry-inventory-before-results.json`, `registry-inventory-after-denial.json` y `registry-inventory-authorized.json` con sus arrays de bundles. Integridad de recuperación y confianza criptográfica son comprobaciones distintas; véase la [justificación de la migración](cosign-bundle-migration.md#recuperación-estricta-del-inventario-del-registro).

También deben coincidir los conjuntos estrictos de descriptores anteriores y posteriores; `F13-inventory-consistency.json` conserva la comparación. Descriptores añadidos, eliminados o cambiados provocan fallo; el orden no importa. Se presupone un único publicador controlado y un digest nuevo sin cambios de evidencias durante la petición. No es una instantánea atómica ni excluye cambios transitorios entre observaciones; la admisión L01 posterior del mismo digest sigue siendo obligatoria.

## Representación conservada y límite experimental

Cada imagen conserva `image.bundle.json`, `sbom.bundle.json` y `results.bundle.json`; A conserva además `provenance.bundle.json`. La procedencia nativa de GitHub en B se conserva en los inventarios completos descargados. `attestation-inventory-before-results.json` recoge la preparación de F13 y `bundle-inventory-authorized.json` el inventario autorizado. Estos archivos originales son distintos de los informes satisfactorios `verified-*-bundle.txt` y de las salidas `verified-signature.json`, `verified-sbom.json`, `verified-provenance.json` y `verified-results.json` que consumen los validadores de contenido. Los bundles guardados se autentican de forma independiente con `verify-blob-attestation`, comprobando digest y predicado; analizar su inventario no sustituye esa verificación. La instantánea posterior es `attestation-inventory-after-denial.json`; conserva `bundle-profile-before-results.json`, `bundle-profile-after-denial.json`, `F13-early.json` y `F13-after-denial.json` junto al registro original de admisión. Se conserva `development-public-key.pem` para reproducir la verificación local; las claves privadas quedan excluidas.

Para las evidencias Cosign, `verified-bundle-statement.mjs` extrae el contenido solo después de que el bundle guardado supere la verificación, a los mismos archivos `verified-*.json`. Así, el validador de contenido comprueba la declaración autenticada, no otra salida consultada al registro. El extractor no verifica criptografía. La procedencia nativa de GitHub mantiene su salida satisfactoria de GitHub CLI y sus controles de contenido.

El [verificador hosted doble](../../../docs/ES/maintainers/immutable-envelope-authorization.md#identidad-hosted-y-límites) es un experimento que solo se activa desde código. El workflow ordinario conserva el verificador de cada tipo de evidencia.

`evidence-profile.json` identifica `sigstore-bundle-v0.3`, digest, fase y predicados. Registra configuración y observaciones estructurales, no un dictamen criptográfico independiente. Consérvalo con CycloneDX original, material de confianza y políticas aplicadas para la imagen inicial y `L01-update/`. Excluye claves y credenciales y verifica los hashes del paquete.

La metodología de veinte escenarios no cambia. R y G deben usar la misma revisión fuente fijada; R omite los controles experimentales de firma, atestación y admisión de G, manteniendo las comprobaciones ordinarias de Kubernetes y funcionamiento. Fija el perfil adoptado después de validar el piloto; no combines tiempos de desarrollo clásico con mediciones de campaña bundle. Adoptar bundles no acredita un nivel SLSA superior ni conformidad VSA completa.

La compatibilidad F07 alojada sigue sin demostrar tras la [investigación acotada](cases/F07/hosted-compatibility.md). La sonda preparada se ejecuta por separado después de la entrega normal; no acredita rechazo de admisión ni L01 positivo restaurado. No cambian confianza, caché, emisión ni F07 local.

## Verificación CI fresca y L04

`attestations_issue_delivery` realiza la firma programada. La barrera CI de solo
lectura recupera el inventario actual completo y autentica cada bundle antes de
aceptar digest, predicado y confianza de la vía. No acepta firmas guardadas ni
informes positivos anteriores. La emisión de resultados repite la barrera antes
de autorizar y autentica después el inventario autorizado. La procedencia nativa
GitHub utiliza el bundle descargado exacto y conserva identidad, origen,
certificados y marcas temporales exigidos.

Después de F11, la sustitución local sigue: firma → copia/eliminación F07 previa
a resultados → rechazo CI → restauración exacta → verificación fresca → emisión
y verificación normal de resultados → admisión, despliegue y HTTP de L01,
compartidos con L04. Durante el intento negativo pueden faltar resultados; SBOM
y procedencia deben seguir siendo válidos. El digest nuevo permanece en el mismo
repositorio de la ejecución. F07 de admisión sigue exigiendo las cuatro evidencias.

Solo el código 42 con inventario completo y evidencias restantes autenticadas
acredita `MISSING_IMAGE_SIGNATURE`. Confianza, registro, transporte o contenido
malformado son fallos de integración; la aceptación inesperada es desfavorable.
La recuperación conserva ambos errores. `L04-result.json` y
`F07-CI-completed.json` requieren superar el control positivo. Son registros
vinculados de una ejecución, no escenarios adicionales ni mediciones. Consulta el
[registro y los comandos](cases/L04/record.md).

## Diagnóstico controlado F08

F08 modifica un valor de firma ECDSA del reemplazo local, conserva DSSE/base64/DER
legibles, payload, material de verificación y demás artefactos. Publica blob y
manifiesto nuevos con tamaños y hashes recalculados y retira el referrer original
durante la comprobación negativa. Exige una única firma objetivo y mantiene las
políticas y confianza.

El gate conserva `verificationFailure` con predicado, estado del proceso y tipo
de fallo, sin autorizar tras un rechazo. F08 combina ese resultado con inventarios
actuales, aceptación original, confianza sin cambios, autenticación independiente
del resto y comparación criptográfica original/variante. Un mensaje genérico no
basta. La restauración exacta y verificación nueva preceden la continuación. La
admisión dirigida exige caché deshabilitada, políticas sin cambios, dry-run positivo,
rechazo exclusivo de la firma y aceptación real final de L04. Consulta el
[registro](cases/F08/record.md); F08 alojado sigue NOT_EXECUTED.

## Incremento F05 / F06 / L03

CI valida el esquema oficial CycloneDX 1.7 antes de firmar y tras autenticar el bundle exacto. Los requisitos del laboratorio y la asociación al digest siguen siendo controles separados. Kyverno comprueba campos seleccionados, no el esquema completo. L03 añade un componente real fijado a la imagen de sustitución; no demuestra completitud del inventario. Consulte el [procedimiento y límites](cases/F05-F06-L03/runbook.md).

## F09 / F10 / L05

CI y admisión exigen repositorio configurado, revisión exacta, tipo de construcción
y constructor de la modalidad. Constructor local:
`https://tfm-goldenpath.dev/builders/local-development`; hosted: identidad exacta del
workflow configurado. Los valores esperados proceden de configuración confiable.
La autenticación del bundle exacto precede a sus campos. F09 exige recuperación
completa y otras evidencias válidas; F10 exige que falle solo la autorización del
repositorio seleccionado. Otros fallos siguen siendo errores de integración.
L05 exporta fuentes reales de dos revisiones inmutables distintas. L01/L03 del mismo
commit no establece L05. Ver [procedimiento](cases/F09-F10-L05/runbook.md).

## F13 posterior a emisión / F14

Se conserva F13 previo a emisión/readiness como `F13Preissuance`. Tras autorizar
normalmente la imagen de reemplazo, F13 retira solo resultados y F14 reproduce
bytes P0 auténticos y exitosos sin P1 disponible. P1 sigue siendo `golden-path-v1`;
P0 es `laboratory-results-p0-fixture`, no una política histórica de producción.

CI autorizado distingue `MISSING_RESULTS` y `RESULTS_POLICY_VERSION_MISMATCH`
únicamente tras recuperación completa y validación de toda evidencia ajena.
Autentica los bytes exactos antes de evaluar campos. Otros campos inválidos,
duplicados o errores de verificación/registro siguen siendo errores de integración.
Kyverno exige la misma P1 y añade `RESULTS_POLICY_VERSION`. Cada ensayo requiere
denegación única de resultados, aislamiento, restauración exacta, CI fresco y
L01 del mismo digest con admisión, rollout y HTTP. Véanse [oráculo](cases/F13-F14/record.md)
y [comandos](cases/F13-F14/runbook.md). Barreras reales locales y negativos hosted:
NOT_EXECUTED; las brechas F09/F10/L05 de PR #26 permanecen abiertas. Se conserva el
predicado versionado del laboratorio sin afirmar conformidad VSA completa.

La emisión hosted reintenta únicamente el fallo observado al decodificar la
respuesta ambient-OIDC de GitHub antes de firmar: hasta tres intentos con esperas
de dos/cuatro segundos. `<bundle>.signing-attempt-N.log` conserva cada intento y
`<bundle>.signing.json` su estado final. Bundles existentes/parciales, señales de
firma/publicación y otros errores impiden reintentar. El éxito de firma sigue
exigiendo verificación criptográfica/de contenido y gate CI. Véase la
[auditoría de PR #27](../../registros/pr27_hosted_oidc_failure_ES.md); el usuario informa del éxito
hosted posterior `36746422169` en `d66d223`. No se auditó su paquete en F01/F02
y los negativos hosted F13/F14 siguen omitidos.

## Aceptación estática de workflows: F01 / F02

Los [ensayos](cases/F01-F02/runbook.md) aplican la política Conftest de producción
al original L01 inerte y a variantes aisladas F01/F02. Exigen diagnósticos
estructurados exactos, separan errores del proceso y nunca ejecutan comandos de
las entradas. El parser YAML fijado convierte `on` sin comillas en `true`; la
política consulta ambas claves. Prohibir pull_request_target no es análisis de
flujo. Se conserva el alcance de SHA completo para Actions/workflows externos y
la excepción local `./`. CI sigue validando workflows reales. El merge depende
de reglas externas y CI confiable, no de los tests solos. La aceptación estática
no demuestra autorización de entrega, cierra brechas en vivo ni añade mediciones.


## Comparaciones de manifiestos en ejecución

[F11/F12/L06](cases/F11-F12-L06/record.md) mantienen evidencia válida del digest.
F12 usa únicamente el tag original persistido y exige resolución de lectura al
mismo digest antes y después. Las reglas de firma limitadas a digest no verifican
referencias solo por tag; no cambian ese alcance, el repositorio autorizado ni
`mutateDigest=false`. CI autentica el digest y L01/L06 aportan controles positivos.
La denegación exige atribución exacta y NotFound tras CREATE o identidad/spec
inalterados tras UPDATE. Compartir CREATE L01/L06 no añade escenarios.

## Análisis del SBOM original

Se genera CycloneDX antes del análisis; Trivy analiza ese archivo con una base
congelada. El informe original conserva `ArtifactType=cyclonedx`. Reference,
RepoDigests e ImageID deben coincidir con el SBOM y el digest entregado. Los hashes
de ambos archivos se verifican antes de autorizar resultados; también en
prepare/finish hosted. Conftest puede informar de cero éxitos ante varias denegaciones. La clasificación exige entrada, namespace, código de salida, contadores y correspondencia completa con los hallazgos bloqueantes del informe original. La autorización vuelve a comprobar la decisión limpia y la imagen contra esos bytes. HIGH/CRITICAL bloquean con o sin corrección. Se verifican
hashes de base/metadatos antes y después; conservar sus bytes fuera de Git para
reproducir el ensayo. [F03/F04/L02](cases/F03-F04-L02/runbook.md) reutilizan este
camino; los negativos no reciben resultados exitosos ni despliegue protegido.
Kyverno no incorpora un escáner ni cambia la confianza o los contratos firmados.

## Límite de medición de una entrega

El [runner R/G pareado](paired-rg-measurements.md) coordina módulos compartidos
mediante fases prepare/procedencia nativa/finish/cleanup, con una construcción
y entrega legítima independiente por brazo. No ejecuta el demo ni escenarios.
Pruebas del servicio y controles G se miden; regresiones completas, infraestructura,
cachés y readiness sin candidato se registran aparte. El demo conserva preflight
y readiness de resultados ausentes.

La identidad exacta de `paired-rg.yml` en main usa emisor GitHub, builder nativo
y controles de fuente existentes. R no produce evidencias G. El formato
`paired-rg-observation/v1` conserva tiempos monotónicos/UTC y observaciones
incompletas; los paquetes distinguen mediciones individuales de escenarios.
Instrumentación implementada; desarrollo y cuatro pares del piloto temporal
completados en la [revisión incorporada](paired-rg-pilot-review.md). Aceptación
humana pendiente.

Para [campaña](paired-rg-campaign.md), `paired-rg-campaign-plan/v1` vincula fuente
y configuración finales, posiciones balanceadas, base y recibos de desarrollo.
`paired-rg-campaign-control/v1` contiene ese plan y una declaración humana
explícita con esquema propio y hash canónico del plan. La validación al publicar
tiene un recibo separado; ni checksums ni éxito de entrega implican autorización.
Los esquemas de observación/par conservan v1, añadiendo referencias al control
solo en registros de campaña. El análisis rechaza entradas incompatibles y
conserva originales.

El [procedimiento manual A](manual-task-calibration.md) reutiliza los controles de
producción. Oráculos de preparación, acciones humanas y tiempos quedan separados
de la autorización. F03 exige análisis nuevo de la imagen corregida y compatibilidad
funcional; F10 selecciona un artefacto autorizado existente y verifica de nuevo
sus evidencias; F11 conserva las restricciones explícitas de privilegios. Ningún
evento manual ni registro temporal autoriza una carga protegida.

## Perfil de ejecución P03

La [entrega legítima local](../../../docs/ES/legitimate-delivery.md) conserva las
siete `CHECKS`, `golden-path-v1`, predicados y confianza local. Los recibos vinculan
fuente/configuración y evidencia de imagen; logs no vacíos no autorizan.
La procedencia acepta un productor validado: conserva `implementacion/scripts/demo.sh`
por defecto y delivery-v1 declara/verifica `implementacion/scripts/deliver.sh`.
`legitimate-delivery-package/v1` describe una entrega sin resúmenes de escenarios;
no cambia la política firmada. Hosted mantiene obligaciones de certificados, OIDC,
transparencia, procedencia nativa e identidades autorizadas.

El manifiesto de candidato de M1 (`candidate-evidence/v1`) vincula la fuente, el motor y la configuración esperados con los registros de etapas y los resultados iniciales y de recuperación. El recibo de custodia verificada corresponde a un único paquete local. Autenticidad, preparación de release y publicación tienen campos independientes.

## Perfil de consumidor independiente

La ejecución `consumer-v1` utiliza los mismos módulos. Fuente, workflow, pruebas
y contexto de build proceden del repositorio Git del consumidor; motor, políticas,
esquemas y herramientas pertenecen al motor. Antes de autorizar se recomprueban
pin exacto y ambos snapshots confirmados. Procedencia y resultados firmados
contienen el vínculo exacto configurado `node-http-consumer/v1` o `java-http-consumer/v1`, verificado contra configuración
confiable de ejecución en CI y admisión. No cambian productores ni autorización
de laboratorio, `delivery-v1` o modo alojado. Véanse la
[guía del consumidor](../../../docs/ES/consumer-quickstart.md) y la
[validación exacta](../../../docs/EN/maintainers/independent-consumer-validation.md).

### Límite de calidad Node optativo

`bin/deliver quality --consumer PATH` es una operación separada local/CI.
`src/quality-gate.mjs` reutiliza captura comprometida de consumidor/motor;
`src/quality-contract.mjs` valida alcance, eventos y cobertura;
`src/quality-reporter.mjs` serializa eventos nativos Node;
`src/quality-runner.py` acota ejecución, retira descendientes propios y recoge sin
seguir enlaces. La selección existente de `src/` incluye estos módulos en captura
y exportación reducida, sin ejecutar trabajo al importarlos.
`service/quality-gate.json` ya pertenece a las entradas de consumidor/construcción;
no se relaja `validateConfig` ni la comprobación de entradas comprometidas.

La puerta conserva evidencia sin firma vinculada a una ejecución nueva. No añade
predicado, comprobación de resultados firmados ni condición de admisión Kubernetes.
Entrega Node/Java y las cuatro evidencias autenticadas independientes mantienen su
contrato. Consulte [configuración, resultados y límites](../../../docs/ES/consumer-quickstart.md#puerta-optativa-de-pruebas-y-cobertura).

### Adaptador Java acotado

`src/consumer-profiles.mjs` selecciona solo dos perfiles fijos; Node sigue siendo
el predeterminado. `src/java-toolchain.json` fija builder/runtime. Java valida
POM/Docker fijos, captura main/test/recursos y excluye únicamente `target/` raíz,
coherente con Docker. Construye desde bytes capturados; recursos binarios usan
base64 explícito. `src/java-tests.py` ejecuta el contenedor acotado, retiene ID
inmutable y verifica propiedad en cleanup, también desde el coordinador tras una
interrupción. No monta credenciales ni socket Docker.

El productor debe retirarse y confirmarse su ausencia antes de inspeccionar
salidas. La recolección usa descriptores relativos con `O_NOFOLLOW` y valida el
objeto abierto; rechaza enlaces simbólicos/duros y entradas no regulares, incluidas
raíces/directorios intermedios de informes y artefactos JAR/POM. Límites: 10.000
entradas, 32 niveles, 64 MiB por artefacto y 512 MiB totales; 4 MiB por informe y
16 MiB totales. Conserva bytes, mtime y hashes originales. Son límites del starter,
no una política Maven configurable.

El retiro se intenta independientemente de errores de ejecución, recibos o
recolección. Cualquier error sigue siendo no cero, conserva la excepción primaria
y no emite `java-tests.json` satisfactorio. `java-test-errors.json` es best effort
si no queda espacio; `java-test-work.json` identifica trabajo recuperable fuera
de la evidencia que se sube. Sin retiro confirmado no se recopilan salidas y se
conservan trabajo/recibos. Cleanup exige ID exacto, propietario e imagen fijada;
una etiqueta sola no autoriza borrar. La repetición confirma ausencia.

`src/java-test-reports.py` exige XML Surefire nuevo y proceso exitoso.
`java-tests.json` vincula log, informes, hashes de artefactos y toolchain; el campo
`unitTests` Java apunta a ese recibo y autorización recomprueba sus archivos. Node
conserva TAP/log. El POM fijado no constituye lock completo de transitivas. Runtime
no contiene bibliotecas de prueba; identidad, puerto, controles y 192 MiB siguen fijos.

La identidad DB Java añade schema 2 con objeto `java` de metadatos/hashes; la DB
principal conserva schema 1 para llamadas existentes. Descarga explícita en caché
nueva, snapshots preservados, updates desactivados y hashes antes/después impiden
cambios silenciosos. Snapshots grandes quedan fuera del paquete/Git; identidades
y comandos sí se incluyen, junto con XML de pruebas y sus hashes. Admisión compara
perfil/productor exactos, nunca acepta ambos indiscriminadamente. Consulte la
[validación real pendiente](../../../docs/EN/maintainers/java-consumer-validation.md)
y los [comandos](../../../docs/ES/java-consumer-quickstart.md).
