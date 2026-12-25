# Hosting readiness

The Relay hotel booking lab can be published as a read-only portfolio
demonstration. This page records what each provider actually offers, checked
against its own documentation, and what the public demonstration is allowed to
do.

The read-only demonstration is live at
[relay-production-e2fcf68b.up.railway.app](https://relay-production-e2fcf68b.up.railway.app).
It was deployed with the owner's Railway CLI account on the Trial plan; the
steps and observed results are in [railway.md](railway.md). The provider
comparison below still records what each platform offers.

## What the demonstration needs

| Requirement | Why |
|---|---|
| Python 3.11+ and FastAPI in Docker | The application is a container already |
| MySQL 8 with persistence | Reservations, payments, refunds and tickets |
| Environment variables | Database credentials, gateway mode, app mode |
| HTTPS | The platform terminates TLS in front of the container |
| A health check | `GET /health` already checks the application and the database |
| A free or low-cost tier | This is a portfolio demonstration, not a product |
| No credit card where possible | The owner has not authorised spending |

## Options, with their actual limits

### Railway, Free plan - recommended for a public demonstration

- The Free plan costs **$0**, includes **$5 of usage credit every month** and
  needs **no credit card**. A new account also gets a 30 day trial with a
  one-off $5 credit and no card.
- Limits on the Free plan: **1 vCPU and 0.5 GB RAM per service**, **0.5 GB of
  volume storage**, **1 project with up to 3 services**, a `*.up.railway.app`
  domain, and **no custom domain** (custom domains are a Trial feature).
- **MySQL is available on the Free plan** as a single-node database with a
  0.5 GB volume; it sleeps when idle and wakes on the next connection. High
  availability clusters start on the Hobby plan, which is $5 a month.
- Volume storage is billed at **$0.15 per GB per month** and RAM at $10 per GB
  per month once the credit is used up.
- Source: [Free plan](https://docs.railway.com/pricing/free-plan),
  [pricing](https://railway.com/pricing), [volumes](https://docs.railway.com/volumes).

This is the only option checked that offers Docker, a persistent MySQL 8 and a
no-card free tier at the same time.

### Aiven for MySQL, Developer plan, plus a free app host

- The **Aiven free MySQL tier has been retired**. New MySQL services cannot be
  created on the free plan. The cheapest managed MySQL is the **Developer plan
  at $5 a month**: a single node, 1 CPU, 1 GB RAM, up to 8 GB of disk, always
  on, with daily backups.
- The Aiven free tier still exists for PostgreSQL, Valkey and OpenSearch, not
  for MySQL.
- One Aiven documentation page still lists MySQL among the free tier services.
  That page is out of date: the pricing page and the retirement notice both
  say the MySQL free tier is closed. Treat the retirement notice as current.
- Source: [MySQL free tier retired](https://aiven.io/free-mysql-database-retired),
  [pricing](https://aiven.io/pricing.md),
  [service pricing](https://aiven.io/docs/platform/concepts/service-pricing).

This is the better answer for a demonstration that must stay awake, but it
costs $5 a month and needs a payment method.

### Render, Free web service

- Free web services run Docker with no credit card, but they **spin down after
  15 minutes without traffic** and the **filesystem is ephemeral**, so no
  persistent disk can be attached on the free plan.
- Render offers managed **Postgres** and Key Value. There is **no managed
  MySQL**, so the database would have to come from another provider.
- The free Postgres database **expires 30 days after creation**.
- Source: [free instances](https://render.com/docs/free),
  [Docker hosting and pricing](https://render.com/hosting/docker).

Render alone does not fit this application, because the database is MySQL 8.

### Fly.io

- A new account gets **$1 of credit with no card**, which **expires after 7
  days**, and **$5 a month once a card is added**. Up to 3 Machines are
  allowed on the Free plan.
- **A credit card is required for most accounts**; all organisations except
  linked ones need one on file.
- The smallest always-on Machine is **$2.19 a month** and volumes are $0.15 per
  GB per month.
- Fly.io offers **Managed Postgres, not managed MySQL**. MySQL would have to be
  self-hosted on a volume or come from another provider.
- Source: [free plan](https://docs.fly.io/about/free-plan),
  [billing](https://docs.fly.io/about/billing),
  [resource pricing](https://docs.fly.io/about/pricing).

## Recommendation

1. **Railway Free plan** for the public demonstration: the app container and a
   one-click MySQL, no credit card, HTTPS from the platform, and enough for a
   read-only demo. Use `SEED_STAYS=2000` so the dataset fits the 0.5 GB
   volume, and expect the service to sleep when nobody is looking at it.
2. **Aiven Developer MySQL ($5 a month) plus Railway Hobby or Render** if the
   demonstration has to stay awake and keep its data. This needs a card and
   spends money, so it needs the owner's authorisation.
3. Keep the full investigation workspace, the seeded investigation records and
   the private logs on the local machine only. Never publish them.

## What the public demonstration is allowed to do

The container image only contains `app/`, `db/`, `tests/` and `scripts/`. The
`investigations/`, `release/`, `templates/`, `tracker/` and `docs/` folders are
never copied into it, so a deployed instance cannot serve them.

| Restriction | How it is enforced | How it was checked |
|---|---|---|
| No writes | `APP_MODE=demo` returns 403 `READ_ONLY` for every non-GET request | `tests/test_tickets.py::test_demo_mode_refuses_writes` |
| No private pages | The diagnostics router returns 404 when the app is in demo mode | The `/payments`, `/activity`, `/logs`, `/traces` and `/investigations` routes are gated in `app/pages.py` |
| No open API documentation | `/openapi.json` is disabled in demo mode | `app/main.py` |
| No credentials in the page | Credentials are read from environment variables only and are never rendered | `app/db.py`, and the template review |
| No raw SQL from the browser | The application has no endpoint that takes SQL | Route review in `app/main.py` and `app/pages.py` |
| Synthetic data only | The demonstration database is seeded from `db/seed.py` | `python -m db.validate` |
| No real payments | Every charge goes to the mock gateway in `app/gateway.py` | The gateway is the only payment path |
| No hidden faults published | The public image is built from the clean source, not from a fault branch | Build from the tagged source |

## Configuration for a hosted demonstration

Copy `deployment/demo.env.example` into the platform's variable settings. The
values that matter are `APP_MODE=demo`, `LOG_TARGET=stdout`,
`GATEWAY_MODE=success` and the database credentials.

## Deployment procedure

See [railway.md](railway.md) for the step by step deployment, and
[smoke-test-checklist.md](smoke-test-checklist.md) for the checks to run
afterwards. [backup-and-recovery.md](backup-and-recovery.md) covers backup,
restore and the deployment rollback.
