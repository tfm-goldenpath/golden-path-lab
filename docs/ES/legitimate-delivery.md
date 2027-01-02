# Una entrega legítima de quotes-node

[Guía](README.md) · [English](../EN/legitimate-delivery.md) ·
[Etapas y controles](how-it-works.md) · [Implementación](../../implementation/docs/ES/architecture.md#organización-implementada-y-dependencias)

`bash bin/deliver local` construye una imagen quotes-node, comprueba y firma sus
evidencias, autoriza su despliegue en kind local efímero, observa la carga y
retira los recursos y resultados temporales al finalizar.

La opción de desarrollo local `--admission-backend experimental-envelope` permite ensayar un segundo controlador. Consulta los [comandos, la identidad de evidencia y los límites de soporte](maintainers/immutable-envelope-authorization.md#local-envelope).

<a id="preparar-y-ejecutar"></a>

## Requisitos y capacidad

Empieza en la raíz de un motor de confianza confirmado en Git sobre Linux AMD64.
Necesitas Bash, utilidades GNU (incluidos `nproc` y `df`), `free` (procps), Git,
Python 3.11+, make, tar, curl, jq y OpenSSL. Ambos modos de producto comprueban
los comandos y las API de Python, incluida la limpieza segura mediante descriptor
de directorio para Java. La capacidad se mide por separado.
Incluye en PATH Node, npm, Docker CLI y dockerd, Buildx, kind y kubectl en las
[versiones fijadas](../../implementation/versions.env) y Trivy, Conftest, Cosign y
Helm según el [lock](../../implementation/tools.lock.json). El producto prescinde
del editor, credenciales de IA, act y la CLI de Kyverno. La admisión de Kyverno
sigue vigente durante la entrega.
Instala Buildx para todo el sistema. La entrega usa una configuración privada
de Docker. La comprobación de producto omite los plugins y contextos personales.
Usa un endpoint local y comprueba el acceso al socket.

```bash
bash bin/deliver preflight --tools-only
bash bin/deliver setup  # Solo si faltan los módulos de validación del motor.
# Arranca el daemon local de Docker antes de la comprobación completa.
bash bin/deliver preflight
```

`setup` requiere acceso al registro y las versiones fijadas de Node y npm.
Comprueba `implementation/versions.env` y prepara como entrada temporal de npm
solo los archivos `package.json` y `package-lock.json` de `implementation/tooling/`
confirmados en Git. `npm ci --ignore-scripts --no-audit --no-fund` instala Ajv y
sus dependencias, sin la CLI del devcontainer. No envía nada a Docker ni sustituye
módulos existentes. Usa entradas regulares sin enlaces (0600, 0640 o 0644).
Tras el éxito solo conserva `implementation/tooling/node_modules`. Retira su
directorio temporal y caché en fallos ordinarios e interrupciones gestionadas.
Tras una terminación forzosa o daños, usa otra copia limpia de confianza.

El preflight fijo omite los directorios generados `node_modules`, `.tools` y
`__pycache__` en la selección. Conserva intactas las entradas rastreadas.
La entrega fija también exige que `git diff --quiet HEAD -- .` en la raíz
del repositorio pase, incluso para cambios rastreados fuera de esa selección.

`preflight` comprueba en modo de solo lectura las entradas confirmadas y versiones
de herramientas. La comprobación completa exige además el servidor Docker, Ajv
local y los archivos fijados de CycloneDX, incluida LICENSE. Añade `--consumer PATH`
a cualquiera de las dos comprobaciones para un repositorio [Node](consumer-quickstart.md)
o [Java](java-consumer-quickstart.md) confirmado. Si falla, revisa el commit, PATH y
el acceso al socket. El éxito no concede autorización y deja sin comprobar capacidad,
construcción y admisión. La entrega requiere red y sus propios controles.

**Mantenimiento.** Conserva el repositorio completo y el devcontainer. Usa
`make -C implementation setup-validation` y `make -C implementation doctor`
para las herramientas y pruebas de entorno del repositorio.

Confirma la fuente en Git antes de ejecutar. Se rechazan cambios versionados y
archivos sin seguimiento en las entradas seleccionadas. Cada entrega recibe una
identidad nueva; no se admite reanudar ni seleccionar estado con `GP_STATE_DIR`.
Cada reintento crea un identificador nuevo.

Comprueba capacidad real; usa la raíz de Docker indicada por el comando:

```bash
nproc
free -h
docker_root=$(DOCKER_CONFIG=/proc/self docker info --format '{{.DockerRootDir}}')
df -h -- "$PWD/implementation" /tmp "$docker_root"
df -i -- "$PWD/implementation" /tmp "$docker_root"
DOCKER_CONFIG=/proc/self docker system df
```

Antes de crear infraestructura, la [entrega](../../src/lib/local-delivery.sh)
reserva 3 GiB una vez por dispositivo y suma el crecimiento de cada ruta del
mismo dispositivo. Si Docker usa un dispositivo exclusivo, necesita 8 GiB libres
para fijo/Node o 10 GiB para Java. Si las cuatro rutas comparten dispositivo,
aplica estos mínimos en GiB.

| Perfil | Reserva + trabajo + Docker + copia de DB + caché del escáner | Espacio libre |
| --- | --- | ---: |
| Fijo / Node | 3 + 0,5 + 5 + 2 + 2 | **12,5 GiB** |
| Java | 3 + 0,5 + 7 + 4 + 4 | **18,5 GiB** |

Comprueba espacio e inodos libres en cada etapa. Conserva los demás controles.
Ejecuta una integración cada vez. Nunca reduzcas controles ni borres recursos ajenos.

## Ejecutar

Desde la raíz, después de las comprobaciones:

```bash
bash bin/deliver local
```

Una ruta absoluta de entrada funciona desde otro directorio. El perfil fijo usa
quotes-node, confianza local con clave de desarrollo, `tfm-golden` y el actor
restringido `deployer`. Consulta el [alcance actual](#alcance-actual).

La secuencia es fuente confirmada → pruebas de servicio/workflow → build → política
de manifiesto → SBOM original y análisis de vulnerabilidades → evidencia autenticada
y autorización de resultados → readiness y server dry-run autorizado → despliegue,
rollout, imagen efectiva y HTTP → limpieza. Siguen siendo obligatorios
`unitTests`, `manifestPolicy`, `workflowPolicy`, `vulnerabilityPolicy`, `signature`,
`sbom`, `provenance`. Un control obligatorio fallido o incompleto detiene las etapas
protegidas posteriores. Firma independiente, SBOM, procedencia y resultados siguen
siendo contratos separados.

<a id="interpretar-conservar-y-retirar"></a>

## Inspeccionar resultados y evidencias

| Entrada | Modo | Qué queda al terminar |
| --- | --- | --- |
| `bash bin/deliver local`, con o sin `--consumer PATH` (Node o Java) | `development` por defecto | Resumen en consola y código de salida. Se retiran los originales temporales tras comprobar la limpieza. |
| La misma entrega con `--evidence-mode candidate` | Candidato explícito | Originales en el directorio indicado, para finalizar la revisión exacta. La entrega por sí sola no produce ningún paquete. |
| `bash bin/deliver quality --consumer PATH` | Desarrollo | Ejecuta el gate configurado, verifica los informes y retira su salida temporal. Sin configuración informa `NOT_EXECUTED`. |
| `quality --consumer PATH --output DIR_NUEVO` | Salida funcional explícita | El llamante verifica con `quality --verify DIR_NUEVO` y retira después los informes. |
| `python3 src/java-tests.py SERVICE DIR_NUEVO` o `make -C implementation test-java JAVA_TEST_OUTPUT=DIR_NUEVO` | Salida funcional explícita | Los informes de prueba quedan a cargo del llamante. Véase [recuperación de la prueba Java](java-consumer-quickstart.md#recuperacion-de-la-prueba-independiente). |
| `make -C implementation test` o `test-workflows` | Desarrollo | Se verifican y retiran los informes de workflows. Con un destino nuevo explícito en `WORKFLOW_EVIDENCE` o `--output`, el llamante conserva y retira los informes. |
| `make -C implementation smoke-env`, `demo`, `reference` | Desarrollo local | Resumen de ejecución y retirada. Los tres targets aceptan `LAB_RETENTION=campaign` para su protocolo histórico. |
| Campañas, pares, manual, defensa, vulnerabilidades, flujo alojado por fases | Protocolo propio | Pueden conservar o publicar material. Están fuera del desarrollo efímero y del finalizador de entrega local. |

Una entrega usa un directorio exclusivo bajo `implementation/.tmp/runs/`. Allí se generan informes, SBOM, firmas, bundles, fuentes y configuración, logs, claves locales y datos de trabajo del escáner. Los resultados distinguen rechazo atribuible, error operativo y etapa no alcanzada. El código funcional, la retirada de recursos y la conservación se informan por separado. Tras la retirada ya no se pueden recuperar ni verificar esos bytes a partir del resumen. Si hacen falta para aceptar una versión, ejecuta de nuevo la validación pertinente en modo candidato desde los commits identificados.

## Limpieza

La salida normal cierra productores, comprueba los recursos propios y retira el directorio de desarrollo. El supervisor vigila una hora de ejecución, 8 GiB de trabajo, 12 GiB para datos y 100 000 entradas. Si no puede demostrar la retirada, devuelve error e indica el directorio de recuperación. La recuperación de una ejecución que superó la cuota puede consumir hasta 64 MiB adicionales para retirar los datos existentes. El recibo fija una ventana de diagnóstico de 24 horas. La siguiente invocación del mismo tipo inspecciona hasta 64 entradas y retira diagnósticos de desarrollo caducados solo cuando acredita propiedad, cierre de procesos y limpieza. Los casos bloqueados se indican para recuperación explícita. Si el host se detuvo, recupera desde el checkout original al volver a iniciarlo. Usa la ruta absoluta que imprimió el proceso:

```bash
bash bin/deliver cleanup "$RUN_DIRECTORY"
# Para el laboratorio o smoke, según el origen del recibo:
bash implementation/scripts/demo.sh local cleanup --recover "$RUN_DIRECTORY"
bash implementation/scripts/smoke-environment.sh --recover "$RUN_DIRECTORY"
```

Si una ejecución supera la cuota de entradas, usa el mismo comando de recuperación. Inspecciona hasta 101.025 entradas y admite hasta 1.024 entradas nuevas y 64 MiB de crecimiento. Si la inspección no abarca el árbol, la recuperación también vigila los inodos y bloques libres del sistema de archivos. La actividad de otro proceso puede detenerla. Tras verificar la retirada de recursos, el modo desarrollo puede retirar el árbol propio y seguir informando de inventario incompleto. Un candidato con colección incompleta requiere una recuperación satisfactoria antes de finalizar. El directorio superior está reservado para metadatos del supervisor. Si contiene más de 128 entradas, la recuperación se detiene para inspección. Tras SIGKILL o la pérdida del host, recupera cuando estén disponibles el checkout original y el host. Un fallo persistente de almacenamiento al retirar los últimos recibos puede requerir inspección manual.

La limpieza comprueba la identidad de la ejecución y rechaza recursos activos, ajenos o sustituidos. El diagnóstico puede contener datos privados. El modo candidato conserva sus originales para verificación explícita. Los siete días de elegibilidad para finalizar un candidato no eliminan sus originales. El operador los retira explícitamente tras la verificación, cuando la copia necesaria está asegurada. Los recibos anteriores a M1 conservan su propio procedimiento de retirada.

## Finalizar un candidato local identificado

La finalización comprueba la ejecución bajo bloqueo, incluida la retirada verificada de recursos, la colección y el cierre de productores. La verificación offline usa los registros de retirada incluidos en el paquete. Un fallo funcional sigue siendo auditable tras completar la retirada. Un fallo de limpieza pendiente exige recuperación previa.

Selecciona el commit revisado del motor y ejecuta un candidato nuevo. Para un consumidor Node o Java independiente, registra su commit como `SOURCE_SHA`, comprueba el pin completo del motor y añade `--consumer "$CONSUMER"` al comando de entrega. Para quotes-node fijo, ambos commits corresponden al checkout del motor.

```bash
ENGINE_SHA=$(git rev-parse --verify 'HEAD^{commit}')
SOURCE_SHA="$ENGINE_SHA"
bash bin/deliver local --evidence-mode candidate
```

Asigna a `RUN_DIRECTORY` la ruta absoluta de recuperación que imprime la ejecución terminada. Elige para `OUTPUT_DIRECTORY` una ruta absoluta nueva fuera de todo el árbol de la ejecución. Compara `delivery-config.json` con el perfil revisado, los commits y las rutas asignadas. Registra por separado el SHA-256 aprobado. Las rutas hacen que ese hash sea propio de esta ejecución.

```bash
CONFIG_SHA256=$(sha256sum "$RUN_DIRECTORY/delivery-config.json" | cut -d ' ' -f 1)
pins=(--source-sha "$SOURCE_SHA" --engine-sha "$ENGINE_SHA" --configuration-sha256 "$CONFIG_SHA256")
python3 src/finalize-candidate.py create --run "$RUN_DIRECTORY" --output "$OUTPUT_DIRECTORY" "${pins[@]}"
```

Para volver a autenticar los bundles locales, añade `--public-key /ruta/absoluta/clave-confiable.pem` a `create`. La clave debe estar fuera de todo el árbol de ejecución y su huella debe haberse aprobado de forma independiente durante la validación. Cosign comprueba cada bundle disponible contra el digest de imagen, el tipo de predicado y el statement registrado. Sin esa ancla, autenticidad queda en `NOT_EXECUTED`. La confianza local tiene un alcance distinto de OIDC alojado y de una decisión de admisión en vivo.

La creación adquiere el bloqueo de la ejecución, confirma el cierre de productores, empaqueta los registros originales y prueba una restauración acotada. Admite recibos de candidato de hasta siete días. La ausencia de vínculos de fuente u originales, las identidades mezcladas y la retirada incompleta detienen la finalización. Una salida cero confirma la verificación local del paquete. Consulta `candidateOutcome` y `lifecycleOutcome` para conocer los resultados funcional y de supervisión, incluidos los fallos iniciales y los intentos de recuperación. `releaseReadiness` queda en `NOT_EVALUATED` y publicación en `NOT_EXECUTED`.

Asigna a `ARCHIVE` el tarball generado. Guarda el SHA-256 verificado fuera de su directorio y usa ese valor independiente como `ARCHIVE_SHA256` para comprobaciones posteriores. Elige una ruta absoluta nueva para restaurar.

```bash
python3 src/finalize-candidate.py verify --archive "$ARCHIVE" --archive-sha256 "$ARCHIVE_SHA256" "${pins[@]}"
python3 src/finalize-candidate.py restore --archive "$ARCHIVE" --archive-sha256 "$ARCHIVE_SHA256" \
  --output "$FRESH_RESTORE_DIRECTORY" "${pins[@]}"
```

Ambos comandos comprueban identidades esperadas, hash exterior, inventario interno y bytes restaurados. Informan de la autenticidad registrada. El paquete permite auditar una entrega local. Quedan fuera los bytes de fuente, capas de imagen, bases del escáner, cachés, claves privadas y credenciales. Para repetir exactamente la entrega harían falta entradas disponibles por separado. Los límites son 256 MiB, 2.000 archivos, reserva de 3 GiB y 10.000 inodos libres más el crecimiento de salida. Revisa los logs antes de una transferencia autorizada por separado. Retira solo copias propias e inactivas tras verificar bytes de destino y recuperación. Si falla la publicación, conserva la única copia necesaria con responsable, tamaño y caducidad. La custodia remota sigue pendiente.

<a id="synthetic-custody"></a>

## Ensayo de custodia sintética

**[Objetivos aprobados](maintainers/cloud-execution-plan.md#owner-decisions).** `D3a=B` elige el **nivel 2**. `D3b=A` fija un objetivo de **12 meses** de custodia privada, protegida, versionada y deduplicada por contenido solo para candidatos finalizados expresamente. La aprobación no concede permisos operativos ni cambia la conservación. Nunca archives ni transfieras ejecuciones de desarrollo.

M1 verifica y restaura paquetes locales. El plazo de siete días solo limita la creación del paquete. El ensayo utiliza bytes ficticios en memoria. Queda por demostrar la recuperación desde una custodia real.

El **nivel 1** audita integridad y decisiones registradas. El **nivel 2**, único objetivo de la simulación, añade restauración y verificación independiente frente a valores esperados guardados fuera del destino. El **nivel 3** reproduce la ejecución y puede requerir fuentes completas, capas de imagen, herramientas, dependencias y bases del escáner. Los hashes por sí solos no acreditan el origen ni la disponibilidad futura.

| Categoría y mínimo que conservar | Qué se puede comprobar | Función y plazo objetivo | Qué excluir y por qué |
|---|---|---|---|
| Candidato, revisiones de fuente y motor, digest de configuración, políticas y umbrales | Qué entradas y reglas se aplicaron | Custodio, 12 meses | La configuración privada y los secretos exponen accesos |
| Digest del artefacto y plataforma de destino (`linux/amd64`), identidades de herramientas y bases de datos | Objetos exactos y contexto del análisis | Custodio, 12 meses | Las entradas completas de compilación y las cachés añaden coste de reproducción |
| Cuatro originales simulados independientes por objeto cuando se hayan emitido —firma de imagen, SBOM, procedencia y resultados— y material público de verificación | Función, objeto y verificación registrada de cada evidencia | Custodio, 12 meses | Las claves privadas y credenciales permiten actuar en nombre de terceros |
| Entradas por caso, informes originales, decisiones esperadas y observadas, errores, límites y etapas no alcanzadas | Éxito, rechazo atribuible, error operativo o `NOT_EXECUTED` | Custodio, 12 meses | Los logs crudos pueden filtrar datos. Un registro ausente no justifica ninguna conclusión |
| Inventario, tamaños, digests, referencias lógicas e instrucciones de recuperación | Integridad y bytes restaurados frente a una expectativa independiente | Custodio, 12 meses | Duplicar bytes añade coste sin aportar contexto |
| Confirmación de custodia separada tras verificar el destino y recuperar con éxito | Quién comprobó cada versión y cuándo | Custodio, 12 meses | El recibo de transferencia por sí solo no demuestra la recuperación |

Dentro de un mismo ámbito de confianza, recalcula SHA-256 sobre los bytes efectivos y verifica el contenido existente antes de reutilizarlo. Conserva cada asociación con candidato, configuración, caso y función. Repetir una finalización idéntica no cambia nada. Rechaza contenido distinto para el mismo identificador sin sobrescribir el registro.

El [modelo](../../implementation/tests/release/synthetic_custody.py) cuenta bytes (B) por función y en total. La base suma los cuerpos de todas las referencias y sus filas de asociación (JSON ASCII compacto con LF). El destino suma las mismas filas, los cuerpos únicos y una clave de ámbito y digest por cuerpo único. Los bytes compartidos se imputan una sola vez a la primera función. El ahorro neto es la base menos el destino. Cada transferencia cuenta las claves, cuerpos y filas copiados a la zona de preparación. Al verificar de nuevo un ID idéntico se copian cero bytes.

El pico de envío es la mayor suma simultánea de un origen (cuerpos lógicos y filas), destino y bytes nuevos en preparación. La columna `peak` desglosa por función el máximo global, que aquí se alcanza durante la recuperación. Cada sujeto tiene 18 referencias de hasta 1.024 B de cuerpo y 256 B de fila. Se reservan 2 KiB por referencia con índice incluido para dos sujetos (72 KiB en total) y 144 KiB para trabajo. Son límites del modelo. Se excluyen memoria del intérprete, búferes de codificación, expectativas independientes y estado de control. No se miden almacenamiento físico, compresión, réplicas, cabeceras de transporte ni tarifas.

Mantén aparte el material privado imprescindible para recuperar, con acceso restringido, responsable y caducidad. El estado vigente de autorización y revocación queda fuera del material restaurado. Restaurar nunca autoriza un despliegue.

### Comprobación de un minuto para el custodio propuesto

Desde la raíz del repositorio, usa Python 3.11 o posterior con su biblioteca estándar. El ensayo no admite argumentos, funciona sin red y solo muestra recuentos y estado. No abre ejecuciones ni crea archivos de evidencias ni invoca M1.

```bash
python3 -B -I -S implementation/tests/release/synthetic_custody.py
```

Busca dos resúmenes `SYNTHETIC-only` y el mensaje final de recuperación y retirada con salida 0. Hay dos candidatos ficticios con cuatro casos cada uno. La pareja con reutilización comparte política, material público de verificación, identidades de herramientas y entradas de prueba. La otra cambia esos bytes sin cambiar su longitud. Cada referencia conserva candidato, ámbito de confianza, caso, función, resultado, tamaño y SHA-256. Unas constantes independientes fijan todas las filas en orden. Las [regresiones](../../implementation/tests/release/test_synthetic_custody.py) rechazan incluso una alteración coordinada del cuerpo y su fila.

| Bytes medidos por pareja | Con reutilización | Sin reutilización |
|---|---:|---:|
| Originales lógicos + filas de asociación | 11.520 + 5.108 | 11.520 + 5.108 |
| Base sin deduplicar | 16.628 | 16.628 |
| Originales únicos + índice adicional | 6.656 + 2.210 | 11.520 + 3.060 |
| Destino con filas incluidas | 13.974 | 19.688 |
| **Ahorro neto** | **2.654** | **−3.060** |
| Inicial + interrupción + reintento incremental + repetición | 8.053 + 100 + 5.921 + 0 | 9.844 + 100 + 9.844 + 0 |
| Transferidos al destino, incluido el fallo | 14.074 | 19.788 |
| Recuperados por separado, ambos / solo B retenido | 13.974 / 8.053 | 19.688 / 9.844 |
| Pico de envío (destino + 8.314 B de origen) | 22.288 | 28.002 |
| Pico global al recuperar / margen de trabajo | 27.948 / 119.508 | 39.376 / 108.080 |
| Margen de almacenamiento | 59.754 | 54.040 |

Los 100 B del corte solo añaden tráfico. El reintento parte de la última versión verificada. La recuperación mantiene el destino y una copia aislada a la vez, de modo que el pico global duplica los bytes almacenados. El ahorro neto de almacenamiento por sí solo no garantiza un pico de recuperación menor. Sin reutilización, el índice supone un coste neto. **Proyección hipotética** — 12 × parejas al mes × B almacenados por pareja, con grupos independientes, sin bloqueos de conservación ni retirada anticipada. Dos parejas al mes ocuparían 335.376 B o 472.512 B antes del primer vencimiento. No permite estimar el coste ni la capacidad del repositorio real.

En M1, `create` registra la autenticidad de los bundles conservados que comprueba con una clave local independiente o `NOT_EXECUTED` si falta esa clave. M1 `verify` y `restore` muestran ese registro sin volver a comprobar las firmas. Esta simulación nunca maneja firmas reales.

Sin el origen, el ensayo copia el destino completo en memoria nueva, vuelve a verificar las identidades y recupera `PASS`, `POLICY_REJECTED`, `ERROR` y `NOT_EXECUTED` con sus límites originales. La confirmación separada exige verificación y limpieza satisfactorias. Si falla la transferencia se conserva la versión anterior. Tras diagnosticar la causa, reintenta con la misma entrada. Una transferencia incompleta, un inventario dañado o un fallo de recuperación impiden la retirada.

**Supuestos de confianza.** El ensayo presupone que son fiables las expectativas independientes, el reloj UTC, la fecha de confirmación, los bloqueos de conservación y la identidad del custodio. Antes de una custodia real hay que decidir quién podrá modificar estos controles, protegerlos por separado frente a alteraciones y auditar cada cambio.

**Calendario propuesto.** En la simulación, el plazo empieza en la primera confirmación. Se mantienen la hora UTC y el día 12 meses naturales después, ajustando al último día del mes si hace falta. El 29 de febrero de 2024 a las 13:30 UTC pasa al 28 de febrero de 2025 a las 13:30 UTC. El vencimiento solo permite estimar qué podría retirarse. Se exige una decisión explícita para ese sujeto tras levantar cualquier bloqueo de conservación. Mientras B está retenido, solo se considerarían retirables los 5.921 B o 9.844 B exclusivos de A. El ensayo vuelve a restaurar B antes de levantar el bloqueo y simular su retirada. No se elimina ningún dato real.

**Antes de la custodia real.** El propietario debe resolver las obligaciones legales y organizativas, designar un custodio, elegir ubicación, presupuestar reintentos, copias y espacio de recuperación y acordar un ensayo de restauración. Se propone un almacén fuera del runner con acceso restringido, escrituras auditadas y revisión independiente de la recuperación cada trimestre y tras cambios de verificador o almacén.

Obtén autorización separada para validar y finalizar un candidato identificado. Verifica el destino y la autenticidad de los originales. La transferencia requiere autorización expresa. Si falla, comunica la custodia incompleta y protege solo la copia temporal imprescindible según lo indicado arriba. Para retirar el ensayo, quita juntos sus dos archivos Python, entradas de inventario y referencias en las guías. M1 permanece intacto.

## Alcance actual

El comando sin `--consumer` sigue fijado a **quotes-node local**. Para otro
repositorio, utilice la [guía del consumidor Node](consumer-quickstart.md).
Configuración general y adaptadores de producción siguen fuera de alcance. Referencia, escenarios, medición y presentación pertenecen al
[laboratorio](../../lab/README.es.md). Claves locales no acreditan verificación
alojada OIDC/certificados/transparencia. Una ejecución correcta no establece
preparación para producción, conformidad DORA completa, SLSA Build L3, inventario
SBOM completo ni ausencia general de vulnerabilidades. Las ejecuciones históricas
validan sus revisiones registradas, no un checkout posterior. Véanse
[decisiones y siguiente incremento](../../implementation/TODO.md#current-decisions-and-actions).

<details>
<summary>Avanzado: configuración conservada y compatibilidad</summary>

`GP_SOURCE_REPOSITORY` indica el repositorio HTTPS esperado (por defecto este).
`GP_VULNERABILITY_DB` selecciona una DB Trivy real existente; en otro caso se descarga
la del publicador. La ejecución fija su propio `TRIVY_CACHE_DIR` y rechaza un `GP_VULNERABILITY_SNAPSHOT_ROOT` externo. Las bases de datos aportadas por el usuario siguen bajo su control.

Rutas de motor/servicio/políticas/tooling/evidencias/privados son **rutas internas
derivadas**, registradas en `delivery-config.json`; se rechazan raíces con symlinks.
Véase el [contrato de módulos](../../implementation/docs/ES/architecture.md#contrato-de-módulos).
`bash implementation/scripts/deliver.sh local`, su cleanup y
`make -C implementation deliver` delegan en la misma implementación. La procedencia
conserva el productor autorizado `implementacion/scripts/deliver.sh` y sigue
compatible `legitimate-delivery-package/v1`.

La [validación de mantenimiento](../EN/maintainers/delivery-core-validation.md#p01b-implementation-boundary--4-november-2026)
registra independencia con sparse checkout, revisiones exactas, hashes y
compatibilidad histórica. No cierra custodia ni revisión humana.

</details>

### Directorios en inglés y acceso compatible

Las nuevas ejecuciones usan `implementation/`; `bin/` y `src/` mantienen entrada
y motor, y `lab/` la orientación del laboratorio. No completa la separación total.
Linux Codespaces conserva enlaces Git para rutas de fuente antiguas y un Makefile
`implementacion/Makefile` que delega cambiando al CWD canónico. No hay dos copias.
`bin/deliver` y ambas grafías de `scripts/deliver.sh` admiten help, local y cleanup.
También se conservan los comandos directos de laboratorio:
`bash implementacion/scripts/demo.sh local` y
`GP_STATE_DIR=/ruta/absoluta/original/run-directory bash implementacion/scripts/demo.sh local cleanup`.
El coordinador y las otras entradas shell conservadas resuelven el fichero
invocado antes de calcular la raíz canónica. Regresiones acotadas comprueban
preflight y validación de estado de demo desde repositorio, directorio de entrada
y otro CWD con ruta absoluta; no crean ni eliminan recursos reales.
Las plataformas sin enlaces Git deben utilizar comandos canónicos.

Evidencias, DB y estado privado ignorados **no se mueven**. Permanecen bajo
`implementacion/evidence/` y `implementacion/.tmp/`. Cleanup acepta el directorio
absoluto original en cualquiera de las dos raíces exactas, verifica recibos y
conserva el destino original del paquete. No permite reanudar. La limpieza de
laboratorio reconoce las raíces originales; para sesiones manual/defensa antiguas
se restaura la revisión registrada en la ubicación original del repositorio,
pues sus rutas de sesión dependen de esa revisión.
No se modifican declaraciones firmadas ni recibos históricos.

Los productores locales `implementacion/scripts/deliver.sh` y
`implementacion/scripts/demo.sh` siguen siendo identificadores compatibles,
respaldados por las entradas antiguas. Nuevas capturas registran rutas reales
`implementation/`; formato de archivo y verificación histórica no cambian.
Se mantienen nombres de workflows, identidades, contextos lógicos y versiones.
Véase el [contrato](../../implementation/docs/ES/architecture.md#contrato-de-módulos).
