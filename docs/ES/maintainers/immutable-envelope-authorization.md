# Autorización experimental por envoltorio inmutable — 1 de noviembre de 2026

<a id="local-envelope"></a>
## Autorización local experimental por envoltorio — diciembre de 2026

El propietario autorizó implementar una alternativa optativa y ensayarla en Kubernetes mantenido. El [NO_GO de Kyverno 1.20 para bytes de declaración](kyverno-cel-migration.md#m2-1) conserva su alcance. Aquí la preparación confiable fija el blob OCI clásico que contiene todo el DSSE. Reempaquetar o volver a firmar puede exigir otra preparación. Cada imagen de reemplazo necesita sus cuatro asociaciones. Una declaración nueva sin seleccionar tampoco revoca la entrega preparada.

El stack #91 integró el experimento en `46a4527`. En Java el [intento 1](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48607043021/job/149373323886) se detuvo por HTTP 502 y timeout de APT. El [intento 2](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48607043021/job/150004629163) llegó a HTTP en `5ad3937`. Ambos resultados pertenecen a ese árbol histórico.

Ejecuta `bash implementation/tests/integration/experimental-envelope-admission.sh --profile pair` en el contenedor de desarrollo fijado. El perfil fijo liga servicio y motor a un único HEAD. El ensayo usa dos commits consecutivos del consumidor Node independiente. El segundo añade una cabecera HTTP. Se fijan motor, configuración, autoridad local y BD Trivy verificada. Cada digest pasa sus siete controles y obtiene cuatro originales firmados propios. M1 conserva ambos estados hasta la retirada. El instalador relee las dos publicaciones inmutables, instala las dos políticas exactas y espera su disponibilidad antes de habilitar cargas. Un fallo parcial detiene la instalación y preserva las etiquetas anteriores.

El perfil pair ensaya L01 real. El actor restringido intenta cambiar el Deployment a I3, referencia bien formada sin preparar. Tanto el parche real como el dry-run de Pod deben activar la restricción nativa de imagen correspondiente. Se vuelven a comprobar UID, generación, plantilla, identidad de Pods activos y HTTP antes de aplicar I2 al mismo Deployment. Se exige avance de generación, un ReplicaSet propietario nuevo, Pods nuevos y Ready, digest efectivo y commit del consumidor por HTTP. Ambos negativos se repiten con I2 activa. Pueden quedar ReplicaSets históricos inactivos. La construcción monoplataforma exige el digest exacto en ejecución. Para contar otro manifiesto de plataforma haría falta probar su vínculo con el índice. I1 sigue autorizada junto a I2. El dry-run ordinario de anotaciones conserva su propio resultado.

Ejecuta el mismo supervisor con `--profile f13` para un consumidor Node nuevo y un registro propio vacío. Tras CI-delivery (VERIFIED, salida 0), el verificador en fase authorized debe devolver MISSING_RESULTS (42) con inventario completo y solo la firma de imagen, el SBOM y la procedencia autenticados. El ensayo compara descriptores y modo de descubrimiento y exige MANIFEST_UNKNOWN en el tag clásico antes y después. Un error de transporte o verificación hace fallar el ensayo. La preparación se detiene antes del CREATE restringido. La petición queda NOT_EXECUTED. La contraparte positiva emite resultados reales para el mismo digest, exige las cuatro verificaciones, admisión, rollout, digest efectivo y HTTP y después comprueba el límite de cuatro E retirando solo la asociación de resultados en memoria. El catálogo inválido demuestra el NO_GO de admisión previa a la emisión con este contrato. Ni la omisión posterior de resultados ni la regresión de Kyverno demuestran este rechazo.

Desde la raíz del repositorio en Linux AMD64, usa Cosign y Node fijados, las dependencias de esquema y Docker. Elige un directorio privado nuevo. La configuración confiable identifica clave pública local, raíz, fuente, imagen, contexto de admisión y namespace. Las asociaciones indican un bundle canónico y un envoltorio por requisito. La preparación comprueba firmas, sujeto, contenido y correspondencia, y devuelve el SHA-256 que consume el renderer. El administrador conserva ese valor en el contexto confiable.

```bash
catalog_sha256=$(node src/envelope-authorization.mjs prepare "$config" "$associations" "$work/catalog.json" | jq -er .catalogSha256)
node src/envelope-authorization.mjs validate "$work/catalog.json" "$catalog_sha256"
node src/envelope-policy.mjs "$work/catalog.json" "$catalog_sha256" "$image"
bash implementation/tests/integration/install-envelope-tester.sh "$work/tools"
mkdir -m 700 "$work/runs"
python3 implementation/tests/integration/experimental-envelope-crypto.py \
  --tester "$work/tools/tester" --scratch-parent "$work/runs" --fixture synthetic
```

El último comando usa un registro aislado, el tester oficial, firmas locales reales y predicados sintéticos identificados. El ciclo de desarrollo verifica el resultado y retira sus recursos. Si falla la retirada, usa la ruta de estado que imprime el supervisor con `experimental-envelope-crypto.py --recover RUTA_ESTADO_ABSOLUTA`. El catálogo y las herramientas descargadas por los comandos explícitos quedan bajo custodia del operador. No se genera un archivo histórico. La PR vincula los resultados a cada revisión. La aplicación en workloads, la identidad hosted y la adopción requieren pruebas y decisiones independientes.

El ensayo con productores ejecuta el mismo tester sobre los originales de una entrega de desarrollo real. Requiere el entorno de desarrollo fijado. Los siete controles deben pasar antes de que un resultado firmado pueda autorizar la admisión.

```bash
bash implementation/tests/integration/experimental-envelope-delivery.sh --tester "$work/tools/tester"
```

### Admisión local optativa

Desde la raíz del repositorio en el entorno de desarrollo Linux AMD64 fijado, ejecuta:

```bash
bash implementation/tests/integration/experimental-controller-trial.sh
bash bin/deliver local --admission-backend experimental-envelope
bash bin/deliver local --consumer "$consumer" --admission-backend experimental-envelope
```

El primer comando crea y retira un clúster kind propio para ensayar la instalación independientemente de los controles de la aplicación. La entrega vincula namespace, fuente y digest actuales al catálogo confiable. El webhook de Sigstore autentica los cuatro envoltorios seleccionados. ValidatingAdmissionPolicy de Kubernetes controla la referencia exacta y la configuración de seguridad de Pods y Deployments. El mutador excluye el namespace protegido, de modo que un tag permanece visible. El coordinador comprueba salud, tipado y peticiones de prueba con el actor restringido antes del despliegue. Un error de instalación o verificación detiene la entrega.

Antes de crear la ClusterImagePolicy seleccionada, el instalador envía el mismo manifiesto al API server en modo dry-run. Registra cada intento y solo reintenta una conexión TCP rechazada al servicio verificado del webhook de políticas. La política se crea una sola vez.

El instalador fija policy-controller v0.15.1, sus CRD oficiales, el índice de imagen, la identidad Linux AMD64 y el SHA-256 del chart 0.10.8. La imagen predeterminada del chart es v0.13.1. Se comprueban versión, commit e identidad de la imagen en ejecución. El README upstream enumera Kubernetes 1.27–1.29. El ensayo usa Kubernetes 1.35.8. La PR registra el resultado observado. El soporte declarado para esta pareja y la adopción requieren decisiones independientes.

El ciclo de desarrollo retira clúster, registro y materiales privados. Tras una interrupción usa `bash bin/deliver cleanup "$estado_absoluto"` con el recibo de recuperación impreso. Omitir el selector devuelve la siguiente entrega a Kyverno. El coste añadido comprende una réplica del controlador, CRD, webhooks, políticas nativas, un manifiesto clásico y cuatro blobs privados por imagen y una verificación adicional de los cuatro bundles canónicos locales. La identidad hosted, la publicación y el cambio predeterminado siguen pendientes.

El workflow experimental selecciona las pruebas a partir del diff de Git e identifica los trabajos omitidos como `NOT_EXECUTED`. Una PR exclusivamente documental ejecuta el selector ligero. Cuando el workflow esté en la rama predeterminada, se podrá repetir la instalación con `gh workflow run experimental-envelope.yml --ref <rama-revisada> -f profile=controller`. El evento de pull request permite probar este stack antes de integrarlo.

### Reproducir la matriz de compatibilidad

Ejecuta cada comando hasta su finalización en el mismo checkout fijado. El controlador de pruebas crea un entorno nuevo por perfil. Los consumidores independientes Node y Java usan su plantilla versionada y fijan el commit candidato del motor. El perfil fijo ejecuta primero la matriz detallada de admisión.

```bash
bash implementation/tests/integration/experimental-envelope-admission.sh --profile fixed
bash implementation/tests/integration/experimental-envelope-admission.sh --profile node
bash implementation/tests/integration/experimental-envelope-admission.sh --profile java
bash implementation/tests/integration/experimental-controller-trial.sh --retirement-drill
```

El ensayo independiente de retirada interrumpe el controlador instalado antes de autorizar un workload, desconecta únicamente a ese proceso de Docker durante la limpieza y ejecuta la recuperación ordinaria de M1. Comprueba el resultado de la señal, las dos limpiezas, la desaparición de cada contenedor y volumen identificados por recibo y la retirada del directorio privado.

El perfil fijo distingue la indisponibilidad del registro del vencimiento del plazo del webhook. Limita temporalmente el servicio Zot propio a la interfaz de bucle local, comprueba que conserva el ID del contenedor y la dirección de red y restaura la configuración original. El webhook debe atribuir el fallo de conexión a ese registro exacto. La pausa de Zot comprueba el plazo del webhook por separado. Un timeout genérico no satisface el primer caso.

La política de vulnerabilidades rechazó la plantilla Node independiente original. La captura de fuente también rechazó un cambio aplicado únicamente al Dockerfile del consumidor porque el perfil exige que coincida con la plantilla del motor fijado. La plantilla Node candidata aplica las mismas cinco versiones Alpine revisadas para la misma base de quotes-node. Los consumidores inicializados con este motor reciben la corrección. Al fijar un consumidor existente a este candidato, copia el Dockerfile de la plantilla y registra ambos cambios en Git antes de la entrega. El perfil sigue exigiendo correspondencia exacta, siete controles y firmas de la imagen real.

| Ámbito | Oráculo |
| --- | --- |
| Bundles locales y blobs OCI clásicos | El tester oficial debe aceptar las cuatro selecciones originales y rechazar un E distinto frente a los mismos candidatos. |
| quotes-node fijo | Actor restringido, peticiones Pod y Deployment, Pods generados, UPDATE rechazado, controles de evidencia y ejecución, rollout, digest y HTTP. |
| Node y Java independientes | Configuración y revisión propias del consumidor, mismo commit del motor, controles obligatorios, autorización y observaciones de la carga por perfil. |
| F13 y L01 | La falta de la identidad esperada es un error de configuración. Retirar resultados ya seleccionados es otro ensayo. L01 exige otro digest de imagen autorizado de forma independiente y verificar el reemplazo. |
| Identidad hosted del producto | NOT_EXECUTED. Una clave local en Actions ejercita la confianza local. Un ensayo hosted requiere fijar ruta/ref del workflow protegido y commit del repositorio, emitir procedencia nativa para ambos digests, verificar cada bundle con identidad exacta de certificado e issuer GitHub, comprobar transparencia y contrastar la representación autenticada que devuelve admisión. Se deben probar la selección original y otra incorrecta con ese backend. El workflow histórico escribe en el registro y publica imágenes. Su destino y permisos requieren autorización expresa antes de ejecutarlo. |

Cada `ACCEPT` o `POLICY_REJECTED` debe identificar la petición y el componente que aplicó el control. Un fallo del registro, webhook o una denegación ambigua se registra como `INTEGRATION_ERROR`. Los casos sin prerrequisitos observados quedan `NOT_EXECUTED`. La PR indica la combinación y el SHA realmente ensayados, incluidos los resultados desfavorables. Tras la retirada queda el resumen en los logs nativos de GitHub. Los originales eliminados dejan de ser recuperables por esa vía.

El presupuesto prevé un solo clúster activo. M1 reserva 3 GiB y estima 5 GiB de Docker para Node, 7 GiB para Java y 2/4 GiB respectivamente para el escáner. Como estimación de planificación, reserva 1 GiB adicional para el controlador y los blobs clásicos. Al medir espacio libre, cuenta una sola vez cada filesystem compartido. Siguen activos los límites de tiempo y cuota de M1.

El índice firmado oficial lleva la etiqueta v0.15.1. El binario Linux AMD64 de esa imagen declara la versión de módulo `v0.15.1+dirty` y el commit `cc75baab1d34d3bae47bde7bd934bf79e5ca3afc`. El instalador compara el log de arranque y el ID de la imagen en ejecución con esa identidad. La reproducibilidad desde fuentes requeriría su propia prueba.

La instalación y retirada explícita del controlador fijado en Kubernetes 1.35.8 terminó con cero recursos del controlador. En el producto fijo, el candidato `89998ccd` cumplió 50 de 51 expectativas. Una petición legítima de prueba se aceptó cuando ya había cero endpoints listos. La matriz actual registra ese intervalo de drenaje por separado y comprueba la desaparición de todos los Pods y endpoints que sirven el webhook antes de probar la caída total. La construcción Java recibió HTTP 503 del snapshot firmado de Ubuntu antes de llegar a admisión. [Instalación y retirada](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48510242126) · [Observaciones de compatibilidad](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48512026769) · [Candidato actual y resultados](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

El perfil de admisión ejecuta de forma secuencial el servicio fijo, Node y Java, el ensayo de retirada y la regresión del Kyverno predeterminado. En el disparo manual se selecciona con `-f profile=admission`. La prueba de recuperación registra el primer dry-run autorizado, código de salida, duración y causa pública acotada antes de que M1 retire los originales. Comprueba la configuración de política y envía un caso dirigido de rechazo de runtime. En `417072ff`, la caída total del controlador bloqueó la admisión. La primera petición legítima tras restaurarlo se aceptó en 144 ms con la misma preparación y el control nativo rechazó la petición prohibida. El registro y el plazo también se recuperaron al primer intento. La causa del fallo anterior en `c0568623` sigue sin determinarse. Si falla la adquisición de paquetes Java, el diagnóstico conserva la fase, el código de salida y la causa observada antes de la retirada. [Ejecución observada](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48573070635) · [Candidato actual y resultados por consumidor](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

En `b035f448`, la primera petición legítima tras aparecer las réplicas y endpoints listos recibió una conexión TCP rechazada del servicio del webhook a los 77 ms. La comprobación funcional admite hasta cuatro peticiones idénticas en 12 segundos, con intervalos de 1, 2 y 4 segundos únicamente tras ese rechazo exacto de conexión. Registra cada intento y la duración total antes del rechazo dirigido. Un error de política, certificado, plazo o causa desconocida detiene la prueba. Antes de interrumpir el registro, la matriz comprueba con peticiones de esquema de política en modo dry-run que el API server alcanza el mismo servicio TLS. Estas peticiones conservan fría la caché de verificación del workload. [Fallo de conexión observado](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48580968201/job/149282699352).

La plantilla Java conserva el índice AMD64 firmado de Ubuntu noble-security/main del 9 de noviembre de 2026 para APT y libapt `2.8.4ubuntu0.1`. En `2773049c`, Trivy comunicó el aviso HIGH de Ubuntu `CVE-2026-136270` para `libc-bin`, `libc6` y `locales` en `2.39-0ubuntu8.9`. La plantilla fija los tres paquetes a la versión corregida de Ubuntu `2.39-0ubuntu8.13` con un segundo índice fechado `20261210T150000Z`. Cada transacción verifica la firma de Ubuntu, las versiones y los SHA-256 antes de la instalación sin red. Los fallos de transporte permiten un máximo de dos adquisiciones por índice. Un paquete inesperado o un error de firma o digest detiene el build. En `c0546c75`, el primer intento se detuvo durante la resolución Maven antes de Surefire. El segundo intento, sobre el mismo árbol, verificó ambos conjuntos de paquetes Ubuntu, pasó las pruebas Java y completó la recuperación dirigida con el actor restringido. Su recibo nativo registró 248 ms. Cada consumidor tiene ahora su propio paso de informe para que sean visibles todos los casos y la limpieza. Los consumidores que adopten el motor deben incorporar en Git el Dockerfile de la plantilla y el nuevo pin del motor. [Hallazgos de Trivy y entrega original](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48586844270/job/149304212996) · [Candidato actual](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

## Investigación histórica — noviembre de 2026

**INCONCLUSIVE**. La selección mínima funciona, pero no se demuestra GO_LOCAL.
Las fuentes oficiales inspeccionadas no acreditan una combinación del controlador
con una versión de Kubernetes todavía mantenida. Eso no demuestra incompatibilidad
técnica. Se cierra esta investigación acotada sin activar una migración ni iniciar
otra cadena de PR documentales. [Informe canónico EN](../../EN/maintainers/immutable-envelope-authorization.md).

Rama exacta: `spike/inmutable-envelope-authorization`. Base actualizada:
`7ba200fd1119082b93d49dd80bee960e4709244b`, merge de PR #67. Esa fusión no acredita
adopción ni revisiones humanas no documentadas. Los dos archivos npm ajenos de la
raíz siguen sin seguimiento y no se modificaron.

## Qué objeto autoriza esta propuesta

En la ruta DSSE clásica, el digest expuesto corresponde al **blob de la capa OCI
que contiene el JSON del envoltorio DSSE**, con SHA-256 y media type
`application/vnd.dsse.envelope.v1+json`. Incluye su representación, payload y firmas.
No es el digest de imagen, del manifest OCI, del bundle canónico ni del statement
decodificado. Un archivo local solo comparte esa identidad si tiene exactamente
los bytes publicados. Las anotaciones, certificados y pruebas de transparencia
externas al envoltorio no forman parte de ese hash; siguen siendo obligaciones de
autenticación independientes.

Reempaquetar o volver a firmar puede exigir nueva preparación aunque el statement
sea idéntico. Ese coste es deliberado y diferente del contrato anterior de cuatro
hashes de statements. Se conservan su definición y el NO_GO de PR #67.
En la ruta nativa de bundles, el digest devuelto corresponde a un envoltorio
derivado y serializado por el verificador; no identifica los bytes del bundle
original. No se extrapola la asociación clásica a esa ruta.

La preparación confiable autentica el bundle canónico y vincula el blob de admisión
con su contenido y firmas, imagen, autoridad y contexto. El motor debe autenticar
y evaluar el mismo objeto del que obtiene el digest. La colección externa contiene
únicamente los candidatos que superaron la política interna. Se mantienen cuatro
requisitos independientes: sign/v1, SBOM, procedencia y resultados.

El administrador/coordinador sería propietario de las políticas y bindings;
el workload no podría cambiarlos mediante anotaciones, labels ni otra política.
Ese aislamiento por RBAC **no se ha ejecutado**. Se necesita comprobarlo antes de
adoptar la propuesta. Una configuración incompleta es error, no ausencia demostrada.

## Qué se ejecutó y qué falta

Se consultaron las fuentes oficiales el **2026-11-01 UTC**. La última publicación
sigue siendo policy-controller **0.15.1**, commit `cc75baab1d34d3bae47bde7bd934bf79e5ca3afc`.
El tester usa Cosign 3.0.5; el productor y verificador local usa el pin 3.1.4.
Se descargó y verificó el tester mediante checksum y firma keyless de su workflow
exacto, con certificado y transparencia, antes de ejecutarlo.

El último intento completó diez evaluaciones CLI reales:

| Caso | Resultado observado |
| --- | --- |
| Cuatro artefactos sintéticos seleccionados | Aceptación |
| Duplicado idéntico | Aceptación |
| PASS seleccionado con otro FAIL, ambos órdenes | Aceptación / aceptación |
| FAIL seleccionado con otro PASS, ambos órdenes | Rechazo externo / rechazo externo |
| Solo FAIL seleccionado | Rechazo interno; política externa no alcanzada |
| Falta el descriptor esperado en descubrimiento clásico, existe el reempaquetado | Rechazo por selección |
| Nueva preparación selecciona el reempaquetado | Aceptación |
| Firma real emitida por `cosign sign`, otros tres tipos sintéticos | Aceptación |

Cada permutación conserva imagen, política, firmas, contenido y conjunto completo
de candidatos; solo cambia el orden. Se conservan inventarios antes/después y bytes
de todos los envoltorios. Retirar el descriptor del inventario clásico no demuestra
la eliminación física del blob sin referencias ni ausencia en otros mecanismos.
Los intentos previos de nueve y diez evaluaciones también
se preservan. El código ejecutado final se identifica por SHA-256
`43950a52f9460e59b6edbfbbb926cc7b0874408f4830656af1a63ac72d4975b8`, sobre la base
más cambios sin commit; no se atribuye la ejecución a un commit posterior.

La tabla de soporte del controlador llega a Kubernetes 1.29. Su matriz E2E de la
versión publicada llega a 1.34, cuyo soporte terminó el 27 de octubre de 2026.
El chart oficial inspeccionado referencia otro controlador, 0.13.1. Ninguno de esos
hechos acredita la combinación requerida con una versión mantenida. No se creó un
clúster usando versiones EOL ni se supuso compatibilidad con el pin 1.35.8.

**NOT_EXECUTED:** contratos locales completos de SBOM/procedencia/resultados;
matriz completa de ausencias, sustitución, campos parciales, digest/firmante/contexto
incorrectos, corrupción nueva, configuración y fallos de integración; actor/RBAC;
Pod CREATE, Deployment CREATE/UPDATE y Pods generados; tags, namespaces/webhooks,
caché E1→E2, fallo cerrado, rollout y HTTP. La matriz completa y causas de suspensión
figuran en EN. Las pruebas unitarias de clasificación y conservación de resultados
no sustituyen esas ejecuciones. La corrupción criptográfica observada en PR #67
sigue siendo histórica.

La ruta nativa bundle con clave local continúa sin soporte en esta API. Solo se ha
demostrado la representación clásica adicional con clave local y la firma sign/v1
del productor real; no compatibilidad con todos los bundles. GitHub, certificados,
issuer, transparencia y procedencia nativa alojada permanecen **NOT_EXECUTED**.

## Integración, costes y decisión

Se conserva el orden: firma/SBOM/procedencia autenticadas → controles y ausencia
previa de resultados → emisión/verificación de resultados → binding completo →
admisión. No se emitió un PASS completo golden-path-v1 para suplir controles aún
no ejecutados. Los predicados `authorized:true` son fixtures de selección.
Los siete checks (`unitTests`, `manifestPolicy`, `workflowPolicy`,
`vulnerabilityPolicy`, `signature`, `sbom`, `provenance`), fuente y versión de
política deben proceder de una única declaración válida. Se mantienen repositorio,
revisión, build type y builder específicos de cada vía en procedencia, y CycloneDX
1.7 con componente principal y lista de componentes no vacía. La validación completa
CycloneDX en CI, los campos evaluados
en admisión y la exactitud del inventario son propiedades distintas.

Retirar un artefacto ya seleccionado no demuestra F13 previo a emisión. F13 sigue
pendiente de inventarios completos y estables, configuración válida, contrapartes
auténticas y rechazo atribuible. Un hash de resultados sin configurar no lo prueba.
La imagen inicial y cada digest de sustitución necesitan autorizaciones propias.

Esta propuesta autoriza una entrega concreta: un FAIL no seleccionado no revoca
automáticamente un PASS seleccionado. La recuperación requiere nuevo binding.
Difiere de las políticas activas que comprueban todos los contenidos aplicables.
No introduce revocación continua, relojes, ledger ni defensa frente al productor
autorizado comprometido. Conservar artefactos exactos y volver a preparar tras
reempaquetarlos son costes operativos adicionales.

Existe una dirección mantenible potencial mediante capacidades oficiales, pero
**no una implementación desbloqueada**. Falta primero acreditar una combinación
publicada con Kubernetes mantenido; después, completar los contratos locales y la
matriz de admisión ya definida. La validación alojada necesita autorización separada.
No se enviaron comentarios upstream ni workflows alojados manuales.

Tres registros propios secuenciales quedaron retirados; no hubo clúster, volumen
nuevo, construcción de imagen, DB de escáner ni instalación de controlador.
Se preservan las tres imágenes y tres volúmenes previos. Quedan aproximadamente
8,6 GiB y 1,69 millones de inodos libres en workspace/Docker. El binario temporal
se retiró después de verificar el paquete, comprobando su recibo y hash. EN contiene
el comando reproducible y checksum del paquete local de 268.811 bytes, cuyos 339
miembros se verificaron contra los originales. `doctor`, suite compartida, 14
regresiones del harness, inventario (525 rutas, diez pruebas), enlaces, ejemplos
y comprobación del diff pasaron; CI del commit final se enlaza en la PR.

La reversión consiste en dejar de invocar el modo experimental y conservar sus
evidencias; las rutas activas, pins, productores, demos y golden-path-v1 siguen
intactos. Codex realizó la investigación; revisión humana y adopción pendientes.
TODO sitúa `perf/codex-context-retrieval` inmediatamente después de este spike y
`spike/serena-repomix-evaluation` al final del roadmap. No se instalaron esas herramientas.

### Correcciones de revisión — 1 de noviembre de 2026

Los dos comentarios de PR #67 sobre el estado de salida ante un checksum incorrecto
y los fallos de limpieza seguían siendo aplicables. El tester no verificado ahora
termina con estado 1 antes de crear salida o ejecutar el motor. Tras confirmar la
propiedad, se intentan independientemente logs, retirada e inspección de ausencia;
los errores quedan en `cleanup.json` y fuerzan ERROR/INCONCLUSIVE. Si no se confirma
la propiedad, no se elimina el recurso. Se conserva también el error original.

Cuatro nuevas pruebas de regresión (18 en total, con subcasos de fallo) reprodujeron
los defectos antes de corregirlos. Pasaron las 18 pruebas focalizadas, la suite
compartida, doctor y el inventario sobre los archivos corregidos. Los resultados se conservan
por separado en `implementation/evidence/raw/inmutable-envelope-review-20261101/`
y PR #68. Las diez observaciones del motor, su código ejecutado y el paquete
anterior no cambian; no hubo otra ejecución del motor ni de admisión con las correcciones.
