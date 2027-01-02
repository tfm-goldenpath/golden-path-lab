"""Static #211 host review. The caller authenticates each Git blob before use.

Line spans record manual control-flow review of the pinned code. Recompute the
npm closure, probe pins and build inputs from data without running that code.
"""
import ast
import base64
import posixpath
import re

from check_distribution_rights import parse, require


def _setup(source, expected):
    # Restricted forms at reviewed locations. Never evaluate JS or read paths from it.
    lines = source["src/setup.mjs"].splitlines()
    folder = re.fullmatch(r"const tooling = '([^']+)';", lines[11]).group(1)
    env, manifest, lock = re.fullmatch(
        r"const inputs = \['([^']+)', tooling \+ '([^']+)', tooling \+ '([^']+)'\];", lines[12]
    ).groups()
    names = re.fullmatch(
        r"    for \(const \[file, value\] of \[\['([^']+)', projection\.manifest\], "
        r"\['([^']+)', projection\.lock\]\]\)", lines[112]
    ).groups()
    require([env, folder + manifest, folder + lock] == expected
             and [folder + "/" + name for name in names] == expected[1:], "npm inputs")
    return _projection(parse(source[expected[1]]), parse(source[expected[2]]))


def _projection(manifest, lock):
    launcher = "@devcontainers/cli"
    roots = {"ajv": "8.20.0", "ajv-formats": "3.0.1", "ajv-formats-draft2019": "1.6.1"}
    root = dict(name="golden-path-validation-tools", version="1.0.0", dependencies={**roots, launcher: "0.93.0"})
    packages = lock["packages"]
    require(manifest == dict(root, private=True, type="module") and packages[""] == root
             and lock == dict(name=root["name"], version=root["version"], lockfileVersion=3,
                              requires=True, packages=packages), "manifest and npm lock")
    require(packages["node_modules/" + launcher]["version"] == root["dependencies"][launcher], launcher)
    selected, pending = {}, list(roots)
    allowed = set("version resolved integrity license funding engines dependencies peerDependencies peerDependenciesMeta bin".split())
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        require(re.fullmatch(r"[a-z0-9][a-z0-9.-]*", name), "flat validator graph")
        pin = packages["node_modules/" + name]
        version = pin["version"]
        require(allowed.issuperset(pin) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
                 and roots.get(name, version) == version
                 and pin["resolved"] == f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz", name)
        digest = base64.b64decode(pin["integrity"].removeprefix("sha512-"), validate=True)
        require(len(digest) == 64 and pin["integrity"] == "sha512-" + base64.b64encode(digest).decode(), name)
        selected[name] = version
        for field in ("dependencies", "peerDependencies"):
            for child, constraint in pin.get(field, {}).items():
                require(re.fullmatch(r"\*|[~^]?[0-9]+\.[0-9]+\.[0-9]+", constraint), child)
                pending.append(child)
    require(len(selected) == 19 and len(packages) == 21, "closed npm projection")
    return {"roots": roots, "excluded": launcher, "count": len(selected),
            "transitive": {k: selected[k] for k in sorted(selected.keys() - roots.keys())},
            "checked": "Dependency and peer closure, flat lock, exact registry URLs and SHA-512 SRI encoding",
            "limits": "No tarballs, package execution, range solving or upstream authenticity checks"}


def _tools(source):
    env = {}
    for line in source["implementation/versions.env"].splitlines():
        if not line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        require(re.fullmatch("[A-Z][A-Z_0-9]*", key) and key not in env
                 and re.fullmatch("[A-Za-z0-9_+./:=@-]+", value), "versions.env")
        env[key] = value
    script = source["src/check-environment.sh"]
    checks = re.findall(r'^check ([\w-]+) "v?\$([A-Z_]+)" ', script, re.M)
    pins = {label: env[key] for label, key in checks}
    require(pins == {"Node": "24.22.1", "npm": "12.2.2", "kind": "0.33.0", "kubectl": "1.35.8",
                      "Docker-CLI": "29.9.2", "dockerd": "29.9.2", "Docker-server": "29.9.2",
                      "Buildx": "0.38.1"}, "host pins")
    lock = parse(source["implementation/tools.lock.json"])
    tools = lock["tools"]
    # Limit extraction to the reviewed --delivery branch. Never import the target module.
    module = ast.parse(source["src/check-tool-versions.py"])
    branches = [n for n in ast.walk(module) if isinstance(n, ast.If)
                and ast.unparse(n.test) == "sys.argv[1:] == ['--delivery']"]
    require(len(branches) == 1, "security probe selection")
    product = ast.literal_eval(branches[0].body[0].value.generators[0].iter)
    require(product == ("trivy", "conftest", "cosign", "helm"), "delivery tools")
    require(lock["platform"] == "linux/amd64" and set(tools) == set(product + ("act", "kyverno"))
             and all(re.fullmatch("[a-f0-9]{64}", row["sha256"]) for row in tools.values()), "tool lock")
    base, capacity = re.findall(r"^\s*tools\+?=\(([a-z0-9 ]+)\)$", script, re.M)
    require(set(product) <= set(base.split()) and capacity.split() == ["free", "nproc", "df"]
            and not {"act", "kyverno"}.intersection(base.split()), "product command boundary")
    return {"platform": "Linux/x86_64", "versionProbes": pins,
            "securityProbes": {key: tools[key]["version"] for key in product},
            "commands": base.split() + capacity.split(),
            "capacityCommands": capacity.split(),
            "invocation": "Bash, dirname, GNU realpath, uname, awk and head in addition to command -v checks",
            "python": "3.11+, Path.is_relative_to, symlink-safe shutil.rmtree with dir_fd",
            "limits": "PATH, API and version probes do not authenticate installed binaries"}, env


CONFIGS = ("implementation/.devcontainer", ".devcontainer/implementation", ".devcontainer/defense")


def _maintainer(source, env):
    context = "implementation"
    dockerfile = context + "/.devcontainer/Dockerfile"
    feature = "ghcr.io/devcontainers/features/docker-in-docker:4.1.3"
    resources = {"cpus": 4, "memory": "16gb", "storage": "32gb"}
    for directory in CONFIGS:
        prefix = "" if directory.startswith("implementation/") else "implementation/"
        lock = parse(source[directory + "/devcontainer-lock.json"])
        require(lock == parse(source[CONFIGS[0] + "/devcontainer-lock.json"]) and
                lock["features"][feature]["version"] == "4.1.3", "feature locks")
        config = parse(source[directory + "/devcontainer.json"])
        paths = {k: posixpath.normpath(posixpath.join(directory, v)) for k, v in config["build"].items()}
        require(paths == dict(context=context, dockerfile=dockerfile)
                 and config["hostRequirements"] == resources
                 and config["features"][feature]["version"] == env["DOCKER_VERSION"]
                 and config["features"][feature]["installDockerBuildx"] is False
                 and config["postCreateCommand"] ==
                 f"npm ci --prefix {prefix}tooling --ignore-scripts --no-audit --no-fund && "
                 f"bash {prefix}scripts/check-environment.sh --tools-only", directory)
    instructions = [line.split() for line in source[dockerfile].splitlines() if line.strip()]
    copies = [src for cmd, src, dest in (row for row in instructions if row[0] == "COPY")]
    rules = source["implementation/.dockerignore"].splitlines()
    exceptions = {"!" + src for src in copies} | {"!.devcontainer/", "!.devcontainer/codex/", "!scripts/"}
    require(instructions[0] == ["FROM", env["NODE_IMAGE"]] and len(set(copies)) == len(copies) == 7
             and all(source[context + "/" + src] for src in copies)
             and rules[0] == "**" and set(rules[1:]) == exceptions, "maintainer build context")
    require("doctor:\n\tbash scripts/check-environment.sh\n" in source["implementation/Makefile"]
            and 'node --test "$root/tests/environment/probe.test.mjs" "$root/tests/environment/config.test.mjs"'
            in source["implementation/scripts/check-environment.sh"], "maintenance test boundary")
    return {"context": context, "copy": copies, "declaredHost": resources,
            "layers": "Pinned Node image, Debian packages, Docker-in-Docker feature and maintainer installers",
            "postCreate": "Full tooling lock including launcher, wrapper --tools-only and repository tests",
            "doctor": "Daemon and full security lock including act and Kyverno CLI, probe and config tests",
            "reason": "Tests read defense and editor inputs. The build separately installs Codex. Keep full checkout."}


def review_host(read):
    """Return a JSON-compatible review or reject drift. read(path) supplies pinned bytes."""
    manifest, lock = ("implementation/tooling/" + name for name in ("package.json", "package-lock.json"))
    inputs = ["implementation/versions.env", manifest, lock]
    refs = {
        "setup": ["bin/deliver#L3", "src/run-delivery.sh#L9-L38", "src/consumer.mjs#L32-L122",
                  "src/setup.mjs#L12-L132", "src/validate-sbom-schema.mjs#L28-L146"],
        "preflight": ["src/preflight.mjs#L9-L58", "src/check-environment.sh#L27-L94",
                      "src/check-tool-versions.py#L16-L36", "implementation/tools.lock.json"],
        "delivery": ["src/run-delivery.sh#L75-L79", "src/run-delivery.sh#L175-L249",
                     "src/lib/local-environment.sh#L24-L133", "src/lib/context.sh#L39-L98",
                     "src/lib/local-delivery.sh#L5-L42", "src/lib/delivery.sh#L4-L27",
                     "src/lib/delivery.sh#L109-L145", "src/lib/delivery.sh#L245-L269",
                     "src/java-tests.py#L286-L304", "src/java-tests.py#L622-L630",
                     "src/java-tests.py#L815-L835", "src/java-toolchain.json"],
        "maintenance": ["implementation/Makefile#L2-L48", "implementation/scripts/check-environment.sh",
                        "implementation/tests/environment/config.test.mjs#L101-L136", "implementation/.dockerignore",
                        *(directory + "/" + name for directory in CONFIGS
                          for name in ("devcontainer.json", "devcontainer-lock.json")),
                        "implementation/.devcontainer/Dockerfile", "implementation/.devcontainer/debian.sources",
                        "implementation/.devcontainer/install-tools.sh", "implementation/.devcontainer/codex/package.json",
                        "implementation/.devcontainer/codex/package-lock.json", "implementation/scripts/install-security-tools.sh"],
    }
    paths = set(inputs) | {ref.partition("#")[0] for group in refs.values() for ref in group}
    try:
        source = {path: read(path).decode("utf-8") for path in sorted(paths)}
        tools, env = _tools(source)
        npm = _setup(source, inputs)
        maintainer = _maintainer(source, env)
    except (AttributeError, IndexError, KeyError, SyntaxError, TypeError) as error:
        raise ValueError("Invalid host review inputs") from error
    return {
        "references": refs, "tools": tools, "maintenance": maintainer,
        "setup": {"committed": inputs, "projected": inputs[1:], "npm": npm,
                  "generated": "implementation/tooling/node_modules",
                  "requires": "Canonical Git checkout, Bash, GNU realpath, pinned Linux Node/npm, registry TLS. "
                              "Regular single-link 0600/0640/0644 inputs and writable tooling with no node_modules.",
                  "boundary": "Fresh local modules only. Private npm ci --ignore-scripts --no-audit --no-fund, "
                              "isolated cache, proxy and CA settings allowed. No Docker context or COPY.",
                  "retention": "Recheck packages and inputs before rename. Staging cleanup on handled exit only."},
        "preflight": {"both": "Fixed selection or Node/Java consumer, committed inputs and host tools. "
                              "Local Git configuration only. No capacity, build, admission or delivery.",
                      "toolsOnly": "--product-tools skips server and local validators, still probes dockerd binary",
                      "full": "--product adds Linux Docker server, local Ajv and locked CycloneDX files including LICENSE",
                      "limits": "Socket access, origin credentials and image trust require separate review.",
                      "docker": "DOCKER_CONFIG=/proc/self for probes. Delivery uses private config. System Buildx required."},
        "delivery": {"check": "Consumer capture and --delivery including daemon, separate from product preflight",
                     "local": "Local Docker socket, no active kind, cgroup v2 by default, direct zot connectivity. "
                              "Writable .tmp/runs. Fixed also checks tracked changes. Build, evidence, admission, "
                              "rollout, digest and HTTP have separate controls.",
                     "downloads": "kind node, zot, BuildKit and application image layers, "
                                  "default Kyverno chart by curl with checksum plus controller images. "
                                  "Helm runs locally. Trivy DB and additional Java DB unless GP_VULNERABILITY_DB is supplied.",
                     "storage": "nproc, free, df, inode and Docker reports. Before infrastructure reserve 3 GiB per "
                                "device plus the sum of profile growth on that device. Recheck after build and before Java analysis. "
                                "CPU, RAM and inode reports do not enforce the devcontainer sizing."},
        "inferred": "Cold planning thresholds assume local visibility of DockerRootDir. No measurement of usage.",
        "pending": "Independent clean-host provisioning, tool provenance, socket permissions, network reachability, "
                   "actual storage and end-to-end operation remain unverified by static review.",
    }
