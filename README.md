# platform

A production-style DevOps reference platform, built iteratively as a learning project. Each iteration adds one layer of a realistic delivery pipeline and is documented as it lands.

**Current state: iteration 1.** A Python FastAPI service backed by PostgreSQL, containerized and run locally with Docker Compose.

## Roadmap

- [x] 1. FastAPI service + PostgreSQL, containerized (this iteration)
- [ ] 2. GitHub Actions CI: ruff, pyright, pytest, Trivy, SonarCloud, OIDC to AWS
- [ ] 3. Terraform: VPC, ECR, IAM OIDC, S3 remote state
- [ ] 4. Kubernetes with Kustomize and ArgoCD
- [ ] 5. Observability: OpenTelemetry, Prometheus, Grafana
- [ ] 6. Ansible

## Architecture

```
 host :8000
     |
+----v-----------------------------+
|        Compose network           |
|                                  |
|   api (FastAPI) --> db (Postgres)|
|                      :5432       |
|                      (not published to host)
+----------------------------------+
```

`api` reaches Postgres at `db:5432`. Only `api` publishes a port (`8000`).

## Endpoints

| Path | Purpose | Behavior |
|---|---|---|
| `/healthz` | Liveness | Process only, no dependency checks. Always `200 {"status": "ok"}`. |
| `/readyz` | Readiness | Runs `SELECT 1` against Postgres with a 2 s connect timeout. `200 {"status": "ready"}` when ready, `503` otherwise. |

They are separate on purpose: if liveness depended on the database, a DB blip would make the orchestrator restart healthy API containers and cause a restart cascade. A failing readiness check only takes the instance out of rotation.

## Quick start

Requires Docker with Compose v2.

```bash
cp .env.example .env
docker compose up -d --build

curl -i localhost:8000/healthz
curl -i localhost:8000/readyz

docker compose down        # add -v to also delete the named Postgres volume
```

`.env.example` holds placeholder values only; edit `.env` for anything beyond local use.

## Running the tests locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest -v
```

The tests mock the database connection, so no Postgres (or Docker) is needed.

## Design notes

- **Multi-stage build** on `python:3.14-slim`: dependencies are installed into a venv in a builder stage, and only the venv and `app/` are copied into the final image.
- **Non-root runtime**: the container runs as `appuser` (uid 10001). App code is root-owned and read-only for that user, so a compromised process cannot modify it.
- **uvicorn binds to `0.0.0.0`** inside the container: the published port delivers traffic to the container's network interface, not its loopback. Exposure is controlled by Compose, not the bind address.
- **Postgres on the default Debian-based (glibc) image**, not alpine, for collation parity with typical production Postgres.
- **Named volume** (`postgres_data`) holds the database data across container recreation.
- **Healthcheck + `depends_on: service_healthy`**: `db` runs `pg_isready`, and `api` starts only once it passes.
- **Postgres is not published to the host**; it is reachable only from other services on the Compose network.
- **Secrets hygiene**: `.env` is gitignored (and excluded from the Docker build context); `.env.example` is committed.

## License

MIT, see [LICENSE](LICENSE).
