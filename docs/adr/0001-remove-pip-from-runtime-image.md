# ADR 0001: Remove pip from the runtime image and always build on a freshly pulled base

Status: Accepted · Date: 2026-12-09

## Context

`platform` is a FastAPI API packaged with a multi-stage Dockerfile on `python:3.14-slim`. The builder stage creates a venv at `/opt/venv` and pip-installs `requirements.txt`. The runtime stage copies `/opt/venv`, runs as non-root UID 10001 and starts uvicorn in exec form.

In CI (GitHub Actions), the `build` job needs `lint`, `test` and `gitleaks` to pass first. It builds the image, then runs Trivy 0.77.0 as a gate: `--severity HIGH,CRITICAL --ignore-unfixed --exit-code 1`. The gate fails only on findings that have a fix available, because those are the only ones we can act on now.

On 2026-12-07, Trivy reported:

- **5 HIGH in Python packages**: msgpack and urllib3, both vendored inside pip. The runtime image had pip in two places:
  - the system pip from the base image (`/usr/local/lib/python3.14/site-packages/pip`)
  - the venv's pip (`/opt/venv/...`), which `python -m venv` puts there through ensurepip
- **7 fixable findings in Debian 13.8 OS packages**. Another 46 had no fix, and `--ignore-unfixed` deliberately does not block on those.

The application does not need pip at runtime.

## Options considered

### A. Rebuild on the current base with `docker build --pull`

The `python:3.14-slim` tag is mutable. `--pull` fetches its current digest, which is a rebuild from 2026-12-08 that ships pip 26.3 with updated vendored libraries.

**Pros**
- Clears the Debian findings and most of the pip findings with no change to the Dockerfile.
- Picks up upstream OS fixes on every rebuild.

**Cons**
- On GitHub-hosted runners every job runs on a fresh VM, so the base is pulled anyway. `--pull` mainly matters locally and on self-hosted runners. The real lever for OS fixes is rebuilding regularly, not the flag.
- We wait for upstream to ship fixes, and pip's vendored dependencies can bring in new CVEs at any time.
- As long as pip stays in the image, it still carries 1 HIGH (see Decision).

### B. Remove pip from the runtime image

- **Builder stage:** `RUN pip uninstall -y pip` after installing requirements. This removes the venv's pip.
- **Runtime stage:** `RUN python -m pip uninstall -y pip`, placed **before** `ENV PATH="/opt/venv/bin:$PATH"`. Before that line, `python` is the system Python. After it, `python` and `pip` point to the venv.

Deleting `bin/pip` is not enough. It is a symlink, and scanners read the package's dist-info metadata.

**Pros**
- Removes the whole class of pip CVEs, not just today's.
- An attacker with code execution in the container has no package installer.
- Fewer packages to track.
- The image becomes immutable: any change has to go through a rebuild.

**Cons**
- No pip for ad-hoc debugging inside a running container.
- Reordering the Dockerfile could silently bring pip back. The Trivy gate would still catch any resulting CVEs.
- The image does not get smaller. The uninstall adds a whiteout layer: the files still exist in the base layer but are hidden in the container.

### C. Hardened or distroless-style base

Switch to a minimal base with no shell and no package manager.

**Pros**
- Smallest attack surface.
- More control over exactly what ships.

**Cons**
- Harder debugging.
- A different base to learn and maintain.
- More moving parts for us to own.

## Decision

We adopt **A and B together**: we build with `--pull` and remove pip from both the venv and the system Python in the runtime image. We defer **C** and will revisit it later.

With A applied, pip on the current base still carries 1 HIGH: setuptools 70.3.0, CVE-2025-47273 (path traversal in setuptools `PackageIndex`). Trivy reports it because pip vendors `pkg_resources` and declares setuptools 70.3.0 in its bundled SBOM (`pip/_vendor/bom.cdx.json`, CycloneDX). Our judgment, which we have not verified, is that the vulnerable code is probably not reachable, because pip does not vendor `PackageIndex`. We chose to remove pip instead of arguing about reachability.

## Consequences

**Positive**
- The image passes the gate with 0 fixable HIGH/CRITICAL findings.
- pip CVEs no longer apply to the runtime image.
- Less installed software to monitor.

**Negative**
- Debugging inside a running container is harder.
- The order of the uninstall line relative to `ENV PATH` matters, and that is easy to break in a refactor.
- The image size does not shrink.
- `python:3.14-slim` is still a mutable tag, so the base can change between two builds.

**Follow-ups**
- Add a scheduled rebuild workflow (for example, weekly) so OS fixes land without code changes.
- Revisit option C.
- Decide how to track unfixed findings, for example a `.trivyignore` entry with a justification and an expiry date.

## Verification

All checks were run on 2026-12-09.

| Check | Result |
|---|---|
| A and B, local Trivy on `platform:ci` | 0 HIGH/CRITICAL, exit 0 |
| Runtime check without pip | Container starts; `GET /readyz` returns 200 |
| Negative test: A applied, system-pip uninstall line removed | Debian 0; Trivy exit 1 with 1 HIGH (setuptools 70.3.0, CVE-2025-47273), so the gate fails when it should |
| PR #2 | All 4 CI jobs green |
| Push run on `main` after the squash merge | Green |

```bash
# Build and scan (same gate as CI)
docker build --pull -t platform:ci .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 platform:ci

# Negative test: drop the system-pip uninstall, expect exit 1
sed '/python -m pip uninstall/d' Dockerfile > /tmp/Dockerfile.broken && docker build -f /tmp/Dockerfile.broken -t platform:broken .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 platform:broken
```
