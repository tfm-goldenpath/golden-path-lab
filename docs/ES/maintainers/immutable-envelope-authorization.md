# Autorización experimental por envoltorio inmutable — 1 de noviembre de 2026

<a id="platform-review"></a>
### M2.7 · Revisión de plataformas · 17 de diciembre de 2026

**[D4=A aprobada el 29 de diciembre de 2026](cloud-execution-plan.md#owner-decisions). La adopción sigue bloqueada.** Esperar un verificador oficial con mantenimiento que haga cumplir [D1](attestation-selection-contract.md) en una combinación de Kubernetes con soporte. La revisión del 17 de diciembre no encontró ninguno. El digest experimental del envoltorio E no sustituye las identidades de las declaraciones originales autenticadas. Mantener aislados el experimento y la vía histórica. No se adoptó ningún controlador ni versión.

| Componente publicado | Mantenimiento, compatibilidad y decisión |
| --- | --- |
| [Kubernetes 1.38.0](https://github.com/kubernetes/kubernetes/releases/tag/v1.38.0) · 16 de diciembre | Las [ramas de publicación](https://kubernetes.io/releases/) enumeran ahora 1.36–1.38. El [calendario de 1.35](https://github.com/kubernetes/website/blob/02afdd646ba6ed0ea74fcc304c434bd74be10f78/data/releases/schedule.yaml#L69-L80) fija mantenimiento restringido desde el 28 de diciembre de 2026 y fin de soporte el 28 de febrero de 2027. Se ha publicado [1.35.12](https://github.com/kubernetes/kubernetes/releases/tag/v1.35.12). Revisar aparte parches e imágenes kind compatibles para la versión 1.35.8 del laboratorio. |
| [Kyverno 1.20.0](https://github.com/kyverno/kyverno/releases/tag/v1.20.0) · última estable | El [soporte comunitario](https://kyverno.io/docs/installation/releases/) cubre Kubernetes 1.34–1.37 con parches limitados para fallos críticos y vulnerabilidades altas o críticas hasta 1.21 (estimada en febrero de 2027). [#18049](https://github.com/kyverno/kyverno/pull/18049) sigue [eligiendo por fecha](https://github.com/kyverno/kyverno/blob/v1.20.0/pkg/image/verifiers/ivpol/cosign/verifier.go#L483). La selección del original sigue pendiente. Reservar 1.19.2, sin parches comunitarios, al laboratorio histórico aislado. |
| [Sigstore Policy Controller 0.15.1](https://github.com/sigstore/policy-controller/releases/tag/v0.15.1) · última estable | La [política publicada](https://github.com/sigstore/policy-controller/blob/v0.15.1/README.md#support-policy) enumera 1.27–1.29 con reservas sobre las pruebas. La [CI de la versión](https://github.com/sigstore/policy-controller/blob/v0.15.1/.github/workflows/kind-e2e-cosigned.yaml) cubre 1.31–1.34. La [CI de desarrollo en 1.35–1.37](https://github.com/sigstore/policy-controller/actions/runs/49347584184) y E local en 1.35.8 no amplían soporte ni acreditan compatibilidad del producto. E selecciona bytes del envoltorio. |

Ningún verificador acredita soporte para 1.38. Reabrir [M2.8](cloud-execution-plan.md#m27) solo con una versión mantenida, una combinación compatible parcheada y una vía creíble de selección exacta de declaraciones autenticadas. Probar primero ese contraejemplo.

<a id="local-envelope"></a>
## Autorización local experimental por envoltorio — diciembre de 2026

El propietario autorizó implementar una alternativa optativa y ensayarla en Kubernetes mantenido. El [NO_GO de Kyverno 1.20 para bytes de declaración](kyverno-cel-migration.md#m2-1) conserva su alcance. Aquí la preparación confiable fija el blob OCI clásico que contiene todo el DSSE. Reempaquetar o volver a firmar puede exigir otra preparación. Cada imagen de reemplazo necesita sus cuatro asociaciones. Una declaración nueva sin seleccionar tampoco revoca la entrega preparada.

El stack #91 integró el experimento en `46a4527`. En Java el [intento 1](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48607043021/job/149373323886) se detuvo por HTTP 502 y timeout de APT. El [intento 2](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48607043021/job/150004629163) llegó a HTTP en `5ad3937`. Ambos resultados pertenecen a ese árbol histórico.

Ejecuta `bash implementation/tests/integration/experimental-envelope-admission.sh --profile pair` en el contenedor de desarrollo fijado. El perfil fijo liga servicio y motor a un único HEAD. El ensayo usa dos commits consecutivos del consumidor Node independiente. El segundo añade una cabecera HTTP. Se fijan motor, configuración, autoridad local y BD Trivy verificada. Cada digest pasa sus siete controles y obtiene cuatro originales firmados propios. M1 conserva ambos estados hasta la retirada. El instalador relee las dos publicaciones inmutables, instala las dos políticas exactas y espera su disponibilidad antes de habilitar cargas. Un fallo parcial detiene la instalación y preserva las etiquetas anteriores.

La preparación y la publicación comparten un lector acotado para los dos estados. Comprueba la propiedad de M1, rechaza enlaces y archivos no regulares y verifica la identidad antes y después de cada lectura. Si cambia un estado, falta parte de I2 o falla la segunda política, la ejecución se detiene antes de activar la admisión en el espacio de nombres. M1 retira ambas revisiones juntas. Si falla la limpieza, ejecuta `bash bin/deliver cleanup DIRECTORIO_ABSOLUTO_DE_RECUPERACIÓN` con la ruta indicada. Una recuperación correcta conserva el fallo funcional original.

El perfil pair de L01 comprueba HTTP y el digest exacto en ejecución para I1 e I2, autorizadas por separado. Reemplazar I1 por I2 debe avanzar la generación del mismo Deployment y producir un ReplicaSet propietario nuevo y Pods nuevos y Ready. Pueden quedar ReplicaSets históricos inactivos. I1 sigue autorizada. Otro manifiesto de plataforma requiere un vínculo verificado con el índice.

En cada revisión, exigir el rechazo del UPDATE a I3 sin preparar por `gp-envelope-deployments` y comparar de inmediato la carga con su estado original. Detenerse ante cualquier cambio. Repetir la comparación tras el rechazo del dry-run de Pod I3 por `gp-envelope-pods`. Comprobar UID, generación y spec del Deployment incluida la plantilla, identidades y propietarios del ReplicaSet y los Pods activos, réplicas, disponibilidad, identidad efectiva y digest. Cada resultado de integridad de los nueve casos exige ahora ambas comprobaciones (`live-revision-after-update-and-pod`). Los anteriores solo comprobaban el estado tras el par.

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

**D4 · NO_GO de adopción, revisado el 13 de diciembre de 2026.** [Controller v0.15.1](https://github.com/sigstore/policy-controller/blob/v0.15.1/README.md#support-policy) enumera Kubernetes 1.27–1.29 con pruebas limitadas. Sus [pruebas con kind](https://github.com/sigstore/policy-controller/blob/v0.15.1/.github/workflows/kind-e2e-cosigned.yaml) cubren 1.31–1.34. Ninguna lista coincide con las [ramas mantenidas](https://kubernetes.io/releases/) 1.35–1.37. El [calendario](https://github.com/kubernetes/website/blob/main/data/releases/schedule.yaml) sitúa el fin de soporte de 1.35 el 28 de febrero de 2027. El [chart 0.10.8](https://github.com/sigstore/helm-charts/blob/ac3cd6b417947f4c7f85d67b81ee47937ac3ca0f/charts/policy-controller/Chart.yaml) usa por defecto v0.13.1. El instalador fija por separado los bytes del chart, las CRD, el índice de imagen, la imagen AMD64 y el controlador v0.15.1. El ensayo en 1.35.8 solo acredita compatibilidad en los casos observados. [Kyverno 1.20](https://github.com/kyverno/website/blob/main/src/content/docs/docs/installation/releases.md) cubre 1.34–1.37, pero [#18049](https://github.com/kyverno/kyverno/pull/18049) ordena las declaraciones verificadas por tiempo. Carece del selector de bytes originales exigido en #87.

El ciclo de desarrollo retira clúster, registro y materiales privados. Tras una interrupción usa `bash bin/deliver cleanup "$estado_absoluto"` con el recibo de recuperación impreso. Omitir el selector devuelve la siguiente entrega a Kyverno. El coste añadido comprende una réplica del controlador, CRD, webhooks, políticas nativas, un manifiesto clásico y cuatro blobs privados por imagen y una verificación adicional de los cuatro bundles canónicos locales. La identidad hosted, la publicación y el cambio predeterminado siguen pendientes.

El workflow experimental comprueba los padres ordenados del merge evaluado y combina el diff inmediato con los cambios desde el ancestro común único con `origin/main`. En un stack nativo recorre hasta ocho merges (incluido el evaluado), verificando cada head inferior, árbol y ascendencia hasta ese ancestro. Incluye los diffs intermedios incluso tras reversiones. Bastan los SHA del evento y los objetos Git locales. La pertenencia al stack por sí sola no acredita el árbol evaluado. Solo se reduce la selección para los auxiliares experimentales enumerados explícitamente. Una entrada desconocida o una comparación incierta activan los cuatro trabajos. Solo se admite omitir una dependencia si queda fuera de la selección. Los fallos bloquean los ensayos posteriores.

El resumen de scope identifica la comparación, revisiones y trabajos seleccionados. El perfil de CI compartida es independiente. Por ejemplo, la decisión de mantenimiento de [#109](https://github.com/tfm-goldenpath/golden-path-lab/pull/109) sigue requiriendo CI compartida completa, pero un stack documental verificado solo necesita scope en este workflow. Modificar el propio selector exige selection, producer, controller y admission.

<a id="admission-observations"></a>
### Leer un job de admisión finalizado

**[O4=A](cloud-execution-plan.md#owner-decisions) · Solo diagnóstico.** La matriz fija sigue en `PARTIAL`. La admisión de F13 antes de emitir resultados sigue en `NOT_EXECUTED` porque no se envió ninguna solicitud. Ni la recuperación posterior ni los rechazos de L01 demuestran ese rechazo pendiente.

Desde la raíz del repositorio en Linux, usa Bash, la versión fijada de Node y
una sesión de `gh`. Empieza con las **anotaciones** de este [job de admisión de #182](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52260393588/job/161630290728)
de `experimental-envelope.yml` si tienes lectura de Checks.

```bash
set -o pipefail
gh api 'repos/tfm-goldenpath/golden-path-lab/check-runs/161630290728/annotations?per_page=100' \
  --paginate --jq '.[] | [.annotation_level,.message]' |
  node implementation/tests/integration/admission-observations.mjs --annotations \
    --run 52260393588 --job 161630290728 --attempt 1 \
    --expect-sha 14ca5e2f66573c0850a92b6177c16621e0232527 --view
```

Espera **PARTIAL (2)** incluso con tres observaciones de F13 y nueve de L01.
`ANNOTATIONS_ONLY` y `NO_JOB_END` indican que la fuente no permite confirmar
cierre, exhaustividad ni autenticidad. Conserva el orden de todas las páginas.
El lector admite la secuencia completa directa o inversa, hasta 128 pares.
Las anotaciones de error añaden una laguna. El texto libre no aporta decisiones.

Si ya tienes acceso al **log del job**, puedes usar esta alternativa.
Si el log devuelve 403, las anotaciones pueden seguir disponibles sin ampliar permisos.

```bash
set -o pipefail
gh api repos/tfm-goldenpath/golden-path-lab/actions/jobs/161630290728/logs |
  node implementation/tests/integration/admission-observations.mjs \
    --run 52260393588 --job 161630290728 --attempt 1 \
    --expect-sha 14ca5e2f66573c0850a92b6177c16621e0232527 --view
```

Abre la dirección local en la misma máquina. Cierra con **Ctrl+C**. Omite
`--view` si solo quieres el resumen en la terminal. No se guardan logs ni
artefactos. Si falla el acceso, comprueba los permisos de lectura de Actions
y la caducidad del log. Las evidencias de desarrollo retiradas no permiten
reconstruir un log caducado.

- **F13** distingue los resultados ausentes en CI, la petición de admisión
  sin enviar (`NOT_EXECUTED`) y la recuperación posterior con cuatro
  declaraciones para el mismo digest.
- **L01** distingue la sustitución de I1 por I2 de los rechazos del UPDATE y
  el dry-run de Pod con I3. Los dos digest proceden del bloque pair. Cada caso
  solo aporta decisión y control. Faltan identidad propia por fila y digest de I3.

En Bash, ejecuta `echo "${PIPESTATUS[@]}"` justo después de la tubería.
Espera `0 2` para anotaciones. Descarta la lectura si falló `gh`, aunque
llegase parte de una página. Node no recibe el código de salida de `gh`.

Para otro job, comprueba el nombre, la ejecución y el intento con
`gh api repos/tfm-goldenpath/golden-path-lab/actions/jobs/JOB_ID --jq '[.name,.run_id,.run_attempt,.check_run_url]'`.
Toma el ID del check de `check_run_url` y actualiza las referencias juntas. Usa el SHA
`checkout` del aviso de alcance en `--expect-sha`. Puede diferir del head de la
PR y de main. Ejecución, job e intento son etiquetas declaradas. El lector no
autentica la entrada ni su vínculo con esas etiquetas, no verifica firmas ni
concede permisos.

Para logs, usa el flujo completo con fechas, inicio del runner, nombre del job, avisos
nativos `##[notice]` y marca de cierre. Las continuaciones sin fecha son texto
inerte. Límites de 8 MiB, 50 000 líneas, 64 KiB por línea y 128 avisos JSON de
hasta 4 KiB cada uno. Si la tubería entrega los datos, el lector devuelve
**0 READ** para lectura completa, **2 PARTIAL** para lagunas o fallos y
**1 ERROR** para entrada u opciones inválidas. Un rechazo esperado puede
coincidir. Ni READ ni un PASS de perfil califican el job completo. Comprueba
la retirada por separado. La matriz fija sigue PARTIAL.

### Reproducir la matriz de compatibilidad

Ejecuta un perfil cada vez en el checkout fijado. Espera la limpieza y retirada correctas antes de continuar. Cada consumidor independiente fija el commit del motor. El perfil fijo ejecuta la matriz detallada de admisión.

```bash
bash implementation/tests/integration/experimental-envelope-admission.sh --profile f13
bash implementation/tests/integration/experimental-envelope-admission.sh --profile pair
bash implementation/tests/integration/experimental-envelope-admission.sh --profile fixed
bash implementation/tests/integration/experimental-envelope-admission.sh --profile node
bash implementation/tests/integration/experimental-envelope-admission.sh --profile java
bash implementation/tests/integration/experimental-controller-trial.sh --retirement-drill
bash bin/deliver local --evidence-mode development
```

El supervisor y CI contrastan las observaciones originales con la ejecución, el commit del motor, el consumidor, el backend y los digests. En una PR, compara su head con el SHA y el árbol del merge sintético en el check de alcance. La marca de inicio nunca acredita la finalización. Si el productor termina con éxito y faltan observaciones, se repiten o se contradicen, falla la integridad del informe. Si falla el productor se conserva su primer error y un diagnóstico parcial. El perfil fijo sigue en `PARTIAL` por sus seis límites explícitos. El éxito en desarrollo exige limpieza completa y `retained=false`. Tras la retirada ya no se pueden recuperar los originales.

El ensayo independiente de retirada interrumpe el controlador instalado antes de autorizar un workload, desconecta únicamente a ese proceso de Docker durante la limpieza y ejecuta la recuperación ordinaria de M1. Comprueba el resultado de la señal, las dos limpiezas, la desaparición de cada contenedor y volumen identificados por recibo y la retirada del directorio privado.

El perfil fijo distingue la indisponibilidad del registro del vencimiento del plazo del webhook. Limita temporalmente el servicio Zot propio a la interfaz de bucle local, comprueba que conserva el ID del contenedor y la dirección de red y restaura la configuración original. El webhook debe atribuir el fallo de conexión a ese registro exacto. La pausa de Zot comprueba el plazo del webhook por separado. Un timeout genérico no satisface el primer caso.

La política de vulnerabilidades rechazó la plantilla Node independiente original. La captura de fuente también rechazó un cambio aplicado únicamente al Dockerfile del consumidor porque el perfil exige que coincida con la plantilla del motor fijado. La plantilla Node candidata aplica las mismas cinco versiones Alpine revisadas para la misma base de quotes-node. Los consumidores inicializados con este motor reciben la corrección. Al fijar un consumidor existente a este candidato, copia el Dockerfile de la plantilla y registra ambos cambios en Git antes de la entrega. El perfil sigue exigiendo correspondencia exacta, siete controles y firmas de la imagen real.

| Ámbito | Oráculo |
| --- | --- |
| Bundles locales y blobs OCI clásicos | El tester oficial debe aceptar las cuatro selecciones originales y rechazar un E distinto frente a los mismos candidatos. |
| quotes-node fijo | Actor restringido, peticiones Pod y Deployment, Pods generados, UPDATE rechazado, controles de evidencia y ejecución, rollout, digest y HTTP. |
| Node y Java independientes | Configuración y revisión propias del consumidor, mismo commit del motor, controles obligatorios, autorización y observaciones de la carga por perfil. |
| F13 y L01 | Ejecutar los perfiles aislados f13 y pair. El perfil fijo por sí solo deja ambos casos pendientes. |
| Identidad hosted del producto | Emisión y admisión nuevas NOT_EXECUTED. Una clave local en Actions sigue usando confianza local. |

Cada `ACCEPT` o `POLICY_REJECTED` debe identificar la petición y el componente que aplicó el control. Un fallo del registro, webhook o una denegación ambigua se registra como `INTEGRATION_ERROR`. Los casos sin prerrequisitos observados quedan `NOT_EXECUTED`. La PR indica la combinación y el SHA realmente ensayados, incluidos los resultados desfavorables. Tras la retirada queda el resumen en los logs nativos de GitHub. Los originales eliminados dejan de ser recuperables por esa vía.

Antes de cada perfil, suma los crecimientos simultáneos una vez por dispositivo. Se estiman 5 GiB para análisis y workspace, 1 GiB para temporales y 8 GiB de Docker incluido el controlador y las capas (10 GiB para el par). Mantén 3 GiB de reserva y 50 000 inodos libres por dispositivo junto con los controles de fase, tiempo y cuota de M1. Las mediciones antes y después no permiten calcular el pico.

El índice firmado oficial lleva la etiqueta v0.15.1. El binario Linux AMD64 de esa imagen declara la versión de módulo `v0.15.1+dirty` y el commit `cc75baab1d34d3bae47bde7bd934bf79e5ca3afc`. El instalador compara el log de arranque y el ID de la imagen en ejecución con esa identidad. La reproducibilidad desde fuentes requeriría su propia prueba.

La instalación y retirada explícita del controlador fijado en Kubernetes 1.35.8 terminó con cero recursos del controlador. En el producto fijo, el candidato `89998ccd` cumplió 50 de 51 expectativas. Una petición legítima de prueba se aceptó cuando ya había cero endpoints listos. La matriz actual registra ese intervalo de drenaje por separado y comprueba la desaparición de todos los Pods y endpoints que sirven el webhook antes de probar la caída total. La construcción Java recibió HTTP 503 del snapshot firmado de Ubuntu antes de llegar a admisión. [Instalación y retirada](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48510242126) · [Observaciones de compatibilidad](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48512026769) · [Candidato anterior y resultados](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

El perfil de admisión ejecuta de forma secuencial F13, L01, el servicio fijo, Node y Java, el ensayo de retirada y la regresión del Kyverno predeterminado. En el disparo manual se selecciona con `-f profile=admission`. La prueba de recuperación registra el primer dry-run autorizado, código de salida, duración y causa pública acotada antes de que M1 retire los originales. Comprueba la configuración de política y envía un caso dirigido de rechazo de runtime. En `417072ff`, la caída total del controlador bloqueó la admisión. La primera petición legítima tras restaurarlo se aceptó en 144 ms con la misma preparación y el control nativo rechazó la petición prohibida. El registro y el plazo también se recuperaron al primer intento. La causa del fallo anterior en `c0568623` sigue sin determinarse. Si falla la adquisición de paquetes Java, el diagnóstico conserva la fase, el código de salida y la causa observada antes de la retirada. [Ejecución observada](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48573070635) · [Candidato anterior y resultados por consumidor](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

En `b035f448`, la primera petición legítima tras aparecer las réplicas y endpoints listos recibió una conexión TCP rechazada del servicio del webhook a los 77 ms. La comprobación funcional admite hasta cuatro peticiones idénticas en 12 segundos, con intervalos de 1, 2 y 4 segundos únicamente tras ese rechazo exacto de conexión. Registra cada intento y la duración total antes del rechazo dirigido. Un error de política, certificado, plazo o causa desconocida detiene la prueba. Antes de interrumpir el registro, la matriz comprueba con peticiones de esquema de política en modo dry-run que el API server alcanza el mismo servicio TLS. Estas peticiones conservan fría la caché de verificación del workload. [Fallo de conexión observado](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48580968201/job/149282699352).

La plantilla Java conserva el índice AMD64 firmado de Ubuntu noble-security/main del 9 de noviembre de 2026 para APT y libapt `2.8.4ubuntu0.1`. En `2773049c`, Trivy comunicó el aviso HIGH de Ubuntu `CVE-2026-136270` para `libc-bin`, `libc6` y `locales` en `2.39-0ubuntu8.9`. La plantilla fija los tres paquetes a la versión corregida de Ubuntu `2.39-0ubuntu8.13` con un segundo índice fechado `20261210T150000Z`. Cada transacción verifica la firma de Ubuntu, las versiones y los SHA-256 antes de la instalación sin red. Los fallos de transporte permiten un máximo de dos adquisiciones por índice. Un paquete inesperado o un error de firma o digest detiene el build. En `c0546c75`, el primer intento se detuvo durante la resolución Maven antes de Surefire. El segundo intento, sobre el mismo árbol, verificó ambos conjuntos de paquetes Ubuntu, pasó las pruebas Java y completó la recuperación dirigida con el actor restringido. Su recibo nativo registró 248 ms. Cada consumidor tiene ahora su propio paso de informe para que sean visibles todos los casos y la limpieza. Los consumidores que adopten el motor deben incorporar en Git el Dockerfile de la plantilla y el nuevo pin del motor. [Hallazgos de Trivy y entrega original](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48586844270/job/149304212996) · [Candidato actual](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

### Comprobaciones de privilegios e interrupción

Antes de escalar el controlador aislado, comprobar Role y ClusterRole fijados, ambos bindings, los permisos de despliegue y las concesiones heredadas entre namespaces. Consultar a Kubernetes el acceso efectivo en 50 operaciones de autorización sin leer secretos. Instalador y preparador confiable comparten las credenciales de administración de kind. Prueban operaciones distintas sin separación efectiva de responsabilidades.

El controlador puede leer secretos individuales entre namespaces, gestionar los de su espacio y modificar ClusterImagePolicies y TrustRoots. Son permisos excesivos para el ensayo local. El actor puede escribir Pods y Deployments en el namespace de la carga. Comprobar cada Pod activo en el perfil fijo, Node, Java y ambas revisiones de L01, incluso tras cada rechazo de I3. Exigir la cuenta predeterminada y el booleano false para el montaje automático del token de API. Ninguna de ambas cuentas debe tener acceso directo a secretos ni permisos administrativos. Crear Pods aún permite exponer credenciales mediante montajes u otras cuentas. Usar un namespace exclusivo sin secretos ajenos. Antes de adoptar se requieren permisos upstream más limitados y restricciones de identidad de cargas.

En el perfil fijo, tras comprobar el plazo del servidor por separado, mantener pausado el registro propio e interrumpir a los cuatro segundos un CREATE de Pod restringido en dry-run de servidor. Exigir que duración y contador de CREATE del webhook validador exacto confirmen una llamada interrumpida antes de su plazo, sin aceptación adicional ni Pod persistido y con UID, generación y spec del Deployment intactos. Un timeout del cliente no basta. Restaurar el registro y comprobar la primera petición autorizada. Se ensaya un error de integración. Siguen sin probarse la interrupción de toda la entrega durante admisión y la reversión en caliente. El simulacro independiente de retirada prueba la recuperación M1. Otra entrega con Kyverno comprueba solo la vía predeterminada.

Ambos tiempos monotónicos empiezan justo antes de CREATE. `clientElapsedMs` termina al regresar el cliente o vencer su plazo, antes de leer métricas. `observationElapsedMs` termina al observar el primer cambio correspondiente. El delta del histograma `webhookMs` puede superar el tiempo del cliente si la cancelación llega después. Ninguna duración debe superar la de observación. El `elapsedMs` histórico incluye la consulta de métricas.

En [Kubernetes 1.35.8](https://github.com/kubernetes/kubernetes/blob/v1.35.8/staging/src/k8s.io/apiserver/pkg/admission/plugin/webhook/validating/dispatcher.go#L172-L193), cancelar el contexto registra la duración del fallo y omite el [contador de rechazos](https://github.com/kubernetes/kubernetes/blob/v1.35.8/staging/src/k8s.io/apiserver/pkg/admission/metrics/metrics.go#L191-L203). Exigir primero series de política y transporte ya establecidas y un error de llamada adicional al vencer el plazo del servidor. Después exigir un único fallo lento sin cambios de causa ni código de rechazo en dos lecturas. Rechazar reinicios, observaciones ausentes y totales incoherentes. Revalidar este contador alfa con cada cambio de servidor.

<a id="admission-readiness"></a>
<a id="decisión-de-admisión-para-el-propietario--14-de-diciembre-de-2026"></a>
### Revisión histórica de admisión · 14 de diciembre de 2026

Las recomendaciones fechadas a continuación son anteriores a la [votación de producto](cloud-execution-plan.md#owner-decisions). D2a limita GP-RC1 a Linux AMD64 local con quotes-node fijo, Node independiente y Java acotado. Cada perfil sigue pendiente de validación con admisión soportada.

**D1.** Mantener cuatro selecciones independientes por imagen para firma, SBOM, procedencia y resultados. El digest de imagen identifica el sujeto. El descriptor OCI identifica el bundle. SHA-256 del payload firmado y decodificado identifica la declaración. **E** cubre la capa DSSE clásica completa con su salto de línea final. Volver a serializar JSON no demuestra ninguna de las dos secuencias originales.

| Alternativa | Consecuencia para una entrega | Recomendación |
| --- | --- | --- |
| Declaración firmada original | Estable al volver a firmar los mismos bytes. Exige un selector autenticado exacto antes de evaluar campos. | Conservar el [requisito original](attestation-selection-contract.md). NO_GO en las versiones estudiadas. |
| E preparada | El administrador confiable fija fuente, imagen, confianza, política y ámbito antes de desplegar. Si firmar o reempaquetar cambia E, se exige otra preparación. | Solo local y optativa. Publicación, consulta y política adicionales por imagen. El propietario debe aceptar el cambio de identidad. |
| La más reciente o cualquier declaración favorable | Una declaración posterior puede desplazar la autorizada. Un PASS ajeno puede ocultar un FAIL seleccionado si basta cualquier coincidencia. | Rechazar ambas. Ninguna vincula la decisión de la entrega. |

Con E los duplicados idénticos y el orden no cambian la decisión. Otro objeto autenticado no sustituye, rescata ni revoca la selección. Al cambiar el ámbito o la política se requiere otra decisión confiable. Comprobar caché fría y caliente, selección ausente y restauración en ese contexto. Los fallos de registro son errores de integración. Quedan fuera la revocación y la comprobación continua de vigencia. En hosted nativo sigue faltando vincular conjuntamente E original y certificado. Ver [límites observados](#m2-review).

**D2.** Conservar el [alcance local de GP-RC1](cloud-execution-plan.md) con siete controles obligatorios, cuatro requisitos autenticados y admisión soportada. Excluir Java general, plataformas no probadas, clústeres productivos, confianza hosted, calidad firmada y detección continua de vulnerabilidades en ejecución.

**D4.** El [mantenimiento de Kubernetes](https://github.com/kubernetes/website/blob/f8458564efbde1604328cd5aedae469cd133138a/data/releases/schedule.yaml) cubre 1.35, 1.36 y 1.37 hasta el 28 de febrero, 28 de junio y 28 de octubre de 2027 respectivamente. El laboratorio fija 1.35.8. La rama 1.35 entra en mantenimiento el 28 de diciembre de 2026. Aun con soporte de la rama hay que revisar sus parches.

| Alternativa | Soporte y observación | Operación, riesgo y salida | Decisión |
| --- | --- | --- | --- |
| [Kyverno 1.19.2](https://github.com/kyverno/kyverno/releases/tag/v1.19.2) ClusterPolicy | El laboratorio histórico pasa en 1.35.8. Ya está fuera del [calendario comunitario de parches](https://github.com/kyverno/website/blob/1507de9f1cb8600adb5e41730000b2f7dbd6b0e2/src/content/docs/docs/installation/releases.md). | Privilegios de admisión actuales y menor coste de cambio. Limitar desde ahora a laboratorios desechables. Aislar o retirar antes de aumentar la exposición. | NO_GO para entrega soportada. |
| [Kyverno 1.20.0 CEL](kyverno-cel-migration.md#m2-1) | Soporta 1.34–1.37 hasta 1.21, prevista para febrero de 2027. #18049 elige la más reciente. #18164 y #18228 confirman que cesa la aplicación de reglas legacy. | Exige reescribir políticas y validar nuevos permisos en otro clúster. El [código en desarrollo](https://github.com/kyverno/kyverno/blob/b88eb2242c51e92b01fdb3fdb8e4cee2c3f21fe5/pkg/image/verifiers/ivpol/cosign/verifier.go) aún elige la más reciente. | NO_GO para selección exacta. Evitar la actualización directa. |
| [Policy controller 0.15.1](https://github.com/sigstore/policy-controller/releases/tag/v0.15.1) y política nativa | Matriz publicada y chart arriba. [Upstream main](https://github.com/sigstore/policy-controller/blob/36603894f3b34cb6efe7d481a16931e4d346f745/README.md#support-policy) documenta CI hasta 1.34 para 0.15.x. [#2040](https://github.com/sigstore/policy-controller/pull/2040) adelantó solo algunas pruebas. [Tres jobs de desarrollo](https://github.com/sigstore/policy-controller/actions/runs/49347584184) pasaron en 1.35–1.37. | Controlador adicional, CRD, acceso a secretos y gestión de webhooks. El chart 0.10.8 trae 0.13.1. El [instalador](../../../src/envelope-controller.py) sustituye la imagen por digest. Retirar el clúster aislado. | NO_GO para adopción. Ni esos jobs ni nuestro ensayo en 1.35.8 amplían el soporte publicado. |
| Solo políticas nativas | Restringen imagen y ejecución. Carecen de autenticación en registro de los cuatro objetos seleccionados. | Coste bajo. Quitar el verificador elimina un control obligatorio. | NO_GO como sustitución. |
| Aplazar la migración | No se identificó un selector publicado adecuado ni una combinación soportada para E. | Aislar el desarrollo. Evaluar sustitutos en paralelo al último entorno protegido. Exigir negativos, caché, privilegios y reversión antes de cambiar. | Recomendado. Bloquear GP-RC1 y mantener el backend actual. |

**Revisión de seguridad antes de reutilizar.** [Kyverno 1.19.2](https://github.com/kyverno/kyverno/blob/v1.19.2/go.mod), [1.20.0](https://github.com/kyverno/kyverno/blob/v1.20.0/go.mod) y [policy-controller](https://github.com/sigstore/policy-controller/blob/v0.15.1/go.mod) integran Cosign 3.1.2, 3.1.3 y 3.0.5 respectivamente. Actualizar la CLI no corrige esas bibliotecas. Los [avisos de Cosign](https://github.com/sigstore/cosign/security/advisories) cubren la CLI 3.1.4 hasta 3.1.5, con corrección en 3.1.6. Mantener el [control independiente de tipo de firma](https://github.com/sigstore/cosign/security/advisories/GHSA-8984-84r5-8mvx) y revisar formato clásico, sellado temporal y registro local. Los [avisos de Helm](https://github.com/helm/helm/security/advisories) cubren 4.3.1, con corrección en 4.3.3. Fijar los bytes del chart limita la exposición. Revisar archivos, credenciales y caché por separado. La coincidencia de versión exige comprobar si la ruta afectada se ejecuta. Reservar una actualización de seguridad específica antes de cualquier candidato.

<a id="supported-strategy"></a>
### M2.5 · Estrategia de admisión soportada · 15 de diciembre de 2026

**Recomendación de entonces.** Aplazar la adopción. Consultar la [tabla de versiones y soporte](#admission-readiness) junto con la [evaluación actualizada de seguridad](../../EN/maintainers/security-toolchain-refresh-validation.md#m25). Todas las opciones requieren selección por entrega aprobada por el propietario, cuatro evidencias autenticadas independientes por digest y protección equivalente en CREATE y UPDATE. Separar la identidad alojada. Desplegar una carga solo demuestra el caso observado.

| Vía | Selección, contradicciones y caché | Operación, mantenimiento y riesgo residual | Decisión |
| --- | --- | --- | --- |
| Kyverno ClusterPolicy histórico aislado | Predicados separados para el mismo digest. El emparejamiento por política carece de selección exacta. Incluso con la caché de verificación desactivada quedan sin resolver declaraciones válidas contradictorias y reempaquetado. | Instalación existente y privilegios de admisión en el clúster. Menor cambio inmediato y mayor exposición a código sin parches. Conservar un laboratorio protegido mientras se prueban sustitutos por separado. | **GO** solo para regresión restringida. **NO_GO** para GP-RC1. |
| Kyverno CEL / ImageValidatingPolicy | Gana la más reciente aunque se haya preparado otra. Firmar de nuevo o introducir contradicciones puede cambiar la selección. La caducidad de la caché no corrige ese orden. | Versión mantenida, operación conocida y dependencia de Kyverno. Reescribir cinco políticas, auditar permisos y verificar caché fría y caliente en otro clúster. Las políticas anteriores dejan de aplicarse al actualizar. | **NO_GO** hasta demostrar selección exacta con las mismas pruebas. |
| Sigstore Policy Controller y políticas nativas | E local vincula las cuatro evidencias. Invertir el orden o duplicar conserva la selección. Reempaquetar exige preparar de nuevo. El controlador caliente y el reiniciado rechazan la E incorrecta. Faltan revocación continua y vínculo nativo alojado. | Una réplica adicional, CRD, webhook, política y cuatro blobs publicados por imagen. Chart e imagen se actualizan por separado. Persisten acceso excesivo a secretos y falta de soporte publicado pese a la recuperación local. | **NO_GO** para adoptar. Mantener el experimento optativo aislado. |
| Autorización independiente de entregas (opción histórica D) | Verificar originales antes de emitir. Kubernetes debe autenticar la decisión y contrastar la petición real de forma independiente. Faltan pruebas de selección, protección contra reutilización, rotación y vínculo alojado. | Puede reducir el código específico por controlador. Añade emisor de confianza, custodia de claves, verificador independiente, disponibilidad y estado de revocación. Sin solución completa soportada identificada ni medida. | **EVIDENCE_REQUIRED** para una prueba acotada de viabilidad. Implementación sin autorizar. |

#### Qué debe demostrar D

1. Un verificador independiente comprueba firma de imagen, SBOM, procedencia y resultados sobre un digest y los siete controles. Evaluar los bytes seleccionados bajo la política aprobada antes de emitir. Otro PASS no rescata un fallo. Duplicados idénticos y reordenación deben ser inocuos. Conservar las identidades seleccionadas para poder auditar las cuatro. Con E, un envoltorio cambiado exige nueva preparación.
2. Una autoridad distinta con claves protegidas y rotables firma un permiso de vigencia breve. Vincular emisor, audiencia, clúster y namespace de destino, identidad y plantilla de carga, operación permitida, digest, consumidor, origen, motor, configuración, revisión de política, cuatro selecciones, ID único de entrega y periodo de validez. Solo una identidad autorizada de forma independiente puede revocarlo. Decidir expresamente si confiar en el emisor para los hechos previos satisface D1. Una autoridad comprometida podría autorizar entregas inválidas.
3. En admisión, verificar de forma independiente firmante, firma, audiencia, tiempo, revocación y campos pertinentes. Denegar autoridad ausente o caducada, sustitución y reutilización. Permitir solo descendientes aprobados creados por el controlador y reintentos idempotentes dentro de ese rollout. Vincular la caché a permiso, política y destino e invalidarla ante rotación, revocación o caducidad. Bloquear si se desconoce el estado. Mantener independientes las restricciones de ejecución.
4. Las [políticas nativas](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/) evalúan petición y parámetros. Las [bibliotecas CEL documentadas](https://kubernetes.io/docs/reference/using-api/cel/) no acreditan verificación de firmas externas. Una anotación editable o un PASS son insuficientes. Exigir un verificador soportado y probar pérdida de claves, caída del emisor, parámetros falsos, reutilización, caché obsoleta, reversión y vínculo emisor/certificado antes de considerar confianza alojada.

#### Aislamiento temporal y transición protegida

**Implementado** · Usar el clúster kind propio, namespace exclusivo, credenciales locales efímeras y registro privado de laboratorio. Verificar las cuentas efectivas de los Pods y el montaje automático desactivado. Retirar solo estado propio mediante M1 y comprobar la recuperación por separado. **Observado** · Las consultas de acceso muestran administración compartida y privilegios amplios del controlador. Las primeras peticiones tras la restauración y otra ejecución de Kyverno solo cubren recuperación y entrega nueva. **Pendiente antes de ampliar uso** · Excluir operadores y cargas sin confianza, acceso a producción, secretos ajenos y escritores externos del registro. Exigir separación entre operador y preparador, permisos mínimos, restricciones de montajes e infraestructura parcheada. Algunas condiciones siguen siendo operativas.

Inventariar [las cinco políticas activas](../../../implementation/policies/kyverno/render.py) antes de modificar clústeres. Preservar `tfm-runtime`, incluidos los contenedores efímeros. Mapear por separado `tfm-signature`, `tfm-sbom`, `tfm-provenance` y `tfm-results`. En una instalación soportada aparte, comparar admisiones reales y rechazos dirigidos de Pods, Pods generados y cambios de Deployment. Incluir identidad y digest incorrectos, ausencia individual de evidencias, contradicciones, orden, caché, plazos, caída del verificador y recuperación. Exigir resultados atribuibles con controles idénticos y un ensayo de transición aprobado. La presencia de una política no demuestra su aplicación.

Mantener intacto el destino protegido anterior hasta que el nuevo aplique todos los controles. Congelar cambios durante la transición. Ante un fallo, detener nuevas escrituras, volver solo a un destino aprobado que conserve la protección y repetir sondas negativas y positivas. Si ninguno cumple, mantener el bloqueo. Retirar el controlador anterior y sus credenciales tras verificar la vía nueva y ensayar la reversión. No conmutar automáticamente. Siguen sin probarse la reversión en caliente y la interrupción de la entrega completa.

<a id="m26"></a>
### M2.6 · Autorización de una sola entrega · 16 de diciembre de 2026

**Puerta A no superada.** NO_GO para las configuraciones estudiadas. Un protocolo más fuerte de cierre permanece INCONCLUSIVE. Ninguna justifica GO_FOR_BOUNDED_EXPERIMENT. En la fecha de consulta, Kyverno CEL y Sigstore Policy Controller seguían sin nueva versión estable. Priorizar un selector directo con soporte si se publica. La autorización independiente añade custodia de claves y estado duradero incluso con verificación criptográfica en admisión. [Contrato de revisión y criterios de reapertura](attestation-selection-contract.md#delivery-authorization-v1).

#### Contraejemplo en la persistencia

Supongamos firma, emisor, destino, plantilla y vigencia perfectos. Se razona sobre interfaces publicadas, sin ejecutar solicitudes.

1. Kubernetes admite A, pero otra comprobación o la escritura falla. Consumir el permiso al admitir impide el reintento legítimo. Una simulación tampoco puede producir efectos de entrega. Véanse [efectos externos](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/#side-effects) y [validación final e idempotencia](https://kubernetes.io/docs/concepts/cluster-administration/admission-webhooks-good-practices/).
2. Si A persiste y después se borra, los mismos bytes y permiso vigente pueden crear otro UID. Ambos CREATE carecen de objeto previo. Ni el identificador de solicitud, la imagen o la caché distinguen el reintento. Una réplica con datos antiguos también puede desconocer la revocación.
3. Incluso retirando el permiso antes del borrado y consultando el estado en directo, dos solicitudes pueden superar admisión antes del cierre. Una persiste y la otra se retrasa hasta que el nombre queda libre. [Validar precede a escribir](https://github.com/kubernetes/kubernetes/blob/v1.37.4/staging/src/k8s.io/apiserver/pkg/registry/generic/registry/store.go#L569-L594). [CREATE](https://github.com/kubernetes/kubernetes/blob/v1.37.4/staging/src/k8s.io/apiserver/pkg/storage/etcd3/store.go#L297-L336) comprueba ausencia de la clave de destino sin comparar la revisión de un permiso separado. Agotar el tiempo no prueba el fin de las escrituras. La concurrencia optimista con UID y revisión previos ayuda en UPDATE.

Denegar DELETE al desplegador ayuda. Prohibirlo para siempre, admitir solo UPDATE sobre objetos precreados o confiar en el desplegador cambia el requisito. Reabrir A con una barrera soportada que cubra escritores, borrado, sustitución de namespace, recolección y recuperación, incluida la escritura tardía tras revocar. Un servicio propio de reconciliación exigiría autorización, custodia, exclusión de escritores antiguos, recuperación, guardias y revisión de seguridad.

#### Matriz de capacidades

La [matriz canónica con fuentes, privilegios y avisos](../../EN/maintainers/immutable-envelope-authorization.md#m26) detalla las versiones y referencias para repetir la revisión por etiqueta. S = SUPPORTED, P = PARTIAL, U = UNSUPPORTED en esa composición, ? = UNKNOWN. Emisor e imagen corresponden al objeto verificado. Firma se refiere al permiso de entrega. Clúster exige identidad fiable, NS es namespace, carga incluye configuración, C/U distingue CREATE y UPDATE. Reuso mide su prevención, reintento incluye respuesta perdida, caché exige seguridad ante datos antiguos, separación se refiere al desplegador y Pods incluye demostrar ascendencia.

| Vía | Firma | Emisor | Audiencia | Clúster | NS | Carga | Imagen | C/U |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| VAP | U | U | U | P | S | S | S | S |
| JWT + VAP | S | S | S | P | S | S | S | S |
| Kyverno IVP | P | S | P | P | S | S | S | S |
| Policy Controller + VAP | P | S | P | P | S | S | S | S |
| Gatekeeper + JWT | S | S | S | P | S | S | S | S |
| OPA + GET directo | S | S | S | P | S | S | S | S |
| Ratify + Gatekeeper plantilla de imagen | U | S | U | U | U | U | S | P |
| Kubewarden política de imagen | U | S | U | U | U | U | S | P |
| Connaisseur | U | S | U | U | U | U | S | P |
| kubectl sigstore | P | S | U | U | P | P | P | U |
| Binary Authorization v1 | U | S | U | P | P | U | S | U |

| Vía | Tiempo | Reuso | Reintento | Revocar | Rotar | Caché | Separación | Pods |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| VAP | U | U | P | P | U | P | P | P |
| JWT + VAP | P | U | P | P | P | P | P | P |
| Kyverno IVP | S | U | P | P | P | P | P | P |
| Policy Controller + VAP | P | U | P | U | P | P | P | P |
| Gatekeeper + JWT | S | U | P | P | P | P | P | P |
| OPA + GET directo | S | U | P | P | P | P | P | P |
| Ratify + Gatekeeper plantilla de imagen | U | U | U | U | P | P | P | P |
| Kubewarden política de imagen | U | U | U | U | P | P | P | P |
| Connaisseur | U | U | U | U | P | P | P | P |
| kubectl sigstore | U | U | U | U | P | ? | U | U |
| Binary Authorization v1 | U | U | U | P | P | ? | P | P |

| Opción publicada | Límite y coste estimado |
| --- | --- |
| Kubernetes 1.37.4, ramas mantenidas 1.35–1.37 | VAP compara campos a bajo coste. JWT añade emisor y claves del API server. Un token portador carece de revocación individual y el parámetro puede venir de caché. |
| Kyverno 1.20.0 y Policy Controller 0.15.1 con VAP | Kyverno mantiene la selección por fecha en 1.34–1.37. Policy Controller verifica E local pero su tabla publicada llega a 1.29. Coste medio y alto respectivamente por políticas, registro y privilegios. Sus cachés carecen de estado por entrega. |
| Gatekeeper 3.24.0 y OPA directo 1.23.2 | JWT permite verificar firma, emisor, audiencia y fechas si se exigen. La réplica de inventario es eventual. OPA permite GET sin caché entre consultas y excluye efectos externos mediante http.send. Coste medio o alto según quién gestione TLS y estado. |
| Ratify 1.4.9 con Gatekeeper, Kubewarden 1.39.0 con verify-image-signatures 1.0.15 y Connaisseur 3.14.1 | Mismo resultado para otra instalación de la imagen. Revisar correspondencias vacías, aprobación automática de descendientes y cachés de 10, 60 y 30 s respectivamente. Desactivar la aprobación automática en Connaisseur limita la validación a Pods y puede admitir un Deployment cuyos Pods se rechacen. Coste medio a alto por proveedores, registro y permisos. |
| k8s-manifest-sigstore 0.5.4 y Binary Authorization v1 | El cliente es evitable. La segunda vía requiere plataforma gestionada y valida imágenes por atestador. Ninguna acredita admisión independiente por entrega en kind. |

Los módulos integrados requieren revisión propia. Destacan las versiones de Cosign en Kyverno y Policy Controller y OPA en Gatekeeper y Ratify. Los permisos proceden de las fuentes y charts, sin prueba efectiva de RBAC para D. Aplicar la [transición protegida](#supported-strategy) en cualquier sustitución. Un [resumen de verificación SLSA](https://slsa.dev/spec/v1.2/verification_summary) describe la evaluación de artefactos sin conceder una instalación exclusiva. No se afirma conformidad VSA.

<a id="m2-review"></a>
### Observaciones de M2 · stack #96 integrado

| Caso y autoridad | Observación de la capa indicada |
| --- | --- |
| [Dos preparaciones independientes](https://github.com/tfm-goldenpath/golden-path-lab/pull/92) · clave local | Dos revisiones Node, ocho asociaciones originales y ambas políticas listas. I1 alcanzó HTTP. |
| [Reemplazo L01](https://github.com/tfm-goldenpath/golden-path-lab/pull/93) · clave local | Mismo Deployment, cambio real I1 → I2, nuevo ReplicaSet, Pods Ready, imageID y HTTP verificados. Los controles nativos rechazaron I3 en el UPDATE del Deployment y en el dry-run del Pod antes y después del cambio. |
| [F13 antes de emitir](https://github.com/tfm-goldenpath/golden-path-lab/pull/94) · CI | Node pasó before-results (0) y devolvió MISSING_RESULTS (42). Tres tipos autenticados, API de referrers estable y MANIFEST_UNKNOWN en el tag clásico. |
| F13 · admisión | CREATE NOT_EXECUTED. La preparación se detuvo en DELIVERY_STAGE_NOT_ESTABLISHED. El control de tres E en memoria devolvió INVALID_CATALOG_IMAGE, lo que confirma NO_GO para esta capacidad. |
| F13 · contraparte positiva | El mismo digest pasó authorized (0) con los cuatro tipos auténticos, CREATE restringido, rollout, digest efectivo y HTTP. |
| Selección hosted · #95 | Pasaron las pruebas sintéticas de asociación. Las firmas históricas se verificaron aparte. Emisión y admisión nuevas NOT_EXECUTED. |
| Regresión · PR de L01 | El perfil fijo cubrió 56 casos, incluidos resultados no seleccionados en conflicto, duplicados, caché y recuperación de fallos. Node independiente cubrió 13 y Java 15. Kyverno predeterminado alcanzó HTTP. El simulacro recuperó la limpieza tras la señal 143 y el fallo provocado. |

Cada fila pertenece a su perfil y revisión. Los resúmenes de PR incluyen SHA exactos, ejecuciones, fallos iniciales y repetición acumulada. El productor real se detiene antes de firmar controles fallidos, así que el FAIL seleccionado con PASS alternativo sigue siendo sintético. Interrumpir la instalación no demuestra una interrupción durante admisión de la carga. La retirada incompleta exige su propio fallo provocado y recibo de recuperación verificado. Siguen pendientes la aceptación humana, la adopción y la publicación.

### Identidad hosted y límites

El workflow de GitHub conserva la verificación ordinaria. GitHub CLI verifica la procedencia nativa. Cosign verifica la firma, la SBOM y los resultados por separado. La vía local utiliza la clave de desarrollo. Ningún fallo cambia la autoridad elegida.

Solo la llamada explícita a `verifyExperimentalHostedDelivery` desde código activa la doble verificación. Ni el workflow ni el consumidor pueden seleccionarla. El adaptador asocia cada bundle recuperado a su manifiesto OCI por digest. Exige Cosign 3.1.6 con la raíz pública Sigstore y `gh attestation verify` sobre los mismos bytes. Estas herramientas verifican el artefacto, certificado Fulcio, SCT, tiempo e inclusión en Rekor. Se exige una única fila verificada coincidente, el issuer de GitHub, ruta/ref y SHA firmante del workflow, URI/ref/SHA de origen y runner de GitHub. Otra fila válida no rescata la seleccionada. La procedencia nativa de GitHub es uno de cuatro requisitos por imagen. Firma, CycloneDX y resultados requieren verificaciones independientes. Cosign sign/v1 puede omitir el nombre del sujeto, por lo que se siguen exigiendo la ruta GHCR confiable y la asociación OCI del sujeto. Las pruebas sintéticas solo ejercitan asociación, argumentos, contenido y errores.

**D2 · NO_GO de admisión hosted nativa bajo E.** El digest de imagen identifica la imagen. El descriptor OCI identifica los bytes exactos del bundle. El hash de la declaración identifica el payload decodificado. E incluye la capa DSSE clásica completa con su salto de línea final. El [controlador fijado](https://github.com/sigstore/policy-controller/blob/v0.15.1/pkg/webhook/validator.go#L1374) exige autoridad keyless en bundles nativos. Su [verificador Cosign 3.0.5](https://github.com/sigstore/cosign/blob/v3.0.5/pkg/cosign/verify.go#L1884-L1903) usa `json.Marshal(dsse.DsseEnvelope)` tras verificar y devuelve una atestación estática. Esa serialización omite el salto de línea final original. Su hash no demuestra E. Se mantiene el renderer de clave local limitado a blobs clásicos. La admisión hosted necesita un mecanismo soportado que vincule objeto nativo verificado y certificado con los bytes originales seleccionados.

**Comprobación histórica de solo lectura.** En [d39086c](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/36741081776), Cosign verificó dos procedencias nativas públicas (prefijos SHA-256 de imagen `371a278ea23e` y `566e5d40e76b`). Cada una rechazó el digest intercambiado y los cambios de SAN, issuer, commit de origen y ref. Las extensiones de certificado coincidieron con origen, firmante y runner de GitHub. GHCR respondió 401 a la lectura anónima del manifiesto e impidió verificar por OCI con gh. Este ensayo histórico no cubre el candidato nuevo, los cuatro requisitos ni admisión.

**Decisión separada del propietario.** Aplazar hasta disponer de soporte para el mismo objeto. Entonces autorizar un SHA y ref protegidos, un runner aislado secuencial de hasta 60 minutos Linux y un responsable del registro. Limitar el workflow revisado a `contents: read`, `packages: write`, `attestations: write` e `id-token: write`. Nunca dar esas credenciales al código de PR. Publicar dos imágenes en `ghcr.io/tfm-goldenpath/golden-path-lab-quotes-node`, con cuatro objetos por imagen incluida la procedencia nativa de la acción attest fijada. Verificar selecciones correctas y cruzadas con la identidad real del workflow. Probar admisión restringida y rechazo dirigido solo si se demuestra la asociación de bytes. Retirar inmediatamente los recursos propios del runner. Acordar límite de almacenamiento, transferencia y caducidad antes de publicar, inventariar los nuevos digests y retirar solo objetos propios con autorización separada de borrado. Los registros de GitHub, Fulcio/CT y Rekor pueden persistir tras esa retirada. El límite de coste es propuesto. Los bytes y el importe no se han medido. El workflow golden-path actual también conserva un paquete 14 días y queda fuera de las validaciones de desarrollo.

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
