# Primeros pasos

[Índice](README.md) · [English](../EN/getting-started.md)

## Localizar la implementación

Lee [las etapas y controles](how-it-works.md) y sigue un digest con la
[tabla de módulos](../../implementation/docs/ES/architecture.md#organización-implementada-y-dependencias).
Estos comandos solo leen la implementación canónica y sus entradas conservadas:

```bash
git ls-files bin src implementation/services/quotes-node implementation/policies implementation/schemas implementation/tooling
# Adaptadores de compatibilidad y laboratorio:
git ls-files implementation/scripts/lib
```

`bin/deliver` es la entrada; `src/run-delivery.sh` ordena el motor compartido y
es propietario de la limpieza. `implementation/scripts/lib/` contiene imports
de compatibilidad y comportamiento de laboratorio, no un segundo motor. Políticas,
esquemas, servicio seleccionado y herramientas siguen bajo `implementation/`.

## Ejecutar la entrega local disponible

Sigue [la guía operativa](legitimate-delivery.md): requisitos, capacidad,
`bash bin/deliver local`, resultados y limpieza. Requiere Linux AMD64,
herramientas fijadas, Docker, red y fuente confirmada en Git. El devcontainer
solicita 4 CPU / 16 GB RAM / 32 GB disco; manda el espacio libre real.
Consulta los [límites actuales](legitimate-delivery.md#alcance-actual).

<a id="leer-e-inspeccionar-sin-clúster"></a>
<a id="ejecutar-deliberadamente-el-laboratorio"></a>

## Explorar la investigación registrada

La [ruta del laboratorio](../../lab/README.es.md) contiene ejecución demo/referencia,
escenarios, mediciones y presentación. Para leer sin clúster, consulta sus registros
y la [matriz de preparación](../../implementation/docs/ES/evaluation-readiness.md).
Identifica SHA, carril, ejecución y frontera antes de interpretar un resultado.
Código, CI verde o merge no prueban una nueva ejecución ni aceptación humana.
Leer un hash no reautentica firmas; usa herramientas revisadas, no código recuperado
del archivo.

<a id="plantilla-de-consumidor-prevista"></a>

<a id="siguiente-implementación"></a>
## Consumidores independientes

La [plantilla Node](consumer-quickstart.md) y la [prueba acotada Java](java-consumer-quickstart.md)
usan el mismo motor fijado desde repositorios separados. Consulta los [límites actuales](../../implementation/TODO.md#blocked)
antes de planificar una evaluación.

## Reutilización y soporte

No se ha declarado licencia global ni compromiso de soporte. Elegir Apache-2.0
para futuros archivos de producto con derechos verificados no concede derechos hoy. Revisa el
[alcance de reutilización y los avisos de terceros](maintainers/cloud-execution-plan.md#d5-rights)
antes de copiar código, documentación o ejemplos. Usa las [incidencias públicas](https://github.com/tfm-goldenpath/golden-path-lab/issues)
solo para preguntas y defectos sin información sensible.

<a id="sensitive-findings"></a>
### Si sospechas de un problema de seguridad

**Mantén los detalles en privado.** El proyecto carece de recepción privada verificada.
No publiques hallazgos, datos de usuarios, secretos, registros, pasos sensibles,
ejemplos ni pruebas en incidencias, pull requests, discusiones o formularios
públicos. Esto incluye adjuntos y enlaces. Ante la duda, trata el hallazgo como sensible.

Como máximo, solicita un canal privado verificado sin revelar nada sobre el
hallazgo. Si no hay ninguno verificado y accesible para ti, detente. Restringe
el acceso a la información imprescindible y sigue el procedimiento interno
aprobado por tu organización cuando corresponda. No envíes detalles a contactos sin verificar.

La [vía privada de GitHub elegida](maintainers/cloud-execution-plan.md#d5-reporting)
sigue desactivada y sin probar. Para cambios ordinarios consulta [CONTRIBUTING](../../CONTRIBUTING.md)
o [propón un caso de uso](use-case-intake.md).
