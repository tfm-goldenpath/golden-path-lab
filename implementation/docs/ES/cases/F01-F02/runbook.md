# Ensayos estáticos F01 / F02

Véanse la [ficha](record.md) y el [registro](../../../../registros/f01_f02_workflows_ES.md).
Desde la raíz, en devcontainer/Codespaces:

```bash
export PATH="$PWD/implementation/.tools/bin:$PATH"
make -C implementation test-workflows
# Salida funcional optativa: directorio NUEVO que el llamante retirará tras usarlo.
make -C implementation test-workflows WORKFLOW_EVIDENCE=/absolute/fresh-workflow-review
python3 -m unittest discover -s implementation/tests/policies -p test_workflow_scenarios.py
make -C implementation test
```

El directorio nombrado debe ser nuevo. `test-workflows` requiere Python 3, Git y
Conftest 0.71.1 fijado; comprueba esa versión sin Docker, kubectl, GHCR, firmas ni
OIDC. No necesita `doctor`. La suite compartida mantiene sus otros requisitos,
incluidos sockets HTTP locales.

Sin `WORKFLOW_EVIDENCE` (o `--output` directo), usa un directorio temporal propio,
verifica los informes y lo retira antes de terminar. También ocurre en el
`make test` habitual: no genera un archivo histórico de workflows. Solo devuelve
cero con L01 aceptado, rechazos exactos F01/F02, verificación y retirada correctas.
La misma política y el mismo evaluador deben aceptar L01 y rechazar F01/F02 solo
por los diagnósticos previstos. El parser YAML fijado convierte `on` sin comillas
en `true`; la política contempla ambas claves. No cambia el alcance de referencias
externas, workflows reutilizables ni la excepción local `./`.

Con salida explícita se retienen `result.json`, `*-evaluation.json`, stdout/stderr, `tool.json`,
`hashes.json`, entradas `.yaml`, `*-diff.txt` y `workflow.rego.txt`. No se ejecutan
comandos ni expresiones de las entradas. Fallos de herramienta, YAML, compilación,
timeout, salida inválida, aceptación inesperada o denegaciones adicionales no
son detecciones. Antes de retirar, vuelve a leer el inventario completo de hashes
y stdout/stderr originales, reclasifica cada respuesta y contrasta las decisiones
con los oráculos fijos. El resumen de consola identifica revisión, cambios sin
confirmar, hashes de implementación, casos alcanzados,
salida funcional, verificación y retirada por separado. `RETIRED` indica que esos
bytes ya no están disponibles; el resumen no es un archivo histórico.

Los temporales predeterminados se retiran también ante errores de preparación o
evaluación y SIGINT/SIGTERM manejados, después de detener el evaluador. Un fallo de
retirada devuelve error e identifica el directorio recuperable. SIGKILL o pérdida
del host pueden dejar temporales: comprueba propiedad y ausencia de productores
antes de retirarlos; no borres otros directorios `gp-workflows-*`. No hay reanudación.
La salida explícita conserva informes parciales ante errores y pertenece al
llamante, que debe revisarla y retirarla. Se rechazan rutas existentes o con enlaces.
Las campañas y defensa conservan su protocolo de salida explícita; el desarrollo
ordinario no la empaqueta ni publica.

L01 significa solo aceptación de workflow. CI ordinario ejecuta los ensayos mediante
`make test`, sigue validando los workflows reales con `check-policies.sh`, conserva
los informes mientras sus checks los necesitan y después retira su directorio propio,
sin subir artefactos ordinarios.
Rechazar correctamente un fixture hace pasar el ensayo; presentar ese workflow
inválido al control normal hace fallar el control. CI confiable y reglas externas
del repositorio imponen el merge; los tests no configuran esas protecciones ni
impiden que un candidato modifique sus controles.

Nunca instalar las entradas en `.github/workflows/`, despacharlas, cargarlas con
source o ejecutarlas en R/G. F01 no prueba compromiso ni análisis general de flujo
no confiable; F02 no ejecuta Actions ni modifica tags externos. Observaciones
estáticas, regresiones, integración de entrega y mediciones de campaña permanecen
separadas. Las brechas de integración F09/F10/L05 y F13/F14 siguen abiertas.
