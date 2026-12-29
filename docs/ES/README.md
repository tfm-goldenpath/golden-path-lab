# Guía del producto y la implementación

[Repositorio](../../README.es.md) · [English](../EN/README.md)

[Antes de reutilizar archivos](getting-started.md#reutilización-y-soporte) · [Hallazgos sensibles](getting-started.md#sensitive-findings) · [Condiciones de ejecución de D5](maintainers/cloud-execution-plan.md#d5-review)

1. [Entender las etapas y controles de entrega](how-it-works.md).
2. [Ejecutar una entrega legítima local](legitimate-delivery.md): `bash bin/deliver local`; Linux AMD64, herramientas fijadas, Docker y fuente confirmada en Git, con el perfil local fijo de quotes-node.
3. [Crear un consumidor Node independiente](consumer-quickstart.md).
   [Prueba Java acotada](java-consumer-quickstart.md) (aceptación real pendiente).
4. [Explorar escenarios y experimentos registrados](../../lab/README.es.md).

Para orientarte sin ejecutar, consulta [primeros pasos](getting-started.md).
Para mantenimiento: [contrato de módulos](../../implementation/docs/ES/architecture.md#organización-implementada-y-dependencias),
[mapa del repositorio](../EN/maintainers/repository-map.md) y [decisiones actuales](../../implementation/TODO.md#current-decisions-and-actions).
El [plan de ejecución cloud y cierre](maintainers/cloud-execution-plan.md) define M0–M3,
los [criterios de producto aprobados](maintainers/cloud-execution-plan.md#owner-decisions) y cómo retomar el trabajo. GP-RC1 sigue bloqueada.
[Propón un caso de uso](use-case-intake.md) o consulta los límites del
[ADR de selección](maintainers/attestation-selection-contract.md).
[Reevalúa una imagen en ejecución sin red](maintainers/attestation-selection-contract.md#gp28) con un aviso sintético.
[Decide cuándo reintentar o pedir otra autorización](maintainers/attestation-selection-contract.md#redeployment-exercise) con la matriz sintética.

La [arquitectura](../../implementation/docs/ES/architecture.md), los
[contratos](../../implementation/docs/ES/delivery-contracts.md) y el
[índice técnico](../../implementation/docs/ES/README.md) conservan sus URLs.
[TODO](../../implementation/TODO.md) recoge trabajo actual; los registros históricos
mantienen fechas y estados originales. El [repositorio del TFM](https://github.com/tfm-goldenpath/golden-path)
conserva el catálogo académico y las decisiones de investigación.

El inglés es primario para código, mensajes y contribución. Las guías españolas
explican la misma implementación, comandos e identificadores. Traducir no modifica
oráculos ni registros. Véase [CONTRIBUTING](../../CONTRIBUTING.md).
