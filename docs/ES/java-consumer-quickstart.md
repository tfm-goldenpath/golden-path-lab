# Prueba acotada de consumidor Java

[Guía](README.md) · [English](../EN/java-consumer-quickstart.md) · [Validación y límites](maintainers/java-consumer-validation.md)

`java-http-consumer/v1` entrega un servicio JDK HttpServer sin bibliotecas de
producción, con Temurin 25.0.5+8 y Maven 3.10.0. El motor fijado mantiene controles,
evidencia e infraestructura. El consumidor mantiene código Java, pruebas y
recursos; POM, Dockerfile y `.dockerignore` son fijos. Sin `--profile` se conserva
Node. Perfiles desconocidos, pins móviles y configuración ampliada se rechazan.
La entrega real Java/Node y admisión dirigida pasaron en la revisión exacta del
recibo mantenedor; la aceptación humana permanece pendiente.
No constituye soporte general Java/frameworks.

«are yours» en el README de la plantilla describe la responsabilidad de mantenimiento.
No implica cesión de derechos. [Revise las condiciones de reutilización](maintainers/cloud-execution-plan.md#d5-rights)
antes de copiar o adaptar la plantilla, incluidos su workflow y ejemplos.

## Requisitos y creación

Siga la [preparación para Linux AMD64](legitimate-delivery.md#preparar-y-ejecutar)
con un consumidor Git independiente. La prueba en contenedor prescinde del JDK
local. Inspeccione CPU/RAM,
`df -B1`, `df -i`, contenedores, volúmenes y builders. Docker necesita **10 GiB
libres**: reserva de 3 GiB, crecimiento existente de 5 GiB y margen Java de 2 GiB.
La salida de pruebas necesita 3,5 GiB libres y el sistema temporal, 5 GiB.
Durante la entrega, el origen y la instantánea de la DB requieren 7 GiB cada uno. Si
comparten filesystem, los márgenes pueden acumularse: compruebe crecimiento real.
Las pruebas usan dos CPU, 1 GiB, un worker y repositorio Maven temporal nuevo.
Ejecute un trabajo cada vez. `/tmp` solo aporta capacidad si su montaje es distinto;
no amplía Docker. No borre recursos ajenos ni evidencias históricas.

Defina rutas absolutas reales, SHA revisado de 40 caracteres del checkout del
motor e identidad HTTPS esperada del consumidor. HEAD y origin del motor deben
coincidir. Una identidad `example.invalid` sin remoto es solo dato local declarado.

```bash
ENGINE=/absolute/golden-path-engine
CONSUMER=/absolute/my-java-service
ENGINE_SHA=REPLACE_WITH_REVIEWED_FULL_SHA
SERVICE_REPOSITORY=https://your-source-host.example/your-team/my-java-service
bash "$ENGINE/bin/deliver" setup  # Solo si faltan los módulos de validación del motor.
bash "$ENGINE/bin/deliver" init "$CONSUMER" \
  --profile java-http-consumer/v1 \
  --repository "$SERVICE_REPOSITORY" --engine-commit "$ENGINE_SHA"
git -C "$CONSUMER" init
git -C "$CONSUMER" add .
git -C "$CONSUMER" commit -m 'Initialize independent Java consumer'
bash "$ENGINE/bin/deliver" preflight --consumer "$CONSUMER"
```

`init` verifica el pin, rechaza destinos no vacíos y deja el motor separado.
`preflight` comprueba las mismas entradas y modos Git, configuración, cadenas
origin y herramientas que `check --consumer PATH`, además de Ajv local y los
esquemas fijados. No demuestra pruebas, análisis, admisión ni propiedad remota. Se capturan main,
test y recursos relativos. `service/target/` queda fuera tanto de inputs como del
contexto Docker. JAR/classes generados y configuración Maven adicional se rechazan.

## Pruebas, entrega y evidencia

Elija un directorio nuevo para cada intento de pruebas. Se retienen salida Maven,
estado del proceso, XML Surefire originales, hashes de artefactos e identidad del
contenedor. Informes ausentes, antiguos, malformados, vacíos, fallidos u omitidos
rechazan; un proceso fallido tampoco pasa aunque su XML parezca correcto.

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

```bash
TEST_OUTPUT=/absolute/fresh-java-test-evidence
python3 "$ENGINE/src/java-tests.py" "$CONSUMER/service" "$TEST_OUTPUT"
bash "$ENGINE/bin/deliver" local --consumer "$CONSUMER" --evidence-mode development
```

La entrega repite pruebas y verifica fuentes antes de construir y autorizar. Usa
bytes capturados, builder y JRE fijados por digest, sin Maven, cachés ni bibliotecas
de prueba en runtime. Los hashes de artefactos resueltos son observaciones: el POM
fijado **no es un lock completo** de transitivas.

Se conservan namespace `tfm-golden`, Deployment/contenedor `quotes-node`, actor
`deployer`, puerto 3000, límite 192 MiB y controles no-root, solo lectura, seccomp,
capabilities eliminadas y readiness. Presupuesto JVM: heap 64 MiB, metaspace 48 MiB,
code cache 24 MiB, stacks 256 KiB, Serial GC. Su aceptación real sigue pendiente.
`/healthz` responde desde el listener activo; `/version` identifica `independent-java`
y `BUILD_COMMIT` real; `/` devuelve el saludo determinista.

Siguen obligatorios siete controles y cuatro evidencias independientes. Procedencia
y resultados autentican perfil/productor Java exactos, repositorios/commits de
consumidor y motor, snapshots y hash de configuración. Java no satisface una
expectativa Node. Trivy analiza el digest entregado → CycloneDX validado → informe
de vulnerabilidades. Se adquieren explícitamente DB principal y DB identificadora
Java, se conservan snapshots y se verifican metadatos/hashes, sin actualizaciones
ambientales durante el análisis. Una DB antigua no es evaluación actual. Sin
bibliotecas de producción, no se demuestra cobertura general Java ni SBOM completo.

Para desarrollar, ejecute la entrega desde el consumidor confirmado. Use `--evidence-mode candidate` para conservar los originales de una validación final. Consulte [modos y retirada](legitimate-delivery.md#interpretar-conservar-y-retirar).

### Cómo interpretar un fallo de la prueba Java

Empieza por el primer `Java test summary` del paso fallido. La anotación de error
incluye los mismos campos clave. Cuando aparece, `operation` identifica la operación intentada. Lee
`phase`, `category`, el posible `symptom` y `reason` en conjunto. Solo una salida
observada del proceso del contenedor aporta `processExitCode`. Si es nulo, la
salida queda sin confirmar. Ante un fallo, la CLI indica `commandExitCode=1`
y Make puede devolver 2.

| Observación | Comprobación segura | Siguiente acción |
| --- | --- | --- |
| `docker-info` o `capacity` | Comprueba el daemon y las tres [reservas de espacio](#requisitos-y-creación). | Recupera la medición para `capacity-unavailable`. Si aparece `insufficient-capacity`, libera solo recursos propios identificados. |
| `image-acquisition` durante la creación | Comprueba la referencia fijada y la disponibilidad del registro. Con `denied-or-missing` siguen en duda el acceso y la disponibilidad. | Revisa el acceso existente ante `http-401` o `http-403`. Respeta la demora del servidor ante `http-429`. |
| `create`, `initial-inspect` o `prepare-output` | Verifica en privado el ID completo, el propietario, la imagen fijada y el destino nuevo. | Detente ante discrepancias. No inicies un contenedor dudoso. |
| `start` o `state-inspect` | Compara el síntoma del cliente con la salida observada. Exige la marca explícita de OOM para `out-of-memory`. | Investiga primero cliente, estado o límites. Agotar el plazo o sufrir una interrupción no demuestra un fallo de las pruebas. |
| `cleanup=pending` o `temporaries=recovery-pending` | Comprueba por separado la causa inicial y `collection`. | Sigue la [recuperación independiente](#recuperacion-de-la-prueba-independiente). Nunca recojas datos de un productor posiblemente activo. |

**Ejemplo sintético.** `operation=image-acquisition symptom=http-429 processExitCode=null`
describe una descarga implícita de Docker. Tras el arranque, `dependency-resolution`
con `diagnostic.httpStatus=429` describe una transferencia Maven. Un informe
reciente de Surefire permite identificar `assertion-failure` aunque la aserción
mencione 429. Considera `unknown` inconcluyente y conserva las sumas estrictas.
Consulta [límites, reintentos y reversión](maintainers/java-consumer-validation.md#container-diagnostics). El [aviso de Resolver](maintainers/java-consumer-validation.md#maven-telemetry) cubre solo el paso del servicio en la CI del motor.

<a id="recuperacion-de-la-prueba-independiente"></a>

Si se interrumpe una prueba Java independiente, cierre el proceso de prueba y revise sus informes. Use el directorio de salida original para retirar el contenedor identificado y el directorio de trabajo privado registrado:

```bash
python3 "$ENGINE/src/java-tests.py" cleanup-work "$TEST_OUTPUT"
```

Conserva el directorio privado original mientras la retirada sea incierta.
Si el marcador `.java-create-pending` está vacío o contradice el recibo del CID,
la retirada automática queda bloqueada incluso con un listado vacío. El marcador
solo puede impedir el cierre. Nunca lo edites, deduzcas un ID de la etiqueta
ni borres el trabajo para silenciar un fallo. Reconcilia primero la identidad
con el responsable del runner. CI retira los informes temporales confirmados
y deja los casos pendientes al desmontaje del runner alojado. El resumen no
permite reconstruir logs o XML descartados.

El subcomando `cleanup` retira solo el contenedor. Tras la verificación, el llamante también retira su propio directorio de informes `TEST_OUTPUT`.

Diagnóstico: fuentes (`consumer-inputs.json`, `run.log`); pruebas/descargas Maven
(`unit-tests.log`, `java-test-exit.txt`, `java-test-reports/`); adquisición de la imagen
(resumen estructurado de la prueba); DB/análisis (`database-download.log`, `java-database-download.log`,
`database-identity.json`, `sbom-generation.log`, `vulnerability-scan.log`); rechazo
(`analysis.json`, `admission-failure.json`). Errores de descarga no son pruebas
realizadas; errores de red/escáner no demuestran detección.

OIDC alojado, publicación pública, producción y catálogo completo: **NOT_EXECUTED**.
No hay licencia global ni recepción privada verificada. [Mantenga los hallazgos en privado](getting-started.md#sensitive-findings).
Siguen pendientes la custodia y la revisión humana.

## Actualizaciones del entorno Java y migración del consumidor

La etapa de ejecución conserva el digest de la imagen base y el límite de
192 MiB. Aplica en orden tres transacciones de Ubuntu `noble-security/main`.

| Familia | Instantánea (UTC) | Paquetes | Versión instalada |
| --- | --- | --- | --- |
| apt | `20261109T000000Z` | `apt`, `libapt-pkg6.0t64` | `2.8.4ubuntu0.1` |
| glibc | `20261224T232803Z` | `libc-bin`, `libc6`, `locales` | `2.39-0ubuntu8.14` |
| shadow | `20261217T100000Z` | `login`, `passwd` | `1:4.13+dfsg1-4ubuntu3.4` |

La actualización de apt corrige [CVE-2026-109518](https://ubuntu.com/security/CVE-2026-109518).
Ambos paquetes de shadow requieren la época Debian `1:` en la versión que
corrige CVE-2026-150246 según [USN-9867-1](https://ubuntu.com/security/notices/USN-9867-1).
APT autentica cada índice mediante el `InRelease` firmado por Ubuntu. La
construcción comprueba los hashes SHA-256 fijados de los `.deb` oficiales antes
de instalarlos y verifica las versiones instaladas. Solo los fallos transitorios
de descarga admiten un segundo intento con caché nueva. Los errores de firma o
de hash detienen la construcción.

[USN-9923-1](https://ubuntu.com/security/notices/USN-9923-1) sustituye
`2.39-0ubuntu8.13` solo en el entorno de ejecución Java. El constructor se conserva.
Actualice juntos los dos binarios amd64 y locales, independiente de la arquitectura.
La instantánea firmada proporciona el índice y el archivo de Ubuntu los bytes.
Un consumidor existente requiere migración manual. Si mezcla revisiones del motor
y el Dockerfile o del POM de Surefire 3.6.1 y 3.7.0, `check` falla antes de
ejecutar código del consumidor.

**Antes de editar**, consulte la [preparación y los códigos del planificador común](consumer-quickstart.md#plan-consumer).
Conserve el pin original y dirija `ENGINE` a un checkout limpio y separado del
`ENGINE_SHA` revisado con ambas revisiones disponibles en local. Ejecute estos
comandos por separado antes y después del commit de migración. Si hay rutas
desactualizadas, el inventario devuelve 1.

```bash
python3 -B -E -S "$ENGINE/implementation/scripts/dependencies/maintenance.py" plan-consumer --consumer "$CONSUMER" --target "$ENGINE_SHA"
python3 -B -E -S "$ENGINE/implementation/scripts/dependencies/maintenance.py" inventory --consumer "$CONSUMER"
```

El planificador solo lee datos locales y funciona sin red, Docker ni Maven.
Si el resultado es `plan`, añada `--diff` al primer comando para revisarlo.
Deténgase ante `review` o `incomplete`. Resuelva los conflictos y recupere el
historial que falte antes de continuar.

En un único commit dedicado cambie solo `engine.commit` en `golden-path.json`
y los fijos pendientes. Respete los bytes y permisos de ejecución de
`service/pom.xml`, `service/Dockerfile` y `service/.dockerignore` según
`$ENGINE/templates/java-http/`. Conserve identidad, fuentes, pruebas, recursos
y `service/quality-gate.json`. Revise `.github/workflows/ci.yml` por separado.
Tras el commit, exija `current` e inventario `compatible` (ambos con salida 0).
Ejecute `check`, las pruebas y, si está habilitado, `quality`. El plan no
autoriza la entrega ni autentica paquetes. Contraste las versiones instaladas
con la SBOM del digest desplegado y revise el análisis del sistema operativo.

**Recuperación.** En caso de fallo, aísle el servicio afectado. Restablezca juntos
el SHA del motor y los archivos fijos desde una revisión segura, aprobada y verificada.
Conserve los cambios ajenos. Revierta el commit de migración solo si su padre sigue
siendo seguro. Repita los controles en el SHA recuperado. Nunca vuelva a desplegar
la revisión vulnerable.

## Puerta optativa de calidad Java

Según [O2](maintainers/cloud-execution-plan.md#owner-decisions), el equipo del servicio decide si activa esta comprobación y revisa sus exclusiones y umbrales. Queda fuera de los siete controles obligatorios del resultado firmado.

El perfil Java validado admite ahora `quality`. Sin
`service/quality-gate.json` comprometido devuelve **NOT_EXECUTED / 0** (antes
NOT_APPLICABLE); no acepta cobertura ni altera las pruebas de entrega.
Use `ENGINE`, `CONSUMER` y el commit completo definidos arriba.

```bash
cat > "$CONSUMER/service/quality-gate.json" <<'JSON'
{
  "schema": "java-quality-gate/v1",
  "include": ["src/main/java/"],
  "exclude": [],
  "thresholds": {"lines": 80, "methods": 80, "branches": 70},
  "limits": {"timeoutSeconds": 300, "maxOutputBytes": 16777216}
}
JSON
git -C "$CONSUMER" add service/quality-gate.json
git -C "$CONSUMER" commit -m 'Enable reviewed Java quality gate'
QUALITY_OUTPUT=/absolute/evidence/fresh-java-quality
bash "$ENGINE/bin/deliver" quality --consumer "$CONSUMER" --output "$QUALITY_OUTPUT"
bash "$ENGINE/bin/deliver" quality --verify "$QUALITY_OUTPUT"
```

80/80/70 es un ejemplo revisable, no un estándar ni garantía de PASS del starter.
El alcance admite archivos o directorios literales terminados en `/` bajo
`src/main/java/`; todas las reglas deben corresponder a entradas comprometidas.
Sin comandos, glob ni opciones JVM. Incluye clases productivas nunca ejecutadas.
Las métricas son **líneas, métodos y ramas**: JaCoCo puede contar constructores e
inicializadores como métodos y no cuenta manejo de excepciones como ramas.
Cobertura no demuestra calidad de aserciones ni seguridad. Un denominador cero
es NOT_APPLICABLE para la métrica y ERROR para su umbral solicitado; los umbrales
se comparan sin redondear.

Requiere Linux, Node fijado, Python, Git, Docker y descarga limitada de JaCoCo/Maven.
No necesita JDK anfitrión. Mantenga **10 GiB libres en Docker, 3,5 GiB en salida y
5 GiB en temporales**, sumando crecimiento cuando comparten filesystem. Una tarea
pesada cada vez. Cada productor tiene 2 CPU, 1 GiB sin swap, un fork, heap de
pruebas de 128 MiB y de Maven/informe de 256 MiB. Timeout de 1–300 s **por fase**;
salida de 4 KiB–16 MiB por log/colección seleccionada; límites fijos de 10.000
entradas, 32 niveles, 512 MiB de trabajo y 128 MiB de evidencias.

JaCoCo **0.8.16**, verificado el 15/11/2026, queda fijado por hashes del ZIP oficial
y agente/CLI en `src/java-quality-toolchain.json`. El POM derivado mediante XML
conserva original, límites y `forkCount=1`; incorpora agente y sesión exactos.
Compila, ejecuta `surefire:test` **una sola vez** y genera informe en otro productor.
El ajuste Surefire exclusivo de calidad permite atribuir aserciones mediante XML;
no cambia el POM del consumidor ni los criterios de entrega.

| Resultado | Código | Interpretación |
| --- | --- | --- |
| PASS | 0 | Pruebas completas y cobertura suficiente. |
| FAIL | 1 | Aserción atribuible o umbral incumplido. |
| ERROR | 2 | Configuración, compilación, descarga, ejecución, agente, asociación, XML, colección o limpieza inválidos. |
| NOT_EXECUTED | 0 | Control ausente, sin aceptación de cobertura. |

Consulte `summary.txt`, `result.json`, `inputs.json`, POM original/efectivo y
`transformation.json`. `compile/`, `tests/`, `report/` conservan comandos, logs,
recibos de proceso/propiedad, Surefire, clases/hashes, datos de ejecución y XML.
Se contrastan IDs de clases, sesión/intervalo y capturas de fuentes/configuración.
Se admite solo el DOCTYPE conocido de JaCoCo, sin resolver DTD ni entidades.
La colección final es estricta y no sigue enlaces. `checksums.json` verifica
bytes locales, no firmas ni autorización de despliegue.

Revise `unit-tests.log` y `errors.json` de cada fase ante errores. Descarga fallida
no significa pruebas ejecutadas. Un recorrido completo puede rechazar una entrada
y terminar la limpieza. Si la retirada o la recogida quedan incompletas,
`result.json` identifica el trabajo de recuperación externo. Use `python3
"$ENGINE/src/java-tests.py" cleanup "$QUALITY_OUTPUT/tests"` sustituyendo la fase
registrada; exige ID, propietario e imagen exactos. No elimine trabajo vivo.

CI usa Ubuntu con Node/Docker y motor por SHA; calidad activa o pruebas ordinarias
una vez, con resumen y verificación incluso al rechazar. El runner alojado retira sus informes. Sin Docker-in-Docker
privilegiado, secretos de publicación ni cambios de admisión. El
[contrato de pruebas](maintainers/java-consumer-validation.md#verificación-de-los-casos-de-calidad-java) distingue fixtures
locales/CI del motor de ejecución alojada en un repositorio consumidor real.

**Mantenimiento en Codespaces.** Para el desajuste universal/NVM examine `type -a node npm npx`,
`node -p 'process.execPath'`, `npm config get prefix` y enlaces resueltos. Ante una
instalación correcta oculta, anteponga `implementation/.tools/bin` de forma
persistente y compruebe shells actuales y nuevas. Si falta npm fijado, reutilice
la descarga oficial y `NPM_INTEGRITY` de `implementation/.devcontainer/install-tools.sh`,
con `--engine-strict`, sin scripts ni `latest`; no ejecute todo el instalador.
`doctor` comprueba herramientas reales, no acredita la selección del perfil.
