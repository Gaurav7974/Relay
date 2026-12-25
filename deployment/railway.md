# Deploying the demonstration to Railway

The read-only demonstration is live on Railway:

**https://relay-production-e2fcf68b.up.railway.app**

It was first deployed on 24 December 2026 and redeployed on 25 December 2026
with the redesigned dashboard, using the Railway CLI from the local source
tree. The source is published at
[github.com/Gaurav7974/Relay](https://github.com/Gaurav7974/Relay). The
workspace is on Railway's Trial plan, so the deployment uses one container and
the 0.5 GB volume limit. See [README.md](README.md) for the provider
comparison and the Free plan's limits.

## How it is packaged

The workspace's plan rejected a second service (`Free plan resource provision
limit exceeded`), so MySQL and Relay share one container. The pieces are:

- `deployment/railway/Dockerfile`: Ubuntu 24.04 with MySQL 8.0 and Python 3.12.
- `deployment/railway/entrypoint.sh`: starts MySQL on `127.0.0.1:3306`, creates
  the `harbor` database and the `desk` user from `DB_PASSWORD`, applies
  `db/schema.sql`, seeds only when `reservations` is empty, then starts
  uvicorn on `$PORT`.
- `.dockerignore`: allows `deployment/railway/**` into the build context. The
  image still contains only `app/`, `db/` and the entrypoint, so no
  investigation worksheet, tracker or release document is published.

MySQL is bound to loopback inside the container and is never exposed publicly.
The Railway volume is mounted at `/var/lib/mysql`.

| Setting | Value |
|---|---|
| Project | `relay-demo` |
| Service | `relay` |
| Public domain | `https://relay-production-e2fcf68b.up.railway.app` |
| Volume | 0.5 GB at `/var/lib/mysql` |
| Build | Dockerfile at `deployment/railway/Dockerfile` |
| Health check | HTTP `GET /health`, 300 second window |

## Variables set on the service

| Variable | Value | Why |
|---|---|---|
| `APP_MODE` | `demo` | Refuses every write and hides the private pages |
| `LOG_TARGET` | `stdout` | The platform collects the log stream |
| `GATEWAY_MODE` | `success` | The mock gateway behaves normally |
| `GATEWAY_DELAY_MS` | `0` | No artificial latency |
| `DB_HOST` | `127.0.0.1` | MySQL runs inside the same container |
| `DB_PORT` | `3306` | Internal MySQL port |
| `DB_NAME` | `harbor` | Application database |
| `DB_PASSWORD` | random 48-character hex value | Generated for this deployment and stored only in Railway; it is not in the repository |
| `SEED_STAYS` | `50000` | Full demonstration dataset; the local MySQL directory measured about 246 MB |
| `PORT` | `8000` | Port uvicorn listens on inside the container |
| `RAILWAY_DOCKERFILE_PATH` | `deployment/railway/Dockerfile` | Tells Railway to build the all-in-one image |

## What was checked

Checks run against the live URL on 25 December 2026, after the redesign:

| Check | Result |
|---|---|
| `GET /health` | 200 `{"status":"ok","database":"ok","mode":"demo"}` |
| `GET /`, `/tickets?sla=breached`, `/tickets/3` | 200 |
| `GET /logs`, `/traces`, `/activity`, `/payments`, `/investigations`, `/openapi.json` | 404 |
| `POST /api/tickets`, `POST /tickets/new` | 403 `READ_ONLY` |
| Browser (Chrome): overview, `/tickets?sla=breached`, `/tickets/3` at 1440 px and 390 px | Support desk counts and queue rendered; Breached chip current; SLA progress bars on ticket detail; no write forms in demo; zero console errors; no horizontal overflow |

Checks run against the live URL on 24 December 2026:

| Check | Result |
|---|---|
| `GET /health` | 200 `{"status":"ok","database":"ok","mode":"demo"}` |
| `GET /`, `/reservations`, `/tickets`, `/tickets/13` | 200 |
| `GET /api/tickets`, `/api/tickets/13`, `/api/rooms/availability?check_in=2026-12-24&check_out=2026-12-26` | 200 |
| `GET /logs`, `/traces`, `/activity`, `/payments`, `/investigations`, `/openapi.json`, `/docs` | 404 |
| `POST /api/tickets`, `POST /api/guests` | 403 `READ_ONLY` |
| Browser (Chrome): overview, tickets list | Rendered with seeded data: length-of-stay counts and 13 tickets including `TK-SYN003` |

The deployment log shows `Created 50000 stays`, `Created 12 synthetic practice
tickets` and `Created 1 investigated case tickets`, then uvicorn serving on port
8000. A local run of the same image also confirmed that data persists across a
container restart (the second start logged `Existing seed data found; skipping
seed`) and stayed under 250 MiB of memory.

## Redeploying

From the `relay` directory with the Railway CLI linked to the project:

```
railway up -s relay -e production --detach -m "Relay read-only demo"
railway logs <deployment-id> -d -s relay -e production
```

If the volume is empty, the entrypoint initialises MySQL and seeds it;
existing data is never overwritten because the seed is skipped when
`reservations` has rows. The same image can be built locally with:

```
docker build -f deployment/railway/Dockerfile -t relay-railway-demo:local .
```

## Limits and rollback

- The Trial credit is limited and expires; check the workspace's usage before
  relying on the demo staying up. If the credit runs out, Railway stops the
  service and the URL returns an error until the workspace is upgraded or
  the deployment is moved.
- Because both processes share one container, a MySQL crash stops the
  container; Railway restarts it on failure (3 retries configured).
- The rollback procedure is in
  [backup-and-recovery.md](backup-and-recovery.md). A code rollback is a
  redeploy of the previous image; the demonstration database holds only
  synthetic data.
- The service has no authentication, public rate limiting or durable log
  retention. Keep `APP_MODE=demo`; never expose the lab mode or MySQL.
