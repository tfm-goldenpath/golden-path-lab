# ADR: selección explícita de la autorización de entrega

**Criterios de producto aprobados el [29 de diciembre de 2026](cloud-execution-plan.md#owner-decisions).** R=B y D4=A exigen esperar una solución oficial de admisión con mantenimiento que pueda hacer cumplir la selección exacta. La implementación y la adopción de CEL siguen bloqueadas. El voto no concede permisos de despliegue ni acepta ninguna implementación.

**D1a=A.** Para cada digest de imagen, seleccionar por separado el SHA-256 de los bytes originales de cada declaración autenticada de sign/v1, SBOM CycloneDX, procedencia SLSA y resultados de verificación. Vincular cada una a su representación firmada original, firma, bundle y contexto aprobado. Ni el JSON serializado de nuevo ni el digest del envoltorio sustituyen esa identidad. El orden del registro, la fecha y un PASS ajeno no invalidan el veredicto seleccionado. Rechazar un FAIL seleccionado, una ausencia demostrada o una discrepancia. Las entradas inaccesibles o los vínculos de confianza contradictorios bloquean la verificación por error. Cambiar la selección exige otra autorización.

ADR original · **30 de octubre de 2026** · `design/attestation-selection-contract`.
El [ADR canónico en inglés](../../EN/maintainers/attestation-selection-contract.md)
contiene la tabla completa de decisiones, funciones oficiales, hashes, pruebas y
plan. Esta explicación mantiene el mismo alcance; no modifica el contrato activo.

Seguimiento del **1 de noviembre de 2026**: la [prueba de viabilidad oficial](admission-selection-feasibility.md)
cierra Kyverno 1.19.2 y policy-controller 0.15.1 como **NO_GO para los cuatro hashes**.
La alternativa por digest de sobre se ejecutó con firmas reales y no conserva la
identidad de declaración. No hubo nueva admisión ni ejecución alojada. En aquel
momento seguían pendientes la aprobación y la implementación. Las
observaciones fechadas siguientes conservan su procedencia original.

<a id="redeployment"></a>
<a id="m27--redespliegue-propuesto"></a>
## M2.7 · Redespliegue vinculado al contexto

**D1b=B.** La reutilización exige un permiso explícitamente reutilizable, vigente y sin revocar. Volver a verificar de forma independiente las pruebas exactas y todo el contexto en cada solicitud. Denegar los permisos revocados y bloquear si se desconoce su estado. Un actor comprometido aún podría provocar reinicios repetidos o consumir recursos dentro del ámbito autorizado. Limitar privilegios y réplicas, auditar cada intento y exigir un permiso nuevo ante cualquier cambio de contexto. La instalación única queda aplazada.

Los tres modelos requieren digest, cuatro originales autenticados, política vigente, actor y destino permitidos y plantilla segura. El mínimo está en [GP01–35](../../../implementation/docs/ES/delivery-contracts.md#product-baseline). Mantener verificación directa y separación entre productor, verificador y desplegador. Ninguna combinación evaluada acredita todas las garantías en admisión soportada.

| Modelo | Reutilización y auditoría | Confianza y revocación | Operación, disponibilidad y recuperación |
| --- | --- | --- | --- |
| artifact-based | Reutilizar pruebas por digest con comprobaciones independientes en cada solicitud. Traza débil del vínculo al contexto. | Verificar claves y origen vigentes. Un permiso de artefacto demasiado amplio puede cruzar contextos admitidos. | Coste bajo. GitOps sencillo y poca configuración por equipo. Recuperar registro, claves y política. |
| context-bound | Proteger el ámbito indicado abajo y registrar cada entrega e intento por separado. | El administrador fija el ámbito y el verificador exige estado actual. Renovar ante cambios. Proteger las revisiones y controlar la caché. | Coste medio. GitOps puede reconciliar estado aprobado. Cada equipo define destinos. Recuperar contexto confiable y reconciliar UID antes de escribir. |
| single-installation | Cada instalación necesita una decisión única y registro duradero de consumo. Distinguir persistencia de reintento. | Separar emisión, revocación y coordinación. Proteger claves y cerrar escrituras ya admitidas. | Coste alto. Afecta reintentos de GitOps. Sin coordinación disponible se bloquea. Restaurar historial consistente. [M2.6](#delivery-authorization-v1) sigue en NO_GO para las configuraciones revisadas. |

### ¿Qué identidad cambia?

| Registro protegido | Significado |
| --- | --- |
| `authorizationId` | Identifica el permiso. Vincular consumidor, repositorio y commit de origen, motor de confianza y configuración, repositorio y digest de imagen, identidades de las cuatro declaraciones autenticadas seleccionadas, entorno, clúster, identidades de namespace y carga, cuenta de servicio, actor o controlador, revisiones de política y confianza, operaciones permitidas, permiso expreso de reutilización, vigencia y revocación. |
| `deliveryId` | Identifica un despliegue o redespliegue explícito bajo un permiso. Un reintento técnico conserva entrega e intención. |
| `attemptId` | Identifica una ejecución. Asignar un valor nuevo en cada intento, incluidos los reintentos. |

Solo una autoridad de confianza puede permitir reutilizar el permiso entre entregas. Consultar el registro protegido de forma independiente y contrastar todo su ámbito con la solicitud real y la carga prevista. Aportar identificadores coincidentes no concede derechos. Cambiar el ámbito o recrear el objeto exige otra decisión protegida. Renovar las pruebas firmadas afectadas si cambian sus vínculos, incluso para el mismo digest. El [estudio histórico de instalación única](#delivery-authorization-v1) conserva su NO_GO original.

Por ejemplo, tras un timeout reconciliar la entrega D7 con permiso A1 antes de reintentar como T2. El redespliegue intencionado D8 puede usar A1 con REVERIFY solo si A1 autoriza expresamente reutilizarlo. Un cambio de configuración D9 y una reversión D10 exigen cada uno REAUTHORIZE según la política actual. Si se revoca A1 tras el éxito de D7, denegar cualquier uso posterior de A1.

### Decisiones por operación

`bin/deliver local` prepara una entrega nueva. La tabla conserva el modelo de M2.7 y la cobertura durante el ensayo, incluidas las comprobaciones parciales en otras vías. La etiqueta `PROPOSED` del caso 21 sigue describiendo el control modelado. El voto aprobó los límites de antigüedad sin demostrar su aplicación. API = API server y coordinador, K8s = controladores y admisión, Policy = administrador de política, Verifier = verificador independiente, Trust = responsable de confianza y Security = operaciones de seguridad.

Sin datos fiables, OPERATIONAL_ERROR bloquea la escritura. Un incumplimiento confirmado exige DENY. OWNER_DECISION_REQUIRED bloquea cuando falta una regla aprobada. REAUTHORIZE incluye REVERIFY y una nueva decisión de contexto. REVERIFY exige releer las pruebas exactas, política, confianza, vigencia de análisis y permisos efectivos. Solo ALLOW tras superar todos los controles aplicables. NOT_APPLICABLE indica que el reinicio no genera otra admisión. Un timeout nunca demuestra denegación.

Los 28 casos incluyen tres subcasos adicionales (8a, 18a y 24a). Una revocación o infracción confirmada prevalece sobre la renovación. Contrastar el contexto previsto en cada REVERIFY.

| # | Caso | Autoridad | Propuesta | Estado | Condición y límite actual |
| --- | --- | --- | --- | --- | --- |
| 1 | Reintento por timeout | API | REVERIFY | PARTIAL | Consultar estado e intención antes de repetir. Sin reanudación |
| 2 | Respuesta del API perdida | API | REVERIFY | PARTIAL | Contrastar intención, plantilla, UID, generación y digest. Observar si coincide sin reaplicar. Sin intención duradera |
| 3 | Reconciliación de Deployment | K8s | ALLOW | PARTIAL | Exigir revisión aprobada intacta y controlador. Reconciliación ordinaria sin registro de revisiones |
| 4 | ReplicaSet y Pods nuevos | K8s | ALLOW | PARTIAL | Autenticar controlador y cadena viva, comprobar Pod final. E observa ascendencia aparte |
| 5 | Reinicio del contenedor | K8s | NOT_APPLICABLE | IMPLEMENTED | Mismo Pod e imagen fijada. Reiniciar proceso no genera admisión |
| 6 | Sustitución de Pod fallido | K8s | ALLOW | PARTIAL | Exigir padre vigente y plantilla autorizada. Hay admisión del Pod sin decisión protegida de linaje |
| 7 | Escalado horizontal | K8s | REAUTHORIZE | PARTIAL | Exigir actor y límites aprobados. Sin permiso scale del desplegador, UPDATE del Deployment puede cambiar réplicas |
| 8 | Mismo digest y contexto, permiso reutilizable | API | REVERIFY | NOT_IMPLEMENTED | Otro deliveryId y mismo authorizationId válido. Sin comando de redespliegue ni prueba de rollout sin cambios |
| 8a | Sin permiso reutilizable | Policy | REAUTHORIZE | NOT_IMPLEMENTED | Otro deliveryId exige otro permiso incluso para el mismo digest |
| 9 | Cambio de configuración o fuente del consumidor | Policy | REAUTHORIZE | PARTIAL | Vincular commit y plantilla nuevos. Hash del consumidor comprobado en entrega nueva |
| 10 | Otro namespace | Policy | REAUTHORIZE | PARTIAL | Exigir destino protegido y UID vivo. Las reglas usan nombre |
| 11 | Otro clúster | Policy | REAUTHORIZE | NOT_IMPLEMENTED | Verificar identidad aprovisionada y confianza propias. Kind local desechable |
| 12 | Otra cuenta de servicio | Policy | REAUTHORIZE | PARTIAL | Comprobar UID y permisos efectivos. Restringir montaje de token no vincula identidad |
| 13 | Otro repositorio de imagen | Policy | REAUTHORIZE | PARTIAL | Exigir repositorio aprobado y sus evidencias. La regla actual rechaza imágenes fuera del ámbito |
| 14 | Otro digest | Verifier | REAUTHORIZE | PARTIAL | Exigir análisis y cuatro evidencias propios. Existe en builds nuevos. L01 prueba sustitución aparte |
| 15 | Recrear Deployment por nombre | API | REAUTHORIZE | NOT_IMPLEMENTED | Nueva instancia aunque coincidan bytes. Sin autorización por UID previo |
| 16 | Recrear namespace | Policy | REAUTHORIZE | NOT_IMPLEMENTED | El UID nuevo invalida el contexto. Sin control continuo de identidad |
| 17 | Reversión | Policy | REAUTHORIZE | NOT_IMPLEMENTED | Aplicar reglas vigentes a digest, origen, configuración y confianza previos. Sin comando de reversión |
| 18 | Clave de firma revocada | Trust | DENY | PARTIAL | Denegar pruebas afectadas y obtener otras fiables. Se comprueban claves fijadas sin revocación en vivo |
| 18a | Autorización revocada | Trust | DENY | NOT_IMPLEMENTED | Un éxito anterior no concede excepciones |
| 19 | Política modificada | Policy | REAUTHORIZE | PARTIAL | Reevaluar contra la revisión nueva. La puerta exige su propia versión |
| 20 | Nuevo hallazgo CRITICAL | Security | REVERIFY | NOT_IMPLEMENTED | Reanalizar antes de reutilizar. Si se confirma, bloquea según regla actual. Sin monitor de Pods vivos |
| 21 | BD Trivy o análisis caducados | Security | REVERIFY | PROPOSED | Actualizar y volver a analizar antes de continuar. Si cambia la selección, exigir REAUTHORIZE |
| 22 | Evidencia ausente o corrupta | Verifier | DENY | PARTIAL | Probar ausencia con inventario completo o discrepancia verificada. Existen comprobaciones en entrega nueva |
| 23 | Registro inaccesible | Verifier | OPERATIONAL_ERROR | PARTIAL | No inferir ausencia. Reintentar tras recuperar acceso autenticado. E ensaya caída |
| 24 | Caché de autorización antigua | Trust | REVERIFY | PARTIAL | Descartar entradas antiguas y exigir datos vigentes. Caché histórica de verificación de imagen desactivada |
| 24a | Estado de autorización desconocido | Trust | OPERATIONAL_ERROR | NOT_IMPLEMENTED | Bloquear hasta conocer el ámbito y estado de revocación actuales |
| 25 | Verificador de admisión caído | K8s | OPERATIONAL_ERROR | PARTIAL | Detener escrituras hasta recuperar. Webhook cerrado ante fallos sin garantía de disponibilidad |
| 26 | Cambio de actor o permisos | API | REAUTHORIZE | PARTIAL | Comprobar RBAC efectivo en cada operación. DENY si pierde permisos. Sin vinculación a la revisión de permisos |
| 27 | Mutación de plantilla por webhook | Policy | DENY | PARTIAL | Denegar cambios sin aprobar tras valores predeterminados. Reglas parciales sobre campos |
| 28 | Imagen init o sidecar adicional | Verifier | DENY | PARTIAL | Denegar hasta aprobar su vínculo, pruebas y ejecución. Falta igualdad completa de plantilla |

<a id="redeployment-view"></a>
### ¿Podemos volver a desplegar esta imagen?

Desde la raíz del repositorio, usa la versión fijada de Node. No necesitas
instalar nada ni iniciar el clúster.

```bash
node implementation/tests/integration/redeployment-view.mjs
```

Abre la dirección local que aparece en la terminal en un navegador de la misma
máquina. Elige la operación por ID, nombre, familia o resultado actual.
**Comparar** ofrece parejas guiadas y permite elegir un segundo caso. Lee
primero el siguiente paso, quién debe actuar y si hace falta otro permiso.
Despliega la decisión para ver los bloqueantes o GP28 para consultar el análisis
de la referencia original. Si cambia el repositorio, la nueva referencia
requiere su propia verificación aunque el digest coincida.

Prueba estas comparaciones desde el menú o añade el fragmento a la dirección
local. Al recargar o volver atrás se conservan los casos y el idioma.

- `#case=8&compare=8a&lang=es` · Solo el permiso reutilizable permite volver
  a verificar para otra entrega. El de una sola entrega exige otro permiso.
- `#case=20&compare=21&lang=es` · Un hallazgo crítico confirmado bloquea la
  próxima escritura. Una base caducada exige actualizar y repetir el análisis.
  Ninguna acción detiene un contenedor en ejecución.

Los 31 casos son sintéticos e independientes de los 20 escenarios Fxx/Lxx.
Ni siquiera `ALLOW` concede permiso. D2b aprueba ambos límites de 24 h.
El de 12 h es ilustrativo. La vista funciona en memoria, sin leer informes
reales ni realizar admisiones. Ciérrala con **Ctrl+C**. Al reiniciarla, usa
el fragmento con la nueva dirección que imprima.

<a id="redeployment-exercise"></a>
### Antes de repetir una entrega · ensayo sin red de GP26, GP27 y GP33

Ejecuta este ejemplo sintético desde la raíz con la versión fijada de Node.
Funciona sin registro, credenciales, clúster ni ficheros de salida.

```bash
node implementation/tests/integration/redeployment-decisions.mjs
```

**Lee primero la última línea JSON.** Debe indicar `"modeled":31`,
`"admissions":0` y `"write":false`. La salida 0 indica que las 28 operaciones y
los subcasos 8a, 18a y 24a coincidieron con las
[expectativas del modelo](../../../implementation/tests/unit/support/redeployment-matrix.mjs).
La salida 1 indica un fallo del ensayo. Ninguna concede permiso.

* **Operaciones** consulta el estado real tras agotar el tiempo en D7/T1.
  Si sigue intacto el estado anterior, vuelve a verificar antes de considerar
  T2 sobre D7. Si D7 ya coincide, observa sin repetir la escritura. Reconcilia
  primero cualquier UID, generación, digest o plantilla inesperados. El reinicio
  de un proceso en el mismo Pod nunca genera una solicitud de admisión
  (`NOT_APPLICABLE`). Ante una clave revocada o un hallazgo grave, `STOP`
  afecta solo a una escritura futura. El riesgo sigue visible y el ensayo
  no impide que se reinicie el proceso.
* **Seguridad (D1)** comprueba el contexto autorizado para los cuatro
  originales seleccionados. D8 exige permiso explícito en A1 y nuevas
  verificaciones. Si falta la regla, decide el propietario. D9 cambia la
  configuración y D10 revierte una versión. Ambas requieren nueva autorización.
  Una revocación o rechazo confirmado detiene la reutilización incluso ante un
  fallo independiente. Una consulta incompleta no demuestra ausencia.
* **Producto (D2)** comprueba ambos límites y los motivos de revisión anticipada.
  En [GP28](#gp28), un aviso exige reevaluar. Un HIGH o CRITICAL confirmado
  detiene la operación. Un análisis favorable posterior no cierra un incidente
  ni concede autoridad. Comprueba el SBOM original y la BD utilizada.
* **Plataforma y seguridad (D4)** deben verificar identidad, derechos efectivos,
  revocación, disponibilidad y caché. Descarta las entradas caducadas.
  Investiga cualquier fallo de confianza o verificación antes de escribir.

Para la misma BD, publicación ≤ inicio ≤ fin. En un mismo instante la BD tiene
al menos la edad del análisis. Con ambos límites aprobados e inclusivos de
86.400 segundos, el análisis nunca vence primero. Aquí la BD caduca el 2 de
enero a las 08:00:01Z y el análisis a las 09:00:01Z. Si coinciden las fechas,
caducan juntos. Con una ventana **ilustrativa** de 12 horas para el análisis,
este vence primero el 1 de enero a las 21:00:01Z. Exigir otra BD más reciente
mantiene intacta la antigüedad de la utilizada.

El [evaluador](../../../implementation/tests/unit/support/redeployment.mjs)
separa propuesta, decisión actual, impedimentos, siguiente acción y necesidad
de renovar la autorización. Incluso `ALLOW` es una comparación sintética.
Se presuponen observaciones independientes, identificadores opacos para
declaraciones y bundles y un historial acotado en memoria. Quedan fuera la
equivalencia con Kubernetes y el control duradero de uso único (GP34).
El comando vigente sigue preparando una entrega nueva. Persisten los límites
de M2.6 y la selección exacta en admisión sigue pendiente.

### Vulnerabilidades posteriores

Para reutilizar, exigir la decisión original, SBOM y revisión de BD bajo custodia aprobada. Sin originales verificables repetir la entrega. El desarrollo sigue siendo efímero. Antes de reutilizar, cotejar la antigüedad del análisis y de la BD con límites aprobados. Si cambian las entradas, surge un aviso o falta vigencia, volver a analizar el digest exacto con BD actual y verificar el vínculo del SBOM. Obtener otro resultado autenticado si cambia la decisión o su fundamento. No sobrescribir informes ni sustituir automáticamente la selección por el último PASS.

Para cargas vivas, [Trivy Operator](https://github.com/aquasecurity/trivy-operator) permitiría detección continua con permisos, informes y coste en el clúster. Un análisis programado externo reduciría privilegios internos a cambio de mantener un inventario fiable de digests desplegados. Evaluar soporte y exposición de informes antes de elegir. Ambas vías quedan fuera de GP-RC1 y sin ejecutar. Operaciones validaría alcance, notificaría y prepararía una imagen corregida. El responsable de confianza decidiría revocación y contención. No borrar cargas automáticamente. HIGH y CRITICAL siguen bloqueando la reutilización. No se conceden excepciones. Quedan por fijar los objetivos de disponibilidad y las responsabilidades operativas.

<a id="gp28"></a>
#### Ensayo offline GP28 · un hallazgo nuevo en la imagen de ayer

**Investigación sintética de GP28 y de la vigencia en GP26.** Desde la raíz
del repositorio, con Node, los paquetes de validación y Conftest ya disponibles
en sus versiones fijadas, ejecuta

```bash
node implementation/tests/integration/deployed-image-reassessment.mjs
```

El ensayo valida CycloneDX 1.7 con el esquema oficial, aplica el control de
digest de ejecución a un Pod listo simulado y ejecuta Conftest 0.71.1 sobre
JSON generado de Trivy 0.76.1 por entrada estándar. Imagen, permiso previo,
inventario, reloj, BD y análisis son sintéticos. Se procesan en memoria.
Salir con código cero significa que se observó la respuesta esperada. La
última línea JSON carece de autoridad para desplegar, revocar o retirar cargas.

| Cronología sintética UTC | Qué ha cambiado | Respuesta |
| --- | --- | --- |
| 1 de enero de 2026 · 09:00 | Fin del análisis con la BD de las 08:00. Decisión previa a las 09:05. | `NO_BLOCKER_OBSERVED` dentro de esta cobertura |
| 2 de enero · 06:55 | Aviso aplicable, seguido de una BD a las 07:00. Ambos plazos originales siguen vigentes. | `REFRESH_AND_RESCAN` |
| 2 de enero · 07:02 | Mismo manifiesto y SBOM. La nueva BD revela `SYNTHETIC-001` en `demo@1.0.0`, HIGH sin corrección indicada. | `TRIAGE` y `HOLD_RISK` |

**¿Cuándo deja de servir el análisis anterior?** Usa un reloj fiable al verificar
y compara cada edad por separado con el [límite D2b](cloud-execution-plan.md#owner-decisions).
El límite incluye exactamente 86.400 segundos. El 2 de enero la BD original
caduca a las 08:00:01Z y el análisis a las 09:00:01Z. Usa `UpdatedAt` del
publicador de la BD principal v2 y el fin del análisis de ese digest.
La caché, la descarga, la publicación del informe y la emisión del permiso
no reinician los relojes. La BD de identificación Java es independiente y
queda fuera. Solo se admiten segundos enteros en `YYYY-MM-DDTHH:mm:ssZ`.
Las fechas desconocidas, inválidas, futuras o desordenadas
bloquean el uso. Una revisión de seguridad, política o BD exige reevaluar
incluso antes. Ante un aviso aplicable el ensayo exige una BD y un inicio
del análisis posteriores al aviso.

| Observación en orden de prioridad | Operaciones | Antes de volver a desplegar |
| --- | --- | --- |
| HIGH o CRITICAL confirmado, incluso sin reparación | Revisar la exposición con el responsable y preparar una imagen corregida | Bloquear la reutilización, analizar el nuevo digest y obtener una decisión autenticada nueva |
| Análisis ausente, fallido, sin ejecutar o incoherente | Investigar disponibilidad, asociación y cobertura. Conservar el intento fallido. | Bloquear, recuperar insumos fiables y reintentar por separado |
| Caducidad o cambio de insumos | Actualizar la BD y reanalizar el digest exacto en ejecución con su SBOM original | Renovar la autorización si cambia la decisión o su fundamento |
| Vigente sin bloqueos observados | Revisar incertidumbres, incluida UNKNOWN | Reverificar las cuatro pruebas, contexto, confianza y permiso expreso de reutilización según D1 |

Solo se comparan los mismos objetivos Alpine y Node. La comparación usa
clase, tipo, objetivo, vulnerabilidad, paquete y versión
instalada. Las filas idénticas cuentan una vez. Los conflictos invalidan el
intento. Los cambios desde o hacia UNKNOWN son reclasificaciones. Una bajada
de severidad o una fila ausente no resuelven el incidente. La primera detección
no fecha la publicación. Un recibo dañado marca `DISCONTINUOUS`. Los hallazgos
graves posteriores verificables por separado siguen visibles para evaluación
humana. Se omiten comparaciones a través del hueco y el bloqueo permanece
aunque un análisis posterior salga limpio. Un error del escáner y un intento
sin ejecutar carecen de resultado de política. Ninguno equivale a observar
cero hallazgos.

El [evaluador de prueba](../../../implementation/tests/unit/support/reassessment.mjs)
comprueba un solo manifiesto Node/Alpine Linux AMD64, el digest de su configuración
y la referencia exacta en ejecución. Excluye índices. El anclaje sintético fija
sujeto, contexto, cobertura y hashes ordenados de recibos aparte de los informes.
Un verificador autorizado necesitaría originales, reloj y revisiones autenticados,
inventario de cargas y correspondencias entre imágenes. Quedan por definir
fuentes de avisos, responsables, frecuencia, costes, contención, aprobación y
retirada. La monitorización de producción sigue POST_RC1. Nunca borrar Pods
automáticamente.

<a id="delivery-authorization-v1"></a>
## Propuesta M2.6 · delivery-authorization/v1 · 16 de diciembre de 2026

**Diseño histórico de instalación única.** La [puerta A](immutable-envelope-authorization.md#m26) no encontró una vía de despliegue válida. La propuesta estudió delegar la verificación de los originales. Un emisor comprometido podría autorizar un resultado falso aunque Kubernetes comprobara perfectamente la firma. La [votación posterior](cloud-execution-plan.md#owner-decisions) aplaza la instalación única y mantiene la verificación directa de los objetos seleccionados en admisión.

```mermaid
flowchart LR
    C[Commits de fuente y motor] --> P[Productor de evidencias]
    P -->|Cuatro originales por imagen| V[Verificador independiente]
    V -->|Decisión autenticada| I[Emisor]
    I -->|Permiso firmado| S[Estado protegido de entrega]
    R[Autoridad de revocación] --> S
    D[Desplegador] -->|Deployment| A[Verificador de admisión]
    S -->|Permiso y época vigentes| A
    T[Administrador de políticas] -->|Confianza y reglas| A
    A -->|Aceptación| W[Política de ejecución]
    W -->|Aceptación| K[Persistencia del API]
    K -->|UID y revisión observados| S
    K -->|Solicitudes de controladores para ReplicaSets y Pods| A
```

El diagrama expresa requisitos. Ambas comprobaciones son obligatorias con independencia del orden de los webhooks. La observación de persistencia requiere reconciliación confiable, pendiente de demostrar.

### Permisos mínimos e impacto de un compromiso

| Identidad | Acceso necesario | Riesgo y respuesta |
| --- | --- | --- |
| Productor | Construir y publicar su imagen y cuatro evidencias, sin clave de entrega. | Puede falsear entradas. Proteger fuente y proceso y verificar de forma independiente. |
| Verificador previo | Leer bytes seleccionados, fuente, política y confianza. Autenticar su decisión ante el emisor. | Puede informar falsamente. Vincular identidad, entradas y política para repetir la verificación. |
| Emisor | Leer decisión e intención aprobadas, firmar el permiso y proponer una reserva, sin escritura de cargas ni administración de confianza. | Puede autorizar entregas falsas. Suspender clave y permisos, revisar instancias y volver a verificar. |
| Desplegador | Enviar el Deployment y observar estado en un namespace. Limitar nombre en admisión. Sin suplantación, borrado, hijos directos, emisión de tokens, escalado ni políticas. | Puede reintentar o retener la acción aprobada sin elegir otro permiso. |
| Admisión | Autenticar la solicitud, leer confianza, estado y ascendientes exactos. Sin firma, lectura general de Secrets ni escritura de cargas. | Puede omitir controles. Aislar administración, auditar y mantener política de ejecución independiente. |
| Administrador de políticas | Gestionar reglas, enlaces, identidades, emisor y confianza bajo revisión. | Puede redefinir la frontera. Separar de emisión y despliegue y auditar los cambios. |
| Revocación | Avanzar épocas de denegación para destino, permiso o clave. Sin emisión, reversión ni borrado de estado. | Puede bloquear entregas u omitir revocaciones. Supervisión independiente y bloqueo de emergencia. |
| Reconciliación pendiente | Serializar reserva y cierre y observar escrituras y descendencia, sin firmar ni cambiar confianza. | Puede reabrir permisos. Proteger monotonía y comprobar recuperación por separado. |

El [rol actual](../../../src/lib/local-environment.sh) admite escrituras de Pods y la automatización usa la administración de kind para suplantar la cuenta de servicio. Faltan pruebas efectivas entre namespaces, subrecursos, suplantación, secretos y políticas.

### Información autenticada obligatoria

Usar una implementación mantenida de un formato estándar como [JWS](https://www.rfc-editor.org/rfc/rfc7515) con [JWT](https://www.rfc-editor.org/rfc/rfc7519) y [reglas de validación específicas](https://www.rfc-editor.org/rfc/rfc8725). El perfil describe semántica y deja abierta la implementación. Autenticar cabecera protegida y contenido original antes de confiar en los campos. Rechazar claves duplicadas, ausencias, ambigüedades, versiones, algoritmos o extensiones críticas inadmisibles, datos sin firma y URLs externas de confianza. Exigir firma asimétrica, `typ`, `kid` y `alg` protegidos, un algoritmo permitido por clave fijada para el emisor y solo la clave pública de verificación en admisión.

| Grupo | Quién lo determina | Comparación obligatoria |
| --- | --- | --- |
| Permiso | Emisor y administración | `delivery-authorization/v1`, tipo exclusivo, ID único de entrega (`jti`), emisor, audiencia única de admisión, clave, desplegador autorizado, ID y revisión de política y época de confianza frente a reserva vigente y actor autenticado. Identificar la emisión por SHA-256 de los bytes exactos del permiso firmado. |
| Vigencia | Emisor bajo límites administrativos | Segundos enteros UTC, `iat ≤ nbf < exp`, duración máxima y `nbf ≤ ahora < exp` en cada decisión inicial. Bloquear si faltan límites o el reloj es incierto o alcanza una frontera dentro de su margen de error. |
| Imagen y origen | Intención aprobada y verificador | Registro, repositorio y digest OCI inmutable por imagen Linux AMD64. En índices, autenticar el descriptor antes de admitir. Exigir resolución inequívoca al manifiesto de plataforma verificado. Bloquear si no se puede imponer la imagen escaneada y autenticada. Comprobar el digest efectivo al desplegar. Contrastar repositorio, ref autorizada, commit completo, consumidor y perfil, repositorio y commit del motor, hash de configuración versionada e identidades de verificación y construcción con la preparación confiable. Exigir el vínculo completo del consumidor cuando corresponda, incluidos `producer`, `engineSnapshot`, `consumerSnapshot` y `configurationSha256`. |
| Destino | Administración e intención aprobada | Identidad local fiable de clúster, nombre y UID vivo de namespace, grupo, versión, tipo y nombre, nombre y UID de cuenta de servicio, operación, plantilla y política de controladores. CREATE requiere reserva del nombre libre. UPDATE vincula además UID, generación, plantilla y resourceVersion exacta previos. |
| Decisión | Verificador y firma del emisor | Cuatro asociaciones, identidad autenticada de decisión, perfil de confianza, `golden-path-v1`, revisión exacta y PASS global y por control. Vincular cada evidencia con fuente, imagen y entrega. |

La preparación confiable bajo política administrativa fija intención y cuatro selecciones independientemente del solicitante. La identidad de clúster se fija al aprovisionar cada instancia y se cambia tras recrearla. El permiso incluye la proyección tipada completa aprobada. El emisor reserva un ID único y antes de firmar contrasta la decisión autenticada del verificador sobre ese ID, intención, selecciones y revisión de política. Nunca reutilizar una decisión previa. Admisión obtiene la reserva por destino y operación, verifica el permiso y compara decisión, fuente, política y destino con el estado protegido y la solicitud real tras mutaciones. El solicitante no elige valores esperados mediante etiquetas, anotaciones o tokens.

Por digest, autenticar los [cuatro predicados](../../../src/contracts.mjs) de firma `https://sigstore.dev/cosign/sign/v1`, CycloneDX `https://cyclonedx.org/bom`, SLSA `https://slsa.dev/provenance/v1` y `https://tfm-goldenpath.dev/attestations/verification-results/v1`. Validar sujetos, confianza, esquemas y contenido según los [contratos vigentes](../../../implementation/docs/ES/delivery-contracts.md). Exigir `unitTests`, `manifestPolicy`, `workflowPolicy`, `vulnerabilityPolicy`, `signature`, `sbom` y `provenance`. La calidad Node/Java sigue optativa y fuera de resultados firmados. Las claves locales no demuestran identidad alojada ni transparencia.

Registrar firmante y perfil, sujeto, localización y digest del descriptor OCI, digest del bundle, SHA-256 de los bytes originales de la declaración firmada decodificada e identidad del envoltorio DSSE completo en su representación declarada. Conservar durante la verificación los bytes exactos o referencias inmutables. [E](immutable-envelope-authorization.md#local-envelope) identifica el blob clásico publicado por separado. Si se usa, exigir asociación exacta de contenido, tipo y firmas. No reconstruir originales serializando JSON. Cambios de representación, firma o selección requieren otra aprobación. Duplicados idénticos y reordenación son inocuos. Un FAIL seleccionado con PASS ajeno o un SBOM sin firma de imagen bloquean la emisión.

### Persistencia, reintentos y revocación

Exigir un historial autoritativo duradero por clúster, instancia de namespace y carga, transiciones condicionales atómicas y épocas crecientes que excluyan escritores antiguos. Proteger el nombre incluso al cambiar UID. Leer en admisión nunca consume el permiso. **Implementación sin demostrar.**

| Evento | Resultado exigido |
| --- | --- |
| Reserva | Reservar un único permiso e intención exacta antes del envío. Una simulación solo evalúa. Duplicados concurrentes pueden validarse, pero como máximo persiste una transición inicial. Rechazar otra intención. El UID de solicitud solo correlaciona diagnósticos. |
| Fallo o respuesta perdida | Conciliar lectura consistente e historial confiable. Reintentar la misma reserva vigente solo sin escritura previa y con destino ausente en CREATE o predecesor intacto en UPDATE. Si existe la escritura exacta, devolver éxito observado sin reaplicar. AlreadyExists por sí solo resulta insuficiente. Bloquear ambigüedades. |
| Persistencia y mantenimiento | Registrar UID, generación, plantilla, controladores y revisiones activas. Una decisión protegida separada para esa instancia permite reparar después de caducar el permiso inicial, sin autorizar otro despliegue. Sin ella, impedir sustituciones y advertir la pérdida de disponibilidad. |
| UPDATE o reversión | Exigir permiso nuevo incluso para el mismo digest, redespliegue o vuelta atrás. Deployment permite actualizaciones incondicionales. Comparar el predecesor firmado con oldObject en cada evaluación y exigir escritura condicional. Un rollout requiere un cambio de plantilla aprobado, como una marca de revisión vinculada. La misma plantilla puede reutilizar un ReplicaSet. La marca por sí sola no concede autoridad. Cambios de resourceVersion, incluso de estado, obligan a preparar de nuevo. Autorizar ambas revisiones solo en el solapamiento explícito y retirar la anterior. |
| Revocación, caducidad o borrado | La caducidad termina la autorización inicial. Revocar también detiene el mantenimiento afectado. Cerrar escrituras, drenar o invalidar solicitudes previas hasta persistencia, conciliar escrituras tardías y guardar el cierre antes de liberar el nombre. Impedir elusión por borrado de namespace o recolección. Recrear exige nueva época y permiso. Una persistencia tardía tras caducar o revocar queda en cuarentena sin mantenimiento automático. Contener Pods existentes requiere acción aparte. |
| Caída y recuperación | Sin emisor no hay permisos nuevos. El mantenimiento exige estado vigente independiente. Bloquear ante pérdida de cuórum, datos antiguos, reloj incierto o verificador caído. Restaurar contrastando el último avance fiable independiente y los UID vivos. Ante historial incierto, congelar y reautorizar en una época nueva. |

Guardar en caché solo la verificación inmutable, identificada por permiso exacto, clave, política, época de confianza y destino. Revalidar vigencia, revocación, actor, padres y solicitud en cada operación. Limitar la caché al primer vencimiento aplicable. Distribuir primero la nueva confianza, acotar solapamiento, emitir con la clave nueva y retirar la antigua tras el cierre. Un compromiso anula el solapamiento. Nunca recuperar permisos antiguos de caché o respaldo.

### Comparación de la carga final

Usar el mismo esquema, conversión y valores por defecto de Kubernetes en preparación y validación final. Comparar una proyección tipada de la especificación completa del Deployment, la plantilla del Pod y los metadatos controlables. Conservar el orden de las listas y la presencia de campos cuando sean significativos. Ignorar el orden de los mapas y normalizar las cantidades con exactitud. Equiparar un campo omitido únicamente a su valor predeterminado documentado. Rechazar campos duplicados y desconocidos en preparación y exigir decodificación estricta en la vía de envío. Admisión ve el objeto ya decodificado y no detecta campos descartados. Rechazar mutaciones sin modelar. Una simulación ayuda a prever inyecciones, pero hay que verificar de nuevo el objeto real tras mutaciones y cada actualización.

- Incluir selectores, réplicas, estrategia, etiquetas, anotaciones, cuenta y montaje de token, secretos de descarga, contenedores normales e init incluidos sidecars, imágenes por digest, comandos, argumentos, sondas, ciclo de vida, recursos, puertos, red, planificación, contextos de seguridad, volúmenes, montajes y entorno. Exigir versiones inmutables protegidas de ConfigMaps y Secrets externos sin sustitución durante la vida de la carga o prohibir sus referencias. Nunca copiar secretos en el permiso.
- Excluir estado, managedFields, tiempos del servidor y UID, generación y resourceVersion generados de la igualdad deseada. Verificar identidad y concurrencia aparte. Restringir el estado a escritores autenticados y denegar cambios de metadatos salvo los modelados como la revisión del controlador.
- Solo el planificador aprobado puede vincular un Pod apto con un nodo Linux AMD64 verificado. Controlar bindings y pods/binding incluidos los metadatos que añaden al Pod. Denegar finalizadores y propietarios sin aprobar, imágenes inyectadas, Pods directos, depuración y contenedores efímeros, escalado y vías alternativas. [tfm-runtime](../../../implementation/policies/kyverno/render.py) sigue independiente incluso con permiso válido en F11. D trasladaría las comprobaciones de tfm-signature, tfm-sbom, tfm-provenance y tfm-results al verificador previo, sujeto a D1.
- Exigir controladores autenticados de Deployment para ReplicaSets y de ReplicaSet para Pods. Validar cadena viva de UID, namespace, revisión activa y plantilla derivada exacta. Validar nombres generados, etiquetas, hash, selectores y valores predeterminados según las reglas fijadas. Una ownerReference resulta insuficiente. Limitar escrituras a reconciliación y réplicas permitidas. Impedir adopciones huérfanas y transformaciones desconocidas. Observar aparte Pods Ready, digest y HTTP.

### Reapertura

**Puerta A — Evaluación de capacidad oficial**. Exigir una barrera soportada o alternativa equivalente. **Puerta B — Contraejemplo criptográfico**. Exigir firmas reales y verificador oficial sobre los casos anteriores, emisor, clave o audiencia incorrectos, límites temporales, rotación, campos alterados o ambiguos, originales sustituidos, estado antiguo y recuperación. **Puerta C — Validación real de admisión**. Exigir clúster aislado con parches, RBAC efectivo, L01, F11, integridad tras cada rechazo, reinicio, límites de tiempo, caché fría y caliente, concurrencia, reversión protegida y limpieza. Las puertas B y C quedaron NOT_EXECUTED para la autorización independiente.

En F13 distinguir inventario completo sin resultados en CI, imposibilidad de emitir, rechazo de admisión sin permiso y rechazo directo por falta del original. El último exige verificación directa. En el [F13 anterior](immutable-envelope-authorization.md#local-envelope) no hubo solicitud de admisión antes de emitir los resultados. Conservar NOT_EXECUTED en esa frontera. Un negativo exige entrada prevista, control alcanzado, motivo preciso y contraparte positiva íntegra. Errores de red, permisos, dependencias, transporte, verificador o almacenamiento bloquean como fallos operativos. Un código no nulo es insuficiente.

## Decisión y alcance históricos

El ADR y las notas de validación siguientes conservan su alcance original. Las aprobaciones pendientes, los pasos propuestos y las condiciones de implementación corresponden al estudio de entonces. Consulta los criterios vigentes en las [decisiones de producto](cloud-execution-plan.md#owner-decisions).

Propuesta experimental separada, **1 de noviembre de 2026**:
`spike/inmutable-envelope-authorization` investiga identificar el blob OCI del
envoltorio DSSE completo por SHA-256, asociado al mismo objeto autenticado y
evaluado. Reempaquetar o volver a firmar puede exigir nueva preparación. Los
bundles siguen siendo canónicos; cualquier representación adicional conserva
la asociación de payload y firmas, imagen, autoridad y contexto. Permanecen
cuatro requisitos independientes y el alcance de una entrega concreta.
El [nuevo informe](immutable-envelope-authorization.md) concluye **INCONCLUSIVE**:
selección mínima y productor sign/v1 comprobados por CLI, pero no se acreditó una
combinación oficial con Kubernetes mantenido. Contratos completos, admisión y
validación alojada: NOT_EXECUTED. PR #67 está fusionada en `7ba200f`; no implica
aprobación de adopción ni revisión humana. El contrato anterior se conserva.

## Recomendación concreta

Autorizar una **entrega concreta** mediante cuatro declaraciones completas,
autenticadas y seleccionadas desde la configuración confiable de esa preparación.
Identificar cada una por el SHA-256 de los bytes exactos de su declaración firmada,
sin volver a serializar JSON. Reutilizar el coordinador, la verificación CI, los
recibos y el renderer existentes. No seleccionar por orden del registro, por
«algún PASS», por un identificador opaco sin comprobar unicidad o por la fecha mayor.

Separar dos necesidades:

- **A, ahora:** autorizar esa entrega con las evidencias y contexto elegidos por
  la administración. No necesita relojes, secuencias, caducidad ni un servicio nuevo.
- **B, posterior:** reevaluar, sustituir o revocar automáticamente una autorización
  previa. Necesita una fuente confiable de vigencia, reglas de actualización,
  caché y tratamiento de cargas ya ejecutándose. No la proporciona una lista de
  objetos en el registro.

Esto limita deliberadamente la recomendación más ambiciosa de autorización vigente
de la PR #65. Un FAIL nuevo publicado en el registro no revoca automáticamente una
preparación inmutable que todavía selecciona un PASS anterior. El producto debe
declararlo. Cambiar esa decisión requiere una preparación nueva y autorizada.
No se construye una plataforma de autorizaciones para completar la migración.

**Resultado de viabilidad:** ninguna versión oficial inspeccionada permite
implementar el contrato completo propuesto. #18049 todavía no está publicada y,
por sí sola, tampoco lo implementa. Se conservan ClusterPolicy, los productores,
los pins y `golden-path-v1`. La propuesta es revisable aunque la adopción siga
bloqueada; aprobar el diseño no demuestra compatibilidad del motor.

## Contexto y fronteras de confianza

El contexto esperado incluye repositorio de imagen y digest, cuatro tipos de
declaración, clave local o identidad alojada exacta/emisor/raíces, repositorio y
revisión de origen, versión del contrato/políticas y constructor/build type donde
ya se exigen. No se añade entorno/canal si no cambia una decisión real.

El operador autorizado selecciona fuente y configuración; el coordinador resuelve
el digest y CI autentica las evidencias exactas. La preparación registra sus cuatro
hashes y el renderer los incorpora como constantes protegidas. El solicitante de
un Pod o Deployment no puede cambiar esos valores, elegir otro contexto mediante
anotaciones ni escribir políticas, excepciones o confianza. La administración que
puede sustituir las políticas sigue siendo una autoridad confiable.

Flujo: **productor → evidencias firmadas → verificación CI y configuración confiable
con hashes → admisión independiente → decisión**. El diagrama del ADR distingue
administración/CI, registro no confiable y solicitante restringido. El recibo no
crea otra cadena criptográfica: siguen verificando las herramientas oficiales.

La admisión debe autenticar los mismos bytes cuyo hash compara; no basta una
anotación OCI o un campo firmado que afirme contener un hash. La selección precede
a evaluar PASS/FAIL. Las declaraciones de otro contexto no sustituyen la elegida.
No se mezclan campos de declaraciones diferentes.

Firma independiente sign/v1, SBOM, procedencia y resultados siguen siendo cuatro
requisitos. Se conservan CycloneDX y su validación completa de schemas en CI,
origen/revisión/build type/builder y los siete checks PASS de resultados. Las
comprobaciones parciales de admisión no demuestran inventario exhaustivo. No se
aplican reglas temporales de resultados al SBOM o a la procedencia.

## Alternativas y consecuencias

| Alternativa | Garantía y recuperación | Coste/límite |
| --- | --- | --- |
| Todas las declaraciones autenticadas aplicables cumplen | Rechaza contradicciones visibles; un FAIL antiguo puede impedir recuperación | No es un estándar universal; tampoco detecta declaraciones ocultas. IVP no expone la colección completa |
| Alguna declaración completa cumple | Permite recuperación tras FAIL sin combinar campos | Un PASS antiguo puede seguir autorizando tras un FAIL nuevo; no equivale a revocación |
| **Contenido exacto elegido desde preparación confiable** | La entrega requiere ese contenido completo; otro PASS auténtico no puede sustituirlo | Cuatro hashes y preparación nueva para cambios. Falta selección oficial de bytes autenticados antes de descartar candidatos |
| Autorización vigente por tiempo/sustitución | Permitiría revocar y recuperar según una autoridad vigente | Requiere estado confiable adicional y reglas temporales/concurrentes. Se difiere |

Ejemplos del contrato propuesto:

| Entrada | Decisión esperada |
| --- | --- |
| Las cuatro declaraciones seleccionadas son completas y conformes | Aceptar |
| Falta cualquiera; otra declaración intenta sustituirla | Bloquear; distinguir ausencia demostrada de error de recuperación |
| Digest, firmante, identidad, origen, revisión, builder o versión seleccionados incorrectos | Rechazar cuando esté aislado y demostrado; ambigüedad de verificación es error |
| Duplicados con bytes idénticos | Misma autorización, sin renovarla |
| Declaraciones distintas conformes o contradictorias, en ambos órdenes | Decidir exclusivamente sobre el contenido esperado; su ausencia bloquea aunque haya otro PASS |
| PASS antiguo y FAIL posterior sin cambiar la preparación | Se mantiene la selección; **no hay revocación automática** |
| FAIL y después recuperación autorizada | Solo aceptar tras preparación nueva con el nuevo contenido completo |
| Fechas ausentes, futuras o iguales | No ordenan autorizaciones; se mantienen las comprobaciones criptográficas temporales existentes |
| Mismo ID/secuencia con contenidos contradictorios | El hash de contenido los distingue; no se usa el ID/secuencia. Dos hashes esperados para un único requisito son configuración inválida |
| Otras fuentes/versiones, o declaraciones complementarias incompletas | No sustituyen ni se combinan para fabricar un PASS |
| Registro oculta la decisión posterior | No demuestra vigencia. Si se cambió el hash esperado y lo oculta, bloquear; si no cambió, la preparación conserva su alcance anterior |
| Publicación parcial, cambio concurrente o caché obsoleta | Bloquear entrega; no contar un error como detección satisfactoria |

El cambio de semántica requiere una versión sucesora de políticas —se propone
`golden-path-v2` para revisión— y un recibo de preparación versionado. No se cambia
ahora el formato del predicado ni se añaden IDs, fechas o secuencias. Una nueva URI
de predicado solo sería necesaria si cambia su schema. Las evidencias v1 no se
reescriben ni reinterpretan.

Los bundles modernos siguen siendo el formato canónico de generación, CI y
conservación. Otra representación oficial en admisión exige demostrar los cuatro
requisitos y el vínculo con el mismo contenido autenticado. Una firma clásica
convencional no es una atestación DSSE sign/v1 almacenada por el mecanismo clásico.
Ni observar una consulta clásica ni un rechazo local prueba compatibilidad alojada.

## Estado oficial y pruebas

Consulta directa iniciada a **2026-10-30T19:27:59Z**, fuentes fijadas recuperadas a
**19:28:59Z**, artefactos comprobados posteriormente ese día. La PR
[#65](https://github.com/tfm-goldenpath/golden-path-lab/pull/65) seguía abierta en
`f553b9eacad6ee6a4eb1ebcc0d8608315dd1793b`; esta rama parte de main
`e0fbe6490794b0da679777d465117a43bdb482ad` sin fusionar/copiar sus commits en la preparación inicial. Se usa
su [investigación fijada](https://github.com/tfm-goldenpath/golden-path-lab/blob/f553b9eacad6ee6a4eb1ebcc0d8608315dd1793b/docs/EN/maintainers/kyverno-cel-migration.md).
Después, #65 se fusionó en main `2b654f94e9c1bbb42ee3a6e75e788bc167407787`
a **2026-10-30T20:19:06Z**. La PR #66 incorpora ahora esa revisión para resolver
el solapamiento de TODO, conservando investigación y diseño. El
[documento de investigación](kyverno-cel-migration.md) y el reproducer ya existen
en esta rama; no se modifica la procedencia de las observaciones originales.
Tras sincronizar, el inventario cubre **519 rutas**; sus 10 pruebas, 174 enlaces
relativos, sintaxis Bash y comprobación del diff pasan. Runtime, tests y pins
coinciden con main actualizado.

- [Última estable](https://github.com/kyverno/kyverno/releases/tag/v1.19.2):
  **1.19.2**, chart **3.9.2**, Kubernetes fijado **1.35.8** dentro del rango
  oficial 1.33–1.35. CLI y controlador permanecen alineados en 1.19.2.
- [Soporte](https://kyverno.io/docs/installation/releases/): 1.19 sigue soportada
  hasta publicar 1.20; noviembre es una estimación. La
  [retirada anunciada](https://kyverno.io/docs/guides/migration-to-cel/) es en
  1.20, tras deprecar ClusterPolicy en 1.19. No se declara fin de soporte por una
  estimación ni se actualiza automáticamente.
- [#18049](https://github.com/kyverno/kyverno/pull/18049), merge `edd8b239`, sigue
  en main `a6ff05d6`, ausente de la release y de `release-1.19` inspeccionadas.
  Sus bytes finales seleccionan el más reciente, deduplican payloads idénticos y
  desempatan por bytes. No ofrecen selección exacta ni colección autenticada.
- Se comprobaron checksums/miembro del archivo CLI y metadatos del binario del
  controlador OCI oficial por digest. Ambos incorporan **Cosign 3.1.2**, sigstore
  **1.10.9**, sigstore-go **1.3.0**, Rekor **1.5.3** y rekor-tiles **2.3.0**.
  La CLI Cosign del laboratorio es **3.1.4**; no actualiza esas bibliotecas.
- #18049 prefiere tiempos de bundles si todos los tienen, o fechas firmadas si
  todos las tienen; si no, falla. Un singleton no necesita fecha. Mezcla categorías
  de pruebas temporales, no impone TTL/límite de futuro y fusiona candidatos entre
  autoridades por imagen/predicado. El ADR detalla la vinculación, deduplicación,
  fechas reconocidas, empates y diferencia local/alojada. Es análisis de código,
  **no ejecución del motor corregido**.

Se resolvió una incertidumbre nueva mediante el reproducer existente y un adaptador
pequeño conservado con la evidencia: `cosign.annotations` filtra anotaciones del
**sujeto firmado**, antes de seleccionar contenido. Son distintas de anotaciones
del Pod. Con una clave local y bundles nuevos, nueve evaluaciones CLI mostraron:

- PASS con ID esperado: acepta; ID incorrecto o ausente: rechaza.
- PASS esperado + FAIL de otro ID: acepta en ambos órdenes.
- FAIL esperado + PASS de otro ID: rechaza en ambos órdenes.
- PASS y FAIL del mismo ID: **rechaza/acepta según el orden**.

El experimento `annotations-02` terminó correctamente, pero la alternativa basada
solo en ID **no cumple**; adopción bloqueada, exit 2. No prueba el contrato de hashes
ni admisión real. `annotations-01` se conserva como error del adaptador anterior a
evaluar políticas; se corrigió la invocación de Cosign a `attest-blob --statement` y
la comprobación del mensaje de ausencia durante cleanup. No se oculta ese intento.

La investigación anterior conserva sus resultados y NOT_EXECUTED. No hay nueva
admisión Kubernetes, ejecución alojada, entrega, demo, vulnerabilidades o campaña.
La CI verifica regresiones del código, no adopción de la migración. Los fixtures
de investigación no se instalan desde las rutas normales.

## Límites, siguiente PR y reversión

El registro puede ocultar resultados posteriores; Rekor prueba inclusión, no
ausencia de revocación posterior. Una secuencia firmada necesita un mínimo esperado
conocido por otra vía; caducidad no equivale a revocación inmediata. Desempatar por
bytes no confiere autoridad. Denegar admisiones nuevas no retira Pods existentes.
La caché puede conservar permisos anteriores: mantenerla deshabilitada y probar
cambios de confianza/contexto/política antes de considerar habilitarla.

El único estado adicional de A reside en preparación/políticas existentes, bajo
administración. Su indisponibilidad o incoherencia bloquea la entrega. No se promete
atomicidad de una actualización concurrente de varias políticas; se serializa la
preparación y se utiliza un entorno nuevo. No se modifica en caliente un clúster.

Siguiente rama: **`feat/delivery-authorization-selection`**, solo después de aprobar
el contrato y demostrar una capacidad oficial de seleccionar/verificar los bytes
esperados. El ADR delimita los módulos, disponibilidad/RBAC/snapshots/diagnósticos,
matriz semántica y pruebas locales/alojadas requeridas. #18049 publicada por sí
sola no basta. Coste esperado: cuatro hashes por imagen y adaptación de módulos
existentes; el trabajo principal son las garantías del motor y las integraciones.

Si no existe una ruta oficial antes del fin de soporte, evaluar una sola alternativa
mantenida: [Sigstore policy-controller](https://docs.sigstore.dev/policy-controller/overview/)
para imágenes y ValidatingPolicy para runtime. Añade otro componente/políticas y
requiere demostrar selección exacta, bundles, sign/v1, identidad/transparencia,
caché y rechazo de tags. No se declara compatible ni se instala aquí. La migración
parcial de runtime con verificación legacy no soluciona la retirada de ClusterPolicy.

La revisión del **2 de noviembre de 2026 sigue próxima**, no vencida. Revisar antes
si se publica 1.20. El recordatorio existente del **30 de noviembre a las 09:00,
Europe/Madrid**, permanece intacto; no es la fecha confirmada de retirada.

Reversión futura: retirar únicamente el laboratorio propio mediante cleanup con
comprobación de propiedad, conservar su paquete y preparar **otro entorno** en la
revisión/pins/contrato anteriores. No mezclar políticas legacy/CEL, cambiar recibos
sellados ni presentar una revisión fuera de soporte como solución permanente.
En esta rama solo se revierten documentos. No hay merge, release ni envío upstream.

Validación documental inicial del diseño: 170 enlaces relativos, sintaxis Bash/JSON, inventario exacto
de 515 rutas, 10 pruebas existentes del inventario y `git diff --check` correctos.
Solo cambian seis archivos de documentación/inventario; CI comprobará el SHA final
sin convertir el resultado del experimento en compatibilidad. Revisión humana
pendiente; asistencia de OpenAI Codex.

Recursos: 4 cores / 16 GB / 32 GB, 9.1 GiB libres al inicio y 9.0 GiB al cierre,
reserva de 3 GiB conservada. Ambos registros temporales propios fueron retirados
con ausencia comprobada; no se crearon clústeres ni se copiaron DB/imágenes/históricos.
Se conservaron los volúmenes e imágenes preexistentes y el trabajo ajeno.
Paquete pequeño fuera de Git:
`implementation/evidence/packages/attestation-selection-design-e0fbe64-20261030.tar.gz`,
849.839 bytes, 180 entradas, SHA-256
`42caf36666c2fea6d0bd60c9c9b1361e893dec3534b2a73bf7b6141148e2b47d`.
Se compararon todas sus entradas con los originales. No contiene claves privadas,
credenciales, binarios/capas del controlador ni DB de vulnerabilidades.
