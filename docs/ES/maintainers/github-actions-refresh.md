# Actualización de GitHub Actions

## Revisión coordinada · 23 de diciembre de 2026

El [stack #139](cloud-execution-plan.md#m271) integró #136–138 en `79df2b271685` con el árbol revisado `094a9869cb57`. Ambas propuestas originales están cerradas sin integrar. [#126](https://github.com/tfm-goldenpath/golden-path-lab/pull/126) solo modificó los workflows de la raíz. [#127](https://github.com/tfm-goldenpath/golden-path-lab/pull/127) omitió la revisión independiente de la versión. En `b31c152` ambos parches originales fallaron en sus respectivos controles.

La [tabla de commits y cambios upstream](../../EN/maintainers/github-actions-refresh.md) identifica las tres etiquetas revisadas. setup-node v7.2.0 usa node24 internamente y el token predeterminado para la API de GitHub. Si falla esa consulta, la alternativa para el manifiesto en crudo no envía el token. Los alias estables excluyen versiones preliminares por defecto. El único cambio de ejecución de la compuesta upload-pages-artifact v5.0.1 es su acción anidada upload-artifact v7.0.1, que conserva node24 y las entradas y actualiza la biblioteca HTTP incluida. Las subidas directas siguen en v7.0.2.

Aplica los [controles de coordinación](dependabot-tooling.md) a las seis declaraciones de setup en cinco workflows de la raíz y a la CI de ambas plantillas. Los consumidores existentes deben actualizar sus propias copias. Mantén Node `24.22.1`, la caché del gestor desactivada y las entradas de mirrors, tokens personalizados y `allow-alpha` ausentes. El SHA de la acción no congela el manifiesto remoto de versiones. Comprueba los alias expandidos de Lane A y los jobs experimentales de producción y admisión antes de cada lanzador.

Solo el workflow manual desde main puede entregar el [sitio verificado](../../../implementation/docs/ES/defense/github-pages.md) a la compuesta. Conserva `include-hidden-files: false`. En Linux tar sigue los enlaces, por lo que el verificador debe rechazar enlaces y archivos inesperados antes de empaquetar. La comparación de bytes sintéticos cubre el empaquetado local. Subida y despliegue reales siguen **NOT_EXECUTED**.

Para un stack nuevo, compara la última capa con su base directa y con main antes de integrarlo. Una capa de pruebas puede tener la lista directa vacía y mantener ambas filas acumuladas en `REVIEW_REQUIRED`. Para revertir, restaura conjuntamente las llamadas afectadas, las copias de las plantillas y los controles independientes de SHA, versión y lanzador. Repite las pruebas de políticas, lanzadores, empaquetado y análisis acumulado. Conserva el sitio congelado y su lock.

## Revisión histórica · 3 de noviembre de 2026

Rama `chore/github-actions-refresh`, desde main fusionado
`0b2ab83d24b1841e19f9ef52fd956ac7f6ce4ee4` (PR #69).
El [registro EN](../../EN/maintainers/github-actions-refresh.md) conserva la tabla
completa de versiones, SHAs y fuentes oficiales consultadas el 3 de noviembre.
No cambia dependencias de aplicación, pins de herramientas de seguridad,
admisión, conclusiones del benchmark ni la demostración congelada.

## Cambios y compatibilidad

Se actualizan setup-node 7.0.0 → 7.1.0, upload-artifact 7.0.1 → 7.0.2,
upload-pages-artifact 4.0.0 → 5.0.0, configure-pages 5.0.0 → 6.0.0 y
deploy-pages 4.0.5 → 5.0.1, manteniendo referencias completas a commits oficiales.
Checkout 7.0.1, attest 4.2.2 y devcontainers/ci 0.3.1900000450 siguen vigentes y
sin cambios de implementación. Se precisa el comentario de versión del último.
Los tags consultados resuelven directamente a commits; se inspeccionó `action.yml`
en cada commit, además de las notas, requisitos y metadatos disponibles.

Las Actions JavaScript seleccionadas usan Node 24; configure/deploy Pages pasan
de Node 20 a 24. Requieren runner ≥2.327.1; checkout conserva su requisito adicional
≥2.329.0 para operaciones Git autenticadas dentro de Docker actions. El Node de
aplicación/tooling sigue fijado en **24.22.1**: no es el runtime interno de las Actions.
Se mantienen Ubuntu 24.04 alojado, permisos, `persist-credentials: false`, historial
completo donde se exige, timeouts, concurrencia, limpieza y propagación de fallos.

Las tres invocaciones de setup-node declaran `package-manager-cache: false`, sin
entrada `cache`: evita introducir caché automática por futuros cambios de metadatos,
especialmente en entrega privilegiada y mediciones pareadas. No deshabilita el
tool cache local del runner para la distribución Node. La 7.1.0 incorpora
mejoras de resolución/versiones y dependencias; upload-artifact 7.0.2 incorpora el
cliente 6.3.1 con reintentos 429/Retry-After. Configure mantiene `enablement: false`
y deploy conserva `page_url`, con cambios en el sondeo/reintentos.

La dependencia anidada de upload-pages-artifact 5.0.0 sigue siendo
upload-artifact **7.0.0**, SHA `bbbca2ddaa5d8feaa63e36b76fdaad77386f024f`,
con cliente artifact `^6.2.0`. Actualizar referencias directas a 7.0.2 no la cambia.
Se conserva el composite oficial y se comprueba su transporte real, sin fork ni
afirmar que todas sus dependencias son las últimas.

Las ocho consultas de avisos públicos por repositorio no devolvieron entradas;
las consultas npm localizaron GHSA-6q32-hq47-5qq3 (artifact 2.0.0–<2.1.2) y
GHSA-9w6v-m7wp-jwg4 (http-client <1.0.8). Los rangos artifact revisados excluyen el
afectado, incluido el cliente API separado `^2.1.8` de deploy-pages. Esto no es una
auditoría transitiva completa ni demuestra ausencia de vulnerabilidades. Se
conservan los 404 de README/package.json en la raíz del tag de distribución de
devcontainers/ci junto con la definición real de la Action.

## Política y empaquetado

La excepción privilegiada de [workflow.rego](../../../implementation/policies/conftest/workflow.rego)
solo cambia los dos SHAs exactos revisados. Las pruebas siguen rechazando refs
incorrectas/flotantes, pasos arbitrarios, permisos ampliados, variables extra y
bypass de guardas/dependencias. Se conserva ejecución manual desde main, validación
previa, entorno GitHub Pages y prohibición de habilitar Pages. Se usa el parser
Conftest existente, sin añadir PyYAML.

Se descargó el transporte congelado existente y se validó **antes de extraerlo**
con [pages.py](../../../implementation/scripts/defense-demo/pages.py). Su SHA-256
sigue siendo `deba74a10eb63503cfbe58b1e447f3d1cbb06a2ed9f404ddd0c2519c4cbf7a92`.
Los **541 archivos / 60.567.916 bytes** no tienen componentes ocultos. El tar local
con el comando Linux del composite conserva todos sus hashes y tamaños; se
comprueban rutas y tipos sin extraer el tar resultante. La validación previa
rechaza enlaces/archivos especiales antes de que el composite desreferencie.
`include-hidden-files: false` conserva este sitio y excluye material oculto.
No se regeneró el sitio, el lock, los checksums ni ninguna evidencia histórica.

CI ordinaria añade un smoke sintético de tres archivos y marcadores ocultos
inofensivos, asociado al SHA/run/intento. Usa el composite fijado, sin permisos
Pages ni despliegue. El [helper](../../../implementation/tests/integration/actions-artifact-smoke.py)
valida ZIP/tar descargado sin extraer, comparando con hashes calculados a partir
de la entrada esperada y la identidad del run elegida externamente. Rechaza
faltantes, extras, corrupción, identidades incorrectas, enlaces y rutas ambiguas.
El artefacto smoke caduca al día; se conservan recibos fuera de Git. La evidencia
estática mantiene sus 14 días y subida `always()`, incluidos fallos.

## Validación y límites

Salidas originales y recibos en
`implementation/evidence/raw/github-actions-refresh-20261103/`, ignorado por Git.
Las pruebas locales registran SHA base y hashes de archivos modificados; no se
atribuyen a commits posteriores. Entorno inicial: 4 cores, 15 GiB RAM observados,
8,6 GiB libres en workspace y 108 GiB en `/tmp`, sistemas distintos. Se conserva
reserva ≥3 GiB; no hubo builds, clúster, registro, bases de escáner, benchmark ni
instalaciones. Validación local PASS con `PATH="$PWD/implementation/.tools/bin:$PATH"`:
`doctor`, suite compartida (9 entorno, 1.000 servicio/unitarias, 119 políticas Python,
153 defensa, 22 release, Cosign local, F01/F02 y Rego/Kyverno); 4 pruebas de workflow,
5 de artefactos, 112 contratos alojados/fuente, 16 Lane A y 13 publicación congelada;
Conftest 45/45, inventario exacto de 534 rutas, 10 regresiones de inventario,
160 enlaces locales y `git diff --check`. La comparación estructural conserva todo
lo ajeno a los cambios enumerados. Las regresiones de inputs explícitos fallaron
primero por su ausencia y pasan tras el cambio. El registro EN conserva los
resultados CI y descarga por commit, separados de las comprobaciones locales.

La [CI push 41668073074](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/41668073074)
pasó sobre `3bae81443f98949b93bf3dcd975e4731e062d37d`, con runner **2.338.2**,
Node 24.22.1, checkout/setup-node, suite completa y ambos upload-artifact (directo
7.0.2 y anidado 7.0.0). Se descargaron los dos artefactos: los ZIP de 8.799/518 bytes
coinciden con sus digests GitHub. Se verificaron 18 checksums de evidencia estática,
revisión y hashes de implementación/política, L01 aceptado y F01/F02 rechazados;
el smoke conserva exactamente los 3 archivos esperados, identidad SHA/run/intento
y exclusión de todos los marcadores ocultos. El EN conserva IDs, hashes y comando
de reproducción; recibo `ci-41668073074/verification.json`, SHA-256
`04bf00ef8f790cf87b5ddae8c101211a148d37007217f18b5360ca95c096fec5`.

La [PR #70](https://github.com/tfm-goldenpath/golden-path-lab/pull/70) identifica
el commit final y sus comprobaciones/descargas tras esta actualización documental;
las observaciones anteriores conservan su fuente real. Se retiraron 142 MiB de
temporales propios tras verificar recibos, dispositivo/inodo y ausencia final.
No se borró el activo original remoto. Quedan 8,6 GiB libres en workspace y
108 GiB en `/tmp`, con inodos suficientes. Los archivos npm ajenos no versionados
en la raíz conservan sus bytes.

Configure/deploy Pages reales quedan **NOT_EXECUTED**. Tras revisión humana,
merge y autorización separada de publicación:

```bash
gh workflow run demo-pages.yml --repo tfm-goldenpath/golden-path-lab --ref main
```

El comando consulta la configuración existente, sube el sitio verificado y
**publica GitHub Pages**; no habilita Pages. Después, seguir la
[verificación pública](../../../implementation/docs/ES/defense/github-pages.md).
No requiere crear una release ni reconstruir el sitio; no relajar la guarda main.
No se despacharon golden-path, paired-rg ni lane-a-validation. Attest y el launcher
no cambian: no se atribuye nueva integración OIDC/procedencia o devcontainer.
Las regresiones conservan dos procedencias por digest, emisión solo G, fuentes
restringidas, retirada de credenciales y evidencias fallidas. Cambios futuros de
esas implementationes exigirían su validación alojada; cualquier comprobación
pareada posterior usaría desarrollo y main exacto, nunca repetir la campaña.

Para revertir, retirar conjuntamente los commits de esta actualización: refs e
inputs de workflows, dos pins de política Pages, smoke y pruebas. Preservar activos
congelados, evidencias y cambios ajenos posteriores. Codex asistió implementación,
pruebas y documentación; revisión humana pendiente. Admisión continúa INCONCLUSIVE
y el piloto sigue sin evidencia suficiente para cambiar la navegación.

## Observación Pages posterior al merge — 3 de noviembre de 2026

El **NOT_EXECUTED** anterior conserva la situación previa al merge. Se inspeccionaron
independientemente [run 41672595733](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/41672595733),
metadatos de jobs y logs: `.github/workflows/demo-pages.yml`, `workflow_dispatch`
por `Xylons`, fuente `9e68811b13cb202bc0231ba1b9b0de3e8f592ae4`, 16:17:05–16:17:54 UTC.
`validate` y `deploy` finalizaron correctamente, incluido consumo del transporte
verificado, configure-pages y deploy-pages. El propietario confirma su despacho
explícito tras fusionar PR #70; esta inspección no inició otra ejecución.

Esto acredita ejecución alojada satisfactoria en esa revisión, no aceptación humana
ni verificación independiente de los bytes servidos públicamente. No se atribuyen
esas comprobaciones. Metadatos/logs de solo lectura conservados en
`implementation/evidence/raw/dependabot-tooling-20261103/pages-*`.
