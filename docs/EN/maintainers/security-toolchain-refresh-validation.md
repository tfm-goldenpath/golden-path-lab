# Verification toolchain

<a id="trivy-patch"></a>
## Trivy CLI 0.76.1 → 0.76.2 · Linux AMD64 · 26 December 2026

[Release checks / Procedencia #156](https://github.com/tfm-goldenpath/golden-path-lab/pull/156) · [Comparison / Comparación #157](https://github.com/tfm-goldenpath/golden-path-lab/pull/157) · `da81bbe10a0b`

**Adoption INCONCLUSIVE.** Keep the [active lock](../../../implementation/tools.lock.json). Review the three assessment layers together. The verified pair agreed on one base and one DB. Candidate delivery of the prepared service, Java coverage and fixture images remain untested. Actions tests the active pin.

**Resultado para la adopción INCONCLUSO.** Conserva el [lock activo](../../../implementation/tools.lock.json). Revisa las tres capas juntas. Los dos binarios verificados coincidieron en una base y una DB. Quedan pendientes la entrega del servicio preparado con el candidato, la cobertura Java y las imágenes de las pruebas. Actions prueba el pin vigente.

### Repeat safely · Repetición segura

Use a clean checkout with the [existing tools](../../../implementation/docs/EN/environment.md), locked schema dependencies, Buildx and a private temporary filesystem with at least 12 GiB free and 50,000 free inodes. Run one command at a time from the repository root. Only the last two use the network. The last includes both publisher checks.

Usa un checkout limpio con las [herramientas existentes](../../../implementation/docs/ES/environment.md), dependencias de esquema fijadas, Buildx y almacenamiento temporal privado con al menos 12 GiB y 50 000 inodos libres. Ejecuta un comando cada vez desde la raíz. Solo los dos últimos usan la red. El último incluye ambas verificaciones de procedencia.

```bash
python3 -B -I -S -m unittest discover -s implementation/tests/policies -p 'test_trivy_*.py'
python3 -B -I -S implementation/tests/integration/trivy_patch.py
python3 -B -I -S implementation/tests/integration/trivy_patch.py --compare
```

The [trial](../../../implementation/tests/integration/trivy_patch.py) uses a private installer prefix for locked Cosign and, for comparison, Conftest. Each stable Linux-64bit tar must match its exact release, asset size, API digest, unique published checksum and expected SHA-256. Cosign verifies the official bundle and transparency against the [pinned root](../../../src/envelope-controller.py), GitHub issuer and exact tagged release workflow before extraction and version checking. Stop on any error, including incomplete cleanup. The private directory, tools, DB and reports are transient. A later run may receive a different DB.

El [ensayo](../../../implementation/tests/integration/trivy_patch.py) prepara Cosign y, para comparar, Conftest en un destino privado con las versiones fijadas. Cada tar Linux-64bit estable debe coincidir con la publicación exacta, tamaño, digest de API, suma oficial única y SHA-256 esperado. Antes de extraer y comprobar la versión, Cosign verifica el bundle y la transparencia con la [raíz fijada](../../../src/envelope-controller.py), emisor de GitHub y workflow exacto del tag. Detente ante cualquier error, incluida una retirada incompleta. El directorio privado, las herramientas, la DB y los informes son temporales. Otra ejecución puede recibir una DB diferente.

### CLI and image exposure · Exposición de la CLI y de la imagen

[Control](https://github.com/aquasecurity/trivy/releases/tag/v0.76.1) · [Patch / Parche](https://github.com/aquasecurity/trivy/releases/tag/v0.76.2) · [Changes / Cambios](https://github.com/aquasecurity/trivy/compare/v0.76.1...v0.76.2) · [Advisories / Avisos](https://github.com/aquasecurity/trivy/security/advisories)

The candidate asset `trivy_0.76.2_Linux-64bit.tar.gz` matched `bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf`. Separately, we read the authenticated binaries with `readelf -p .go.buildinfo` before cleanup. The command verifies releases and effective versions. It does not repeat this module inspection, query advisory feeds or establish code reachability. Alpine 3.24.3 musl, libcurl and brotli fixes apply to the vendor image only.

El tar candidato coincidió con el SHA-256 indicado arriba. Como comprobación independiente se leyó `.go.buildinfo` de ambos ejecutables autenticados mediante `readelf -p .go.buildinfo` antes de retirarlos. El ensayo verifica las versiones efectivas. No repite ese inventario, no consulta avisos ni demuestra que se ejecuten rutas afectadas. Las correcciones de musl, libcurl y brotli en Alpine 3.24.3 corresponden exclusivamente a la imagen del proveedor.

| Component / Componente | Control → patch | Interpretation / Interpretación |
| --- | --- | --- |
| x/net | 0.60.0 → 0.62.0 | [HTML parser](https://pkg.go.dev/vuln/GO-2026-6860) and [renderer](https://pkg.go.dev/vuln/GO-2026-6866) fixes / Correcciones de análisis y generación de HTML. |
| go-jose/v4 | 4.1.5 → 4.1.6 | [JWK parsing fix](https://github.com/go-jose/go-jose/security/advisories/GHSA-mgcc-cww5-fp2q) / Corrección al procesar claves JWK. |
| containerd/v2 | 2.4.1 → 2.4.2 | [Daemon advisory](https://github.com/containerd/containerd/security/advisories/GHSA-vwhp-8p66-mq4f). CLI exposure unknown / Exposición de la CLI desconocida. |
| Go, OpenTelemetry SDK and trace | 1.27.3, 1.46.0 → unchanged / sin cambio | Review [later Go fixes](https://go.dev/doc/devel/release#go1.27.5), [baggage](https://github.com/open-telemetry/opentelemetry-go/security/advisories/GHSA-rrfc-gjm9-cgrj) and [attribute limits](https://github.com/open-telemetry/opentelemetry-go/security/advisories/GHSA-q7gw-24fr-5p69) before adopting / Revisar aplicabilidad y límites antes de adoptar. |

[0.77.0](https://github.com/aquasecurity/trivy/releases/tag/v0.77.0) is a separate line outside this trial. The published Trivy advisories reviewed covered earlier versions. [Backport guidance](https://github.com/aquasecurity/trivy/blob/v0.77.0/docs/community/maintainer/backporting.md) gives no continuing support guarantee for 0.76.

0.77.0 pertenece a otra línea y queda fuera del ensayo. Los avisos de Trivy consultados cubrían versiones anteriores. El procedimiento de mantenimiento no garantiza soporte continuo para 0.76.

### Scope and rollback · Alcance y reversión

**Initial trial at `da81bbe10a0b`.** Both arms agreed on the base, but synthetic regressions exposed two false matches. An extra target could hide a CRITICAL finding and identical components could hide a redirected dependency. Use the corrected comparison for review.

**Ensayo inicial en `da81bbe10a0b`.** Ambos brazos coincidieron en la base, pero dos regresiones sintéticas demostraron falsas igualdades. Un objetivo adicional podía ocultar un hallazgo CRITICAL y dos componentes idénticos podían ocultar una dependencia redirigida. Revisa la comparación corregida.

**New trial at [`f9441de31126`](https://github.com/tfm-goldenpath/golden-path-lab/commit/f9441de31126e0370586ad627f1b86e423da402c).** The [comparison](../../../implementation/tests/integration/trivy_compatibility.py) uses the Linux AMD64 Node base from [versions.env](../../../implementation/versions.env) through `registry-1.docker.io`. Buildx checks manifest `47019ffab12a` and platform. Both scanners shared one fresh acquisition of DB schema 2 (26 December, 07:15 UTC, SHA-256 prefix `2be78bf7e1f7`). The publisher still served the same revision. No prior files were reused. Checks cover the update window and both DB and metadata hashes before and after each scan. Both inventories passed the full CycloneDX 1.7 schema and digest association.

**Nuevo ensayo en `f9441de31126`.** Buildx comprobó la plataforma y el manifiesto Linux AMD64 de la base Node de `versions.env` en el registro indicado. Se descargó una sola DB de esquema 2 para ambos brazos. El editor seguía ofreciendo la misma revisión. No se reutilizaron archivos anteriores. Se comprobaron vigencia y huellas de DB y metadatos antes y después de cada análisis. Ambos inventarios superaron el esquema completo CycloneDX 1.7 y la asociación al digest.

The same absolute SBOM input path preserves [target-dependent fingerprints](https://github.com/aquasecurity/trivy/blob/v0.76.2/pkg/types/vulnerability.go) with distinct originals and memory caches. Ambiguous graph endpoints stop the trial. The npm probe requires exactly the four lockfile targets and compares all package names, versions and multiplicities with each lock and across arms. The empty key identifies the project root, excluded from the installed dependencies.

Se utiliza la misma ruta absoluta de entrada para conservar las huellas que dependen del objetivo, con originales y cachés independientes. Si una arista tiene un extremo ambiguo, se detiene el ensayo. Se exigen exactamente los cuatro objetivos npm y se contrastan nombres, versiones y multiplicidad de todos los paquetes con cada lockfile y entre brazos. La clave vacía identifica la raíz del proyecto y se excluye del recuento de dependencias instaladas.

| Check / Control | Observed in both arms at `f9441de31126` / Observado en ambos brazos de la revisión corregida |
| --- | --- |
| Components / Componentes | 166. Alpine and npm coverage / Cobertura de Alpine y npm. EOSL omitted, support unproven / EOSL omitido, soporte sin acreditar. |
| Separate SBOM scan / Análisis separado | 91 findings / hallazgos. 43 HIGH, 34 MEDIUM, 14 LOW. Same multiplicity, versions and fixes / Misma multiplicidad, versiones y correcciones. |
| Conftest | `BLOCKED` on the unprepared base. The [service build](../../../implementation/services/quotes-node/Dockerfile) upgrades packages and removes npm. This result does not imply a failed service delivery. / `BLOCKED` en la base sin preparar. El servicio actualiza paquetes y retira npm. Este resultado no implica que fallara su entrega. |
| Real npm lockfile scans / Análisis reales de lockfiles | F03 CRITICAL → repaired / reparado 0, F04 HIGH without a listed fix / sin corrección indicada, L02 target MEDIUM / objetivo MEDIUM. |
| Offline fixtures / Pruebas sintéticas | Synthetic SBOMs and reports exercise real validators and [scenario targets](../../../implementation/docs/EN/cases/F03-F04-L02/record.md). Image delivery and admission with the candidate remain NOT_EXECUTED. / Los datos sintéticos ejercitan validadores y objetivos reales. Entrega y admisión con el candidato siguen NOT_EXECUTED. |

Before changing the lock, confirm support, reassess advisories, verify fresh signed assets and repeat the comparison, real fixture and consumer deliveries, migrations and rollback. The lock feeds the [installer](../../../implementation/scripts/install-security-tools.sh), [version guards](../../../src/check-tool-versions.py), [source capture](../../../src/delivery-source.mjs) and [consumer packages](../../../src/consumer.mjs). **The trial expires on any Trivy pin change**, including adoption of 0.76.2. Retire or update the trial and coupled tests in that same PR. Preserve verification. For rollback restore the reviewed 0.76.1 lock and coupled files from `cde1d51ec0fc`, reinstall with checksum verification and repeat version, schema, DB and policy checks.

Antes de cambiar el lock confirma soporte y avisos, verifica de nuevo los activos firmados y repite comparación, entregas reales de casos y consumidores, migraciones y reversión. El lock alimenta el instalador, las guardas de versión, la captura de fuentes y los paquetes de consumidor. **El ensayo caduca al cambiar el pin de Trivy**, incluso al adoptar 0.76.2. Retira o actualiza el ensayo y sus pruebas acopladas en esa misma PR, manteniendo las verificaciones. Para revertir, recupera el lock revisado 0.76.1 y los archivos acoplados de `cde1d51ec0fc`, reinstala con comprobación de sumas y repite las verificaciones de versión, esquema, DB y política.

<a id="m25"></a>
## Security review · Revisión de seguridad · 15 December 2026

[Linux AMD64 pins and verification metadata](../../../implementation/tools.lock.json) · [Installation](../../../implementation/docs/EN/environment.md) · [Instalación](../../../implementation/docs/ES/environment.md)

**Publisher verification.** The individual verification dates cover the two updated tools. [Cosign 3.1.6](https://github.com/sigstore/cosign/releases/tag/v3.1.6) matched the published checksum and GitHub asset digest. The previous binary matched its committed 3.1.4 hash and verified the new binary with `verify-blob`, the pinned [Sigstore root](../../../src/envelope-controller.py), Google issuer and exact service identity. Its v0.3 message signature includes a timestamp and transparency entry. This path uses neither an image predicate, on-disk OCI layout nor classic attestation. The four advisories below do not invalidate this bootstrap. The installed binary reports Linux AMD64, commit `252f10a`.

**Verificación del proveedor.** Las fechas individuales cubren las dos herramientas actualizadas. Cosign 3.1.6 coincide con el checksum publicado y el digest de GitHub. Se verificó el hash fijado del binario 3.1.4 antes de usarlo con `verify-blob`, la raíz de Sigstore fijada, el emisor Google y la identidad exacta de servicio. La firma de mensaje v0.3 incluye sello de tiempo y entrada de transparencia. Los cuatro avisos no afectan a esta operación, que prescinde de predicados de imagen, layouts OCI en disco y atestaciones clásicas. El binario instalado identifica Linux AMD64 y el commit `252f10a`.

[Helm 4.3.3](https://github.com/helm/helm/releases/tag/v4.3.3) publishes the archive hash and detached signatures. The signed checksum matches the release. George Jenkins' full fingerprint in the lock was checked against the earlier [4.3.1 keyring](https://github.com/helm/helm/blob/v4.3.1/KEYS) and [maintainer's published key](https://api.github.com/users/gjenkins8/gpg_keys). The controller job verifies the actual archive against that fingerprint before extraction. Ordinary installations require identical SHA-256 bytes and one regular `linux-amd64/helm` member. The publisher archive is served by get.helm.sh, so GitHub's asset digest covers the detached signature only.

Helm 4.3.3 publica el hash y las firmas separadas. El checksum firmado coincide con la publicación. Se contrastó la huella completa de George Jenkins con las claves de 4.3.1 y la clave publicada por el mantenedor. El job del controlador comprueba la firma del archivo antes de extraerlo. La instalación ordinaria exige el mismo SHA-256 y un único miembro regular `linux-amd64/helm`. GitHub publica el digest de la firma separada. El archivo procede de get.helm.sh.

### Exposure by execution path · Exposición por ruta

All four Cosign advisories affect v3 through 3.1.5 and are fixed in 3.1.6. All seven Helm advisories affect 4.0.0–4.3.2 and are fixed in 4.3.3. A matching version alone cannot establish exploitation.

Los cuatro avisos de Cosign afectan a v3 hasta 3.1.5 y se corrigen en 3.1.6. Los siete de Helm afectan a 4.0.0–4.3.2 y se corrigen en 4.3.3. La coincidencia de versión por sí sola no demuestra explotación.

| Advisory / Aviso | Project path, mitigation and remaining risk / Ruta, mitigación y riesgo |
| --- | --- |
| Cosign ≤3.1.5 → 3.1.6 · [8984](https://github.com/sigstore/cosign/security/advisories/GHSA-8984-84r5-8mvx) | Image verification could accept other attestations. Require authenticated `sign/v1` per digest even after patching. / La verificación de imagen podía aceptar otras atestaciones. Exigir siempre `sign/v1` autenticado por digest. |
| [2x42](https://github.com/sigstore/cosign/security/advisories/GHSA-2x42-5f92-cm4x) | Local OCI layout integrity. We use a registry API even on loopback. Keep disk layout verification out of scope. / Integridad del layout OCI en disco. Se usa la API del registro incluso en loopback. Mantener fuera el layout local. |
| [vv3j](https://github.com/sigstore/cosign/security/advisories/GHSA-vv3j-mww7-7h5p) | Legacy multisignature timestamp association. Local E has one signature and no TSA. Keep hosted timestamp checks on modern bundles. / Asociación de sello con varias firmas clásicas. E local tiene una firma y carece de TSA. Mantener controles de tiempo alojados en bundles modernos. |
| [m887](https://github.com/sigstore/cosign/security/advisories/GHSA-m887-h3mp-ww97) | Legacy parsing can separate verification from field evaluation. Restrict classic inputs to prepared bytes. Embedded parsers still need review. / El formato clásico puede separar verificación y evaluación. Restringir la entrada a bytes preparados y revisar los analizadores integrados. |
| Helm 4.0.0–4.3.2 → 4.3.3 · [2hw7](https://github.com/helm/helm/security/advisories/GHSA-2hw7-vh8c-mm54), [7jrj](https://github.com/helm/helm/security/advisories/GHSA-7jrj-346p-74mh) | Unbounded repository responses and unverified cache keys. Both installers use hash-checked local charts, outside repository resolution. / Respuestas sin límite y claves de caché sin validar. Ambos instaladores usan charts locales verificados sin resolver repositorios. |
| [93vf](https://github.com/helm/helm/security/advisories/GHSA-93vf-7wpc-3qjq), [57p9](https://github.com/helm/helm/security/advisories/GHSA-57p9-mwjh-ccg7), [h9jf](https://github.com/helm/helm/security/advisories/GHSA-h9jf-x595-f46h) | Rendering loads charts and schemas. Nested archives, entry counts and external references remain review items on each pin change. Preserve schema checks. / El renderizado carga charts y esquemas. Revisar anidación, número de entradas y referencias externas en cada cambio. Mantener la validación. |
| [pc4m](https://github.com/helm/helm/security/advisories/GHSA-pc4m-vgvp-h97q), [qjw6](https://github.com/helm/helm/security/advisories/GHSA-qjw6-785x-f32h) | No dependency build or OCI credentials on the Helm command line. Retain vendored dependencies and private run directories. / No se reconstruyen dependencias ni se pasan credenciales OCI por CLI. Conservar dependencias incluidas y directorios privados. |

### Controller libraries · Bibliotecas de los controladores

| Published tag / Versión | Cosign · sigstore-go | Boundary and action / Límite y acción |
| --- | --- | --- |
| [Kyverno 1.19.2](https://github.com/kyverno/kyverno/blob/v1.19.2/go.mod) | 3.1.2 · 1.3.0 | Active bundle path. Keep independent predicate checks and isolate. / Ruta activa de bundles. Conservar controles independientes y aislar. |
| [Kyverno 1.20.0](https://github.com/kyverno/kyverno/blob/v1.20.0/go.mod) | 3.1.3 · 1.3.0 | CEL selects newest. Reassess on a supported exact selector. / CEL elige la más reciente. Reevaluar con selección exacta soportada. |
| [Policy Controller 0.15.1](https://github.com/sigstore/policy-controller/blob/v0.15.1/go.mod) | 3.0.5 · 1.1.4 | Classic E experiment only. Keep native hosted verification blocked. / Solo experimento E clásico. Mantener bloqueada la verificación nativa alojada. |

No tag replaces these modules. Kyverno CLI build metadata confirms its 3.1.2 dependency. These are source pins for the controllers, without an independent binary inventory of every image. Assess 8984 and m887 at each actual verifier. Also examine [legacy public key trust](https://github.com/sigstore/cosign/security/advisories/GHSA-fx35-mq7g-6g98) through 3.1.2. Require patched upstream builds and targeted regressions before adoption. Updating the host CLI leaves all three embedded versions unchanged.

Ningún tag sustituye estos módulos. Los metadatos de compilación de la CLI de Kyverno confirman 3.1.2. Los pins de los controladores proceden del código publicado. Falta un inventario binario independiente de cada imagen. Revisar 8984 y m887 en cada verificador y la confianza en claves de bundles antiguos hasta 3.1.2. Exigir binarios corregidos por el proveedor y regresiones específicas antes de adoptar. Actualizar la CLI conserva las tres versiones integradas.

### Cluster patch gate · Condición para actualizar el clúster

[Kind 0.33.0](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0) publishes the pinned multi-architecture 1.35.8 node. [Kubernetes 1.35.12](https://github.com/kubernetes/kubernetes/releases/tag/v1.35.12) fixes [API server CVE-2026-124275](https://github.com/kubernetes/kubernetes/issues/144789) and [controller manager CVE-2026-126533](https://github.com/kubernetes/kubernetes/issues/144790). [CVE-2026-2270](https://github.com/kubernetes/kubernetes/issues/142097) was fixed in 1.35.9. [Windows kubelet exposure](https://github.com/kubernetes/kubernetes/issues/142098) falls outside Linux AMD64. Keep untrusted users and inputs out. Require an official compatible 1.35 node at least 1.35.12, then verify digest, architecture, server, kubelet, client, bootstrap RBAC and admission telemetry together. A client patch cannot repair the server.

Kind 0.33.0 publica el nodo multiarquitectura 1.35.8 fijado. Kubernetes 1.35.12 corrige los avisos del API server y del controlador indicados arriba. 1.35.9 corrigió CVE-2026-2270. El aviso de Windows queda fuera de Linux AMD64. Excluir usuarios y entradas sin confianza. Exigir un nodo oficial compatible 1.35 desde 1.35.12 y comprobar conjuntamente digest, arquitectura, servidor, kubelet, cliente, RBAC inicial y métricas de admisión. Un parche del cliente deja expuesto el servidor.

## Security toolchain refresh — 28 October 2026

Base: `4e73bf2171f2f4dde35d7bb5b6edaba52537fa18`, fetched current main after
PR #63. Branch: `chore/security-toolchain-refresh`. OpenAI Codex assisted
implementation, source inspection and execution; human review and final decision
remain pending. No merge, release, campaign or Pages publication is authorized.
The two pre-existing untracked root npm files were preserved in the named stash
`preserve pre-existing root npm files before security-toolchain-refresh`; they are
restored after clean-source validation and excluded from this change.

## Selection and publisher verification

Official releases and repository security advisories were consulted on 28 October.
The selected versions are candidates for the integration results below, not a
claim that the tools or delivered image have no vulnerabilities.

| Component | Previous | Candidate / selected | Official source, compatibility and reason | Required checks |
| --- | --- | --- | --- | --- |
| Trivy | 0.74.0 | 0.76.1 / 0.76.1 | [Release](https://github.com/aquasecurity/trivy/releases/tag/v0.76.1): Go/CA mitigation and scanner fixes; retain CycloneDX 1.7 and DB schema 2 | Actual inventory + separate vulnerability scan, full schema, digest association, EOL, F03/F04/L02 |
| Conftest | 0.70.1 | 0.71.1 / 0.71.1 | [Release](https://github.com/open-policy-agent/conftest/releases/tag/v0.71.1): embedded OPA 1.21.1; retain existing Rego and namespaces | Positive/negative policy decisions, YAML parsers, JSON receipts and evaluator errors |
| Cosign | 3.1.3 | 3.1.4 / 3.1.4 | [Release](https://github.com/sigstore/cosign/releases/tag/v3.1.4): verification/referrer fixes, Go 1.27.3; retain v0.3 bundles and independent image predicate | Offline cryptography, real local registry/admission, separately authorized hosted OIDC/native provenance |
| Kyverno CLI/controllers | 1.19.1 | 1.19.2 / 1.19.2 | [Release/advisories](https://github.com/kyverno/kyverno/releases/tag/v1.19.2): image-verification and other security fixes; supported Kubernetes 1.33–1.35 | CLI policy suite, actual admission, exact image digests/signatures, CREATE/UPDATE/Pod and recovery |
| Kyverno chart | 3.9.1 | 3.9.2 / 3.9.2 | [Publisher index](https://kyverno.github.io/kyverno/index.yaml), appVersion v1.19.2 | Render both lanes, inspect CRDs/dependencies/images/hooks/RBAC/resources and real installation |
| Helm | 4.3.0 | 4.3.1 / 4.3.1 | [Release](https://github.com/helm/helm/releases/tag/v4.3.1): same-minor CRD establishment fix | GPG/checksum, chart rendering and actual install/wait |
| act | 0.2.89 | retained | [Release](https://github.com/nektos/act/releases/tag/v0.2.89); no changed act adapter; not an OIDC substitute | Effective version and existing workflow checks; no additional act laboratory |
| zot | 2.1.21 | retained | [Release](https://github.com/project-zot/zot/releases/tag/v2.1.21); existing OCI registry pin | Real publication/referrers/retrieval and controlled restoration |
| BuildKit | locked SHA-256 | retained | [Publisher](https://hub.docker.com/r/moby/buildkit); unchanged engine digest in lock | Actual Buildx publication and replacement |

Node/npm, Docker/Buildx, kind/Kubernetes, Codex, service base and all three
4 CPU / 16 GB / 32 GB profiles keep PR #63's pins. General Actions updates are
separate. No fixture hashes, oracle expectations, thresholds, filters or trust
exceptions were changed.

Each new binary/archive was compared with the publisher checksum file and, for
GitHub-hosted assets, the release API asset digest. Exact URLs, SHA-256 and
verification identities are in `implementacion/tools.lock.json`. The unchanged
installer still rejects a mismatch before installing. Additional verification:

- Trivy and Kyverno CLI: `cosign verify-blob`, exact tagged release workflow
  identity, GitHub issuer, authenticated certificate/transparency verification.
- Cosign: `verify-blob`, publisher identity
  `keyless@projectsigstore.iam.gserviceaccount.com`, Google issuer. Bootstrap
  verifier 3.1.3 was downloaded against the pre-existing committed hash.
- Conftest: `gh attestation verify`, exact tagged `release.yaml` identity and
  repository; real GitHub provenance returned successfully.
- Helm: detached GPG signature with fingerprint
  `208DD36ED5BB3745A16743A4C7C6FBB5B91C1155`, independently named by the release;
  key from the release-linked Keybase account. An initial agent-start error during
  public-key import was retained; verification with `--no-autostart` succeeded.
  GPG's local web-of-trust warning is retained, not suppressed.
- All seven Kyverno images: resolved manifest bytes/digests and successful Cosign
  verification with exact tagged release workflow identity, GitHub issuer and
  publisher signature repository `ghcr.io/kyverno/signatures`.
- Chart: SHA-256 compared with the publisher index; no detached chart signature
  is claimed. Dependencies are vendored in the verified chart archive.

Public verification outputs and official metadata are retained under ignored
`implementacion/evidence/environment/security-toolchain-refresh/`. No private
signing keys or credentials are included in this record.

## Adapter and chart review

`lab_kyverno_values` is a function-only extraction in the existing laboratory
module, shared by installation and the real chart checks. It uses the chart's
`features.registryClient.allowInsecure` value: true only locally, false hosted,
without duplicate contradictory arguments. The test-hook readiness-checker now
has a matching version and digest. The reports server is explicitly disabled.
The version checker now reports the resolved executable path, with a regression
for an old shadowing binary. No evidence format, policy meaning or classifier
has been broadened.

Both lanes render 43 objects: 22 CRDs, one admission Deployment, its init
container, one test-hook Pod, two Services, two ConfigMaps, one ServiceAccount,
ten ClusterRoles, two ClusterRoleBindings, one Role and one RoleBinding.
No install/upgrade cleanup/migration Jobs or auxiliary controller Deployments
render. The sole Helm test hook is pinned and is not invoked automatically.
Vendored dependencies: grafana/crds 3.9.2, kyverno-api 0.0.1-alpha.4,
openreports 0.1.0 and reports-server 0.1.6, subject to their chart conditions.
The base chart 3.9.1 was also checksum-checked/rendered: it has the same object
count and already enabled `generateValidatingAdmissionPolicy`; no CEL policy is
introduced here. Generated laboratory policies remain ClusterPolicy, Enforce/Fail,
with the restricted actor and protected namespace unchanged. Runtime webhooks
were inspected during the demo: workload validation uses `failurePolicy: Fail`
for CREATE/UPDATE of Deployments, Pods and ephemeralcontainers. The additional
generation-label protection also fails closed. The sole observed Ignore webhook
monitors UPDATE of coordination Leases, not workload enforcement. Namespace
exclusions remain kube-system/kyverno; the policies protect tfm-golden. The ready
admission Pod ran the pinned 1.19.2 digest. Raw webhook/controller JSON is retained.

Admission resources retain chart defaults: request 100m CPU / 128Mi, limit 384Mi
memory (no CPU limit); init and test hook request 10m / 64Mi and limit 100m / 256Mi.
Cache verification remains explicitly disabled. The new upstream verifier still
limits referrers to 50 and decompressed payloads to 10,000,000 bytes, matching the
strict local inventory limits; no limit was raised. See pinned
[sigstore verifier](https://github.com/kyverno/kyverno/blob/v1.19.2/pkg/image/verifiers/cpol/cosign/sigstore.go)
and [payload bound](https://github.com/kyverno/kyverno/blob/v1.19.2/pkg/image/verifiers/limits.go).

Trivy's new [Alpine EOL map](https://github.com/aquasecurity/trivy/blob/v0.76.1/pkg/detector/ospkg/alpine/alpine.go)
includes 3.24, resolving the previously observed missing-version metadata.
The service remains on Alpine 3.23; this source inspection is not a service
migration or an actual scan of an Alpine 3.24 service image.

## Installation, environment and verification

The supplied Codespace has 4 CPUs, about 16 GiB RAM and a 32 GiB workspace/Docker
filesystem. Initial free disk was about 15 GiB. `/tmp` is a separate real disk
filesystem; tmpfs is not counted as additional capacity. No Docker containers,
images or build cache were initially present; three inactive volumes (471.2 MB)
were left untouched.

Despite the machine profile, the running container was Ubuntu 24.04 with older
Node/npm and Docker/Buildx, kubectl 1.37.1 and missing security tools/kind.
The initial doctor failure is retained. No version guard was relaxed. Security
and platform tools were clean-installed into `.tools` using the shared installer.
Docker Engine/CLI were installed at PR #63's exact 29.9.2 using Docker's signed
APT repository, then the sole idle daemon was restarted. The held-package refusal
and explicit exact-version retry are retained. Node/npm were copied from the
successfully built pinned devcontainer image into the local tool prefix.

The shared Dockerfile passed a clean build, including checksummed installation,
signed Debian snapshot packages and optional Codex's non-root version/help checks.
A subsequent cached build incorporated final lock metadata/readiness pin. Running
that image as `node`, without network, confirmed byte-identical embedded/current
lockfiles and actual security binaries from `/usr/local/bin`; Node/npm are
24.22.1/11.19.1 and optional Codex remains 0.164.0. This is a real Dockerfile build,
not a Codespaces UI Full Rebuild or a second nested Docker laboratory.

`setup-validation`, focused version/value regressions and `doctor` pass with
`.tools/bin` first in PATH. `make test` passed environment, 1,000 service/unit, 47 Python policy, 62 Conftest
and 16 Kyverno-engine checks, then stopped at the obsolete literal Cosign 3.1.3
version assertion before cryptography. The probe now reads the exact committed
Cosign pin. Continuing with `test-bundles test-workflows test-defense test-release`
passed the real offline cryptography and remaining shared targets. No previously
successful target was repeated. The original and continuation logs are retained;
these new tests are regressions, not a reconstructed TDD history. Real Conftest
probes separately preserve nonzero malformed-YAML, rule-load and strict builtin
evaluation errors. Existing receipt tests reject empty/malformed evaluation.
The chart was rendered from the production function in both lanes. The real local
integrations below passed, followed by the explicitly authorized hosted execution
recorded below. Compatibility claims are limited to those observed boundaries.

## Real integrations and retained artifacts

All three successful local commands tested committed source
`041f391dea5346076cdcc9d1ad2eb35bfc5a4c57` with clean coordinator inputs and
`GP_SOURCE_REPOSITORY=https://github.com/tfm-goldenpath/golden-path-lab`.
Commit `a1ec5debd804101af3e8b3c1d46e3af9608ff2a9` adds only this maintenance
record and TODO and is the hosted source below. Later follow-up changes update
only documentation, not code, policies, tool pins or fixtures; they are not
claimed as additional delivery executions.

A fresh real DB came from `ghcr.io/aquasecurity/trivy-db:2` through Trivy's
`--download-db-only`. `GP_VULNERABILITY_DB` selected the same frozen bytes for
all three suites. DB schema is 2; UpdatedAt `2026-10-28T13:01:10.618103814Z`,
DownloadedAt `2026-10-28T14:02:48.107452921Z`, NextUpdate
`2026-10-29T13:01:10.618103614Z`. The canonical retained directory is
`implementacion/.tmp/security-refresh-db` (1,640,521,881 bytes):

- `trivy.db`: `faa015429c6ebd9c9a672be99cfbd5aecec2eade21d1d6e59d4dc091dc752ff3`.
- `metadata.json`: `75ccefb55d36ea911801b1cdb555f4d022f0fc8a813e061b0d491fe9752dc706`.

| Command / run | Observed result and boundary | Package SHA-256 / verified inner files |
| --- | --- | --- |
| Initial deliver `delivery-6iEXPup3` | ERROR before infrastructure: isolated DOCKER_CONFIG resolved old Buildx 0.37.1; preserved finalization exit 1, packaging 0 | `a7d4ac95ae727ebdb5de35bc2aad46efcaa7dba0ca0a7b5606377881017db4c1` / 8 |
| deliver `delivery-Juza7mF4` | PASS, native finalization exit 0, packaging 0, cleanup 0; all delivery-v1 stages | `23566bf2f094a6037a477ff5dea66d197d13645cc7aad44abbf1b665fc6e9608` / 160 |
| demo `run-hRUtsdlZ` | PASS, process exit 0; implemented negative/positive boundaries below | `6454b54b6aaa08f1dabad6e0572d6ea4b63bb931ab09a09a64e5e961ca253d63` / 1,715 |
| vulnerabilities `run-q3FVez06` | PASS, process exit 0; F03/F04/L02 below | `e04ef5d4279c1748a565540c4edf72778616b640b6b72d0b6f772765bc0ab758` / 347 |

Archives and sidecar hashes remain under `implementacion/evidence/packages/`,
original results under `implementacion/evidence/raw/<run>/`; independent audit
receipts and command logs are in the environment directory named above. Outer
hashes and every inner SHA256SUMS entry were verified, including safe unique
archive members. P03 emits `finalization.json` and it was inspected. The ordinary
`demo.sh` coordinator used by demo/vulnerabilities does **not** emit that file:
for those runs the retained evidence is the original result, actual process exit,
verified archive and post-cleanup inventory. No synthetic native finalization is
claimed and no duplicate lane-a-validation suite was run.

The first P03 failure exposed a real environment shadowing issue: an isolated
DOCKER_CONFIG hid the user-level Buildx plugin although doctor in the normal
shell passed. Installing the already verified, unchanged 0.38.1 pin in the
system plugin directory fixed both contexts. The retry used the same source and
DB; the failed attempt remains archived.

P03 exercised build/registry, separate inventory and vulnerability scan, full
vendored CycloneDX 1.7 schema validation before signing and after authentication,
independent image/SBOM/provenance/results predicates, authorization, admission,
rollout, effective digest, HTTP and owned cleanup. Original Trivy reports carry
schema 2, image references/repo digests/image ID and Alpine 3.23.7 metadata; scan
logs explicitly enable vulnerability analysis. Base service reports contain no
findings in this snapshot. Generating an SBOM alone is not counted as that scan.
Image: `172.18.0.3:5000/quotes-node-delivery-juza7mf4@sha256:97f91a55ca88c5d2f794eaf71e12566b73d96b884a259c2fa63cb1887ce5b4b9`.

The demo's original results establish F05/F06 missing or misassociated SBOM,
F07/F08 missing or altered independent signature, F09/F10 invalid provenance,
F13/F14 missing or invalid results, with their implemented CI/admission rejection
and recovery receipts. F13 preissuance reports RESULTS_ATTESTATION_MISSING.
F11/F12 preserve their implemented CREATE/UPDATE/Pod runtime barriers and L06
recovery; no generic nonzero-exit classification replaced attribution. Existing
classifier recognition handled the new actual diagnostics without widening.
L01 independently verifies the replacement and observes Ready Pods with its new
digest; L03/L04 share that replacement, while L06 is the legitimate runtime
counterpart. These are functional observations, not independent campaign samples.
L05 remains **NOT_EXECUTED**, requiring its separate immutable revision pair.
Demo repository: `172.18.0.3:5000/quotes-node-run-hrutsdlz`:

- Initial: `sha256:42ddef5365335f8445025a2ea8d98c8cd06062106210d8ffca1e7277b5c0d78e`.
- Replacement: `sha256:1d6d6b46572b0813ed9dd2c76c23c7be28e8917a5f73f5dcde4b63e24c5b1ed2`.

The vulnerability suite preserved the approved oracles and real findings:

- F03: minimist 1.2.5 / CVE-2021-44906 CRITICAL is blocked; repaired 1.2.8
  removes the target, passes the global threshold, dependency/service checks,
  fresh image-specific authorization, admission and HTTP.
- F04: ip 2.0.1 / CVE-2024-29415 HIGH has no FixedVersion in the npm finding;
  policy blocks it. Results authorization and protected deployment are
  NOT_EXECUTED, as required. This is not a universal no-fix claim.
- L02: lodash.unset 4.5.2 / CVE-2026-2950 MEDIUM is observed, together with
  CVE-2025-13465 MEDIUM; no HIGH/CRITICAL findings. It receives fresh evidence,
  authorization, admission and successful HTTP. The additional finding does not
  invalidate the existing oracle. No threshold, severity, dependency, ignore,
  VEX or DB selection was changed to obtain these results.

Vulnerability repository: `172.18.0.3:5000/quotes-node-run-q3fvez06`:

| Image | Digest |
| --- | --- |
| F03 vulnerable | `sha256:aafda7cacfe07ab3237038192d41b525df44cbcf510d66790e1140b89c7b1a86` |
| F03 repaired | `sha256:87ad6347a3c22185d4a8679a18a3152af004dabd22009797f8f844a6ebb1d85a` |
| F04 | `sha256:a65e1ff166efd3d2f52e9b026280be28d6a62c24083650a9b48684cb57322073` |
| L02 | `sha256:c0c6f6a1755e47bdd72e18d2c631168aae9f2d75db3095d0e62f134752a608fd` |

Capacity was checked before every integration and after cleanup. Workspace and
Docker ended with 9.4 GiB free of 32 GiB (about 15 GiB initially), 19% inodes used;
/tmp retained about 109 GiB free on its separate disk. The 3 GiB reserve was never
lowered. Only one laboratory ran at a time. Project cleanup left zero containers,
zero build cache and only the default builder. The same three pre-existing
inactive volumes (471.2 MB) remain; no volume prune was used. Three reusable
platform images (1.973 GB) remain inactive.

After verifying the devcontainer image, its session-owned image and build cache
were retired (4.381 GB cache reclaimed). Final verified image identity was
`sha256:ba13e76a60e83aea3522725d517c4f3e88c93d1380ee735ee928030eb3cc56bb`.
After each successful integration, its 1,640,521,881-byte duplicate DB directory
was verified against both canonical file hashes and retired; receipts map the original
recorded paths to the single retained canonical snapshot. Replay can restore
those paths from that snapshot. No redundant DB bytes are claimed as retained.
Historical packages/snapshots, source work and credentials were not removed.

Remaining warnings are retained in original logs: ClusterPolicy deprecation,
Pod autogen scope, single-replica lab availability, disabled PolicyExceptions,
BuildKit fixture ARG defaults and npm update notices. These are not suppressed
and do not justify changing service/platform pins or admission semantics.

## Authorized hosted integration

After explicit user authorization, [run 40722150890, attempt 1](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/40722150890)
executed `golden-path.yml` on branch `chore/security-toolchain-refresh`, exact SHA
`a1ec5debd804101af3e8b3c1d46e3af9608ff2a9`, and completed successfully on 28 October.
Its package run is `run-p8Vt7khq`. The initial dispatch using the environment's
integration token returned HTTP 403 and created no run. The already configured
GitHub CLI OAuth session could dispatch it; no credentials or permission settings
were changed. Automatic shared CI also passed for the earlier published head:
[push](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/40706109297)
and [PR](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/40706261893).

The checksum installer and original tool reports confirm the selected security
versions on the runner. The ready admission Pod's imageID matches the locked
Kyverno 1.19.2 digest, with policies loaded, insecure registry access false and
verification cache disabled. Hosted Node/Buildx/kind/kubectl are the expected
24.22.1/0.38.1/0.33.0/1.35.8. The unchanged workflow uses the runner-provided Docker
28.0.4; it does not install the local devcontainer's Docker 29.9.2. This hosted
observation is not a claim that both complete platform environments are identical.

Both images were published under `ghcr.io/tfm-goldenpath/golden-path-lab-quotes-node`:

- Initial: `sha256:6f9a0f7d1f303f90a5558da82b4a12bb9d1c159cabe50ac05600e6d5a5992f88`.
- Replacement: `sha256:a3b888e5a7c2ad709c8354688c32fb4c50a9d4312cf2ea0601de97f7c2d42af2`.

The workflow issued separate native GitHub provenance for each digest. Original
verification outputs confirm the exact certificate identity
`https://github.com/tfm-goldenpath/golden-path-lab/.github/workflows/golden-path.yml@refs/heads/chore/security-toolchain-refresh`,
issuer `https://token.actions.githubusercontent.com`, expected source commit/ref,
GitHub-hosted runner and verified Rekor timestamps (16:06:57Z initial, 16:07:13Z
replacement). No main identity, wildcard, local trust exception or classic-signature
fallback was used. Both images have distinct v0.3 image-signature, SBOM, provenance
and results evidence; all delivery/authorization gates report VERIFIED. The six
Cosign signing operations each succeeded on their first attempt. Thirteen retained
full-schema receipts report VALID for CycloneDX 1.7 before signing and after
bundle authentication across both images.

After download, all eight evidence bundles were reauthenticated independently:
Cosign verified image/SBOM/results for each digest with the exact identity and
issuer, and `gh attestation verify` verified each saved native provenance bundle
with exact source digest/ref and `--deny-self-hosted-runners`. Logs and the
`hosted-reverification.json` receipt are retained outside Git.

Original observations establish preissuance F13 denial by `tfm-results` /
`autogen-require-results`, followed by results authorization and legitimate
acceptance. F11/F12 have attributable Deployment CREATE/UPDATE and Pod CREATE
rejections; L06 records accepted CREATE, legitimate UPDATE and a direct Pod
accepted then cleaned. L01 replaced the initial digest with independently verified
fresh evidence and Ready Pods at the replacement digest, observedGeneration 3,
and successful HTTP. L03/L04 are shared positive observations. Hosted F05/F06,
F07/F08/F09/F10, postissuance F13/F14 mutation trials and L05 remain
**NOT_EXECUTED** in their original records. The preissuance F13 observation does
not turn the unsupported postissuance mutation trial into an execution.

The exact [artifact 12831319641](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/40722150890/artifacts/12831319641)
was downloaded using the run/branch/SHA association, not a latest-run shortcut:

- GitHub ZIP: 1,067,100 bytes; SHA-256
  `324cc74b651f6d837cf627a1fdc9d6ea7ae353edcf9855ba595f8b3681494c43`, matching the API and upload log.
- Inner `run-p8Vt7khq.tar.gz`: 1,071,515 bytes; SHA-256
  `d667e49a642c6d05565989abc536d5897779a4c5b64ebd8055bce15a2e5c2a7d`, matching its sidecar.
- All 490 inner file hashes verified; safe unique regular archive entries checked.
  Original result source is the authorized SHA. The downloaded ZIP, package,
  originals and audit receipt are retained under the ignored environment directory,
  including `hosted-40722150890/`. GitHub artifact retention expires 11 November;
  the local retained copy does not depend on that remote lifetime.

The hosted DB has the same `trivy.db` hash/bytes as the canonical local snapshot,
with the same schema and UpdatedAt. Both hosted images share its frozen identity.
DownloadedAt is `2026-10-28T16:06:29.163589942Z`; hosted metadata SHA-256 is
`75a22ac32f46030f53e5d9b5b07b0396795cdf29968dbac3d83320d99b535759`.
`hosted-db-metadata.json` was restored from the archived metadata fields and its
exact bytes checked against that original hash. `hosted-db-retention.json` maps
it to the single retained canonical DB payload. The original runner directory is
not retained, and no redundant 1.6 GB DB copy was made.

The explicit cleanup and artifact-retention steps succeeded, and the job completed.
As with the normal local demo, this coordinator does not emit `finalization.json`.
Its cleanup implementation suppresses individual deletion errors and has no durable
post-deletion resource inventory: step success is observed, independent confirmation
of each hosted resource's absence is **not** claimed. Logs preserve this boundary;
no stronger cleanup receipt was fabricated. The actual integration establishes the
implemented lane-B trust/admission behavior on this branch, not a later main run,
all twenty scenarios, human acceptance or a new campaign sample. After retaining
the downloaded evidence, the local workspace/Docker filesystem has about 9.2 GiB
free and /tmp about 107 GiB; no local laboratory was started for this review.

## Next increment

Prioritize `refactor/kyverno-cel-policies`: migrate the renderer and verification
to supported ValidatingPolicy/ImageValidatingPolicy APIs, with explicit policy
equivalence, independent tests and real positive/negative admission. On 28 October,
the [official support matrix](https://kyverno.io/docs/installation/releases/)
supports 1.19 on Kubernetes 1.33–1.35 until the 1.20 release; the
[API schedule](https://kyverno.io/docs/policy-types/overview/) marks legacy APIs deprecated
in 1.19 and removal in 1.20, estimated November 2026. This estimate is not a
support guarantee. Retaining the patched 1.19 line is a bounded compatibility
step, not a permanent solution. General Actions refresh remains another branch.
