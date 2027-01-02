# Plan de ejecución cloud y cierre acotado de versión

[English](../../EN/maintainers/cloud-execution-plan.md) · [Decisiones actuales](../../../implementation/TODO.md#current-decisions-and-actions) · [Mapa del repositorio](../../EN/maintainers/repository-map.md) · [Decisiones de producto](#owner-decisions) · [Ejecución D5](#d5-review) · [Alcance de producto tras #211](#product-scope-review)

M1 se integró mediante las PR #84–86 en `1c76f81`. El propietario autorizó iniciar M2. El 9 de diciembre de 2026, M2.1 comprobó que Kyverno 1.20.0 carece de un selector para la declaración firmada original fijada por la preparación confiable. La puerta A cerró esa vía de selección por declaración. [Decisión y matriz de M2.1](kyverno-cel-migration.md#m2-1) · [Modos y retirada](../legitimate-delivery.md#interpretar-conservar-y-retirar). Después, el propietario autorizó una [implementación aislada por envoltorio y un ensayo en Kubernetes mantenido](immutable-envelope-authorization.md#local-envelope). El cambio predeterminado y la adopción requieren sus propias puertas.

Los stacks [#91](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/91) y [#96](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/96) integraron #87–90 en `46a4527` y #92–95 en `faee3d6`. El último coincide con el árbol probado `44b3672`. La [CI posterior](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49381385883) pasó la suite compartida. La [tabla de casos](immutable-envelope-authorization.md#m2-review) recoge los ensayos experimentales por separado. Kyverno sigue como predeterminado. El verificador ordinario de GitHub se conserva.

El ensayo con los cuatro productores locales aceptó los envoltorios clásicos seleccionados y rechazó otro E. También completó el rollout, la comprobación del digest y HTTP con Kyverno. El backend optativo combina reglas nativas de workload y el webhook validador oficial de Sigstore. El stack de revisión registra la instalación y la admisión observadas por SHA. [Ensayo real](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48505205666) · [Revisión del backend](https://github.com/tfm-goldenpath/golden-path-lab/pull/89).

El job `tests` de CI compartida selecciona el perfil documental solo si la comparación exacta contiene exclusivamente rutas de `EDITORIAL`. Código, configuración, cambios mixtos o una comparación desconocida ejecutan la suite completa. El CI ordinario verifica los informes, registra el SHA evaluado y no sube artefactos. GitHub retiene los logs según la configuración del repositorio. Para validar una única entrega local de desarrollo en el devcontainer fijado de Actions, selecciona el propósito explícito siguiente. La opción de campaña conserva el comportamiento histórico.

```bash
gh workflow run lane-a-validation.yml --ref "$REVIEWED_BRANCH" -f purpose=development
```

Cambios de M1 integrados por orden de dependencia · [M1.1 #84](https://github.com/tfm-goldenpath/golden-path-lab/pull/84) → [M1.2 #85](https://github.com/tfm-goldenpath/golden-path-lab/pull/85) → [M1.3 #86](https://github.com/tfm-goldenpath/golden-path-lab/pull/86).

<a id="m27"></a>
## M2.7 · Propuesta de producto · 16 de diciembre de 2026

El [stack #110](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/110) integró #108 y #109 en `9fbeca3`. Coincide con el árbol `dc41b72c3a937e11328a1bf4767522c75364986c` de `2494471`. La [CI posterior](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49832957659) pasó al primer intento sin artefactos. Revisar la [seguridad mínima original](../../../implementation/docs/ES/delivery-contracts.md#product-baseline). Los resultados históricos de M2.6 conservan su alcance.

<a id="qué-vía-de-entrega-conviene-financiar"></a>
### Vía de entrega

**[R=B](#owner-decisions) elige las vías 2 + 4.** Diseñar para reutilización controlada por contexto mientras se espera soporte oficial mantenido para la selección exacta. Conservar los siete controles, cuatro evidencias, entrega verificable, restricciones de ejecución, retirada segura y finalización explícita de evidencias. La reutilización no resuelve la selección. Quedan fuera la evaluación privada, la instalación única y un controlador propio.

Las alternativas y estimaciones siguientes corresponden al 16 de diciembre. Las **6–10 PR** dependían de soporte y recursos adecuados, sin fecha garantizada.

| Vía | Beneficio y coste | Trabajo restante tras M2.7 (estimaciones) |
| --- | --- | --- |
| 1 · GP-RC1 actual | Preservar requisitos vigentes. Esperar selección exacta soportada. | Si aparece una versión apta, 2–4 PR para M2, 2–3 para M3 y una finalización, **5–8** en total. |
| 2 · Revisar el reuso | Permitir reinstalación legítima con comprobaciones vigentes. Mantener todos los requisitos esenciales. Aplazar instalación única solo con aprobación. Riesgo de acciones autorizadas repetidas. | **6–10** contando la vía 1 más 1–2 PR para contexto, frescura y pruebas de redespliegue. Exige aprobación y verificador mantenido. |
| 3 · Evaluación privada | Mostrar perfiles locales en entornos aislados desechables. El propietario debe aceptar componentes sin soporte, límites de exposición, público, plazo y retirada. Sin producción ni distribución general. | **2–3** para aislamiento, validación restringida y revisión con perfiles existentes. Distribución sujeta a autorización aparte. GP-RC1 sigue bloqueada. |
| 4 · Esperar a upstream | Evitar un servicio de seguridad propio. Demora la entrega soportada. Mantener aislamiento y revisar parches. | **0** PR de implementación durante la espera. Reabrir con una evaluación incluida en la vía 1 o 2. |

Se excluyen espera y mantenimiento independiente. Sin calendario fiable hasta confirmar soporte y recursos. Las alternativas no se suman. Un servicio de coordinación nuevo requiere encargo y estimación propios.

### Condiciones de salida en orden

1. El propietario aceptó M2.7 dentro de los [límites documentados](#m271). El [voto posterior](#owner-decisions) conserva los resultados experimentales.
2. M2.7.1 y la revisión D5 están integrados. Preparar la gobernanza como próximo encargo separado. Un verificador alternativo mantenido requeriría otro estudio.
3. **Reabrir M2.8** en `spike/supported-admission-revalidation` solo con solución publicada y mantenida, combinación Kubernetes compatible y parcheada y vía creíble para aplicar el contrato de selección aprobado. Reproducir el contraejemplo en la API publicada y revisar bibliotecas y permisos.
4. **Seleccionar candidato** solo con aplicación de las reglas aprobadas de identidad, reutilización y alcance y verificación oficial de los bytes seleccionados con conflictos, ausencias y reordenación. **Iniciar implementación** con plan aislado, destino de recuperación, presupuesto y matriz de aceptación aprobados.
5. **Cerrar técnicamente M2** tras comprobar aplicación independiente en los tres perfiles, CREATE/UPDATE reales, negativos de ejecución, reconciliación autorizada, entradas actuales y antiguas, atribución de errores, RBAC efectivo, caché, recuperación, interrupción, limpieza y reversión protegida. Exigir mantenimiento soportado y revisión del propietario. Mantener protección histórica hasta probar sustitución y vuelta atrás. Bloquear escrituras si falta destino seguro.
6. **Autorizar M3** aparte tras el cierre técnico de M2, candidato identificado, diseño de custodia y recuperación aprobado y autorización aparte para finalizar evidencias. **Preparar GP-RC1** tras matriz completa, restauración independiente y detección de alteración, finalización explícita y revisión de límites. **Publicar** solo con aceptación, licencia, canal privado, distribución autorizada y verificación de bytes en destino.

<a id="independent-maintenance"></a>
### Trabajo independiente mientras la admisión esté bloqueada

Estas ramas pueden avanzar sin M2.8 tras su asignación. Estas propuestas no autorizan ejecución ni publicación. Coordinar cambios coincidentes y ejecutar en serie las integraciones pesadas.

<a id="m271"></a>
#### M2.7.1 — Mantenimiento automatizado de dependencias

El [stack #119](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/119) integró #116–118 el 21 de diciembre de 2026 en `995ff0f`, con el árbol revisado `a70eefc`. Pasó la [CI posterior](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50751170562). La detección sigue en solo lectura y las propuestas se simulan.

Este hito precede a la gobernanza y la revalidación condicional de M2.8. El digest fija el contenido de la imagen base. Las instalaciones posteriores siguen dependiendo del repositorio de paquetes. El 17 de diciembre de 2026 a las 16:37 UTC, [el productor de #112](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50091579865/job/154478641475) se detuvo antes de generar un digest. Alpine 3.23 ofrecía [BusyBox r34](https://github.com/alpinelinux/aports/commit/f6af83adcb64af9bf1f0cdb7f6955f17775e38d1) y ambos Dockerfiles de Node fijaban `busybox`, `busybox-binsh` y `ssl_client` en r33. APK terminó con código 4. Las construcciones anteriores con esos mismos Dockerfiles habían pasado.

El [propietario aceptó M2.7](https://github.com/tfm-goldenpath/golden-path-lab/pull/114#issuecomment-7841850710). El stack #115 se integró en `f22a64d` con el árbol revisado de #114. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50305674714) pasó. En ese momento D1–D5 eran propuestas. La matriz fija conserva PARTIAL y la admisión F13 previa a emisión conserva NOT_EXECUTED.

**Comprobaciones de solo lectura desde la raíz del motor.** Usa Python 3.11 o posterior y define `CONSUMER` con la ruta absoluta del consumidor independiente sin enlaces simbólicos para el segundo comando opcional.

```bash
tool=implementation/scripts/dependencies/maintenance.py
python3 -B "$tool" inventory
python3 -B "$tool" inventory --consumer "$CONSUMER"
python3 -B "$tool" verify --family apk
python3 -B "$tool" simulate --family shadow
```

El inventario lee las declaraciones como datos. Informa de tres referencias OCI, cinco familias de paquetes de ejecución, sus orígenes y versiones repetidas. Un consumidor obsoleto devuelve 1. Revisa la versión del motor y los archivos de plantilla que cambiaron, confírmalos juntos y repite las comprobaciones de [Node](../consumer-quickstart.md) o [Java](../java-consumer-quickstart.md). La compatibilidad del contexto por sí sola no autoriza la entrega.

Los modos en línea requieren HTTPS y Docker con Buildx instalado en el sistema. Selecciona `apk`, `deb`, una familia o el valor predeterminado `all`. Buildx anónimo comprueba la configuración de imagen del digest cuyo manifiesto se verifica por separado. La verificación comprueba la plataforma, los índices firmados en las bases fijadas y los hashes de los paquetes de Noble. Tras el sondeo se retiran los contenedores y la configuración temporal de Docker. Docker puede conservar imágenes base en caché.

La simulación consulta los índices fechados de Noble a la hora del análisis (UTC). `checkedSnapshot` registra el instante solicitado. Solo los metadatos firmados aportan candidatos y hashes. Una versión sin cambios conserva su referencia original. La comparación usa versiones numéricas de Alpine y `dpkg --compare-versions` para Noble. Recoge las correcciones posteriores a la versión fijada hasta la candidata inclusive, también las intermedias y las de paquetes retirados. Los avisos posteriores se muestran por separado en `pendingAdvisories` aunque aún no haya un paquete nuevo. La salida 0 permite continuar. La salida 1 exige revisar avisos pendientes, correcciones sin clasificar o atribuir, o un consumidor obsoleto. Las entradas inválidas y las comprobaciones incompletas devuelven 2 sin generar propuestas.

La base secdb de Alpine debe incluir una sola vez cada origen solicitado de BusyBox u OpenSSL. Una entrada válida sin correcciones aplicables permite clasificar el cambio provisionalmente como funcional. La falta de cobertura detiene la consulta. Para apt, glibc y shadow, exige [paginación completa de los avisos públicos de Noble](dependabot-tooling.md#notice-coverage) dentro de los límites indicados. Descarta todo el análisis ante incoherencias o límites agotados. Excluye las métricas de cobertura de la huella de la propuesta.

Ante retiradas recurrentes, priorizar imágenes mantenidas que incorporen las correcciones. Una instantánea inmutable firmada también permitiría reproducir la instalación, con garantías de retención, revisión de caducidad y un proceso de actualización. Conservar las fuentes aprobadas mientras se evalúan las alternativas.

<a id="proposal-review"></a>
#### Revisar un análisis de paquetes

Desde una copia de confianza, usa el comando `inventory` anterior y ejecuta las pruebas sin conexión con las herramientas fijadas. Los dos últimos comandos consultan GitHub en modo de lectura. Asigna a `RUN_ID` el identificador de la ejecución que revisas.

```bash
python3 -B -I -S -m unittest discover -s implementation/tests/unit -p 'test_dependency_*.py'
gh run list --workflow dependency-maintenance.yml --limit 5
gh run view "$RUN_ID" --json event,headSha,status,conclusion,jobs,url
```

Comprueba la revisión exacta, la resolución firmada cuando corresponda, los avisos de simulación y la retirada de sondas. El [workflow](../../../.github/workflows/dependency-maintenance.yml) está programado a las 06:17 UTC. Un análisis autorizado `resolution-failure` en main diagnostica una instalación fallida sin reintentar la entrega. Para un diagnóstico en línea autorizado usa `python3 -B implementation/scripts/dependencies/automation.py --family all --diff`. Una familia concreta comprueba todo su ecosistema. Lee el JSON junto con el código de salida. Los ejemplos siguientes son sintéticos.

| Resultado | Decisión |
| --- | --- |
| 0 · `current` o `create` con `repeat=unchanged` | Nada pendiente o un parche simulado. No se envió ninguna PR. Para un cambio manual autorizado, reproduce sobre main actual y verifica avisos, versiones, hashes y ediciones exactas en ambos consumidores. Exige la validación seleccionada que se describe debajo. |
| 1 · `blocked`, `unclassified`, `pending` o avisos pendientes | Detente aunque haya parche. Contrasta avisos y versiones firmadas. Ante conflictos compara todas las familias y PR competidoras con sus autores. Conserva los cambios humanos y pide al propietario que elija una sola propuesta. Recalcula desde la nueva base tras resolver el conflicto. Nunca reutilices un plan obsoleto ni atribuyas una rama por su nombre. |
| 2 · `incomplete` | Sin plan utilizable. Localiza el fallo de descubrimiento o de propuesta. Los repositorios inaccesibles y las páginas de PR incompletas o duplicadas dejan el estado desconocido. Una segunda página truncada puede parecer `[]`. Descarta todo el análisis ante respuestas HTTP parciales, longitudes ambiguas o transferencias interrumpidas. Nunca deduzcas una retirada o ausencia. |
| CI ausente, control omitido o cambio de base/head | Compara el selector esperado, los eventos y el código descargado. Justifica las omisiones previstas. Mantén pendientes los controles exigidos hasta evaluar la revisión correcta. |

Ante 403/429 comprueba el acceso, las cuotas y `Retry-After` o la hora de restablecimiento. Detente sin ampliar permisos ni entrar en bucle. Ante paginación incoherente descarta la lectura completa. Para una incidencia transitoria confirmada, verifica la recuperación mediante una lectura acotada antes de un único reintento autorizado del mismo candidato. [#138 falló](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51376628082/attempts/1) pese a la resolución firmada y [se recuperó](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51376628082/attempts/2). Una firma o hash incorrecto requiere investigación independiente. Conserva las verificaciones y versiones fijadas.

Dentro del mismo proceso, la simulación mantiene la instantánea y el número originales en consultas Ubuntu equivalentes. Un cambio material exige un plan nuevo. Tras verificar la identidad y el head, compara el título y el cuerpo actuales con la última publicación simulada en memoria. Si falta texto o alguien lo ha editado, bloquea la reutilización (`changed-pr-text`) e invalida el plan de actualización anterior (`stale-plan`). Conserva la edición y consulta a su autor. La coincidencia del texto nunca demuestra la autoría.

No hay escritor ni registro persistente. Por ello una PR real de automatización coincidente bloquea la CLI. Una persona debe comprobar también las colisiones fuera de `automation/dependencies/`.

APT, glibc y Shadow avanzan de forma independiente. Las pruebas generan la siguiente instantánea sintética en UTC a partir de la más reciente de las tres y cubren las ocho combinaciones de actualizaciones previas. Aplica parches individuales y coordinados en copias desechables, vuelve a leer el inventario y ejecuta allí la suite de dependencias. Las familias no seleccionadas deben quedar intactas. La validación de producción sigue exigiendo versiones e instantáneas posteriores con nuevos hashes de paquetes.

**Validación de PR.** El [workflow experimental](../../../.github/workflows/experimental-envelope.yml) resuelve APK cuando solo se ejecuta el productor. La admisión siempre comprueba APK y los tres grupos de Ubuntu antes de construir imágenes o preparar un clúster, incluso en modo manual. Las pruebas adicionales de migración se eligen según las recetas modificadas. Con cambios mixtos o desconocidos se prueban ambos consumidores. Modificar `experimental-envelope-profile.py` o `experimental-envelope-observations.py` selecciona productor y admisión, también para cambios heredados.

Revisa los trabajos seleccionados y el SHA de la fusión evaluada. Una fuente sin resolver detiene la ejecución antes de la entrega. La comprobación previa solo acredita la resolución. Verifica el productor real, versiones desplegadas, CycloneDX y resultados de sistema operativo de Trivy asociados al digest, políticas, despliegue, digest y HTTP para los perfiles seleccionados. La falta de un resultado de sistema operativo bloquea la verificación. Cero hallazgos bloqueantes no acredita la cobertura de todos los avisos. Revisa la limpieza por separado del fallo inicial. Los runners retiran sus sondas etiquetadas y usan el ciclo de desarrollo sin subir evidencias.

| Stack nativo de GitHub | Base | Alcance y criterios de aceptación |
| --- | --- | --- |
| 1 · `feat/container-dependency-maintenance` | `main` | Generar un inventario local único de solo lectura a partir del servicio fijo y las plantillas independientes, los Dockerfiles, `implementation/versions.env`, `src/java-toolchain.json` y los contratos. Agrupar paquetes por origen y entorno de ejecución. Localizar declaraciones repetidas y señalar versiones contradictorias. Verificar digests OCI, índices APK/APT firmados, instantáneas fechadas de Ubuntu y hashes esperados para la arquitectura de destino. La simulación debe distinguir versiones retiradas, actualizaciones funcionales y correcciones oficiales de seguridad, identificar consumidores obsoletos y proponer una migración coordinada sin modificar archivos. |
| 2 · `ci/dependency-update-automation` | PR 1 | Ejecutar detección ligera de solo lectura a diario, mediante `workflow_dispatch` y bajo demanda tras fallos de resolución de paquetes. Simular una única PR Ready for review para todos los cambios que comparten archivos. Conservar la propuesta si solo cambia la hora de consulta de Ubuntu. Mostrar en Actions la versión firmada y el primer aviso pendiente, con la lista completa en JSON. Coordinar referencias inmutables, Dockerfiles, pruebas y contratos. Explicar origen, versiones anterior y nueva, riesgo y avisos oficiales. Exigir revisión humana. Sin integración automática. |
| 3 · `ci/dependency-security-validation` | PR 2 | Resolver las versiones exactas con la misma base y repositorios antes de construir imágenes o preparar Kubernetes. Seleccionar pruebas por familia. Exigir construcciones reales, versiones instaladas coincidentes con la SBOM de cada digest, Trivy y políticas, pruebas de migración de consumidores e integración y admisión aplicables. Atribuir fallos por fase, distinguir lagunas de cobertura de avisos y correcciones verificadas y comprobar la limpieza en toda salida. La comprobación previa por sí sola no acredita compatibilidad. |

Reproducir el conflicto de r33 con casos de prueba. Distinguir versiones ausentes, repositorios inaccesibles, firmas o índices inválidos, conflictos de dependencias, arquitectura incorrecta y errores transitorios de red. Las fuentes desconocidas dejan la verificación incompleta. Evaluar repositorios inmutables de paquetes o imágenes base mantenidas ante desapariciones recurrentes.

<a id="update-pilot"></a>
<a id="decisión-del-propietario-sobre-un-futuro-piloto"></a>
#### Piloto hipotético fuera de O1

**Seguir en simulación.** Solo una decisión explícita y separada del propietario que cubra todos estos puntos podría autorizar un piloto acotado. Integrar este [diseño](dependabot-tooling.md#package-governance) no concede escritura.

- [ ] Identificar al mantenedor responsable, al revisor independiente y al responsable de revocación. Delimitar repositorio, familias, rutas, duración y operaciones permitidas.
- [ ] Aprobar las identidades de App, instalación y actor, la firma aislada, los permisos mínimos por función, el estado de confianza y la protección frente a carreras.
- [ ] Definir cómo observar los controles reales de push y PR en cada head, incluidas aprobaciones, ausencias, alertas y limpieza. Detener el piloto si no se demuestra la propagación.
- [ ] Acordar la respuesta a incidentes y ensayar la retirada. Ante vencimiento, ambigüedad, fallo de integridad o escrituras imprevistas, detener la publicación, [revocar el token](https://docs.github.com/en/rest/apps/installations#revoke-an-installation-access-token), retirar el acceso de la instalación e impedir nuevas firmas. Inspeccionar referencias y PR parciales con el propietario. Confirmar los análisis de solo lectura y los controles independientes antes de reanudar. Exigir nueva aprobación para otro piloto.

#### Cobertura de Dependabot y revisión coordinada

El [stack #124](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/124) integró #121–123 en `8c40068` con el árbol revisado `1346468`. Pasó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799979646). La [matriz de responsabilidades y observaciones del servicio](dependabot-tooling.md) cubre npm, Maven y Actions. Separar gobernanza de mantenimiento, ampliación de avisos históricos y autorización para escribir. Se mantienen D1–D5 y las condiciones de entrada de M2.8.

El [stack #131](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/131) integró la CLI, el análisis de dependencias y el resumen de CI en `7516ad359732`. Pasó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51274083660). #120 está cerrada.

El [stack #135](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/135) integró el cambio a Surefire 3.7.0 de #125, la [resolución acotada de Maven](java-consumer-validation.md#resolución-de-maven) y la [migración del consumidor](../java-consumer-quickstart.md) en `b31c152`. El árbol coincide con #134 y pasó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51356351099). [#125](https://github.com/tfm-goldenpath/golden-path-lab/pull/125) se cerró sin integrar el 24 de diciembre tras incorporarse su único cambio mediante #135.

El [stack #139](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/139) integró la [actualización de Actions](github-actions-refresh.md) en `79df2b271685` con el árbol `094a9869cb57` de #138. Pasó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51447162297/job/158979112243). #126 y #127 están cerradas sin integrar. Las pruebas de Pages cubrieron solo el empaquetado local. No hubo subida ni despliegue.

El [stack #143](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/143) integró la gobernanza de paquetes (#140–142) en `bca2c99462b6`, árbol `cb39413e03a4`. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51745971122) pasó en el intento 2. El [stack #147](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/147) integró la actualización coordinada de glibc en Noble, las pruebas de migración y el estudio separado de SpannerCG (#144–146) en `3d079cc48ace`, árbol `c8ca8f9325a9`. Pasó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51840671194). La integración no autoriza publicar actualizaciones ni adoptar un servicio de grafos.

El [stack #151](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/151) integró la [cobertura histórica de Noble](dependabot-tooling.md#notice-coverage). Los heads revisados de #148, #149 y #150 fueron `a2aff5b280e8`, `6c38addf005b` y `5158ed152d76`. Sus merges fueron `e8b202d6ee7b`, `57df31e045f3` y `e3d496f9bcf2`. El árbol final `2707e38247bd` coincide con #150. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51856918680) pasó en el intento 1.

El [primer escaneo programado tras #151](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51953424707/job/160630196393) pasó en `cde1d51ec0fc`. Cinco familias al día, sin escritor, 2.062 avisos y 13 coincidencias, 11 de ellas fuera de los 100 más recientes. Se retiraron las sondas.

El [stack #167](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/167) integró el [estudio de Maven](java-consumer-validation.md#maven-efficiency) como `0666b73ff4d0`, `a4f46f8af2e2` y `a60d9a457486`. El árbol `8a73f0adeeca` coincide con #166. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52082879068/job/161043526118) superó 22 pasos al primer intento. En la ventana anterior se detuvieron dos de nueve primeros intentos por un 429 visible. Separar la estimación sintética de reutilización de las observaciones ordinarias del servicio.

El [stack #171](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/171) integró #168–170 como `522cff27e19f`, `c3b98ff461ba` y `8ff6324e8ee7dd0fcaa8089c509fc05375a3e2a2`. El árbol `7e812ede62fb` coincide con #170. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52098752096/job/161094460122) superó los 22 pasos al primer intento, sin artefactos. La [observación de Maven](java-consumer-validation.md#maven-telemetry) sigue siendo pasiva.

#### Otro mantenimiento independiente

[Stack #155](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/155) integró el [diagnóstico de contenedores Java](java-consumer-validation.md#container-diagnostics). Las revisiones de #152, #153 y #154 fueron `b2edbbbe110b`, `9b3eeedebc6f`, `f3dddc457536`. Se integraron como `d0815cfc7732`, `ba3d584e1fdd`, `cde1d51ec0fc`. El árbol `4fbce2261013` coincidió con #154 y superó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51948314024) al primer intento.

El [stack #159](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/159) integró el [estudio de Trivy CLI 0.76.2](../../EN/maintainers/security-toolchain-refresh-validation.md#trivy-patch) en `f92991ca066a`, árbol `24386ccc39d2` coincidente con #158. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51963071693) pasó al primer intento. Resultado para adopción INCONCLUSO. Se mantiene 0.76.1.

El [stack #163](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/163) integró #160–162 como `55468260e501`, `5c674d6577b1` y `e1b8733428db`. El árbol `126c1ac3ed74` coincide con #162. El [primer job](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52012427518/job/160817693382) superó las pruebas compartidas y se detuvo por HTTP 429 de Maven antes de Surefire. El [segundo](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52012427518/job/160820732092) pasó en el mismo SHA. [D3](../legitimate-delivery.md#synthetic-custody) ensayó la recuperación de nivel 2, alteraciones y caducidad en dos parejas sintéticas en memoria. D3 era entonces una propuesta. La custodia real y la finalización exigen autorización por separado.

| Rama y entregable | Entradas y aceptación | Decisión del propietario |
| --- | --- | --- |
| [Stack #175](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/175) · [ensayo GP28](attestation-selection-contract.md#gp28) | Integrado en `29c1391ce9f7` con el árbol `0503ea9477bb` de #174. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52185570644/job/161372931099) superó 22/22 pasos al primer intento, sin artefactos. | Monitorización de producción POST_RC1. |
| [Stack #179](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/179) · [ensayo GP26, GP27 y GP33](attestation-selection-contract.md#redeployment-exercise) | Integrado en `c0a91ed509b6`, árbol `ffec1e33bd1f` de #178. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52254992251/job/161594870069) superó 22/22 pasos al primer intento, sin artefactos. | Usar la [comparación local](attestation-selection-contract.md#redeployment-view) de 31 operaciones sintéticas para revisar el ámbito y los conflictos (D1), las dos edades y avisos (D2) y los requisitos de confianza y disponibilidad (D4). |
| [Stack #183](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/183) · [comparación sintética](attestation-selection-contract.md#redeployment-view) | Integrado en `8795afc6aee6`, árbol `b29e28d617f6` de #182. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52272169855/job/161651604891) superó 22/22 pasos al primer intento, sin artefactos. | Mantener separadas la simulación y las observaciones reales. |
| [Stack #187](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/187) · [lector de un job](immutable-envelope-authorization.md#admission-observations) | Integrado en `884c2926bc07`, árbol `25c44727cef8` de #186. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52388290694/job/162046045443) superó 22/22 pasos al primer intento, sin artefactos. | Distinguir las solicitudes no enviadas de los rechazos observados. |
| [Stack #191](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/191) · planificación de actualizaciones [Node](../consumer-quickstart.md#plan-consumer) y [Java](../java-consumer-quickstart.md) | #188–190 integradas en `151b9082a3ae` con el árbol `a995194371b3` de #190. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52501784494/job/162425257877) superó 22/22 pasos al primer intento, sin artefactos. | Revisar cambios y conflictos manualmente. Sin aplicación automática ni permiso de reutilización. |
| [Stack #195](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/195) · [revisión D5](#d5-review) | #192–194 integradas en `845f31b4d83b` con el árbol `64bd55960a2c` de #194. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52569206689/job/162656523691) superó 22/22 pasos al primer intento, sin artefactos. | Derechos y soporte sin verificar. Prueba del canal privado NOT_EXECUTED. |
| [Stack #199](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/199) · [criterios de producto](#owner-decisions) | #196–198 se integraron en orden en `69720615ed52` con el árbol `657e6559e073` de #198. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52616238315/job/162818892190) superó los 22 pasos compartidos al primer intento, sin artefactos. | La CI compartida no concede derechos de distribución ni aprueba la admisión. |
| [Stack #203](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/203) · [#200](https://github.com/tfm-goldenpath/golden-path-lab/pull/200) → [#201](https://github.com/tfm-goldenpath/golden-path-lab/pull/201) → [#202](https://github.com/tfm-goldenpath/golden-path-lab/pull/202) | Integradas en orden en `0ec8b4971c23` con el árbol `123e48587942` de #202. La [CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53119187042/job/164490329229) de main superó 22/22 pasos al primer intento, sin artefactos. | El [alcance técnico](#distribution-scope) sigue en propuesta. Sin concesión. |
| [Stack #207](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/207) | Se integraron #204 → #205 → #206 en `22b671edb2bc` con el árbol `3afdeea3b4d0` de #206. La [CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53204079506/job/164757628015) de main pasó 22/22 pasos al primer intento, sin artefactos. La revisión de alcance no concede derechos. |
| [Stack #211](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/211) · [Alcance de producto tras #211](#product-scope-review) | #208 → #209 → #210 conservaron cada árbol. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53278131575/job/164994344144) en `7fe5810c0bcb`, árbol `3c0b13ffaf3a`, pasó 22/22 pasos compartidos al primer intento sin artefactos. |

Las recomendaciones y estimaciones siguientes de M2.6, M2.5 y anteriores son históricas. Ver los criterios vigentes en la [votación posterior](#owner-decisions).

<a id="m26"></a>
## M2.6 · Viabilidad de la autorización independiente · 16 de diciembre de 2026

El [stack #106](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/106) integró #103–105 y #107 en `b7d186e`. La [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49781785983) pasó al primer intento. Su árbol `28d999e1d70799ae5ecc136ca1299d48f943ae02` coincide con `b038009` de #107 y la fusión sintética `e42f96e`. Los [dos intentos fallidos de #105](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49495249256) siguen atribuidos a la resolución Maven antes de Surefire, con causa raíz desconocida. Por separado, en #107 pasaron [push](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49760861685), [PR](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49760884116) y la [integración acumulada de E](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49760884070), incluida admisión Java, tiempos separados y ambas comprobaciones L01 por revisión.

La [puerta A de M2.6](immutable-envelope-authorization.md#m26) detiene la experimentación. NO_GO para las configuraciones revisadas. INCONCLUSIVE para un cierre con barrera verificable. B y C quedan NOT_EXECUTED como puertas de criptografía y admisión de D. Mantener el laboratorio aislado y la exigencia de soporte. M2 sigue abierto, M3 y GP-RC1 bloqueados. La integración de M2.5 deja pendiente la aceptación humana.

Revisar [delivery-authorization/v1](attestation-selection-contract.md#delivery-authorization-v1) y D1–D5 en conjunto. Todas requieren decisión del propietario. Tras una publicación pertinente, revalidar en `spike/supported-admission-revalidation`. Estimación condicionada de 5–8 PR posteriores a M2.6 si aparece una vía mantenida (2–4 para revalidar, implementar y comprobar M2, 2–3 para M3 y una finalización autorizada). Sin vía viable no hay estimación fiable.

Las acciones y estimaciones de M2.5 que siguen corresponden a su fecha.

<a id="m25"></a>
## Revisión M2.5 y próxima decisión · 15 de diciembre de 2026

El [stack #102](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/102) integró #98–101 en `4c19967`, con el árbol evaluado `2f5fede`. Pasó la [CI de main](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49484318014). M2.5 aborda la [exposición de herramientas](../../EN/maintainers/security-toolchain-refresh-validation.md#m25) y refuerza identidad de Pods e interrupción. La [estrategia de admisión](immutable-envelope-authorization.md#supported-strategy) propone aplazar la adopción y una salida protegida de Kyverno 1.19. La aceptación del propietario sigue pendiente.

Revisar el [stack #106](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/106) en conjunto. Exigir una nueva validación acumulada de admisión Java, tiempos de cliente y webhook separados y las dos comprobaciones de integridad L01 por revisión. La causa del [fallo de adquisición de #105](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49495249256) sigue sin determinarse. Aunque pase el candidato corregido, el cierre técnico de M2 queda pendiente y M3 sigue bloqueado.

| Opción del propietario | Beneficio | Coste y límites |
| --- | --- | --- |
| 1 · Mantener los requisitos de GP-RC1 (recomendada) | Preserva selección explícita y aplicación soportada para los perfiles fijo, Node y Java acotado. | Esperar una publicación adecuada o financiar una alternativa soportada. Aprobar D1 y D4 por separado antes de cambiar la confianza. |
| 2 · Autorizar una evaluación privada aparte | Demuestra los tres perfiles locales en clústeres desechables Linux AMD64 con los siete controles y cuatro evidencias. | Aceptar exposición temporal a admisión sin soporte y componentes sin parches bajo aislamiento estricto. Excluir distribución general, producción, confianza alojada y afirmaciones de soporte. No habilita GP-RC1. |

Si se aprueba, iniciar `spike/delivery-authorization-feasibility` revisando verificadores publicados para la opción D. Detenerse salvo que alguno compruebe un permiso ligado al emisor y destino y rechace la reutilización con independencia del actor de despliegue. Solo entonces plantear un contraejemplo acotado y la implementación. Estimar **2–4 PR** de M2.6 incluida la viabilidad, **2–3** de M3 tras cumplir sus requisitos y **una** finalización autorizada. Las **5–8** estimadas tras M2.5 dependen de encontrar una vía soportada viable.

Revisar [#81](https://github.com/tfm-goldenpath/golden-path-lab/pull/81) por separado después de GP-RC1. La [comparación histórica](https://github.com/tfm-goldenpath/golden-path-lab/blob/67a7f2f5f1e416fa540223aff53615afb54e7e67/docs/EN/maintainers/sbom-image-consistency.md) cubre inventarios dpkg de la imagen Node y una base Temurin. Portar comparaciones útiles y negativos en rama nueva con retirada M1, vínculo al digest autenticado y pin revisado de Syft. La conservación de la CI antigua y los conflictos desaconsejan la integración directa. La validez del esquema no garantiza que el inventario esté completo.

<a id="m2-closure"></a>
## Propuesta histórica de cierre de M2 · 14 de diciembre de 2026

La [matriz de admisión](immutable-envelope-authorization.md#admission-readiness) compara selección, soporte declarado, comportamiento observado, privilegios y costes de mantenimiento y salida. Las cuatro decisiones quedan pendientes de revisión conjunta del propietario.

| Decisión | Recomendación | Qué la cambiaría |
| --- | --- | --- |
| Integrar este stack | Revisar en conjunto los controles, el launcher y la documentación. Exigir que el candidato final supere las comprobaciones aplicables. | Una regresión o un hallazgo sin resolver bloquea la integración. |
| Adoptar el controlador | **NO_GO**. Mantener E local y optativo. El controlador publicado carece de soporte declarado en Kubernetes mantenido y tiene privilegios excesivos. | Exigir versiones soportadas, permisos mínimos, autoridad de preparación separada y transición protegida con reversión probada. |
| Cerrar la investigación M2 | Aceptar el aplazamiento explícito. Kyverno CEL elige la declaración más reciente y la verificación nativa alojada pierde los bytes originales del envoltorio. | Reabrir ante un cambio relevante de los indicados abajo. La compatibilidad alojada real sigue sin determinarse. |
| Completar M2 técnicamente e iniciar M3 | **Bloqueado**. Conservar el alcance de GP-RC1 y limitar el backend predeterminado a laboratorios desechables. | Exigir D1/D2/D4 aprobadas y toda la matriz superada en una combinación soportada antes de M3. |

Con aprobación separada, una evaluación privada en Linux AMD64 podría demostrar los tres perfiles locales en clústeres desechables tras la revisión de seguridad. Mantendría los siete controles y las cuatro evidencias independientes. Quedarían fuera la elegibilidad para publicación, la admisión soportada y la confianza alojada. Esta opción mantiene intacto GP-RC1.

Reevaluar cuando una versión publicada permita selección exacta, exponga los bytes autenticados originales, vincule el objeto seleccionado al certificado alojado o declare compatibilidad con Kubernetes mantenido. También procede ante un cambio de contrato aprobado o un fin de soporte próximo. Comprobar primero el código publicado, los avisos y las fechas de soporte. Ejecutar el contraejemplo mínimo afectado con dos objetos contradictorios. Solo si pasa con versiones soportadas, repetir las pruebas afectadas de CREATE/UPDATE, caché, fallos, privilegios, interrupción y reversión antes de considerar la adopción.

Tras la revisión, priorizar `chore/verification-security-refresh` con independencia de M3. Evaluar Helm, Cosign, bibliotecas integradas, parches de Kubernetes y aislamiento o retirada de Kyverno 1.19 antes de ampliar la exposición. Su periodo de parches comunitarios ya terminó. Mantener la protección durante toda la transición.

## Base inspeccionada y reconciliación

El 7 de diciembre se actualizaron `main` y la lista de PRs fusionadas de GitHub:
ambas identifican `03203f4a1b99ed15b7ca1811ee6915e0e3923494` (PR #80). Por tanto,
el SHA facilitado anteriormente seguía vigente al inspeccionarlo; no es una base
fijada para siempre. Reconciliar de nuevo al iniciar cada stack. Inspeccionar código
y leer informes históricos no equivale a una nueva validación de integración.
M0 no necesita un Codespace anterior ni descargar artefactos históricos.

| Área | Base implementada y límites | Trabajo pendiente |
| --- | --- | --- |
| Producto de entrega | [PR #74](https://github.com/tfm-goldenpath/golden-path-lab/pull/74) extrajo `bin/deliver`/`src/`; [#75](https://github.com/tfm-goldenpath/golden-path-lab/pull/75) aclaró los adaptadores. La entrega local fija de quotes-node es distinta del laboratorio. | Aceptación del candidato actual, admisión soportada y nuevo comportamiento de conservación. Mantener `implementation/` como raíz canónica y la compatibilidad documentada de los alias/wrappers `implementacion/`. |
| Consumidores independientes | Están fusionados los perfiles y plantillas Node [#77](https://github.com/tfm-goldenpath/golden-path-lab/pull/77) y Java acotado [#78](https://github.com/tfm-goldenpath/golden-path-lab/pull/78). Los registros [Node](../../EN/maintainers/independent-consumer-validation.md) y [Java](java-consumer-validation.md) describen sus propias revisiones exactas. | Otros frameworks y herramientas de construcción quedan fuera de esta versión; las entregas registradas no validan un candidato nuevo ni demuestran confianza alojada. |
| Calidad | [#79](https://github.com/tfm-goldenpath/golden-path-lab/pull/79) implementa líneas/funciones/ramas con cobertura nativa de Node y [#80](https://github.com/tfm-goldenpath/golden-path-lab/pull/80), líneas/métodos/ramas con JaCoCo para Java. Son puertas optativas locales/de CI. [Comandos y alcance](../consumer-quickstart.md#puerta-optativa-de-pruebas-y-cobertura), [Java](../java-consumer-quickstart.md#puerta-optativa-de-calidad-java), [validación fechada](../../EN/maintainers/consumer-quality-validation.md). La ausencia de configuración significa NOT_EXECUTED, no aceptación de calidad. | La calidad no es un requisito de resultados autenticados ni una puerta de admisión. `src/contracts.mjs` sigue exigiendo siete comprobaciones: unitTests, manifestPolicy, workflowPolicy, vulnerabilityPolicy, signature, sbom, provenance. No volver a planificar la cobertura básica Java. |
| Controles de seguridad | Existen comprobaciones Conftest, SBOM original y validación de esquema, política de vulnerabilidades, firma de imagen/SBOM/procedencia/resultados independientes y admisión Kyverno. | La validez del esquema no demuestra completitud independiente SBOM↔imagen; la frescura/revocación y la selección exacta de autorización son contratos distintos. |
| Investigación de admisión | [#65–68](kyverno-cel-migration.md) investigaron dependencia del orden, [selección por bytes del statement](attestation-selection-contract.md), [viabilidad oficial NO_GO](admission-selection-feasibility.md) y [alternativa de envelope INCONCLUSIVE](immutable-envelope-authorization.md). Los pins activos siguen en Kyverno 1.19.2 y ClusterPolicy. | Fusionar una investigación no autoriza la migración. Los bytes del statement y del envelope OCI son identidades distintas. M2 debe demostrar un contrato aprobado sobre un controlador soportado. |
| Laboratorio | F01–F14/L01–L06, carriles de referencia/protegido, demostración y campañas históricas siguen siendo funciones del laboratorio. La [matriz de preparación](../../../implementation/docs/ES/evaluation-readiness.md) y la aceptación fechada conservan su alcance. | No reabrir la medición aplazada de esfuerzo humano, presentar reparación automatizada como productividad humana ni describir el visor de defensa como un dashboard de producto. |

GitHub también muestra abierta como borrador la [PR #81](https://github.com/tfm-goldenpath/golden-path-lab/pull/81)
en `67a7f2f5f1e416fa540223aff53615afb54e7e67`: investigación optativa de consistencia
independiente SBOM/imagen con observaciones acotadas de dpkg declaradas, **no
fusionada ni adoptada**. Se leyó el informe de la PR; no se repitieron sus
experimentos ni se recuperaron sus artefactos. Reutilizar su diseño si se acepta
por separado, en lugar de duplicarlo. Ver la [decisión de herramientas](dependabot-tooling.md) para #23, #72, #82 y #97.

### Hallazgo temporal sobre admisión

El 7 de diciembre, el [endpoint oficial de última release](https://api.github.com/repos/kyverno/kyverno/releases/latest)
indicaba [v1.20.0](https://github.com/kyverno/kyverno/releases/tag/v1.20.0), publicada
el 12 de noviembre de 2026. Su registro de cambios incluye [upstream #18049](https://github.com/kyverno/kyverno/pull/18049):
selección determinista de la atestación verificada más reciente, reglas temporales
y tratamiento de empates/errores. Eso **no** demuestra selección exacta del statement
autorizado por este proyecto. La release incluye también [#18164](https://github.com/kyverno/kyverno/pull/18164)
y [#18228](https://github.com/kyverno/kyverno/pull/18228): las políticas legacy dejan
de aplicarse; conservar objetos/informes no demuestra protección. Son observaciones
del código/release upstream, no validación local. Ver la [revisión vigente de soporte](immutable-envelope-authorization.md#admission-readiness).

## Versión propuesta para cerrar: GP-RC1

`GP-RC1` es un identificador de planificación, no un tag publicado ni una promesa
de soporte de producción. El objetivo de D2a es un **candidato reutilizable de entrega
local Linux AMD64**, que cubra la ruta fija quotes-node, Node independiente y el
perfil Java acotado existente, sus comandos optativos de calidad/comportamiento
de CI, conservación en desarrollo y autorización explícita en una ruta de admisión
con soporte oficial. La calidad existente continúa separada de resultados firmados
salvo ampliación explícita de alcance por el propietario.

El candidato está completo únicamente cuando:

1. M1 demuestra controles aplicables equivalentes en desarrollo y finalización,
   estado temporal acotado y limpieza segura; desarrollo no produce paquetes históricos.
2. M2 establece admisión soportada y semántica de selección aprobada por el propietario;
   CREATE/UPDATE, contradicciones, duplicados, caché y errores de integración tienen
   resultados atribuibles. Un NO_GO sin resolver bloquea este objetivo. Puede cerrar
   la investigación, pero no la migración ni GP-RC1; reducir el objetivo exige aprobación.
3. M3 prueba un candidato identificado de fuente/motor/configuración en los perfiles
   incluidos, conserva observaciones finales nuevas favorables y desfavorables, y
   verifica el paquete final y el nivel de recuperación declarado. No se combinan
   silenciosamente SHAs distintos. Cambiar un control invalida las comprobaciones
   de aceptación afectadas.
4. Documentación y compatibilidad coinciden con el comportamiento observado. Java
   general no soportado, clústeres de producción y afirmaciones alojadas no probadas
   siguen siendo exclusiones explícitas.
5. El propietario acepta limitaciones, decisiones sobre licencia/canal de comunicación
   y candidato; la custodia/publicación remota requiere autorización explícita y
   bytes verificados en destino. Un paquete preparado o release borrador no es custodia publicada.

La confianza local no demuestra GitHub OIDC. Las comprobaciones alojadas de M2 son
obligatorias para cualquier comportamiento alojado incluido en la decisión. D2a limita el producto
a la entrega local. Tratar la regresión del
laboratorio alojado como validación separada del SHA exacto en un runner autorizado
expresamente. Una comprobación alojada obligatoria ausente sigue bloqueando, no implica
una exención. Este plan no añade soporte general de consumidores alojados.

## Milestones, dependencias y stacks pequeños

| Milestone / rama de PR | Alcance | Aceptación y dependencia |
| --- | --- | --- |
| **M0** `chore/cloud-execution-plan` | Plan EN/ES, TODO reconciliado, navegación e inventario. | Comprobaciones documentales; el propietario revisa las decisiones siguientes. Esta PR no incluye funciones de M1. |
| **M1.1** `feat/development-evidence-mode` | Ciclo explícito de desarrollo/finalización con coordinadores y empaquetadores existentes. Conservar compatibilidad y todos los controles aplicables. Separar salidas funcionales temporales del archivo histórico. | Pruebas que demuestren los mismos controles en ambos modos, propagación de fallos y retirada únicamente de recursos propios. Requiere M0 aceptado. Sin archivo automático en desarrollo, incluidos fallos/interrupciones. |
| **M1.2** `ci/lightweight-development-validation` | Selección proporcional de validaciones, retención corta, sin uploads/downloads intermedios rutinarios; integrar limpieza propia y estado conciso. | Siguen funcionando checks/protecciones obligatorios; los cambios no relacionados no permiten saltarse comprobaciones necesarias; los fallos de limpieza siguen visibles. Depende de M1.1; no cambiar protecciones administrativamente. |
| **M1.3** `feat/release-evidence-finalization` | Validación nueva y acotada del candidato, reutilización de paquete/verificador, prueba de recuperación y tratamiento de fallos de finalización. | Paquete final verificable; alcance claro de auditoría/reejecución y recuperación acotada tras fallo de publicación. Sin release automática. Depende de M1.1–2. |
| **M2.1** `spike/kyverno-1-20-selection-revalidation` | Comprobar versiones/soporte oficiales y solo los casos necesarios para decidir viabilidad del contrato de selección aprobado. Usar el modo efímero de desarrollo de M1. | GO/NO_GO/INCONCLUSIVE con autenticación del mismo objeto, independencia, contradicción/duplicado/orden/caché/CREATE/UPDATE/error y alcance local/alojado. Depende de M1 y de la decisión semántica; investigar alternativas sin adoptarlas. |
| M2 · `feat/experimental-multi-image-preparation` | Dos imágenes inmutables | Una clave local y una BD, dos commits Node capturados y ocho asociaciones autenticadas antes de habilitar cargas. |
| M2 · `test/experimental-l01-image-replacement` | UPDATE real de L01 | Rechazar I3 conservando I1 y verificar el mismo Deployment, nuevos propietarios, digest I2 y HTTP. |
| M2 · `test/experimental-f13-before-results` | F13 antes de emitir | Tres tipos autenticados, inventarios estables, salida 42 y recuperación. Distinguir detección CI de admisión. |
| M2 · `test/experimental-hosted-trust` | Límites de confianza alojada | Identificar el objeto seleccionado y evaluar la confianza en GitHub. Separar la autorización para nuevas emisiones públicas. |

Mantener `chore/product-release-readiness` bloqueada hasta cumplir las [condiciones de M3](#m27). Aplicar [D3](#owner-decisions) a la recuperación y el procedimiento de archivo final a la comprobación de transferencia.

M2 avanza por etapas: primero inspección de soporte/código/API oficiales; después,
el contraejemplo local mínimo de criptografía/selección; luego, admisión real y casos
alojados cuando las etapas anteriores lo permitan. Un NO_GO demostrado detiene las
fases posteriores innecesarias, que permanecen NOT_EXECUTED con motivo. La matriz
aprobada completa es obligatoria para GO/cierre de migración, no para documentar
un rechazo temprano de viabilidad.

En un stack, abrir la primera PR contra main actual y cada PR posterior contra la anterior. Registrar
dependencia, SHAs de base/cabeza y cada ejecución CI pertinente. Mantener cada diff
revisable por separado. Revisar el diff acumulado y el candidato exacto en la cima
del stack al cerrarlo. Tras merges autorizados, reconciliar bases/CI antes de cerrar
dependientes; no inferir permiso de merge. No eludir CODEOWNERS, protección de ramas
ni aprobaciones obligatorias por PR.

## Autonomía, revisiones y decisiones de producto

Dentro de un stack aceptado, el agente puede implementar PRs dependientes, ejecutar
y corregir pruebas del alcance, resolver comentarios técnicos justificados,
actualizar ramas/documentación propias y retirar temporales propios. Los nombres
rutinarios, organización de párrafos y correcciones reversibles no requieren
preguntas. Mantener un resumen conciso por PR/stack con SHA evaluado, comandos,
resultados, checks ausentes, limitaciones y enlaces a runs mientras estén disponibles.
Actualizar plan/TODO al cerrar el stack cuando cambie el estado; sin crónica por intento.

Detenerse para revisión humana en **aceptación de M0, cierre de cada stack, cambios
de semántica de autorización/riesgo aceptado y publicación final**. Si una decisión
no aprobada bloquea una ruta, documentar alternativas y continuar el trabajo
independiente autorizado. La revisión de un agente es automatizada, nunca aceptación
humana. Sin merges, releases, cambios administrativos ni publicaciones ajenas sin
autoridad explícita. No reutilizar aceptación humana antigua para atribuir aprobación
a cambios nuevos.

<a id="owner-decisions"></a>
<a id="decisiones-pendientes-del-propietario"></a>
### Decisiones de producto

**APROBADAS · 29 de diciembre de 2026.** El propietario del repositorio aprobó expresamente las 15 elecciones de la votación resumida, incluida la orientación y los criterios de producto propuestos el 17 de diciembre. La decisión del propietario es independiente de #195 y de la revisión automatizada. Implementación, validación y permisos operativos mantienen estados separados. Este registro no otorga aceptación humana de la implementación ni de la documentación.

| Voto | Criterio aprobado y motivo | Límite o acción pendiente |
| --- | --- | --- |
| `R=B` | Seguir las [vías 2 + 4](#m27). La reutilización por contexto evita otro servicio de coordinación. | Esperar una admisión oficial mantenida. Sin fecha ni evaluación privada. |
| `D1a=A` | Seleccionar cuatro identidades SHA-256 independientes por digest para impedir sustituciones de declaraciones autenticadas. | Seguridad debe probar los bytes originales exactos en admisión, incluso con conflictos. |
| `D1b=B` | Admitir [redespliegue contextual](attestation-selection-contract.md#redeployment) solo con autorización expresamente reutilizable, vigente y sin revocar. | Limitar y auditar repeticiones. Probar revalidación en cada solicitud. Aplazar la instalación única. |
| `D2a=A` | Acotar GP-RC1 a Linux AMD64 local con quotes-node fijo, Node independiente y Java acotado. | Producto debe validar los tres. Excluir OIDC alojado, producción, ARM64 y Java general. |
| `D2b=A` | Limitar por separado la edad de la BD y del análisis del digest a 24 h para evitar decisiones obsoletas. | Probar ambos relojes y la reevaluación anticipada. Mantener el bloqueo HIGH y CRITICAL. |
| `D3a=B` | El nivel 2 restaura y verifica de forma independiente el candidato autorizado sin prometer reconstrucción completa. | Demostrar recuperación real. Desarrollo efímero sin archivo ni transferencia. |
| `D3b=A` | Objetivo de 12 meses de custodia privada, protegida, versionada y deduplicada por contenido solo para candidatos finalizados expresamente. | El propietario debe resolver obligaciones, custodio, ubicación, presupuesto y ensayo de restauración. Sin cambiar la conservación. |
| `D4=A` | Esperar una solución oficial con soporte que aplique D1. Aislar las vías heredada y experimental. | Plataforma y seguridad deben probar aplicación y [reversión](immutable-envelope-authorization.md#supported-strategy). Sin adoptar versiones. |
| `D5a=A` | Elegir Apache-2.0 por sus cláusulas expresas de patentes para el futuro material de producto con derechos verificados. | Verificar [derechos y avisos](#d5-rights) por archivo. Falta autorización del propietario. Sin licencia raíz concedida. |
| `D5b=A` | Elegir GitHub Private Vulnerability Reporting y `SECURITY.md` para divulgación coordinada. Objetivo de acuse en cinco días hábiles. | [Recepción](#d5-reporting) desactivada. Mantener los detalles en privado. Sin plazo de corrección, responsables designados, versiones con soporte ni SLA. |
| `O1=A` | Limitar los paquetes Linux a detección y simulación para mantener el control humano de la publicación. | Sin piloto de escritura automática. Dependabot es independiente. |
| `O2=A` | Mantener la calidad Node y Java optativa por servicio para adaptarla a cada proyecto. | Cada equipo fija exclusiones y umbrales. Fuera de resultados firmados obligatorios. |
| `O3=A` | Preservar evidencias históricas dentro del alcance verificado para evitar aceptación retroactiva. | Siguen abiertas la custodia y revisión detallada P00 y la aceptación humana P01. Sin auditoría integral. |
| `O4=A` | Usar el [lector F13/L01](immutable-envelope-authorization.md#admission-observations) solo para diagnóstico. Una solicitud sin enviar no demuestra rechazo. | Matriz fija PARTIAL. Admisión F13 previa a emisión NOT_EXECUTED. |
| `O5=A` | Priorizar la [preparación de la gobernanza](#d5-review) para detectar pronto bloqueos de distribución. | Acotar aparte un inventario verificable de archivos y avisos con responsables y condiciones pendientes. Sin construir ni conceder derechos. |

**D1 · Selección exacta.** Por cada digest de imagen, seleccionar independientemente el SHA-256 de los bytes originales de la declaración autenticada para sign/v1, SBOM CycloneDX, procedencia SLSA y resultados de verificación. Vincular cada una con su representación firmada original, firma, bundle y contexto aprobado. Conservar `golden-path-v1`, sus siete controles y observaciones históricas. Versionar por separado el futuro contrato de selección y autorización y su recibo. Rechazar reserialización JSON, sustitución por hash del envoltorio, intercambio de tipos, orden del registro, elección por fecha, coincidencias arbitrarias y PASS ajenos. El FAIL seleccionado prevalece. Denegar ante ausencia o discrepancia demostrada. La indisponibilidad o las referencias de confianza contradictorias bloquean por error. Otra declaración no sustituye el veredicto seleccionado. Cambiar la selección exige otra aprobación. M2.6 conserva NO_GO para las configuraciones de instalación única e INCONCLUSIVE para coordinación reforzada. Un controlador propio requiere decisión aparte sobre titularidad, mantenimiento, revisión de seguridad y coste operativo.

**D1 · Autorización.** Verificar independientemente actor, destino, carga, política, confianza y demás ámbito en cada solicitud. Cambiar de contexto exige otra autorización. Distinguir el permiso de cada entrega y de sus reintentos. Limitar privilegios y réplicas y auditar cada intento.

**D2 · Antes de reutilizar.** En el instante fiable de verificación, medir la edad de la BD desde su publicación o actualización en origen y la del análisis desde su finalización para ese digest. El límite de producto es de **24 horas para cada uno**, inclusive. Falta demostrar la aplicación de ambos límites. Publicar un informe después no reinicia ningún plazo. Bloquear si se supera el plazo, se desconoce la vigencia o falta un análisis fiable. Actualizar datos caducados y reevaluar el digest exacto ante avisos relevantes, cambios de política o de entradas de seguridad incluso dentro del plazo. Autenticar resultados nuevos al cambiar la decisión o su fundamento y aplicar D1. Conservar el bloqueo HIGH y CRITICAL sin excepciones automáticas. Aplazar ARM64 y demás arquitecturas, otros lenguajes, monitorización continua, comparación independiente exhaustiva del SBOM ([#81](https://github.com/tfm-goldenpath/golden-path-lab/pull/81)), calidad autenticada obligatoria, dashboard y reparación con IA.

**D3 · Custodia.** Distinguir el objetivo de recuperación de 12 meses de plazos de elegibilidad local como siete días. Los requisitos siguientes solo se aplican tras autorización aparte para un candidato final. Nivel 1 para auditar integridad. Nivel 2 añade restauración y verificación independiente del candidato finalizado. Nivel 3 exige reproducirlo conservando todas las entradas externas necesarias. Los hashes por sí solos no garantizan el nivel 3.

Conservar identidades de fuente, motor y configuración, revisiones de política y contrato, digest y plataforma de imagen, cuatro objetos autenticados originales, material público de confianza, identidades de herramientas y BD de vulnerabilidades, resultados favorables y desfavorables pertinentes, manifiesto de integridad, confirmación de custodia, instrucciones y datos de recuperación. Medir pico, bytes únicos y transferidos por categoría. Guardar una sola vez las dependencias inmutables necesarias para los distintos casos. Verificar bytes en destino, restaurar en aislamiento, rechazar alteraciones y ensayar caducidad con el custodio. Proteger autorización, revocación y estado de seguridad operativos por separado. Un archivo no concede permiso de despliegue.

**D4 · Adopción bloqueada.** Exigir RBAC efectivo mínimo, cachés acotadas, confianza y revocación vigentes, cargas aprobadas y bloqueo ante fallos de dependencias. Acordar objetivos de disponibilidad y demostrar [todas las condiciones de salida](#m27) en versiones con soporte antes de sustituir la protección. Siguen bloqueados el cierre técnico de M2, M3 y GP-RC1.

**D5 · Observación anterior.** El 17 de diciembre de 2026 la API de GitHub indicó repositorio público, sin licencia reconocida y con recepción privada desactivada.

<a id="d5-review"></a>
<a id="d5--una-revisión-del-propietario-antes-de-distribuir"></a>
#### D5 · Condiciones antes de distribuir

**[D5a y D5b aprobadas](#owner-decisions) · ejecución pendiente.** Verificar juntos [derechos](#d5-rights), [recepción privada](#d5-reporting) e [instrucciones vigentes para lectores](../getting-started.md#sensitive-findings). Mantener en privado identidades, informes y detalles de recuperación.

| Pregunta abierta | Qué habría que verificar antes de actuar |
| --- | --- |
| ¿Qué se podría compartir, con quién y bajo qué condiciones? | Identificar revisión exacta, destinatarios permitidos y archivos, incluidas plantillas modificadas y ejemplos. Verificar la autoridad para licenciar cada contribución bajo Apache-2.0. Resolver condiciones de terceros, atribución, cambios y obligaciones de ofrecer código fuente según el contenido real. Excluir lo pendiente o detenerse si es imprescindible. El propietario debe autorizar aparte cualquier concesión para ese alcance exacto. |
| ¿Qué versiones recibirían correcciones y a qué coste? | Especificar perfiles, versiones y fin de vida. Obtener la conformidad de titular y suplente de mantenimiento. Presupuestar tiempo periódico para recepción, parches, divulgación y revisión de accesos. Aplazar compromisos si falta cobertura o financiación. |
| ¿Llegan los informes en privado a las personas adecuadas? | Exigir autorización aparte para habilitar y probar la recepción privada en GitHub. Activar la recepción en un repositorio público puede exponer el formulario de inmediato. Preparar antes guardia y reversión. Un ensayo en otro entorno no valida el canal real. Exigir la prueba privada descrita abajo y proteger cualquier informe real durante la reversión. |
| ¿Quién podría recuperar o retirar la distribución? | Acordar custodio, límite de coste, conservación y recuperación según D3. Exigir restauración verificada de forma independiente y plan de retirada. Volver a comprobar archivos exactos, avisos y privacidad del candidato. Exigir autorización separada del propietario para finalizar evidencias y para publicar en el destino elegido. |

**¿Qué se puede hacer ahora?** Consultar el diseño público, usar Issues solo para cuestiones sin información sensible y mantener en privado los hallazgos. Conservar las evidencias históricas dentro del alcance verificado. El flujo de paquetes Linux sigue en simulación. Cada equipo debe revisar los umbrales y exclusiones de calidad optativa de su servicio.

**O5 · [Revisar los archivos fuente propuestos](#distribution-rights).** Resolver los derechos y avisos pendientes antes de solicitar una concesión. Mantener #81 aparte.

Siguen pendientes la [custodia y revisión detallada de P00](../../../implementation/TODO.md#p00--laboratory-release-custody-before-product-restructuring) y la [aceptación humana de P01](../../../implementation/TODO.md#p01--product-foundation-choreproduct-foundation). Sin cambios en M2.8, M3, confianza alojada ni GP-RC1.

<a id="d5-rights"></a>
#### D5 · ¿Qué incluiría una copia?

**Observación del 29 de diciembre de 2026.** El [repositorio](https://api.github.com/repos/tfm-goldenpath/golden-path-lab) era público con `license: null`. En [151b9082](https://github.com/tfm-goldenpath/golden-path-lab/tree/151b9082a3ae7c6fa473d2cdc35990c0becc9770) no había licencia raíz. Se pueden consultar el diseño publicado y los resultados registrados. La [visibilidad y los forks en GitHub](https://github.com/github/docs/blob/main/content/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository.md) no conceden permiso general de reutilización. Verifique antes los permisos para la copia, modificación o distribución prevista.

Esta muestra histórica corresponde a archivos versionados en esa revisión. Para la cobertura exacta consulta la [revisión O5](#distribution-rights). El [inventario](../../EN/maintainers/repository-inventory.json) asigna responsabilidades de mantenimiento. Falta verificar la titularidad y autoridad para licenciar las contribuciones. Queda pendiente una revisión jurídica completa.

| Material y fuente | Qué tendría que comprobar el mantenedor antes de compartir |
| --- | --- |
| [Entradas del motor](../../../src/consumer.mjs), [políticas](../../../implementation/policies/) y [guías](../README.md) del proyecto | Rastrear contribuciones, derechos de empleadores y ejemplos importados por separado para código y textos. Delimitar los archivos del producto. Excluir por defecto el laboratorio y el material pendiente. |
| Plantillas [Node](../../../templates/node-http/README.md) y [Java](../../../templates/java-http/README.md) | `init` copia toda la plantilla incluida la CI y genera aparte `golden-path.json`. «You own» y «are yours» describen mantenimiento. No implican cesión de derechos. Revisar expresamente plantillas, configuraciones de ejemplo y workflows. Conservar revisión original, avisos y registro de cambios incluso en una copia modificada. Revisar por separado las aportaciones del consumidor. |
| [CycloneDX 1.7](../../../implementation/schemas/cyclonedx-1.7/README.md), [lock](../../../implementation/schemas/cyclonedx-1.7/lock.json) en `4b3f5945` | Mantener el [texto Apache-2.0](../../../implementation/schemas/cyclonedx-1.7/LICENSE) junto a los esquemas y conservar los créditos. El [BOM](../../../implementation/schemas/cyclonedx-1.7/bom-1.7.schema.json) atribuye partes a TensorFlow Model Card Toolkit 0.0.2 y VerifyML 0.0.4 bajo Apache-2.0. [JSF 0.82](../../../implementation/schemas/cyclonedx-1.7/jsf-0.82.schema.json) acredita a Anders Rundgren bajo Apache-2.0. Verificar los avisos originales y por separado la procedencia y condiciones de la [enumeración SPDX](../../../implementation/schemas/cyclonedx-1.7/spdx.schema.json) hasta 3.27.0. |
| El laboratorio [L03](../../../implementation/tests/fixtures/l03/Dockerfile) copia [is-number 7.0.0](../../../implementation/tests/fixtures/l03/component-lock.json) en la imagen | Conservar el copyright de Jon Schlinkert y el [permiso MIT](../../../implementation/tests/fixtures/l03/is-number/LICENSE). Los [casos de vulnerabilidades](../../../implementation/tests/fixtures/vulnerabilities/) fijan por referencia paquetes como minimist 1.2.5. Revisar el contenido resuelto si se incluye. Cada licencia cubre solo su material. |
| [Herramientas descargadas](../../../implementation/tools.lock.json), [Node 24.22.1 / Alpine](../../../templates/node-http/service/Dockerfile) y [Maven 3.10.0 / Temurin 25.0.5+8](../../../templates/java-http/service/Dockerfile) | Separar las herramientas de construcción de las capas distribuidas. Comprobar condiciones, avisos y obligaciones de ofrecer código fuente por binario, digest base y paquete instalado del sistema. La redistribución requiere revisión propia. |
| [Lock npm](../../../implementation/tooling/package-lock.json), [POM Java](../../../templates/java-http/service/pom.xml) y [JaCoCo 0.8.16](../../../src/java-quality-toolchain.json) | Contrastar dependencias transitivas e incorporadas reales con los textos originales. Verificar Ajv 8.20.0, fast-uri 3.1.9, agente y CLI JaCoCo, JUnit Jupiter 6.1.3 y plugins Maven (incluido Surefire 3.7.0) frente a las versiones publicadas. El POM solo fija parte del grafo. Las condiciones externas siguen sin verificar. No basta con un nombre, lock, POM o SBOM. |
| [Trivy 0.74.0](../../../implementation/tests/fixtures/sbom/trivy-1.7.json) ([procedencia](../../../implementation/tests/fixtures/sbom/README.md)), [recursos congelados de la demo](../../../implementation/demo/pages-source.lock.json) y gráficos de los visores de [admisión](../../../implementation/tests/integration/admission-observations/index.html) y [redespliegue](../../../implementation/tests/integration/redeployment-view/index.html) | Preservar originales por separado. Revisar procedencia, consentimiento, marcas y privacidad de gráficos, grabaciones y registros. Excluir lo incierto. Revisar JAR, imágenes, SBOM e informes generados según su contenido real y destinatarios. Retirar datos sensibles de cualquier copia permitida. |

**Elegida para el futuro material autorizado.** [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) concede expresamente derechos de patente de los contribuyentes limitados a reivindicaciones necesarias, con extinción por determinados litigios de patentes. Al redistribuir exige adjuntar licencia, marcar cambios, mantener avisos aplicables y trasladar las atribuciones pertinentes de NOTICE cuando exista. **Alternativas históricas.** [MIT](https://opensource.org/license/mit) es más breve y exige conservar el copyright y el permiso en copias o partes sustanciales. Carece de concesión expresa de patentes. **Aplazar** evita una concesión prematura y deja pendiente la reutilización general. Ninguna opción resuelve derechos de terceros ni autoriza publicar.

<a id="distribution-rights"></a>
##### O5 · Revisar los archivos fuente propuestos

**Solo revisión interna. Distribución BLOQUEADA.** Las [reglas](../../EN/maintainers/distribution-rights.json) cubren el commit [69720615](https://github.com/tfm-goldenpath/golden-path-lab/tree/69720615ed527444c590f96aaef868a89ed31a76), árbol `657e6559e073b91f9f13b3f7f22b5cd080bbcbd2`. Las 995 rutas coinciden con el [inventario de mantenimiento](https://github.com/tfm-goldenpath/golden-path-lab/blob/69720615ed527444c590f96aaef868a89ed31a76/docs/EN/maintainers/repository-inventory.json) de esa revisión. Ni autoría, rol de mantenimiento, commit, visibilidad pública ni elección de Apache-2.0 acreditan permiso. Cualquier archivo imprescindible sin resolver bloquea el producto.

Usa el [lector](../../EN/maintainers/check_distribution_rights.py) desde la raíz de una copia de confianza en Linux con Python 3.11 o posterior y Git del sistema. Lee objetos Git locales sin ejecutar los archivos examinados ni seguir enlaces. Los ejemplos consultan el perfil fijo, Node, Java, un tercero excluido y un grupo de avisos. La comparación final normalmente devuelve **1** en este stack.

```bash
review=docs/EN/maintainers/check_distribution_rights.py
python3 -B -I -S "$review"
python3 -B -I -S "$review" --path implementation/services/quotes-node/Dockerfile
python3 -B -I -S "$review" --path templates/node-http/.github/workflows/ci.yml
python3 -B -I -S "$review" --path templates/java-http/service/pom.xml
python3 -B -I -S "$review" --path implementation/tests/fixtures/l03/is-number/LICENSE
python3 -B -I -S "$review" --group cyclonedx
python3 -B -I -S "$review" --compare "$(git rev-parse --verify HEAD)"
```

- **0** indica que el inventario fijado es coherente, la consulta es válida o el árbol comparado es idéntico. Cada fila conserva `authorization=PENDING`. Revisa modo y blob Git, perfiles de captura, grupo, tratamiento propuesto, origen y fundamento, referencias de avisos, punteros externos, rol responsable y acción.
- **1** indica que el otro árbol queda `UNREVIEWED`. Comprueba el identificador comparado y cada alta, baja o cambio de modo o contenido. Un cambio de nombre figura como baja y alta. Las rutas nuevas no heredan decisiones. Revisa también los nuevos archivos de revisión y las ediciones del inventario de mantenimiento. Ambos árboles dejan fuera los cambios sin confirmar.
- **2** indica que hay que detenerse e investigar. Revisa la ruta o el grupo exactos y el identificador completo en minúsculas del commit o árbol. Si faltan objetos, obtén aparte un clon completo de confianza. Un clon superficial sirve si están todos los objetos necesarios. El lector no sustituye objetos por archivos del directorio de trabajo y admite hasta 10 000 rutas y 32 MiB de blobs distintos por árbol. Ningún código concede derechos.

| Tratamiento | Archivos | Alcance de la revisión |
| --- | ---: | --- |
| PROPOSE | 84 | 53 archivos de motor, políticas y declaraciones, 19 de plantillas, 11 del servicio fijo y el delegador canónico de entrega. Verificar cada uno antes de incluirlo. |
| ESCALATE | 58 | 7 entradas experimentales o alojadas, 5 archivos de esquemas o licencia de terceros, 7 workflows raíz, 10 guías de usuario y 29 archivos de preparación o planificación. Resolver condiciones y alcance o retirar con seguridad y revalidar. |
| EXCLUDE | 853 | 243 enlaces de compatibilidad, una caché generada, 28 archivos de prueba incluidos los de L03, 84 de demo o visores, 64 históricos, 269 de laboratorio o pruebas, 154 documentos internos y 10 de administración. Conservar los originales. |

**Captura y copia.** La [selección del motor](../../../src/consumer.mjs) examina 85 rutas y omite el bytecode de Kyverno versionado en `__pycache__`. Las 84 entradas efectivas incluyen ambas plantillas y material escalado. Difieren de las 84 propuestas. La [captura fija](../../../src/delivery-source.mjs) añade 11 archivos de quotes-node, 7 workflows que evalúa la política e `implementation/scripts/deliver.sh` hasta **103**. Capturar workflows no autoriza ejecutarlos. Los 39 archivos auxiliares quedan fuera de la captura. Las guías, `doctor`, `setup-validation` y el planificador de actualizaciones presuponen una copia completa. Esta revisión no demuestra una compilación autónoma. Por ejemplo, `doctor` ejecuta [pruebas de entorno](../../../implementation/tests/environment/config.test.mjs) que leen `implementation/.dockerignore` y entradas de `.devcontainer/defense/` excluidas. Revisar o sustituir esas dependencias y volver a probar antes de proponer una instalación autónoma.

`init` copia 10 archivos Node o 9 Java, incluida la CI oculta y los archivos de exclusión. Genera aparte `golden-path.json`. La captura del consumidor cubre servicio, workflows y configuración generada. Deja fuera el README y el `.gitignore` raíz copiados. Mantener fijos Dockerfile y `.dockerignore`, además del POM Java. Revisar como material nuevo los cambios de fuentes, pruebas, recursos, ejemplos, workflows y configuración optativa de calidad. Respetar el lock Node sin dependencias y la estructura Java acotada. Preservar avisos originales y documentar modificaciones.

**Comprobaciones de terceros en esta revisión.** Coinciden con el lock de CycloneDX los cinco hashes de esquemas y licencia. Conservar el crédito de OWASP Foundation y los créditos incorporados [anteriores](#d5-rights). Resolver aparte la enumeración SPDX (778 identificadores). Los tres hashes de L03 coinciden con el lock local. La copia MIT queda excluida. La comparación no descargó material externo.

Los dos locks de servicio Node solo contienen sus raíces. El lock de herramientas incluye 20 paquetes además de su raíz. Revisar componentes directos, transitivos e incorporados antes de empaquetar. Separar las herramientas de construcción Maven 3.10.0 del entorno Temurin 25.0.5+8 y del JAR resultante. Verificar APT, glibc y Shadow de Noble y los paquetes BusyBox y OpenSSL de Alpine por digest de imagen. La revisión no resuelve dependencias ni inspecciona capas instaladas ni deduce condiciones externas.

**Qué resolver a continuación.** Los responsables de motor, servicio, plantillas y documentación deben rastrear contribuciones y adaptaciones, incluidos derechos de empleadores y terceros. Seguridad y herramientas deben separar las fuentes de las descargas, entradas de construcción, capas instaladas y salidas generadas. Quienes revisen derechos deben contrastar textos aplicables, créditos, modificaciones y obligaciones de ofrecer código fuente con los originales exactos. Mantener privados los documentos jurídicos y las identidades. Laboratorio y custodia deben preservar las evidencias y medios excluidos. Solo entonces plantear al propietario por separado los archivos exactos, cambios permitidos, destinatarios, propósito y destino de cualquier evaluación futura en Linux AMD64 local.

Repetir la revisión si cambian árbol, uso, destinatarios o dependencias. Actualizar reglas y referencias juntas en otra revisión. El lector comprueba las identidades Git y un SHA-256 independiente de las reglas interpretadas (claves ordenadas, JSON compacto). Las reglas no incluyen su propio hash. Las [pruebas](../../EN/maintainers/test_distribution_rights.py) cubren diferencias y sustituciones. Las comprobaciones estructurales no verifican autoría, suficiencia jurídica, correspondencia con los originales externos ni contenido real de las salidas generadas.

Ejecuta estas pruebas expresamente. La comprobación de mantenimiento de CI no las ejecuta.

```bash
python3 -B -I -S -m unittest discover -s docs/EN/maintainers -p 'test_distribution_rights.py' -v
```

**Para acreditar la suite completa exige `Ran 16 tests` y `OK` sin omisiones.** En un clon superficial sin el commit fijado, `setUpClass` omite la clase `PinnedReviewTests` completa (13 pruebas). Solo se ejecutan tres pruebas sintéticas. `OK (skipped=1)` cuenta una clase omitida y no valida el inventario real. Usa `-v` para ver el motivo. El lector devuelve 2. Repite ambos comandos en una copia de confianza que contenga localmente el commit fijado, sus árboles y blobs. Ninguna herramienta descarga objetos.

<a id="distribution-scope"></a>
##### Alcance técnico después de O5

**Solo revisión interna. Todas las rutas conservan distribución BLOCKED y autorización PENDING.** Las [propuestas](../../EN/maintainers/distribution-scope.json) cruzan las 58 rutas escaladas de O5, sin cambios, con [main tras #203](https://github.com/tfm-goldenpath/golden-path-lab/tree/0ec8b4971c233b80233a9e8459f939b58318d43a). Al pasar de 995 a 998 rutas se tratan aparte tres altas y cinco ediciones de gobernanza y documentación. Ninguna de ellas, las 84 propuestas ni los cambios posteriores reciben permisos. Las 853 exclusiones se mantienen. Una futura evaluación local en Linux AMD64 requiere aprobación separada de archivos, adaptaciones, destinatarios, propósito y condiciones.

Ejecuta el [comprobador sin conexión](../../EN/maintainers/check_distribution_scope.py) en un clon de confianza como arriba. Elige `fixed`, `node` o `java`. Revisa modo y blob Git, referencias, rol, necesidad operativa, consecuencia de retirar el archivo y prueba siguiente. Las referencias literales e importaciones estáticas entre módulos muestran dependencias. No demuestran qué se ejecuta, que la instalación esté completa ni que se cumplan las condiciones jurídicas.

```bash
scope=docs/EN/maintainers/check_distribution_scope.py
python3 -B -I -S "$scope"
python3 -B -I -S "$scope" --path src/github-attestation.mjs
python3 -B -I -S "$scope" --path .github/workflows/ci.yml
python3 -B -I -S "$scope" --path implementation/schemas/cyclonedx-1.7/LICENSE
python3 -B -I -S "$scope" --path implementation/schemas/cyclonedx-1.7/spdx.schema.json
python3 -B -I -S "$scope" --path docs/ES/java-consumer-quickstart.md
python3 -B -I -S "$scope" --path implementation/tests/environment/config.test.mjs
python3 -B -I -S "$scope" --path docs/EN/maintainers/distribution-rights.json
python3 -B -I -S "$scope" --profile node
python3 -B -I -S "$scope" --compare 0ec8b4971c233b80233a9e8459f939b58318d43a
python3 -B -I -S -m unittest discover -s docs/EN/maintainers -p 'test_distribution_scope.py' -v
python3 -B -I -S "$scope" --compare "$(git rev-parse --verify HEAD)"
```

**0** indica coherencia o el mismo árbol. **1** señala un árbol sin revisar, lo esperado para HEAD aquí. La comparación parte de #203, ignora los cambios sin confirmar y registra un cambio de nombre como baja y alta. **2** indica entradas inválidas u objetos ausentes. Usa una copia con ambos commits fijados y sus objetos locales, incluso en clones superficiales. Sin descarga automática. Ejecuta las dos suites específicas en Cloud, **16 pruebas O5 + 14 de alcance** sin omisiones. La nueva falla si faltan las revisiones. Actions ejecuta las comprobaciones generales por separado. Concilia los cambios de reglas antes de actualizar el hash independiente del alcance.

**Revisar las propuestas en bloque.** Conserva las capturas actuales. Los 84 archivos efectivos del motor incluyen 12 escalados. Las 84 propuestas O5 incluyen en su lugar 12 entradas propias del perfil fijo. Los perfiles muestran las rutas pertinentes de las 58, incluidas las opcionales. Se solapan y dejan fuera 14 archivos internos que aún usa el repositorio completo.

| Decisión | Consecuencia y comprobación necesaria |
| --- | --- |
| KEEP 7 | Seguridad debe conservar el lector común de sobres y el módulo GitHub que el [verificador](../../../src/ci-verification-gate.mjs) importa incondicionalmente. Separar la carga alojada tras probar la verificación local y los fallos alojados. Conservar los cinco archivos CycloneDX, incluida la licencia que se lee antes de filtrar los esquemas. |
| ISOLATE 12 | Cinco módulos del backend opcional siguen en la captura. Separarlos en bloque y probar migración del motor y Kyverno por defecto. Mantener internos los siete módulos del planificador opcional Node/Java hasta separar las importaciones de descubrimiento. El plan usa historial local. El inventario completo también lee observaciones experimentales excluidas. |
| RELOCATE 7 | El perfil fijo (33 pertinentes) suma 11 archivos del servicio, un delegador y siete workflows raíz hasta capturar 103. Sacar los workflows de la ubicación activa solo tras adaptar captura y Conftest juntos. Probar identidad y cobertura. Una copia activa podría ejecutarse por push, PR, programación o acción manual. |
| ADAPT 18 | Documentación debe extraer de las diez guías la ayuda pertinente para cada idioma y perfil. Herramientas debe adaptar ocho entradas de instalación. Node y Java (35 pertinentes cada uno) comparten el motor. `init` copia 10 o 9 archivos respectivamente, incluida la CI de cada plantilla para push y PR, y genera aparte `golden-path.json`. Mantener la política de workflows del consumidor y revisar las modificaciones. |
| OMIT 14 | Mantener internos los extras de edición, pruebas de entorno y automatización de mantenimiento. Sustituir primero las dependencias del repositorio completo. Retirar hoy esos archivos puede romper la instalación. |

<a id="product-preflight"></a>
##### Requisitos de producto tras #207

La [imagen de mantenimiento](../../../implementation/.devcontainer/Dockerfile) sigue copiando fuentes de Debian, versiones, instalador de herramientas, manifiestos de Codex, lock de herramientas e instalador de seguridad. La configuración inicial y doctor siguen dependiendo de pruebas del repositorio, entradas de defensa y herramientas de edición. Conservar el checkout completo para el mantenimiento.

La vía local de [preparación y comprobación](../legitimate-delivery.md#preparar-y-ejecutar) usa herramientas del host. El setup prescinde del contexto Docker y de COPY. npm recibe solo dos archivos derivados. Los nuevos `src/preflight.mjs` y `src/setup.mjs` elevan las capturas históricas del motor y del fijo de 84 y 103 a 86 y 105.

El productor existente ejecuta doctor y la [prueba interna](../../../implementation/tests/integration/product-preflight.py) antes de la entrega. Para repetirla en el entorno fijado, usa `python3 -B -I -S implementation/tests/integration/product-preflight.py`. Las proyecciones temporales conservan el commit, los árboles necesarios y solo los blobs seleccionados. Se omiten el historial y el resto del checkout. No se publica ni se entrega desde ellas. La prueba presupone las herramientas del host y no certifica una instalación independiente ni autoriza la distribución.

**Fuentes primarias.** En la revisión del lock coinciden los cinco blobs Git con los originales y los SHA-256 locales con el lock ([LICENSE](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/LICENSE), [BOM](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/bom-1.7.schema.json), [cryptography](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/cryptography-defs.schema.json), [JSF](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/jsf-0.82.schema.json), [SPDX](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/spdx.schema.json)). No apareció ningún archivo llamado NOTICE en ese árbol. Quienes revisen derechos aún deben comprobar modificaciones, avisos y créditos de OWASP, TensorFlow Model Card Toolkit, VerifyML y OpenKeyStore. El [generador](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/tools/src/main/java/org/cyclonedx/tools/SpdxXsdGenerator.java) referencia SPDX 3.27.0. Al ordenar juntos los [699 identificadores de licencia](https://github.com/spdx/license-list-data/blob/d46e94e2c78ceede1cfc63cfa0396472d2798d4c/json/licenses.json) y las [79 excepciones](https://github.com/spdx/license-list-data/blob/d46e94e2c78ceede1cfc63cfa0396472d2798d4c/json/exceptions.json) coinciden los 778 valores con la enumeración ordenada. Revisar aparte las condiciones de los datos. El lector comprueba identidades registradas sin consultar los originales externos. El propietario y quienes revisen derechos deben aclarar las contribuciones y condiciones de terceros antes de plantear una concesión.

<a id="product-scope-review"></a>
##### Revisión de producto tras #211

**Revisión interna · distribución BLOCKED · autorización PENDING.** Parte de un checkout de confianza. El [lector](../../EN/maintainers/check_product_scope.py) necesita los objetos locales de #199, #203, #207 y #211. Lee las [reglas de O5](#distribution-rights) en #203 y las [de alcance](#distribution-scope) en #207 sobre #203. La comparación nueva termina en #211. Ejecuta desde la raíz o usa la ruta absoluta del lector.

```bash
review=docs/EN/maintainers/check_product_scope.py
python3 -B -I -S "$review"
python3 -B -I -S "$review" --delta 207-211
python3 -B -I -S "$review" --path .github/workflows/experimental-envelope.yml
python3 -B -I -S "$review" --profile java
python3 -B -I -S "$review" --compare 7fe5810c0bcb25ccbb27b148976386fa519da681
python3 -B -I -S "$review" --compare "$(git rev-parse HEAD)"
```

**0** indica coherencia o el mismo árbol. **1** indica `UNREVIEWED` respecto a #211, lo esperado en este stack incluidos los ajustes de inventario. **2** indica entrada inválida, reglas alteradas u objetos ausentes. Usa el ID completo en minúsculas de un commit o árbol. La comparación ignora cambios sin commit, descompone los renombrados en baja y alta y nunca descarga objetos. La falta de un corte es un error. En Cloud ejecuta las dos suites de alcance con `python3 -B -I -S -m unittest discover -s docs/EN/maintainers -p 'test_*scope.py'` y añade las [pruebas O5](#distribution-rights). Actions comprueba otros contratos.

Lee cada intervalo por separado. `203-207` añade 3 rutas de gobernanza y modifica 5. `207-211` añade 7 y modifica 20. En ambos intervalos cambiaron los dos planes, el mapa, el inventario y el TODO. `203-211` los cuenta una sola vez y da **10 altas y 20 ediciones**. Las 30 requieren revisión expresa. Cambiaron ocho rutas con propuesta ADAPT (seis guías, Makefile y el script de entorno del mantenedor) y un workflow RELOCATE. Los nuevos bytes no heredan propuestas.

Elige `fixed`, `node` o `java`. El perfil muestra cambios relevantes para el uso o las guías. Consulta una ruta exacta para ver su captura, importaciones y tratamiento histórico cuando proceda. El motor captura ambas plantillas. Al inicializar se copian 10 archivos Node o 9 Java y se genera `golden-path.json`. La selección del consumidor recién versionado abarca 9 u 8 entradas respectivamente. Su contenido posterior puede variar.

| Propuesta | Riesgo | Próxima comprobación | Decisión pendiente del propietario |
| --- | --- | --- | --- |
| Revisar las 86 entradas comunes | Solo 72 de las 84 propuestas históricas pertenecen al motor y cambiaron cinco. | Revisar esas cinco, los dos módulos nuevos, los siete módulos escalados y los cinco originales CycloneDX con LICENSE. Conservar los imports estáticos del verificador. | ¿Qué bytes y avisos pasan a revisión de derechos? |
| Separar las entradas de política del fijo | Mover los siete workflows puede alterar su detección y Conftest. | Conciliar los 105 archivos, incluidos 11 del servicio y el wrapper. Revisar aparte el workflow del consumidor. | ¿Mantener o adaptar ese límite? |
| Acotar un ensayo en un host Linux AMD64 limpio | El runner preparado oculta supuestos de instalación, socket, red y disco. | Especificar procedencia y pruebas de fallo de cada requisito local antes de preparar el host. | ¿Autorizar ese ensayo independiente y sus límites de recursos? |

**Observado.** El [productor de #210](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53219278119/job/164814786359) comprobó doctor, setup aislado, preflight de los tres perfiles sobre proyecciones temporales, controles heredados de consumidor y limpieza en `f35c4b92d6e8`, con el árbol de #211. El [trabajo independiente de admisión](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53219278119/job/164816836650) verificó las entregas de consumidores independientes Node y Java en el runner preparado, incluidos el rollout, el digest desplegado y HTTP. La matriz fija sigue PARTIAL y F13 previo a emisión en admisión sigue NOT_EXECUTED.

**Inferido de las [fuentes del host](../../EN/maintainers/product_host.py).** Setup comprueba tres entradas versionadas y proyecta dos manifiestos npm para 19 paquetes sin `@devcontainers/cli`. Ambos modos de preflight requieren los comandos locales, incluidos Helm, Buildx de sistema para la configuración Docker privada y las API de Python 3.11+. Solo la comprobación completa verifica servidor y validadores locales. La entrega añade descargas y espacio libre por dispositivo. En frío y con un único dispositivo se prevén 12,5 GiB para fijo/Node y 18,5 GiB para Java. Java comprueba además por separado Docker, salida y temporales. Son umbrales de planificación. Mantén aparte la construcción del devcontainer, su post-create y doctor.

Si se autoriza el ensayo, se verificarían la procedencia de las herramientas, el aislamiento y la gestión de fallos en un host limpio hasta preflight en los tres perfiles. Quedan sin validar el aprovisionamiento de un host limpio y la entrega desde las proyecciones aisladas. La revisión de derechos sigue pendiente. Se mantienen [D1–D5 y O1–O5](#owner-decisions), P00/P01 y GP-RC1.

<a id="d5-reporting"></a>
#### D5 · Recepción privada y soporte

**Observación del 29 de diciembre de 2026.** La API del repositorio en GitHub devolvió `enabled: false` para la recepción privada de vulnerabilidades. No se declaran alternativa verificada, versión con soporte ni SLA. Siga las [instrucciones de manejo seguro](../getting-started.md#sensitive-findings) incluso si aparece un formulario inaccesible o sin verificar.

**D5b · Requiere autorización operativa.** El propietario debe autorizar por separado designaciones, guardia y suplencia, activación, prueba privada y reversión. Esta revisión no ha activado ninguna política ni canal ni designado responsables.

1. **Asignar guardia al canal elegido.** [GitHub Private Vulnerability Reporting](https://github.com/github/docs/blob/main/content/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository.md) facilita el triaje junto al código y depende del acceso a la cuenta, los permisos y las notificaciones. Antes de probar, obtener autorización aparte, designar responsable de seguridad y suplente, limitar destinatarios e integraciones y acordar confidencialidad, conservación, escalado y revocación.
2. **Delimitar cobertura y fin de vida.** GP-RC1 aún no se ha publicado. Considerar solo una versión y un periodo de mantenimiento expresos para los tres perfiles locales Linux AMD64 elegidos (quotes-node fijo, Node independiente y Java acotado). Publicar fechas de inicio y fin, guía de actualización y excepciones antes de comprometer parches. Excluir de parches las versiones no enumeradas o fuera de vida útil. Mantener aislados el laboratorio histórico y la admisión heredada con Kyverno. La confianza alojada, la operación en producción y los productos ajenos quedan fuera de la propuesta. Para problemas de proveedores, verificar su propio proceso privado. Compartir solo el mínimo autorizado y evaluar aparte el impacto local.
3. **Asignar tareas.** El responsable o suplente acusaría recibo con un objetivo de **cinco días hábiles** y clasificaría gravedad, exposición y versiones afectadas. El objetivo solo cubre el acuse. No hay plazo de resolución. Mantenimiento prepararía la reparación en privado y una persona independiente la revisaría. El responsable de divulgación acordaría los tiempos con informantes y proveedores afectados antes de pedir autorización para un aviso depurado. Administración de accesos revocaría permisos obsoletos o comprometidos y revisaría destinatarios de notificaciones. Todas las designaciones siguen abiertas.
4. **Probar en privado antes de anunciar · NOT_EXECUTED.** Tras obtener permiso, usar un marcador sintético inocuo y un informante designado. Un observador independiente autorizado comprueba recepción por titular y suplente, acceso restringido, ausencia en vistas públicas y notificaciones indebidas, y respuesta privada recibida por el informante. Cerrar la prueba, retirar accesos y datos temporales cuando esté permitido y comprobar las copias restantes según las reglas de conservación. La prueba no garantiza disponibilidad futura ni borra notificaciones entregadas.
5. **Detenerse ante cualquier fallo.** Suspender la recepción, retirar las instrucciones afectadas y restaurar la configuración anterior con autorización para revertir. Contener cualquier exposición, preservar en privado los registros obligatorios y repetir la prueba tras corregir. Solo tras superarla y obtener aprobación aparte se describirían alcance, vencimiento, canales verificados y alternativa en un [SECURITY.md](https://github.com/github/docs/blob/main/content/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/add-security-policy.md) raíz. Si no hay vía verificada utilizable, mantener los detalles en privado.

## Clasificación del backlog para esta versión

| Elemento | Clasificación | Límite |
| --- | --- | --- |
| Medición de calidad Node/Java existente | **Ya implementado** (#79/#80). | Solo alcance optativo local/CI acotado existente; la revisión humana de umbrales/alcance sigue separada. |
| Calidad en resultados autenticados | **Posterior a esta versión** según O2. | Las siete comprobaciones firmadas actuales no incluyen calidad. |
| Consistencia independiente SBOM↔imagen | **Posterior a esta versión**; el borrador #81 es investigación optativa previa. | No es una puerta fusionada ni garantía general de inventario; revisar antes de reutilizar. |
| Reevaluación de vulnerabilidades de imágenes desplegadas | **Posterior a esta versión**. | Necesita disparadores, antigüedad de DB, digest en ejecución y política de revocación; ya existe análisis ordinario previo a entrega. |
| [Redespliegue contextual](attestation-selection-contract.md#redeployment) | **D1 y D4 aprobadas. Aplicación sin demostrar.** | Comprobar revocación antes de cada escritura. REVERIFY con permiso vigente y expresamente reutilizable. Sin reutilización exigir REAUTHORIZE. DENY ante revocación y bloqueo ante estado desconocido. La monitorización continua sigue aplazada. |
| Admisión soportada y selección explícita | **Necesario para cerrar** GP-RC1. | M2; no basta con que una investigación tenga éxito. |
| Diagnóstico AI → borrador de PR de reparación | **Posterior a esta versión**. | Un futuro flujo optativo acotado de reparación; sin autorización de entrega AI ni tarea manual medida. |
| Políticas adicionales Kyverno y Conftest | **Posterior a esta versión**. | El propietario define los resultados esperados para cargas y excepciones. |
| Dashboard para gestores | **Posterior a esta versión**. | La presentación de defensa existente es funcionalidad del laboratorio, no un dashboard de producto verificado. |
| Licencia/canal de seguridad | **Ejecución de D5 pendiente**. | Exigir permiso verificado para el contenido exacto y recepción privada antes de distribuir. |
| Evaluación de recuperación de contexto/Serena/Repomix | **Posterior a esta versión**, optativa. | El piloto existente es INSUFFICIENT_EVIDENCE; sin adopción ni cadena de benchmarks obligatorias. |
| Custodia completa del dossier antiguo | **Decisión histórica separada**. | Conservar los registros pendientes; no es un requisito nuevo de descargar runs antiguos para M0/M1. |

## Política de conservación: material funcional y archivo histórico

M1 implementa los modos de la [matriz operativa](../legitimate-delivery.md#interpretar-conservar-y-retirar). Los workflows de campañas y alojados mantienen su propio protocolo de conservación. Aceptación de M1, confianza alojada y custodia remota requieren comprobaciones independientes.

El **material funcional** incluye SBOM, firmas/bundles, procedencia/resultados,
informes de calidad, configuración, DB de análisis y entradas necesarias para un
control en ejecución. Debe existir durante el tiempo necesario para ejecutar y
verificar todos los controles aplicables. **Archivo histórico** significa copias,
paquetes/publicaciones conservados para auditoría futura. Eliminar la conservación
posterior nunca permite omitir verificación de firma, identidad, digest, políticas,
cobertura o admisión. Desarrollo y finalización difieren en conservación, no en
semántica de autorización ni puertas aplicables.

Desarrollo conserva estado de checks en GitHub y un resumen conciso de PR/stack,
no un archivo por intento. Sin tar/ZIP rutinarios, copias persistentes de
raw/exports/snapshots/DB, descargas de artefactos, uploads de releases intermedias
ni workspace de tarea indefinido. Usar directorios temporales identificados y propios,
con propietario, máximo de bytes, plazo y recibo de limpieza declarados. Un fallo
conserva solo el diagnóstico necesario para resolverlo y después caduca. Logs y enlaces
a runs pueden desaparecer; no denominarlos evidencia histórica conservada. Si un
resultado de aceptación ya no se puede comprobar, repetir únicamente la validación
pertinente. No reconstruir recibos antiguos ni atribuirlos a otra ejecución. Un
incidente de seguridad que necesite conservación excepcional exige propuesta acotada.

<a id="comportamiento-existente-que-debe-cambiar-m1"></a>

### Conservación histórica inspeccionada en M0

| Productor/consumidor actual | Comportamiento automático o conservado | Cambio previsto |
| --- | --- | --- |
| `src/run-delivery.sh`, `src/lib/context.sh`, `src/lib/local-delivery.sh` | Salida/cleanup llama a `delivery_package`, definida en context; se conservan evidencia y paquete incluso tras fallos. | Propagar modo explícito de ciclo de vida a retirada normal y por fallo; sin archivo de desarrollo. Conservar verificación del modo final y primer fallo. |
| `implementation/scripts/lib/lab.sh`, `demo.sh` | Cleanup del laboratorio llama a `package-evidence.py` antes de retirar recursos propios; algunas operaciones de retirada suprimen fallos. | Aplicar la misma política al adaptador sin cambiar oráculos Fxx/Lxx ni propiedad; hacer visibles los fallos de limpieza del desarrollo nuevo. |
| `implementation/scripts/smoke-environment.sh` | Conserva directorios de logs/diagnóstico bajo `evidence/environment` aunque retire clúster/imagen. | Acotar y retirar las salidas de desarrollo cuando cierren los recursos dependientes. |
| `implementation/scripts/lane-a-validation.py`, `lane_a_evidence.py` | Copia paquetes/checksums, conserva DB y exports. | Desarrollo usa entradas funcionales compartidas y acotadas, sin copias persistentes; el candidato final registra las entradas necesarias reales. |
| `implementation/scripts/paired-rg.py`, herramientas de freeze de defensa/demo | Empaquetado por brazo/campaña y conservación de exports/snapshots estáticos. | Conservar workflows históricos; hacer explícitas y efímeras las ejecuciones nuevas de desarrollo. Campaña/publicación final sigue siendo una operación elegida por separado, no efecto predeterminado del desarrollo. |
| `src/quality-gate.mjs`, `src/quality-java.mjs`, plantillas de consumidor | Informes nuevos de calidad bajo evidence/raw y artefactos CI; ya existe limpieza controlada de scratch. | Conservar informes hasta verificarlos y retirarlos según el modo; no convertir NOT_EXECUTED en PASS ni borrar informes funcionales antes de tiempo. |
| `.github/workflows/ci.yml`, workflows golden-path/lane-a/paired/demo | CI compartida sube artefactos de calidad Java/Node y workflows; otros workflows conservan/publican salidas del laboratorio. | Cambiar selección/conservación del desarrollo nuevo en M1.2 sin debilitar checks obligatorios; separar operaciones explícitas finales/de campaña. M0 no edita estos workflows. |
| `src/package_evidence.py`, `src/verify_package.py`, wrappers de laboratorio/release | Ya existen empaquetado y verificación de miembros seguros/hashes. | Reutilizar para finalización; no crear otro framework de archivo. Verificar hashes no demuestra por sí solo autenticidad ni restauración correcta. |

### Archivo del candidato final

Crear el archivo auditable **solo mediante validación final real y acotada del
candidato identificado**. Conservar resultados desfavorables/incidentes que
fundamenten su aceptación o limitaciones. Incluir identidades de fuente/motor/
configuración, digests de artefactos/imágenes, versiones de políticas/umbrales,
pruebas ejecutadas/no ejecutadas, asociaciones entrada→decisión, informes originales
necesarios para auditar, objetos/identidades autenticados, errores y limitaciones.
Distinguir integridad externa/interna, verificación de firmas/identidad, verificación
remota de bytes y recuperación real; una no demuestra todas las demás.

Declarar un **nivel de auditoría** (el material conservado permite comprobar decisiones
registradas) y un **nivel de reejecución** (qué entradas/toolchains/DB/imágenes se pueden
restaurar y ejecutar realmente). Los hashes y URLs mutables/no disponibles no prometen
reproducción exacta. No incluir automáticamente cachés, node_modules, target, imágenes
Docker, DB duplicadas ni workspace completo. Incluir/referenciar entradas voluminosas
solo cuando el nivel de recuperación lo exija, deduplicando por identidad verificada.
Probar recuperación segura en un directorio nuevo acotado y repetir las comprobaciones
seleccionadas; listar un archivo no equivale a restaurarlo.

Mantener las exclusiones existentes de claves privadas, tokens, kubeconfigs y estado
privado de ejecución. Cualquier material privado indispensable para recuperación
permanece separado, mínimo, con acceso controlado y temporal, propietario y caducidad;
nunca se sube automáticamente como parte del paquete auditable.

Publicar exige destino/autoridad explícitos. Verificar bytes remotos y comprobaciones
de confianza/recuperación aplicables antes de declarar custodia completa o borrar
copias de trabajo. Si falla el upload, conservar temporalmente la única copia local
necesaria para recuperar, registrar propietario/tamaño/plazo e informar de custodia
incompleta. Un upload fallido no es una release correcta y los resúmenes de desarrollo
no pueden reconstruirla.

## Recursos, limpieza y recuperación tras interrupción

Presupuesto: **4 vCPU, 16 GiB RAM, 32 GB de disco**, un laboratorio pesado y como
máximo dos workers auxiliares cuando haya capacidad. M0 observó 5 CPU lógicas, pero
cuota cgroup de 4, límite de memoria de 32 GiB y filesystem del workspace de 63 GiB
con unos 58 GiB libres. Es una observación fechada, no un derecho adquirido ni una
suposición para futuras tareas.

Antes de cada fase pesada, inspeccionar cgroup/memoria disponible, bytes libres y
filesystems reales de Docker/workspace; calcular crecimiento máximo de construcción,
análisis y paquete. Conservar los preflights existentes: entrega local reserva
3 GiB más crecimiento; prevé 0,5 GiB para evidencia, 5 GiB de Docker para Node o
7 GiB para Java, y 2 GiB para cada snapshot/caché de análisis en Node o 4 GiB en
Java en los checkpoints aplicables. La entrega local acumula los márgenes por
dispositivo. Véanse los [ejemplos de capacidad](../legitimate-delivery.md#preparar-y-ejecutar).
El preflight de producto comprueba solo los requisitos previos. El helper de release
conserva también 10 000 inodos libres además del crecimiento previsto. Los límites
de calidad y carril siguen siendo obligatorios. No reducir puertas para forzar un
PASS. Evitar DB/contextos duplicados y no inferir capacidad de una suscripción GitHub.

La [guía operativa](../legitimate-delivery.md#interpretar-conservar-y-retirar) define los límites implementados de trabajo, datos, tiempo y diagnóstico. Calcula el crecimiento de Docker y el escáner en el filesystem real antes de una ejecución pesada. Un host detenido puede conservar diagnósticos pendientes hasta que la recuperación sea segura. La retención de logs depende de la configuración de GitHub. M1 no genera artefactos en el CI ordinario ni modifica los ajustes del repositorio. La publicación y el plazo propuesto de siete días para su recuperación quedan fuera de M1.

La limpieza forma parte de la ejecución: registrar IDs inmutables de recursos e
identidad de run, cerrar y recoger procesos dependientes antes de borrar directorios
y proteger runs activos mediante comprobación de propiedad/actividad. No seguir
enlaces al recolectar/borrar, recorrer fuera de la raíz propia, retirar archivos de
otro run ni usar Docker prune global. Acotar stdout/stderr, bytes y tiempo de
recolección. Ante interrupción, reconciliar recibos propios con recursos reales y
retirar con seguridad; no reanudar etapas protegidas desde estado antiguo cuando
el contrato exija entrega nueva. La limpieza idempotente no debe sobrescribir el
primer diagnóstico útil ni convertir colección, verificación o retirada incompleta
en PASS. Informar por separado del resultado funcional y de limpieza.
Algunas rutas actuales de borrado del laboratorio suprimen fallos con `|| true`;
M1 debe reflejar honestamente la retirada en los runs nuevos de desarrollo, no
limitarse a documentar éxito.

La idoneidad cloud es un requisito previo. En particular, el supervisor de calidad
Node necesita `/proc/self/task/<pid>/children`; un kernel sin `CONFIG_PROC_CHILDREN`
no permite validar esa ruta ni dentro de un contenedor que comparta dicho kernel.
Comprobar herramientas, Docker, acceso proxy/CA y esa capacidad antes de elegir
runner. Una integración no soportada se ejecuta en Actions/otro runner apropiado,
con alcance y permisos explícitos; una prueba omitida/no ejecutada no es válida.
Sin secretos en resúmenes ni configuración.

## Validación por cambio y comprobaciones M0

| Cambio | Comprobación obligatoria de corrección, acotada al comportamiento afectado |
| --- | --- |
| Documentación/M0 | Coherencia AGENTS/CONTRIBUTING, inventario exacto de responsabilidades y fixtures existentes, enlaces/anclas relativos, paridad EN/ES, revisión de comandos/Make en seco, `git diff --check`. Sin laboratorio ni paquetes de runs reales. |
| Servicio/API | Pruebas existentes de servicio/unidad; HTTP real e imagen de runtime fijada si cambia comportamiento de ejecución. |
| Runner de calidad | Pruebas unitarias Node/Java pertinentes y casos reales acotados del adaptador afectado; umbrales, ausencia de opt-in, errores, salidas inseguras y retirada de procesos. Sin relajar aserciones. |
| Ciclo de evidencia/M1 | Fixtures sintéticos normales/de fallo/interrupción/limpieza y compatibilidad; después, el menor flujo real del alcance que demuestre controles iguales y ausencia de archivo de desarrollo. Finalización prueba por separado paquete/recuperación y fallo de publicación sin release real no aprobada. |
| Contratos/políticas/admisión/M2 | Pruebas unitarias/de contrato, políticas Rego/Kyverno independientes y criptografía real offline según proceda; admisión real de imagen exacta y casos de confianza local/alojada exigidos por el contrato aprobado. Los mocks no demuestran admisión. |
| Candidato/M3 | Matriz final nueva sobre fuente/motor/configuración identificados, perfiles acotados y admisión aprobada; integridad/autenticidad/recuperación del paquete y custodia autorizada verificada. Conservar observaciones finales desfavorables y todos los límites NOT_EXECUTED. |

Para M0, desde la raíz del repositorio, añadir al índice solo documentación nueva
e inventario intencionados antes de comprobar las rutas versionadas exactas:

```bash
python3 docs/EN/maintainers/check_inventory.py
python3 -m unittest discover -s docs/EN/maintainers -p 'test_inventory.py'
python3 docs/EN/maintainers/check_inventory.py --summary
python3 -m unittest discover -s implementation/tests/defense_demo -p 'test_documentation.py'
make -C implementation --dry-run doctor test smoke-env
git diff --check
git diff --cached --check
```

Comprobar también enlaces/anclas Markdown cambiados y definiciones de comandos sin
ejecutar comandos de laboratorio referenciados. No añadir una prueba que compruebe
literalmente el texto del plan. Durante M0, los checks de push y PR ejecutaban
suites más amplias y subían artefactos automáticamente. La PR #83 registra la
revisión evaluada y los resultados. Sus comprobaciones locales de planificación
no generaron archivos de ejecución. El flujo de desarrollo de M1 registra el
commit, los checks y el diagnóstico en Actions y retira los informes temporales.

La versión fijada de Conftest puede informar de cero éxitos cuando emite varias
denegaciones. M1 comprueba la entrada, los contadores del evaluador, la imagen y
el SBOM originales y todos los hallazgos bloqueantes antes de clasificar el rechazo.
Una evaluación incompleta sigue siendo un error operativo. La [revisión del stack](https://github.com/tfm-goldenpath/golden-path-lab/pull/86)
identifica las revisiones ejecutadas en los ensayos reales negativo y positivo.

## Iniciar o continuar en una tarea cloud nueva

1. Leer `AGENTS.md`, `CONTRIBUTING.md`, este plan, TODO actual y decisiones enlazadas.
   Leer el resultado de PR/revisión del stack aceptado; si no está disponible,
   su aceptación sigue pendiente. No depender de chat anterior, archivos ignorados
   ni un Codespace antiguo.
2. Inspeccionar estado Git y remotos, preservar cambios ajenos, actualizar main y
   reconciliar PRs fusionadas/abiertas. Usar el checkout cloud aislado existente;
   no crear worktree salvo petición. Usar rama/base de dependencia aprobada, no el
   SHA histórico del documento. Nunca resetear cambios ni commits locales ajenos.
3. Confirmar alcance/criterios de aceptación, pins existentes, capacidad real y
   capacidades del runner. Usar comandos de instalación soportados sin desactivar
   verificación; inspeccionar solo presencia de credenciales y usar primero la
   autenticación GitHub HTTPS inyectada.
4. Usa las entradas de desarrollo admitidas para el trabajo rutinario. Solo una validación final de un candidato revisado pasa al finalizador explícito. Revisa los workflows históricos de campaña antes de invocarlos.
5. Registrar resumen conciso de PR y propiedad/caducidad de temporales; usar estado
   GitHub/enlaces a runs, no logs versionados por intento. Resolver problemas técnicos
   dentro del alcance. Tras interrupción, inspeccionar recursos vivos propios antes
   de limpiar/reintentar.
6. Al cerrar el stack, actualizar plan/TODO, resumir diff acumulado y candidato exacto
   probado, checks no ejecutados, limpieza y decisiones. Preparar instrucción de
   entrada del stack siguiente y esperar revisión humana.
