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

## Requisitos y creación

Utilice las herramientas Linux AMD64 del motor. Java local y reconstruir el
devcontainer no son necesarios para la prueba en contenedor. Inspeccione CPU/RAM,
`df -B1`, `df -i`, contenedores, volúmenes y builders. Docker necesita **10 GiB
libres**: reserva de 3 GiB, crecimiento existente de 5 GiB y margen Java de 2 GiB.
Evidencia necesita 3.5 GiB libres; origen y snapshot de DB, 7 GiB cada uno. Si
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
export PATH="$ENGINE/implementation/.tools/bin:$PATH"
make -C "$ENGINE/implementation" doctor
bash "$ENGINE/bin/deliver" init "$CONSUMER" \
  --profile java-http-consumer/v1 \
  --repository "$SERVICE_REPOSITORY" --engine-commit "$ENGINE_SHA"
git -C "$CONSUMER" init
git -C "$CONSUMER" add .
git -C "$CONSUMER" commit -m 'Initialize independent Java consumer'
bash "$ENGINE/bin/deliver" check --consumer "$CONSUMER"
```

`init` verifica el pin y rechaza destinos no vacíos; no copia el motor. `check`
comprueba inputs/modes Git inmutables, configuración, cadenas origin y herramientas;
no demuestra pruebas, análisis, admisión ni propiedad remota. Se capturan main,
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

Cuando falla la prueba independiente, el runner imprime un registro JSON `Java test summary`. Consulta primero `phase`, `category` y `reason`. `processExitCode` es el código observado del proceso del contenedor y puede ser nulo. `commandExitCode` es el del comando Python. Make puede devolver 2 cuando Python devuelve 1. `cleanup` y `temporaries` describen el productor propio y su directorio privado de trabajo. Si indicaste un destino nuevo para los informes, te corresponde retirarlo.

El ejecutor cuenta aserciones en XML recientes de Surefire tras retirar el productor. Para fallos de compilación, resolución y JVM examina como máximo los últimos 4 KiB y 40 líneas de su propio log. Si Actions indica `dependency-resolution`, consulta `failureKind`, el alias revisado y el estado HTTP si consta. Las señales incompletas o contradictorias pueden dar `unknown`. Mantén la comprobación estricta de sumas. El resumen y la anotación del fallo sobreviven a la retirada de informes. Consulta [diagnóstico y límites de Maven](maintainers/java-consumer-validation.md#resolución-de-maven).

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

<a id="recuperacion-de-la-prueba-independiente"></a>

Si se interrumpe una prueba Java independiente, cierre el proceso de prueba y revise sus informes. Use el directorio de salida original para retirar el contenedor identificado y el directorio de trabajo privado registrado:

```bash
python3 "$ENGINE/src/java-tests.py" cleanup-work "$TEST_OUTPUT"
```

El subcomando `cleanup` retira solo el contenedor. Tras la verificación, el llamante también retira su propio directorio de informes `TEST_OUTPUT`.

Diagnóstico: fuentes (`consumer-inputs.json`, `run.log`); pruebas/descargas Maven
(`unit-tests.log`, `java-test-exit.txt`, `java-test-reports/`); descarga imagen/tool
(salida original); DB/análisis (`database-download.log`, `java-database-download.log`,
`database-identity.json`, `sbom-generation.log`, `vulnerability-scan.log`); rechazo
(`analysis.json`, `admission-failure.json`). Errores de descarga no son pruebas
realizadas; errores de red/escáner no demuestran detección.

OIDC alojado, publicación pública, producción y catálogo completo: **NOT_EXECUTED**.
Licencia, custodia y revisión humana permanecen como decisiones separadas.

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

1. Anote el commit actual del consumidor y el SHA del motor. Compare
   `templates/java-http/` en las revisiones anterior y nueva del motor.
   Revise las diferencias locales antes de editar. Conserve la identidad del
   servicio, fuentes, pruebas, recursos y, si existe, `service/quality-gate.json`.
2. En un único commit dedicado del consumidor, actualice `engine.commit` en
   `golden-path.json` al nuevo SHA completo y haga coincidir `service/pom.xml`,
   `service/Dockerfile` y `service/.dockerignore` byte a byte con la plantilla
   nueva. Revise también los cambios de `.github/workflows/ci.yml`. Detenga
   la entrega si hay conflictos.
3. Antes y después de migrar, compare con el motor de destino limpio mediante
   `python3 -B "$ENGINE/implementation/scripts/dependencies/maintenance.py" inventory --consumer "$CONSUMER"`.
   El código 1 enumera las rutas desactualizadas. Exija 0 y `compatible` antes de
   ejecutar `check` y la entrega de desarrollo anteriores. Repita `quality` si está
   habilitado. La coincidencia de archivos por sí sola no autentica paquetes.
   Contraste las versiones instaladas con el SBOM del digest desplegado y revise
   el análisis del sistema operativo.

**Recuperación.** En caso de fallo, aísle el servicio afectado. Restablezca juntos
el SHA del motor y los archivos fijos desde una revisión segura, aprobada y verificada.
Conserve los cambios ajenos. Revierta el commit de migración solo si su padre sigue
siendo seguro. Repita los controles en el SHA recuperado. Nunca vuelva a desplegar
la revisión vulnerable.

## Puerta optativa de calidad Java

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

Para el desajuste observado universal/NVM: examine `type -a node npm npx`,
`node -p 'process.execPath'`, `npm config get prefix` y enlaces resueltos. Ante una
instalación correcta oculta, anteponga `implementation/.tools/bin` de forma
persistente y compruebe shells actuales y nuevas. Si falta npm fijado, reutilice
la descarga oficial y `NPM_INTEGRITY` de `implementation/.devcontainer/install-tools.sh`,
con `--engine-strict`, sin scripts ni `latest`; no ejecute todo el instalador.
`doctor` comprueba herramientas reales, no acredita la selección del perfil.
