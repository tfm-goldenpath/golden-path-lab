# Laboratorio

Antes de ejecutar un target local, consulte [modos y retirada](../docs/ES/legitimate-delivery.md#interpretar-conservar-y-retirar).

[Introducción del producto](../README.es.md) · [English](README.md)

El laboratorio ejecutable sigue en `implementation/`. Este directorio es solo una
entrada de navegación, separada de la [explicación de entrega](../docs/ES/how-it-works.md).

[Compara decisiones de redespliegue en local](../docs/ES/maintainers/attestation-selection-contract.md#redeployment-view)
con la versión fijada de Node. Explora 31 operaciones sintéticas sin iniciar el clúster.

[Lee F13 y L01 de un job de Actions finalizado](../docs/ES/maintainers/immutable-envelope-authorization.md#admission-observations) sin volver a desplegar.

## Ejecutar el laboratorio

El [runbook L01/F13](../implementation/docs/ES/cases/L01-F13/runbook.md) define
prerrequisitos, respuestas y limpieza propia. Consulta [entorno](../implementation/docs/ES/environment.md)
y [README de implementación](../implementation/README.md). Desde la raíz en el
devcontainer Linux AMD64 configurado:

```bash
make -C implementation doctor
make -C implementation test
make -C implementation demo
```

La demo crea kind, registro, builder y namespaces; construye imágenes inicial/de
reemplazo, ejercita fallos/positivos, conserva evidencia y limpia infraestructura
propia. Necesita Docker, red y espacio libre suficiente. Las configuraciones
de raíz, implementación y defensa piden 4 CPU / 16 GB RAM / 32 GB disco.
Son solicitudes, no garantías de capacidad libre. Leer documentación no requiere
esos recursos. No borres evidencias ni hagas una limpieza global de Docker.

La [integración alojada](../.github/workflows/golden-path.yml) es manual y publica
en GHCR con attestations GitHub; una edición o ejecución local no autoriza lanzarla.

## Escenarios y configuraciones

La [matriz de veinte escenarios](../implementation/docs/ES/evaluation-readiness.md)
es la entrada a **F01–F14 y L01–L06**, revisiones/ejecuciones reales, observaciones
compartidas, fronteras sin ejecutar y aceptación. El [índice técnico](../implementation/docs/ES/README.md)
enlaza runbooks; los [módulos](../implementation/tests/scenarios/) poseen fixtures y oráculos.

- **R/G** selecciona referencia o controles Golden Path. `make reference` omite controles de evidencia G y es una comparación experimental.
- **A/B** selecciona confianza de clave local o GitHub OIDC real. Un devcontainer alojado con claves locales sigue siendo A; `act` no prueba B.
- F01/F02 son estáticos. Los negativos alojados no soportados, incluido F07, siguen `NOT_EXECUTED`.
- Entregas compartidas L01/L03/L04 y positivos no son muestras independientes. Recuperar F13 con el mismo digest no es reemplazo L01.

## Mediciones y límites

Tras [preparación de evaluación](../implementation/docs/ES/evaluation-readiness.md),
consulta el dataset correspondiente: [reparaciones automatizadas](../implementation/docs/ES/automated-remediation.md),
[piloto de cuatro pares](../implementation/docs/ES/paired-rg-pilot-review.md) o
[campaña de diez pares](../implementation/docs/ES/paired-rg-campaign-results.md).
El [protocolo](../implementation/docs/ES/paired-rg-measurements.md) y
[análisis de recursos](../implementation/docs/ES/economic-evaluation.md) definen las
magnitudes. Los ensayos funcionales son otro dataset. Esfuerzo humano, calibración
elegible y congelación de límites siguen aplazados; reparaciones conocidas no son
productividad humana.

## Registros y aceptación

Los [registros originales](../implementation/registros/) mantienen bytes, fechas y
límites. La [decisión del 4 de octubre](../implementation/registros/evaluation_acceptance_20261004_ES.md)
cierra alcance reducido. Las observaciones posteriores del catálogo corregido
conservan su revisión propia. Éxito técnico, release o merge no amplían esa declaración.

## Defensa y demostración

La [guía por objetivo](../implementation/docs/ES/defense/README.md) explica preparación,
controles, grabación, exportación offline y ciclo de vida. La [demo grabada publicada](https://tfm-goldenpath.github.io/golden-path-lab/demo/)
muestra evidencia histórica seleccionada sin Kubernetes; no es un panel vivo ni el
freeze privado completo. Se mantiene el vídeo silencioso original. Narración y
reproducción en el ordenador de presentación fueron excluidas de la tarea de release
por el propietario; no bloquean P00/P01.

## Release congelada y recuperación

[lab-v2026.10.24](https://github.com/tfm-goldenpath/golden-path-lab/releases/tag/lab-v2026.10.24)
conserva fuente seleccionada y transportes originales. La [guía](../implementation/docs/ES/lab-release-freeze.md)
y la [especificación](../implementation/releases/lab-freeze.inputs.json) definen
anclas, capacidad y custodia pública/privada. El [estado P00 (EN)](../docs/EN/maintainers/repository-map.md#p00-baseline)
recoge el informe de verificación independiente y los huecos humanos/de custodia.
La release es mutable (`immutable=false`). Custodia de frozen-0002 no implica
custodia de todo el expediente de evaluación.
