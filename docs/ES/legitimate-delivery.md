# Una entrega legítima de quotes-node

[Guía](README.md) · [English](../EN/legitimate-delivery.md) ·
[Etapas y controles](how-it-works.md) · [Implementación](../../implementation/docs/ES/architecture.md#organización-implementada-y-dependencias)

`bash bin/deliver local` construye una imagen quotes-node, comprueba y firma sus
evidencias, autoriza su despliegue en kind local efímero, observa la carga y
retira los recursos y resultados temporales al finalizar.

<a id="preparar-y-ejecutar"></a>

## Requisitos y capacidad

Usa Linux AMD64, el entorno Codespaces/devcontainer fijado, Docker y red. Desde
la raíz del repositorio, añade las herramientas locales a PATH si hace falta,
instala las dependencias de esquemas solo si faltan y comprueba el entorno:

```bash
export PATH="$PWD/implementation/.tools/bin:$PATH"
make -C implementation setup-validation  # Solo si faltan las dependencias fijadas.
make -C implementation doctor
```

Confirma la fuente en Git antes de ejecutar. Se rechazan cambios versionados y
archivos sin seguimiento en las entradas seleccionadas. Cada entrega recibe una
identidad nueva; no se admite reanudar ni seleccionar estado con `GP_STATE_DIR`.
Cada reintento crea un identificador nuevo.

Comprueba capacidad real; usa la raíz de Docker indicada por el comando:

```bash
nproc
free -h
docker info --format '{{.DockerRootDir}}'
df -h /workspaces /tmp /var/lib/docker
df -i /workspaces /tmp /var/lib/docker
docker system df
```

Conserva **3 GiB de reserva más crecimiento por operación**: inicialmente 5 GiB
para Docker en frío (unos **8 GiB libres en total**), 512 MiB para evidencias en
su filesystem y 2 GiB de trabajo de DB antes del análisis. Estos controles pueden
detener la ejecución; 32 GB nominales no equivalen a espacio libre. Un `/tmp`
separado no aumenta `/workspaces`. Ejecuta un solo clúster/integración local a la
vez. No reduzcas controles ni elimines recursos ajenos para forzar una ejecución.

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

La limpieza comprueba la identidad de la ejecución y rechaza recursos activos, ajenos o sustituidos. El diagnóstico puede contener datos privados. El modo candidato conserva sus originales para verificación explícita. Los recibos anteriores a M1 conservan su propio procedimiento de retirada.

## Finalizar un candidato local identificado

El modo candidato conserva originales; no crea un archivo. Para una validación
final nueva, registra primero los commits revisados de fuente y motor y ejecuta
una entrega local del alcance elegido:

```bash
# En el checkout revisado del motor; para quotes-node fijo ambas identidades son este SHA.
ENGINE_SHA=$(git rev-parse --verify 'HEAD^{commit}')
SOURCE_SHA="$ENGINE_SHA"
bash bin/deliver local --evidence-mode candidate
# Node/Java independiente: registra SOURCE_SHA desde el checkout confirmado del consumidor,
# comprueba que su pin de motor en golden-path.json coincide con ENGINE_SHA y ejecuta:
# bash bin/deliver local --consumer /absolute/consumer --evidence-mode candidate
```

Usa como `RUN_DIRECTORY` la ruta absoluta `recoveryDirectory` que imprime esa
invocación terminada. Revisa su `delivery-config.json` frente al perfil aprobado,
identidades de fuente/motor y rutas reales del run; después registra su SHA-256
fuera del run en el resumen de revisión del candidato. Este hash de configuración,
con rutas asignadas en ejecución, no se puede elegir antes de que se creen dichas
rutas. No extraigas identidades de un archivo no confiable para presentarlas como
expectativas independientes.

```bash
CONFIG_SHA256=$(sha256sum "$RUN_DIRECTORY/delivery-config.json" | cut -d ' ' -f 1)
# OUTPUT_DIRECTORY debe ser un directorio absoluto nuevo fuera de todo el árbol propio del run.
python3 src/finalize-candidate.py create --run "$RUN_DIRECTORY" \
  --output "$OUTPUT_DIRECTORY" --source-sha "$SOURCE_SHA" \
  --engine-sha "$ENGINE_SHA" --configuration-sha256 "$CONFIG_SHA256"
```

El finalizador admite una entrega local terminada, fija o de consumidor Node/Java
independiente. Exige recibo original de ciclo de vida en modo candidato, raíz propia
sin cambios, productores original/adoptados retirados, resultado de finalización,
`lifecycle-summary.json` original inmutable y originales vinculados de fuente/
configuración/etapas. Adquiere el lock del ciclo de vida y rechaza recuperación
concurrente. Exige el recibo actual `linux-subreaper/v1` y la inactividad confirmada.
No admite desarrollo, recibos legacy/ausentes, candidatos de más de siete
días, etapas incompletas, identidades mezcladas ni originales ausentes. Un fallo
anterior a la captura de fuente puede conservarse como diagnóstico, pero no se puede
reparar inventando vínculos del candidato ni reconstruyendo informes desde un resumen.

`create` prepara con seguridad nombres públicos explícitos y patrones de ejecución acotados, reutiliza empaquetador
y verificador, restaura en un directorio nuevo acotado y vuelve a comprobar identidad
y hashes originales. Produce `.tar.gz`, sidecar `.sha256` y `verification.json` solo
para esta operación explícita del candidato. Salida cero significa comprobaciones
locales de custodia completas, **no entrega aceptada**: consulta `candidateOutcome`,
`lifecycleOutcome` y los estados funcional/de limpieza/conservación archivados.
El resumen original del supervisor y cada `lifecycle-recovery-<uuid>.json` separado
se conservan sin cambios; una recuperación correcta nunca borra un error anterior.
Un resumen original ausente no se puede reconstruir desde recuperación.
Ante error sale con código no
cero; una salida parcial carece de recibo de verificación correcto, los originales
permanecen intactos y no hay publicación.

Por defecto, `authenticity.status` es `NOT_EXECUTED`. No es un modo de verificación
keyless. Para volver a autenticar los bundles locales guardados, añade
`--public-key /absolute/independently-approved-public-key.pem` a **create**. La clave
debe estar fuera de todo el árbol propio del run (incluidos los directorios privados/
de datos), coincidir con la pública conservada y tener una huella
aprobada independientemente durante la validación. Copiar la clave pública del run
a otro lugar no establece confianza. Si no se estableció ese ancla para la clave
local generada por el run, conserva el resultado explícito `NOT_EXECUTED`.

Con esa ancla, Cosign verifica cada bundle disponible de imagen/SBOM/procedencia/
resultados contra el digest exacto de imagen y tipo de predicado; el objeto autenticado
debe coincidir con el statement registrado. `VERIFIED_LOCAL_BUNDLES` cubre esos objetos
bajo el modelo existente de clave local. No demuestra GitHub OIDC, transparencia,
estado actual del registro, corrección de políticas, reproducción de admisión ni
aceptación de release. `releaseReadiness` permanece `NOT_EVALUATED` y `publication`,
`NOT_EXECUTED` en todos los modos.

Registra el SHA-256 del archivo resultante de la verificación local correcta en el
resumen del candidato. La verificación/restauración posterior exige ese hash conservado
independientemente y las mismas identidades revisadas; no basta con el checksum
adyacente al archivo:

```bash
python3 src/finalize-candidate.py verify --archive "$ARCHIVE" \
  --archive-sha256 "$ARCHIVE_SHA256" --source-sha "$SOURCE_SHA" \
  --engine-sha "$ENGINE_SHA" --configuration-sha256 "$CONFIG_SHA256"
python3 src/finalize-candidate.py restore --archive "$ARCHIVE" \
  --archive-sha256 "$ARCHIVE_SHA256" --output "$FRESH_RESTORE_DIRECTORY" \
  --source-sha "$SOURCE_SHA" --engine-sha "$ENGINE_SHA" \
  --configuration-sha256 "$CONFIG_SHA256"
```

Todas las rutas deben ser absolutas y canónicas. `verify` realiza y retira una
restauración temporal; `restore` correcto deja un directorio nuevo bajo responsabilidad
del llamante. Si falla la validación, se retira su salida parcial nueva; el archivo
y los originales permanecen. Ambos comprueban integridad/identidad y muestran los resultados criptográficos
anteriores como `recordedAuthenticity`; **ninguno repite autenticación criptográfica**,
y su `authenticity` actual es `NOT_EXECUTED`. El archivo permite auditoría, no es un
entorno de reejecución: no incluye bytes de fuente/toolchains, imágenes ni DB del
escáner. Los archivos desconocidos quedan excluidos incluso con sufijo `.json`,
`.txt` o `.log`; nuevas salidas públicas requieren cambio explícito de la selección
y tests. Se excluyen claves privadas, credenciales/tokens, kubeconfigs, estado privado,
cachés y workspace. La selección no sanea secretos arbitrarios escritos por error en
informes públicos reconocidos: revisa esos originales antes de la custodia. El hash
del paquete no demuestra quién ejecutó un informe local sin firma.

Los límites son 256 MiB de material público/expandido, 2 000 archivos, profundidad
acotada y reserva de tres GiB más crecimiento previsto y 10 000 inodos. Superar el
límite produce error, no omisión de originales obligatorios. Estos límites finitos
se aplican a create/verify/restore del candidato; el verificador histórico genérico
conserva sus valores predeterminados sin límite de tamaño/número de miembros. El finalizador nunca
publica ni borra originales. Tras custodia remota autorizada por separado, verifica
bytes remotos y comprobaciones aplicables de confianza/recuperación antes de retirar
copias de trabajo. Cierra procesos y elimina solo directorios propios de restauración/
salida/run cuya identidad e inactividad estén comprobadas; `cleanup` del candidato
retira recursos de ejecución, pero conserva originales. Si falla la publicación,
conserva la única copia necesaria para recuperar, con propietario/tamaño/caducidad,
e informa de custodia incompleta. No hagas prune ajeno ni presentes este recibo local
como publicación.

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
la del publicador. Los datos de escaneo nuevos se ubican bajo la raíz de la ejecución. Las entradas externas que suministra el usuario siguen bajo su control.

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
