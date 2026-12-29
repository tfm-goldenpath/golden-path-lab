# Actualizaciones y responsables de dependencias

[English](../../EN/maintainers/dependabot-tooling.md) · [Plan](cloud-execution-plan.md#m271) · [TODO](../../../implementation/TODO.md) · [Análisis y recuperación](cloud-execution-plan.md#proposal-review) · [Límites del piloto](cloud-execution-plan.md#update-pilot)

## Quién propone cada cambio

Consulta las versiones en las declaraciones siguientes y usa el [inventario de contenedores](cloud-execution-plan.md#m271) para las imágenes y paquetes repetidos. Las rutas que empiezan por `I/` están bajo `implementation/`. Los enlaces de compatibilidad de `implementacion/`, las expectativas de pruebas y los ejemplos de las guías siguen a la fuente canónica. Cada fila asigna un solo responsable de proponer versiones. Varias fuentes pueden detectar problemas. La CI verifica la propuesta y decide una persona.

| Dependencia y ecosistema | Declaración canónica → referencias vinculadas | Responsable y estado | Verificación, motivo y riesgo residual |
| --- | --- | --- | --- |
| npm · AJV, formatos y CLI de Dev Containers | `I/tooling/package.json` → lock y guardas de SBOM y Lane A descritas abajo | Dependabot · activo | Verificar versiones directas e integridad transitiva con `npm ci`. Un lock válido puede fallar en una guarda independiente. |
| npm · quotes-node y plantilla Node | `I/services/quotes-node/`, `templates/node-http/service/` → paquete y lock respectivos | Mantenedor · sin paquetes externos | Probar ambos con Node 24. Revisar la asignación antes de añadir dependencias. |
| npm · Codex opcional | `I/.devcontainer/codex/` → lock, install-tools.sh y prueba de imagen | Mantenedor · independiente | Verificar paquetes de plataforma y CLI sin conexión. Fuera de la entrega y separado del lanzador. |
| Maven · JUnit Jupiter y cinco plugins | [POM de plantilla](../../../templates/java-http/service/pom.xml) → POM del consumidor, revisión del motor y pruebas de calidad Java | Dependabot · configurado | Mantener versiones exactas y probar Java 25. Falta un lock completo de transitivas. |
| Actions · checkout, setup-node, upload-artifact, attest, devcontainers/ci y tres acciones de Pages | [Workflows raíz](../../../.github/workflows/) → CI de ambas plantillas, pruebas de Lane A y política de Pages | Dependabot · configurado | Verificar tag oficial y SHA completo, F01/F02, plantillas y empaquetado. El descubrimiento raíz omite las copias anidadas. |
| Docker · servicio, compilador y entorno Java, base de desarrollo | `I/versions.env`, `src/java-toolchain.json` → cuatro Dockerfiles, prueba del entorno y consumidores independientes | Mantenedor · coordinado | Verificar tag linux/amd64, índice, digest, paquetes firmados, construcción, SBOM y Trivy. El soporte Docker por sí solo no sincroniza JSON y shell. |
| APK · BusyBox/OpenSSL y APT · apt/glibc/shadow | Dos recetas Node y Dockerfile Java → instantáneas de Ubuntu, hashes, observaciones experimentales y pruebas | [M2.7.1](cloud-execution-plan.md#m271) · simulación | Resolución firmada y migraciones. Persisten posibles retiradas, avisos tardíos y lagunas históricas. |
| SO de desarrollo y Dev Containers | `I/.devcontainer/{Dockerfile,debian.sources}`, tres `devcontainer.json`, incluidos `.devcontainer/{defense,implementation}/` → tres locks y pruebas de entorno | Mantenedor · coordinado | Revisar aparte las fuentes fechadas Debian y los paquetes instalados. Las actualizaciones nativas de Features mantienen locks, pero fijan la versión mayor. Se exigen versiones exactas de la Feature Docker-in-Docker, Docker y Buildx en las tres configuraciones. |
| Node/npm, Docker/Buildx, kind, kubectl y Kubernetes | `I/versions.env` → instaladores, opciones de Feature, imagen kind y guardas de entorno | Mantenedor · manual | Verificar archivos, integridad de npm, compatibilidad del clúster y digests conjuntamente. La retirada de binarios puede impedir reconstruir. |
| JDK, Maven del motor y JaCoCo | `src/java{,-quality}-toolchain.json` → compilador, ejecución, calidad, pruebas y guía rápida | Mantenedor · manual | Verificar descargas, ambos JAR y cobertura. Los cambios del POM no validan estos hashes. |
| [Trivy](../../EN/maintainers/security-toolchain-refresh-validation.md#trivy-patch), Cosign, Kyverno, Conftest, Helm, act, chart e imágenes Kyverno, BuildKit y Zot | `I/tools.lock.json` → instaladores, `src/check-tool-versions.py`, políticas y pruebas | Mantenedor · manual | Revisar editor, URL, checksum, plataforma y firmante con fuentes independientes. Verificar versiones desplegadas y cobertura de la base del escáner. Sin versión independiente de Syft. |
| Controlador y cliente experimental de Sigstore | `src/envelope-controller.py` → chart, imagen, CRD, raíz, instalador y ensayo | Mantenedor · aislado | Verificar firmas, digests, RBAC y recuperación. Sin adoptar el backend. |
| Esquema, demo y controles de laboratorio | `I/schemas/cyclonedx-1.7/lock.json`, `I/demo/pages-source.lock.json`, `I/tests/fixtures/`, casos de escenarios y evidencias históricas | Excluidos de rutina | Revisar hashes de proveedor y demo aparte. Conservar entradas vulnerables deliberadas y sus oráculos. Evaluar las alertas sin reescribir históricos. |

## Elección de actualizador

Los [ecosistemas de GitHub](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories) y sus [opciones](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference) cubren locks npm, declaraciones Maven y propuestas por SHA de Actions con límites y agrupaciones por directorio. El servicio alojado existente evita otro escritor. Agrupar o conservar digests no garantiza compatibilidad entre políticas, shell, JSON y archivos de sumas.

Las [reglas de Renovate](https://docs.renovatebot.com/configuration-options/) permiten agrupar gestores, filtrar rutas, mantener locks y fijar digests. Los [gestores de expresiones regulares](https://docs.renovatebot.com/modules/manager/regex/) podrían vincular declaraciones especiales. Un ensayo independiente podría comprobar un binario y su suma frente a metadatos firmados del proveedor. Habría que revisar extracción y sustitución, exclusión de fixtures, permisos de la aplicación alojada o aislamiento del runner propio, secretos y mantenimiento. Transferir primero la responsabilidad para evitar PR duplicadas. Sin instalar ni configurar Renovate.

<a id="package-governance"></a>
## Quién puede publicar una propuesta de paquetes

**Hoy.** El [workflow](../../../.github/workflows/dependency-maintenance.yml) descarga el código en modo de lectura sin persistir credenciales. El descubrimiento consulta las PR públicas de forma anónima. El adaptador verifica índices firmados y simula un parche. Un mantenedor debe reproducir y presentar cualquier cambio de forma independiente. Conserva un solo proponente por declaración según la tabla. Actualiza los locks derivados y las copias de las plantillas junto con su fuente. Coordínate con la PR existente antes de tocar archivos compartidos. El proponente de versiones nunca debe adaptar checksums independientes, políticas ni lógica de pruebas para que pase un candidato.

**[O1](cloud-execution-plan.md#owner-decisions) · Solo detección y simulación.** Mantener la presentación manual para paquetes Linux. Dependabot funciona por separado. Sin autorización para un piloto de escritura automática. La revisión manual puede retrasar correcciones, pero evita delegar escritura sobre el repositorio.

**Alternativa histórica.** Una GitHub App dedicada podría reducir tareas repetitivas solo para esas cinco familias Linux. Requiere custodiar claves, controlar carreras y responder a incidentes. Integrar el diseño no otorga autorización. Un piloto exige aprobación explícita y separada del propietario, con un responsable de revocación identificado.

### Acceso mínimo para un posible piloto

Usar identidades separadas y [permisos por operación](https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps) solo en este repositorio.

| Función | Operaciones y permisos |
| --- | --- |
| Lector | En lecturas autenticadas, las referencias, commits, árboles y blobs de Git requieren `Contents: read`, el listado de PR requiere `Pull requests: read` y las reglas aplicables a la rama requieren `Metadata: read`. Mantener el descubrimiento y las pruebas de PR en modo de lectura. |
| Publicador | Crear objetos Git y crear o avanzar referencias de propuesta requiere `Contents: write`. Abrir o editar PR requiere `Pull requests: write`. Ambos incluyen lectura. |
| Observador de CI | Consultar ejecuciones, jobs y número de artefactos con `Actions: read`, controles y anotaciones con `Checks: read`. Añadir `Commit statuses: read` solo para consultar el estado por ese endpoint. |

[Aislar la firma](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app) fuera de los jobs de PR. Limitar expresamente cada [token de instalación](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app) al ID de este repositorio y a los permisos necesarios. Omitirlos hereda el alcance de la instalación. El token caduca en una hora. Siguen vigentes las [protecciones de ramas](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches). El permiso de escritura de contenido carece de límites nativos por prefijo de rama o ruta. No presuponer filtros de rutas. Rechazar excepciones, administración, escritura de workflows, PAT y ejecución privilegiada de entradas de PR mediante `pull_request_target`.

[Los eventos de GITHUB_TOKEN](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow) suprimen nuevas ejecuciones en push. `workflow_dispatch` y `repository_dispatch` son excepciones. En `pull_request`, opened, synchronize y reopened pueden dejar ejecuciones pendientes de aprobación por alguien con escritura. Otras actividades como edited no las generan. Los eventos de la App pueden activar workflows ordinarios según sus filtros y reglas. Verificar por separado eventos reales, [SHA de integración de la PR](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request), código descargado y controles completados. Un push verde no acredita la cobertura de la PR.

### Antes de cualquier escritura futura

1. Ejecutar solo lógica de `main` protegida en un entorno aislado y autorizado. Comprobar los ID de actor, App, instalación y repositorio. Desconfiar de comandos, ramas, comentarios, diferencias, cachés y artefactos de PR. Recalcular desde Git verificado y entradas firmadas. Exigir exactamente la [unión de rutas](../../../implementation/scripts/dependencies/updates.py), modos de archivos regulares y bytes regenerados. Permitir solo las sustituciones de datos declaradas, incluso en observaciones y pruebas compartidas. Agrupar familias solapadas en una propuesta.
2. Serializar por repositorio. Volver a comprobar justo antes la política, base, head esperado o ausencia, identidad, parche exacto y todas las referencias y PR competidoras. Exigir creación atómica o una precondición sobre el head. [Avanzar sin forzar](https://docs.github.com/en/rest/git/refs#update-a-reference) no compara el SHA anterior. Parar ante dudas. Nunca escribir en main, forzar, aprobar ni integrar. Verificar tras cada operación. Ante divergencias o escritura parcial, congelar la propuesta para conciliación humana sin sobrescribir trabajo.
3. Antes de reutilizar, autenticar de forma independiente el estado de publicación. [Simulation](../../../implementation/scripts/dependencies/proposal.py) usa el ID de bot 1 y los primeros 40 caracteres de `contentDigest` como head ficticio. La huella ignora horas de consulta Ubuntu equivalentes. El digest exacto del plan incluye la instantánea. Ninguno acredita un commit Git. Vincular repositorio, instalación, actor, PR, rama, SHA de base y head real, árbol, familias y ambos digests verificados a la política autorizada. Recalcular siempre que sea posible. Un vínculo ausente, obsoleto, revocado o contradictorio bloquea la reutilización incluso con texto idéntico. Queda por decidir el almacenamiento de confianza, su invalidación y recuperación. Aquí no se persiste ningún registro.

<a id="notice-coverage"></a>
### Cómo interpretar el historial de Ubuntu

Usa los [comandos de lectura y recuperación](cloud-execution-plan.md#proposal-review).
Solo `simulate` y `automation.py` leen avisos. `inventory` funciona sin red.
`verify` comprueba la resolución firmada de paquetes. La CLI elige el instante UTC
de consulta (`checkedSnapshot`). El índice firmado autentica las versiones y los
hashes en ese instante. Si la versión no cambia, se conserva la instantánea
original. El aviso solo clasifica la candidata.

Para Noble, consulta la [API pública](https://github.com/canonical/ubuntu-com-security-api/blob/430f9ee4b193a07c67cf27d59af2b85889dbcb8e/webapp/views.py#L727-L814)
en [páginas de 20](https://github.com/canonical/ubuntu-com-security-api/blob/430f9ee4b193a07c67cf27d59af2b85889dbcb8e/webapp/schemas.py#L262-L312).
Usa el total declarado y comprueba cada página. La búsqueda textual, las fechas,
los números USN y la primera aparición de la versión fijada no acreditan
cobertura. Las páginas contiguas comparten un registro. Contrasta su ID y las
correcciones de los orígenes seleccionados, rechaza otros ID repetidos y vuelve
a comprobar la primera página tras una lectura de varias páginas. Exige avisos
para cada origen solicitado. Conserva los USN distintos sobre una misma corrección.

Consulta `advisoryCoverage.deb` en el JSON o **Advisory coverage** en Actions.
`complete` indica que se comprobó cada posición del resultado público declarado
para Noble. `matches/beyond100` muestra los USN por paquete fuente y cuántos
quedaban fuera de la ventana anterior. `atOrBeforePin` cuenta correcciones previas
o iguales a la versión fijada. Compara `advisories` (posteriores a esa versión
hasta la candidata inclusive) y `pendingAdvisories` (posteriores a la candidata)
según el orden de Debian, incluida la época. La API carece de instantánea
transaccional. Quedan fuera de la garantía el retraso de caché, los cambios
indetectables entre páginas, avisos ocultos o sin publicar y otras series.

**Ejemplo sintético.** Con glibc fijada en `2.39-0ubuntu8.13`, una corrección
en la posición 101 para la candidata firmada `2.39-0ubuntu8.14` queda ahora
atribuida a la actualización. Si la candidata firmada sigue en `.13`, la
corrección queda pendiente. Detente y revisa aunque otra familia tenga un parche.

[La lectura en Actions](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51843777950/job/160280403351)
del 25 de diciembre de 2026 comprobó 2.062 avisos. De 13 coincidencias por origen,
11 quedaban fuera de los primeros 100 (apt 1/1, glibc 11/10, shadow 1/0,
total/fuera). Las 13 correcciones eran anteriores o iguales a la versión fijada.
Las cinco familias estaban al día, sin correcciones pendientes.
El paso de simulación duró 265 s y el job completo 296 s.

| Lector de Noble | Observado | Límite de parada |
| --- | ---: | ---: |
| Páginas / solicitudes incluida la comprobación inicial repetida | 109 / 110 | 256 / 257 |
| Bytes del mayor cuerpo / acumulados | 6.799.972 / 96.233.475 | 16 / 128 MiB |
| Pares distintos de origen y versión | 13 | 256 |
| Duración del lector | 245,267 s | 480 s |

Se consumió el 72 % del límite de bytes. Se lee una página sin comprimir cada
vez, sin descompresión ni índice persistente. Entre lecturas solo se guardan ID,
comparaciones de páginas y correcciones seleccionadas. El proceso Linux alcanzó
80.368 KiB de memoria residente. El límite independiente de espacio de direcciones
es de 512 MiB o el heredado si es menor. La
[primera simulación](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51842261352)
duró 315 s incluida la resolución. El presupuesto del lector deja 12 minutos de
los 20 del job para el resto. Revisar el crecimiento antes de ampliar límites.

Ante `incomplete`, descarta todas las familias e identifica la fase fallida.
Aplica las [reglas de reintento](cloud-execution-plan.md#proposal-review).
Confirma lectura completa, resolución firmada, conteos previstos por origen y
retirada de sondas antes de reutilizar el resultado. Para volver atrás, revierte
juntos el lector, sus consumidores y sus pruebas, manteniendo las versiones y los
controles de seguridad. Considera incompleta la ventana anterior y revisa a mano
el historial omitido hasta recuperar la cobertura.

## Propuestas observadas el 21 de diciembre de 2026

En `8c40068` el [job de npm](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799988731) ya tenía la [propuesta de CLI #120](https://github.com/tfm-goldenpath/golden-path-lab/pull/120). [Maven](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799989581) propuso Surefire 3.7.0 en #125. [Actions](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799988742) propuso setup-node 7.2.0 en #126 y upload-pages-artifact 5.0.1 en #127. Pasaron los tres jobs. La compatibilidad se revisa por separado en cada propuesta. #23 y #72 se cerraron sin integrar. Main ya incluía AJV 8.20.0, fast-uri 3.1.9 y CLI 0.92.0.

`chore/devcontainer-cli-compatibility` incorpora el [parche original de dos archivos](https://github.com/tfm-goldenpath/golden-path-lab/commit/b0c9c95508021d7550495db0cb60729e7000ce99) junto con la autorización independiente del lanzador y sus pruebas. El [paquete publicado](https://registry.npmjs.org/@devcontainers%2fcli/0.93.0) de 0.93.0 coincidió con el SHA-512 de los bytes descargados. Los [cambios del proveedor](https://github.com/devcontainers/cli/compare/v0.92.0...v0.93.0) incluyen tipos de Docker y tratamiento de WSL/Podman. Se mantienen Node ≥22.12.0 y las transitivas del lock. Ambas versiones de la CLI superaron instalación aislada, reinstalación y lectura de configuraciones en Linux. Para revertir, deshacer conjuntamente la autorización, las pruebas y ambos archivos npm y volver a validar. El stack #131 integró este cambio. #120 está cerrada.

## Inspeccionar una propuesta sin instalarla

Usa el [analizador](../../../implementation/scripts/dependencies/impact.py) desde una copia de confianza con historial completo y Git compatible con `--no-lazy-fetch`. Obtén el candidato como objeto Git y sustituye `HEAD` por su commit. Para una rama del bot desfasada usa el único `git merge-base origin/main HEAD` como base. En un stack usa la punta de la rama inferior como base (`HEAD^` supone un único commit en la capa actual).

```bash
review=implementation/scripts/dependencies/impact.py
python3 -B -I -S "$review" --base origin/main --head HEAD
python3 -B -I -S "$review" --base HEAD^ --head HEAD --stack-base origin/main --format json
```

La salida predeterminada es Markdown. JSON incluye rutas cambiadas, añadidas y retiradas, consumidores, guardas y pruebas. La comparación acumulada muestra el cambio neto desde la base del stack. Para merges sintéticos indica la base del evento en `--base`, el merge probado en `--head` y la punta del evento en `--pr-head`. Conserva el selector conservador de CI para cambios intermedios.

Tres casos requieren especial atención durante la revisión.

- Una PR hija puede completar una actualización de Actions entre workflows y ambas plantillas. Una base mixta tiene varios `baseShas` y carece de una versión de origen única. Comprueba etiqueta raíz, SHA, llamadas restantes y pins independientes. Incluso sin archivos pendientes, el resultado es `REVIEW_REQUIRED`. Las sugerencias mecánicas exigen una versión de origen inequívoca.
- Contrasta el entorno con los consumidores sin modificar. Las imágenes de desarrollo y servicio de Node usan distribuciones distintas. Docker Engine es una opción de una Feature con su propio lock. Si cambia la Feature, comprueba el nuevo digest en los tres locks y las dos aserciones de versión en `config.test.mjs`. La imagen de nodo de kind sigue a Kubernetes. La imagen de construcción de Java usa Maven y la versión mayor del JDK, mientras que la de ejecución usa la compilación completa del JDK. Verifica por separado checksums e identidades de los editores.
- Una subida de versión Maven reconocida también puede cambiar la construcción. Una fila adicional `UNSUPPORTED` del POM exige inspeccionar configuración, coordenadas y orden de ejecución. El analizador ignora sangría y comentarios. Se mantienen los controles independientes de construcción y consumidor.

| Resultado estático | Siguiente paso |
| --- | --- |
| `CONSISTENT` | Las declaraciones reconocidas concuerdan. Verifica por separado procedencia, avisos y ejecución. |
| `INCOMPLETE` | Coordina las referencias pendientes y repite la comparación. |
| `REVIEW_REQUIRED` | Revisa compatibilidad, autorización y consumidores. |
| `UNSUPPORTED` o sin cambio conocido | Inspecciona manualmente las entradas sin cobertura. Una lista vacía no ofrece garantías. |
| `ERROR` | Entrada inválida, ambigua o excesiva. Sale con código 2 y exige validación completa. |

Los demás resultados devuelven 0 y requieren decisión humana. La lectura offline examina hasta 64 archivos conocidos por árbol, 256 KiB por archivo y 2 MiB en total. Rechaza rutas inseguras, cambios en enlaces simbólicos y comparaciones con más de 160 rutas cambiadas.

Para una revisión de setup-node como la de #126 añade `--suggest-action actions/setup-node` al comando con dos referencias. Esta opción explícita usa GitHub CLI en lectura para comprobar la versión estable oficial y el commit de la etiqueta. Solo imprime un diff sin contexto de llamadas desfasadas reconocidas en workflows. Inspecciónalo manualmente. Revisa las dos plantillas, Node y la política de caché y autoriza por separado los pins de las pruebas de Actions y Lane A. La ambigüedad detiene la propuesta. Nunca copies un SHA propuesto a una lista de autorización basándote únicamente en esta comprobación.

### Leer el resumen de CI

En una PR, las pruebas compartidas y la validación de enlaces usan la base y la punta del evento y el merge evaluado. Una capa superior documental hereda los cambios funcionales inferiores, incluidos los revertidos en otra capa. Solo un alcance editorial demostrado permite `docs`. Un historial incierto activa las pruebas completas y los enlaces de todas las guías versionadas. Los pushes se comparan directamente con la revisión anterior. Una rama nueva recibe las comprobaciones completas.

[Golden Path tests](../../../.github/workflows/ci.yml) escribe un [resumen del job](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary) antes de ejecutar pruebas. Para descubrir dependencias solo usa el analizador de la base de la PR o el de `origin/main` en pushes. Una rama nueva se compara desde el ancestro común. Si falta el analizador de confianza, se indica `NOT_EXECUTED`, se ejecuta la CI completa y se requiere revisión manual. Los errores de comparación también exigen la CI completa. El diagnóstico no concede aprobación ni modifica los controles.

Por ejemplo, #120 muestra `@devcontainers/cli | 0.92.0 | 0.93.0 | INCOMPLETE` con el lanzador y su prueba pendientes. Una propuesta coordinada puede aparecer como `CONSISTENT` en **Cumulative stack** aunque la PR actual solo edite la CI. **Observed checks** recoge los resultados reales de ese job, incluidas omisiones justificadas o bloqueos tras fallos. El enlace a la ejecución permite localizar el primer fallo. Confirma la verificación experimental y Lane A por separado.

## Propuestas de versiones programadas

[Configuración](../../../.github/dependabot.yml) · Cada semana a las 08:00 Europe/Madrid. Los límites corresponden a PR abiertas de **versiones** por ecosistema.

| Día | Alcance | Límite | Unidad de revisión |
| --- | --- | --- | --- |
| Lunes | npm `/implementation/tooling` | 3 | `increase`, AJV y sus dos plugins de formatos agrupados solo para versiones minor/patch. Separar las mayores y la CLI. |
| Martes | Maven `/templates/java-http/service` | 2 | Una declaración por vez. JUnit y los plugins de construcción pueden fallar de distintas formas. |
| Miércoles | GitHub Actions `/` | 2 | Una acción en los workflows raíz. Revisar atestaciones y Pages por separado de la construcción. |

El [parser de Maven](https://github.com/dependabot/dependabot-core/blob/f34ccb45913947c899d7bc478b9359c60b2955d8/maven/lib/dependabot/maven/file_parser.rb) selecciona dependencias y plugins explícitos. El POM declara JUnit Jupiter y los plugins clean, resources, compiler, surefire y jar. El [directorio de Actions](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/auto-update-actions) selecciona los siete archivos de `.github/workflows` y abarcaría un posible `action.yml` o `action.yaml` raíz. El [lector](https://github.com/dependabot/dependabot-core/blob/f34ccb45913947c899d7bc478b9359c60b2955d8/github_actions/lib/dependabot/github_actions/file_fetcher.rb) no recorre las dos plantillas.

El grafo de dependencias inventaría los manifiestos reconocidos y las dependencias resueltas disponibles. Las alertas señalan avisos conocidos. Las actualizaciones de seguridad pueden proponer correcciones con otro límite de GitHub. No se pudieron consultar los ajustes de alertas ni actualizaciones de seguridad (403). Se desconoce la completitud del grafo. Trivy revisa la imagen construida. El adaptador de paquetes firmados se ocupa del SO. Se mantienen los ajustes administrativos, sin añadir exclusiones ni credenciales.

## Revisión de npm

1. Revisar releases, avisos, diff del manifiesto/lock, integridad y transitivas,
   preservando pins exactos y alcance.
2. Comprobar compatibilidad AJV/plugins: versiones aceptadas actuales **8.20.0**,
   **3.0.1** y **1.6.1**.
3. Revisar deliberadamente guardas de versión de
   [validate-sbom-schema.mjs](../../../src/validate-sbom-schema.mjs),
   [pruebas SBOM](../../../implementation/tests/unit/sbom-schema.test.mjs) y
   [guía CycloneDX](../../../implementation/schemas/cyclonedx-1.7/README.md).
   Mantener resolución offline, hashes, rechazo de discrepancias, formatos completos
   e internacionales y ausencia de coerción/defaults. No derivar versiones aceptadas
   del manifiesto editado por el bot ni retirar guardas para lograr CI verde.
4. Ejecutar las pruebas SBOM, del lanzador y la suite compartida. Las [pruebas de Lane A](../../../implementation/tests/unit/lane_a_validation_test.py) comprueban CLI **0.93.0** de forma independiente. Verificar las tres configuraciones con la CLI fijada y probar el [lanzador de implementación](../../../implementation/docs/ES/lane-a-validation.md) en desarrollo.
5. Fusionar solo tras revisión. Si falla una guarda en una PR limitada a paquetes,
   diagnosticar y proponer compatibilidad revisada o aplazar/rechazar. No eludir CI.

## Revisión de Maven y Actions

1. Revisar notas del proveedor, avisos y todo el diff. Rechazar una propuesta parcial o completarla en un cambio revisado con los archivos vinculados. Conservar las guardas ante un fallo.
2. **Maven.** Exigir versiones numéricas exactas. Mantener Java 25, fecha de construcción, JAR ejecutable, controles de pruebas y memoria de Surefire y transformación de JaCoCo. Reconstruir y probar el consumidor independiente. Migrar su `service/pom.xml` junto con el commit del motor. El compilador, el entorno de ejecución, Maven del motor y JaCoCo se fijan aparte.
3. **Actions.** Contrastar release, tag (resolver los anotados hasta el commit), SHA, `action.yml`, versión de Node y acciones anidadas del editor antes de modificar los [pares SHA/tag revisados](../../../implementation/tests/policies/test_dependabot_actions.py). Rechazar commits sin tag. [GitHub](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories) puede avanzar esas referencias al último commit. Conservar 40 dígitos hexadecimales, revisar comentarios de versión y sincronizar las repeticiones, incluidas las dos plantillas para checkout y setup-node y las referencias en `lane_a_validation_test.py`. Revisar permisos y desactivar la persistencia de credenciales de checkout. Las acciones JS actuales usan Node 24. Consulta la [revisión coordinada](github-actions-refresh.md) para el pin anidado de Pages, las subidas directas y la reversión.
4. **Pages.** Dependabot puede proponer el cambio. Contrastar configure-pages y deploy-pages con la [lista independiente de Rego](../../../implementation/policies/conftest/workflow.rego) antes de actualizarla. Probar F01/F02, la política real de Pages y el empaquetado local. No lanzar la publicación para validar.

Desde la raíz del repositorio y con el entorno fijado, ejecutar

```bash
make -C implementation setup-validation
python3 -B -I -S -m unittest discover -s implementation/tests/policies -p 'test_dependabot*.py'
python3 -B -I -S implementation/tests/unit/test_ci_scope.py
make -C implementation test
```

Las primeras pruebas aplican parches sintéticos temporales. Verifican contratos sin contactar con un resolvedor. La CI compartida comprueba políticas, guardas, empaquetado y calidad real de Node y Java. Modificar aisladamente calendarios, pruebas del actualizador o el workflow de Pages evita preparar un clúster experimental. Cambiar el POM selecciona productor y admisión. Tooling, entradas desconocidas y mezclas de configuración con ejecución conservan todos los controles experimentales. Las [PR de Dependabot](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-on-actions) se validan en solo lectura y sin secretos de Actions. Nunca ejecutar código de PR con permisos de despliegue.

## Tras el merge y reversión

Consultar **Insights → Dependency graph → Dependabot** en la rama predeterminada. Revisar por directorio la revisión del job, logs, entradas reconocidas, errores y PR. Verificar cada diff generado y sus controles. Puede no haber propuestas. Si un alcance resulta inseguro, revertir ese calendario y sus expectativas de configuración en una PR revisada. Mantener guardas independientes, configuración npm original, alertas e históricos. Revisar las PR pendientes por separado.

## Decisión de herramientas · 14 de diciembre de 2026

Los [cambios de CLI](https://github.com/devcontainers/cli/blob/v0.92.0/CHANGELOG.md) abarcan referencias con tag y digest y enlaces en 0.90, argumentos Docker y diagnóstico OCI en 0.91, y dependencias y [Node ≥22.12.0](https://github.com/devcontainers/cli/blob/v0.92.0/package.json) en 0.92. Usar directamente 0.92.0. La expectativa independiente de 0.89.0 explica el [fallo de #97](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49235447771/job/151469097701). El timeout del registro en su base anterior no demostró una regresión de la CLI.

**15 de diciembre de 2026.** El stack #102 se integró en `4c19967`. Pasó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49484318014). Dependabot cerró #82 y #97. El propietario puede retirar #72 (CLI 0.90.0) y #23 tras confirmar que el lock vigente conserva CLI 0.92.0, AJV 8.20.0 y fast-uri 3.1.9. Mantener #81 independiente.

## Inspección histórica de #23 · noviembre de 2026

La [PR #23](https://github.com/tfm-goldenpath/golden-path-lab/pull/23) sigue abierta
en `7d5734000e2b3a71d4585c463c1aead004b9a26d`: su patch de dos archivos actualiza
AJV 8.17.1 → 8.20.0. El manifiesto coincide con main, pero el lock conserva fast-uri
**3.1.8** frente a **3.1.9**; es la única entrada de paquete diferente. Main ya incluye
las guardas, pruebas y documentación correspondientes. Se recomienda al propietario
revisarla y cerrarla como superada, sin fusionar su lock antiguo. Esta tarea no la
cierra, fusiona ni comenta.

Respuestas API, comparación y logs en
`implementation/evidence/raw/dependabot-tooling-20261103/`, fuera de Git. Las pruebas
usan el parser Conftest existente y unittest stdlib, con mutaciones negativas de
alcance, grupos, ignores/credenciales y segundo updater. Verifican pins exactos y
consistencia del lock sin sustituir guardas independientes. No emulan un resolver
ni constituyen ejecución del bot. Validación local PASS con `PATH="$PWD/implementation/.tools/bin:$PATH"`:
5 pruebas de configuración, 13 SBOM, 16 Lane A, doctor y suite compartida
(9 entorno, 1.000 servicio/unitarias, 124 políticas Python, 153 defensa, 22 release,
Rego/Kyverno, F01/F02 y Cosign local), inventario de 538 rutas, sus 10 pruebas,
179 enlaces locales y `git diff --check`. La prueba inicial falló por ausencia del
archivo y pasó tras crearlo. Los hashes registran los bytes locales ejecutados;
la PR conserva resultados de CI ordinaria push/PR sobre el commit final; la primera ejecución observada del servicio queda pendiente tras merge.
Una configuración correcta no acredita compatibilidad de futuras dependencias.

## Primera ejecución observada — consulta del 4 de noviembre de 2026

Metadatos y logs consultados en solo lectura confirman que [Dependabot 41696607430, job 126128707139](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/41696607430/job/126128707139)
terminó correctamente el 3 de noviembre, con configuración/fuente
`3e5a41c0d94ab8e68b152cc47991812b61e066f0` (PR #71 fusionada). Creó la
[PR #72](https://github.com/tfm-goldenpath/golden-path-lab/pull/72), aún abierta en
`b5d07d3011ac04854f3f1a5f5efedaf4011bce07`, proponiendo `@devcontainers/cli`
**0.89.0 → 0.90.0**. Los logs indican que no hacía falta actualizar `ajv`
**8.20.0**, `ajv-formats` **3.0.1** ni `ajv-formats-draft2019` **1.6.1**.
[CI de main 41696597287](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/41696597287)
también terminó correctamente sobre esa revisión; no prueba el candidato de #72.
Esto cierra la observación del servicio pendiente arriba, no la validación de
compatibilidad ni aceptación de la dependencia propuesta. Requieren comprobaciones
y revisión humana separadas, conservando las guardas existentes. #23 sigue abierta
en su head ya registrado; ninguna PR se modificó, aprobó, cerró ni comentó.
No se lanzó otro job ni se cambió ninguna dependencia para esta observación.
