# Deploying the demonstration to Railway

The steps below describe a Railway deployment of the read-only demonstration.
They have not been executed. The owner has to create the account, confirm the
cost and start the deployment.

Railway was chosen because its Free plan covers the three things this
application needs at once: Docker, a persistent MySQL 8 and a no credit card
tier. The limits are listed in [README.md](README.md).

## 1. Create the project

1. Create a Railway account and a project named `harbor-desk-demo`.
2. Add a **MySQL** service to the project. On the Free plan it is a single-node
   database with a 0.5 GB volume.
3. Railway generates a `MYSQL_URL` variable for the database service. The
   application needs the parts separately, so read `MYSQL_HOST`, `MYSQL_PORT`,
   `MYSQL_USER`, `MYSQL_PASSWORD` and `MYSQL_DATABASE` from the MySQL service's
   variables.

## 2. Add the application

1. Create a service from the repository and point the build at the `Dockerfile`
   in this folder.
2. The Dockerfile installs the requirements, copies `app`, `db`, `tests` and
   `scripts`, and starts the application with `python -m db.init` followed by
   uvicorn. The schema is therefore installed on every start.
3. The service needs the environment variables from
   [demo.env.example](demo.env.example).

| Variable | Value for the demonstration | Why |
|---|---|---|
| `DB_HOST` | The MySQL service host | Railway private networking |
| `DB_PORT` | `3306` | The internal MySQL port |
| `DB_PASSWORD` | From the MySQL service | The application's database user |
| `DB_NAME` | `harbor` | The database created by the MySQL service |
| `APP_MODE` | `demo` | Refuses every write and hides the private pages |
| `LOG_TARGET` | `stdout` | The platform collects the log stream |
| `GATEWAY_MODE` | `success` | The mock gateway behaves normally |
| `GATEWAY_DELAY_MS` | `0` | No artificial latency |
| `SEED_STAYS` | `2000` | Fits the 0.5 GB Free plan volume |

The application user only needs the application database. Do not reuse the
MySQL root password, and do not put any password in the repository.

## 3. Load the demonstration data

Seed once from a local shell or from a one-off job, not on every start. The
seed refuses to overwrite an existing database, so it is safe to run twice.

```
docker compose exec app python -m db.seed
docker compose exec app python -m db.validate
```

For the demonstration database, run the same two commands against the hosted
database with the hosted credentials and `SEED_STAYS=2000`. The seed prints how
many stays and practice tickets it created, and `db.validate` reports that the
seeded data obeys every business rule.

## 4. Health check

The container health check calls `GET /health`, which returns 503 when the
database cannot be reached. Use the same path for the platform health check and
for the deployment gate.

```json
{"status":"ok","database":"ok","mode":"demo"}
```

## 5. Public address and HTTPS

Railway gives the service a `*.up.railway.app` address with HTTPS on the Free
plan. A custom domain is a Trial feature, so the demonstration keeps the
Railway address unless the account is on a plan that includes domains.

## 6. Before announcing it

Run [smoke-test-checklist.md](smoke-test-checklist.md) and record the result.
The demonstration must not be announced while any write route still succeeds.

## Rollback

The rollback procedure is in [backup-and-recovery.md](backup-and-recovery.md).
For this application the code rollback is a redeploy of the previous source
revision, because the demonstration database holds nothing that a guest needs.
