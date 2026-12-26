# Validación del consumidor Java — seguimiento de PR #78

## Compatibilidad de Surefire

El POM revisado usa [Surefire 3.7.0](https://github.com/apache/maven-surefire/releases/tag/surefire-3.7.0) con Maven 3.10.0, JDK 25.0.5+8, release 25 y Jupiter 6.1.3. El proveedor integrado de JUnit Platform evita depender de API de proveedores personalizados. Mantenga las dos opciones de JVM como argumentos separados. El proceso usa ProcessBuilder directamente, sin expansión del intérprete de comandos. Exija la suite completa y mantenga `forkCount=1` y `reuseForks=true` en el POM revisado. Mantenga desactivadas la selección del último fallo y las repeticiones. Ambos lectores rechazan marcas de repetición aunque el total de fallos sea cero.

Solo la puerta de calidad deriva un POM tras validar el original byte a byte. Añade JaCoCo 0.8.16 y permite clasificar aserciones JUnit mediante el XML. Un proceso Maven fallido conserva la clasificación de error.

Con el historial Git completo, ejecute `node implementation/tests/integration/java-migration.mjs` para comparar la revisión actual con `7516ad359732`. El consumidor histórico y el actualizado deben conservar las fuentes y recursos personalizados con la calidad desactivada. Cada mezcla de POM o Dockerfile debe fallar en ambos sentidos antes de ejecutar herramientas. El inventario frente al motor de destino debe señalar exactamente los archivos desactualizados, incluso tras restaurar el árbol original en la reversión de prueba. Esta prueba sin red no instala paquetes antiguos. En la entrega real, exija además `consumerCheck=PASS` y el commit comprobado del consumidor en las observaciones Java.

## Verificación de los casos de calidad Java

Desde la raíz del motor ejecute `node implementation/tests/integration/java-quality.mjs "$NEW_DIRECTORY"` con un destino nuevo bajo un directorio temporal propio. Cada aviso de Actions separa el resultado del producto, la integridad de los archivos y la causa observada. Un `ERROR/2` con hashes válidos puede ocurrir antes de compilar. Exija `fixtureAccepted=true` y la causa correspondiente. Los recibos históricos conservan su interpretación original.

Tras comprobar identidad, retirada y Surefire, el caso positivo exige cobertura válida. El de umbral exige un déficit calculado con recuentos exactos y pruebas correctas. El de aserción identifica la única prueba JUnit que debe fallar. La clase sin ejecutar debe aparecer sin cobertura y explicar el incumplimiento al repetir el cálculo sin ella. Los dos errores de recogida requieren que se ejecute la prueba controlada y que el recolector detecte el directorio en lugar de los datos JaCoCo o el enlace exacto de informes sin seguirlo ni recoger el centinela.

En cada caso, `AgentTest` registra una vez las dos CPU efectivas, el máximo de heap de 128 MiB y la sesión activa de JaCoCo de la JVM que ejecuta esa prueba. La reutilización es una opción de configuración. No se registra el identificador de JVM de cada prueba de la suite. La aserción contiene `HTTP 429` y sigue siendo `FAIL/1`. En el séptimo caso, `premature-exit`, se exige salida 73 de la JVM, salida 1 de Maven y `ERROR/2` sin informe de cobertura.

Los fallos imprevistos de descarga, ejecución, evidencias o limpieza invalidan la integración. Consulte `rejectedAt` y el posible síntoma de Maven. Un recorrido completo permite retirar el trabajo tras rechazar la entrada. Si la retirada o la recogida quedan incompletas, compruebe la recuperación. CI retira el directorio temporal. En local corresponde a quien lo creó, sin archivar evidencias de desarrollo.

<a id="container-diagnostics"></a>
## Diagnóstico y recuperación del contenedor

Usa la [tabla de fallos Java](../java-consumer-quickstart.md#cómo-interpretar-un-fallo-de-la-prueba-java)
para el primer paso fallido. Conserva su revisión, ejecución, intento y resultado
original. Un error posterior de recogida o retirada puede exigir recuperación
incluso tras una salida cero. En calidad Java, un fallo operativo sigue siendo
`ERROR/2`. Comprueba `rejectedAt` y los posibles campos de `container` por
separado de las aserciones o los umbrales.

El cliente de metadatos vacía los dos canales con un plazo de 60 s. Rechaza
stdout superior a 1 MiB y examina hasta los últimos 16 KiB de stderr en busca
de errores completos de creación. Docker puede obtener la imagen durante
`create`. No se añade una descarga previa ni un reintento automático del job.
Un número, el cuerpo de una respuesta o una sugerencia de iniciar sesión no
acreditan un estado HTTP. Tras confirmar una salida distinta de cero y recoger
los datos de forma segura, el diagnóstico Maven examina como máximo los últimos
4 KiB y 40 líneas del log propio. Para atribuir una aserción tiene prioridad el
XML reciente de Surefire.

El cliente puede desconectarse antes de que termine el daemon. Sin ID verificado,
un listado vacío deja pendiente la recuperación. Un marcador privado conserva
los conflictos durante la segunda retirada del adaptador de CI. Para retirar
un contenedor existente se exigen recibo, ID exacto, propietario e imagen fijada.
Confirma la ausencia antes de recoger datos. Mantén en privado el trabajo dudoso
y resuélvelo con el responsable del runner antes de repetir o revertir.

Ejecuta la regresión sin red desde la raíz del motor con
`python3 -B -I -S implementation/tests/unit/test_java_consumer.py DockerPreparation RunnerDiagnostics`.
Ante un incidente externo confirmado, respeta `Retry-After`, comprueba la
recuperación una vez con una lectura acotada y confirma que la cola esté vacía.
Reintenta una sola vez los jobs fallidos del mismo candidato. No repitas una
aserción ni un error de integridad para obtener un resultado favorable. Para
revertir la presentación del diagnóstico, revierte en conjunto el productor y
sus proyecciones, conserva las comprobaciones de identidad y retirada y repite
las regresiones. Mantén las imágenes fijadas, las sumas estrictas y los umbrales
de calidad.

## Resolución de Maven

Las pruebas y la puerta de calidad comparten `MAVEN_ARGS` de `src/java-tests.py`. Cada ejecución parte de un repositorio privado vacío. Las fases de calidad lo comparten dentro de esa ejecución, incluidos los fallos de resolución en caché. La construcción de imagen conserva el Dockerfile fijo del consumidor y sus valores de transporte predeterminados. JaCoCo usa herramientas fijadas por separado.

[Maven 3.10.0](https://github.com/apache/maven/blob/maven-3.10.0/pom.xml) incorpora Resolver 2.0.24. El constructor fijado usa [ApacheTransporter](https://github.com/apache/maven-resolver/blob/maven-resolver-2.0.24/maven-resolver-transport-apache/src/main/java/org/eclipse/aether/transport/apache/ApacheTransporter.java). Su [configuración nativa](https://github.com/apache/maven-resolver/blob/maven-resolver-2.0.24/maven-resolver-api/src/main/java/org/eclipse/aether/ConfigurationProperties.java) permite dos reintentos por GET ante 429, 502, 503 o 504. Espera 2 s y 4 s salvo que Retry-After indique otro plazo. Si supera 10 s, abandona la petición. Los límites de conexión e inactividad de lectura son 15 s y 60 s. Los reintentos de E/S aplicables son independientes. El motor nunca relanza Maven. Conservar los 900 s de pruebas y 1–300 s por fase de calidad. Retry-After admite segundos o una fecha HTTP. El texto no interpretable `invalid` activó la espera nativa en la prueba. No se ensayaron valores numéricos negativos. Estos límites se aplican por transferencia elegible y no acotan las solicitudes totales.

Fijar en dos tanto `aether.connector.basic.downstreamThreads` como `aether.dependencyCollector.bf.threads`. El primero limita las descargas por lotes de cada conector y el segundo la recogida de descriptores en anchura. Con ocho rangos de versiones en un repositorio, ambos reducen las solicitudes simultáneas de JAR, POM y metadatos y pueden ralentizar la resolución en frío. El total de peticiones se mantuvo. Cambiar solo `aether.metadataResolver.threads` no aportó ventajas en esta prueba. No hay un límite global ni garantía frente al 429.

Ejecutar `python3 -B -I -S implementation/tests/integration/maven-resolution.py` con Maven 3.10.0 y OpenSSL en PATH. Fijar `JAVA_HOME` en Temurin 25.0.5+8 antes de ejecutar. Comprobar con `mvn -v` y `"$JAVA_HOME/bin/java" -version` que coinciden el entorno de ejecución y la compilación. Maven prioriza `JAVA_HOME` sobre PATH. CI usa `--from-builder` tras probar el servicio para copiar ambas herramientas de la imagen local por digest. La prueba dirige todos los repositorios a la interfaz local, usa modelos nuevos, comprueba esperas nativas, rechaza fallos de TLS y sumas y compara dos grafos en frío. Solo el caso de espera agotada acorta la inactividad de lectura a 300 ms.

La compilación y las pruebas de una ejecución de calidad reutilizan el repositorio privado. Un fallo en caché puede suprimir un GET y perder el estado HTTP original. Separar repositorios entre revisiones de prueba, jobs de CI, consumidores independientes, entregas experimentales y construcción de imagen. Conservar la elección entre pruebas ordinarias y calidad en el workflow inicial. Evitar una descarga preliminar o reutilizar salidas escribibles del consumidor.

La prueba contrasta las esperas positivas programadas por HttpClient con el tiempo entre peticiones GET. Si no puede distinguir una espera cero del intervalo predeterminado o sincronizar el primer lote en dos segundos, el resultado es inconcluso. La comparación mide el pico de concurrencia con solapamiento controlado.

CI copia las herramientas de un contenedor detenido sin montar directorios del host. Verifica su retirada antes de las pruebas y solo anuncia éxito tras borrar las herramientas temporales. Si falla la retirada, conservar el directorio independiente `maven-owner-*` para la recuperación. Usar `python3 -B src/java-tests.py cleanup "$OWNER"` con el directorio exacto del recibo. Nunca retirar un recurso únicamente por su etiqueta.

Interpretar `resolutionScope`, `component`, `failureKind` y el posible `httpStatus` como síntomas. Solo se admiten estados explícitos de transferencia. Ante 429, errores de pasarela o tiempos de espera agotados, aplicar las [reglas de recuperación](#container-diagnostics). Investigar directamente los fallos de acceso, artefactos ausentes, TLS, metadatos y sumas. Mantener la verificación estricta para rechazar contenido sin suma o incoherente incluso tras la relectura interna del conector. No inferir una causa de `unknown` ni reintentar basándose solo en el log.

## Nuevas entregas y custodia persistente — 10 de noviembre de 2026

Java `delivery-GKchqp9L` y Node `delivery-wZNLxGVu` **PASS** en el motor real
`e083164f749babc070378be052b90577fc4a7d71`, partiendo del árbol limpio. Este registro
añade ejecuciones nuevas; no reasigna recibos históricos. El commit documental
final y las identidades de CI push/PR se registran en PR #78. Revisión humana pendiente.

Al reanudar faltaba `/tmp/pr78-20261109-fresh-temp/` y `/tmp` mostraba otro
dispositivo. El propietario indica que no reinició Codespaces; la causa es
indeterminada. Los consumidores y bytes DB de esos intentos ya no están disponibles.
Los tres paquetes del 9 de noviembre siguen intactos y se reverificaron sus hashes
externos y 67/179/166 internos. Se conserva explícitamente esa pérdida de custodia;
no se reconstruyeron originales. El propietario autorizó intentos nuevos.

Los nuevos consumidores se inicializaron y confirmaron en repositorios separados
bajo `/workspaces/pr78-20261110-consumers/`, con bundles Git verificados en
`implementation/evidence/raw/pr78-20261110-custody/`. Identidades sintéticas:

| Consumidor / sufijo de `https://example.invalid/` | Commit |
| --- | --- |
| Java / `pr78-20261110-java` | `383da64f1b4a15ed668fd677303a633765b450c9` |
| Node / `pr78-20261110-node` | `27768fc2fc2f2a6e4f4fa32dbf429840843f06e3` |

Ambas entregas pasaron captura inmutable, pruebas reales, build fijado, SBOM y
esquema completos, análisis de vulnerabilidades, cuatro evidencias autenticadas,
vínculos exactos, admisión restringida, rollout y HTTP. `/version` identifica cada
commit consumidor y los Pods ejecutan el digest verificado. Java conserva **192Mi**.
El rechazo dirigido cambió solo `engineCommit` en la política aislada de resultados:
`CONSUMER_BINDING_engineCommit`, atribuido únicamente a
`pr78-tfm-results / autogen-require-results`; restaurar aceptó la misma imagen.
Las políticas originales no cambiaron y los recursos aislados se retiraron por UID.

Los paquetes Java/Node verificaron 179/166 hashes internos. Las DB comprimidas
(1.200.301.121/174.320.305 bytes) se conservaron además en el workspace, dentro de
`database-material/`, con sidecars, lectura completa de miembros contra sus
identidades y verificación del SHA-256 tras copiar. Los originales nuevos siguen
en `/tmp/pr78-20261110-work/`, pero ya no son la única copia. El primer intento del
helper Node esperaba un recibo exclusivo de Java y falló antes de escribir; el
error se conserva y la copia posterior comprobó la identidad de origen tras la
entrega. No se modificaron informes. El
[registro EN](../../EN/maintainers/java-consumer-validation.md#renewed-delivery-and-durable-custody--10-november-2026)
contiene todos los digests, archivos, SHA-256, identidades DB y límites.

Se reutilizó la imagen devcontainer verificada, sin reconstruir el Codespace activo.
Hook, smoke no-root sin autenticación, doctor y 10 pruebas de entorno pasaron:
Node 24.22.1, npm 12.2.2, Codex 0.167.0. La suite compartida completa ya pasó en
`1517eae`; solo documentación cambió hasta `e083164`. Los 69 inputs de cada
consumidor conservan bytes y modos ejecutables. CI del head documental final y sus
artefactos Java normal/negativo se verifican en el handoff. También se verificaron
CI push/PR 42659620418/42659635742 de `e083164`. No se justifica otra integración
de perfil fijo: no cambió runtime compartido. No se ejecutaron catálogo ni hosted.

Ejecución secuencial en el host de 2 CPU/8 GB autorizado; los tres perfiles conservan
4 CPU/16 GB/32 GB. Cleanup soportado retiró ambas entregas; luego se retiraron el
contenedor auxiliar y sus dos volúmenes identificados. A las 07:59:40 UTC no quedan
contenedores ni volúmenes: Docker/workspace tiene **10.190.204.928 bytes** y
1.717.688 inodes libres; `/tmp`, **30.327.496.704 bytes** y 2.948.457 inodes.
Consumo neto retenido: 1.395.859.456 bytes de workspace y 11.549.655.040 temporales.
Se preservaron imágenes/cachés previas y paquetes históricos; sin prune general.
La aceptación técnica está completa; revisión humana, instalación efectiva de la
extensión/inicio de sesión, producción y soporte Java general no se infieren.

## Aceptación en Codespace nuevo — 9 de noviembre de 2026

Este seguimiento sustituye el estado bloqueado de los registros históricos de abajo.
Motor integrado: `1517eae9b8bca75ca8c5cf8c58acae42738eda0d`. Java
`delivery-YoZBjqac` y Node `delivery-vJaLLQ4B` **PASS**, con consumidores independientes,
cuatro evidencias autenticadas, admisión restringida, digest desplegado y HTTP.
Java conserva 192 MiB. La prueba aislada rechazó únicamente
`CONSUMER_BINDING_engineCommit` y aceptó la misma imagen tras restaurar la expectativa;
se retiraron recursos por UID y las políticas originales no cambiaron.

El primer intento `delivery-2S0pATl4` conserva su rechazo por CVE-2026-109518,
APT 2.8.3. Se fijaron solo apt/libapt-pkg6.0t64 2.8.4ubuntu0.1 desde la instantánea
firmada Ubuntu 20261109T000000Z antes de crear consumidores nuevos. No se relajaron
políticas, pins de imagen ni límites. Se verificaron los tres paquetes y sus
67/179/166 hashes internos; el [registro EN](../../EN/maintainers/java-consumer-validation.md#fresh-codespace-acceptance--9-november-2026)
contiene commits, identidades sintéticas, digests, SHA-256 y DB exactos.

npm 11.19.1 → 12.2.2 y Codex 0.164.0 → 0.167.0 se verificaron contra metadatos
oficiales, compatibles con Node 24.22.1. El instalador existente verifica npm antes
de instalarlo; Codex conserva lock aislado y `/opt/codex`. Build completo, hook y
smoke sin autenticación como `node` pasaron. Los tres perfiles conservan
4 CPU/16 GB/32 GB y `openai.chatgpt`; no se observó instalación efectiva de la
extensión remota. Inicio de sesión interactivo privado: `codex login`.
El host real tenía 2 CPU/8 GB; el propietario autorizó continuar secuencialmente.
No se reinició el Codespace activo. Doctor pasó en el contenedor configurado.

Las pruebas Java reales y el negativo de enlace pasaron: Maven terminó correctamente,
la colección rechazó el enlace, retiró el productor y no conservó contenido externo.
Los recibos de CI, suite final, continuidad de bytes/modos y capacidad final se
conservan en `implementation/evidence/raw/pr78-20261109-fresh/` y PR #78.
Los paquetes antiguos no se transfirieron ni reverificaron en este entorno.
Se conservan consumidores y DB en `/tmp/pr78-20261109-fresh-temp/`; preservar ese
montaje antes de reiniciar. La evidencia ignorada no está en Git.
El SBOM Java identifica Ubuntu, 108 paquetes Debian y la aplicación, no el JRE
Temurin como componente separado. No demuestra inventario completo ni soporte de
frameworks. OIDC alojado, publicación pública, producción y catálogo quedan fuera.
Revisión humana y decisión de merge **pendientes**; no se fusionó la PR.

Suite final PASS: doctor, 10 pruebas de entorno, 1.096 de servicio/unidad,
132 Python de políticas, Conftest/Kyverno, criptografía offline, workflows,
153 de defensa y 22 de release. Inventario: 854 rutas/11 pruebas; 192 enlaces
relativos/anclas y whitespace correctos. Los 69 inputs de cada consumidor
conservan bytes y modos ejecutables del motor integrado tras editar documentación.
A las 16:55:05 UTC no quedan contenedores ni volúmenes; se retiraron también el
contenedor de validación y sus dos volúmenes identificados. Docker/workspace:
12.376.997.888 bytes libres; `/tmp`: 23.369.474.048. Se conservan cachés
reproducibles y material DB; no se hizo prune general.

El [registro detallado único en inglés](../../EN/maintainers/java-consumer-validation.md#pr-78-review-follow-up--9-november-2026)
conserva revisiones, comandos, hashes, fallos y límites. La
[guía Java](../java-consumer-quickstart.md) contiene los comandos operativos.

Se partió de `25ba72af5393ed37b5441bdbd00698f733a8e8c4`, sin descartar los archivos
npm ajenos. Dos reproducciones con dobles de Docker y un sentinel inocuo fallaron
antes de corregir: recolección de enlaces externos y ENOSPC que impedía cleanup y
sustituía el timeout. Ahora se retira el productor verificado antes de leer salidas;
se usan descriptores relativos sin seguir enlaces, fstat y límites de entradas/bytes.
Se rechazan enlaces, FIFO/socket y otros objetos no regulares, también en JAR/POM.

El retiro se intenta aunque falle ejecución o evidencia. Se conserva el error
primario y se registran errores secundarios por separado; no hay PASS con errores
pendientes. Sin retiro confirmado no se recopila y se preserva trabajo/recibos
para recuperación. Los informes originales mantienen bytes, mtime y hashes.

Las regresiones sintéticas cubren tipos de archivo, carreras al abrir, informes,
límites, ownership y errores de escritura/lectura/hash/retiro. CI añade una prueba
real secuencial del enlace inocuo después de las pruebas Java normales; ese límite
no demuestra admisión ni entrega. Los resultados exactos se enlazan desde el
registro inglés y la descripción de la misma PR. Revisión humana pendiente.

El inventario del 9 de noviembre a las 13:58:13 UTC encontró 8.364.621.824 bytes
libres en Docker/workspace, con **2.372.796.416 bytes adicionales necesarios** solo
para alcanzar la puerta Java de 10 GiB. `/tmp` es independiente y no amplía Docker.
No hay contenedores ni paquetes APT descargados. Los volúmenes históricos carecen
de recibos inmutables de montaje suficientes para autorizar borrado. **0 bytes
recuperados**; se conserva evidencia, snapshots, imágenes y volúmenes.

La ruta antigua `/tmp/java-consumer-trial` no existe en esta sesión; las copias en
`implementation/evidence/raw/java-consumer-trial/` sí. No se atribuyen recibos
antiguos al runner corregido ni se reconstruyen originales perdidos. La entrega
Java completa, DB actuales/SBOM de imagen, rollout a 192 MiB, rechazo de admisión
y restauración, y entrega Node siguen **NOT_EXECUTED** para esta corrección.
Son bloqueos de merge. No se crea otro archivo grande en almacenamiento limitado.

El handoff inglés indica cómo transferir paquetes y sidecars existentes, evidencia
histórica, recuperación privada y snapshots a un Codespace con capacidad verificada,
comprobar hashes, fijar el commit exacto del motor y crear intentos nuevos. Conserva
las puertas de capacidad, perfiles/productores, siete controles y cuatro evidencias.
OIDC hosted, publicación, producción y catálogo completo siguen NOT_EXECUTED.

El fix runtime es `7a0127a5d435f2f34fec652c151d1a839bb0a012`. Push CI
42631337823 y PR CI 42631348008 pasaron en intento 1. En ambos, dos pruebas Java
reales pasaron y el enlace inocuo fue rechazado después de Maven exit 0 y retiro
confirmado. Se descargaron ambos ZIP; digest GitHub y hashes internos coinciden,
sin enlaces ni bytes del sentinel en los 20 archivos de cada artefacto, incluida
la evidencia del intento rechazado. El registro inglés conserva IDs/hashes exactos.
Los cambios posteriores son documentación; se verifica continuidad de los 70
inputs canónicos. La PR y `final-head-ci.json` registran HEAD final y su CI propia.
Esto no elimina el bloqueo de las entregas locales ni demuestra admisión.
