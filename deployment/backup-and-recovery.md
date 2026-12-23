# Backup, recovery and deployment rollback

Two different things are covered here. The **public demonstration** holds
synthetic data only, so its recovery needs to be simple. The **local lab**
holds the investigation evidence, and that is the one that matters, so it never
leaves the machine.

## The local lab is the source of truth

The investigation evidence lives on the local machine:

- `logs/app.log` - the structured application log.
- `logs/` and the database volume behind the local MySQL container.
- `investigations/` - the reports, the worksheets and the evidence.

None of it is published. The public demonstration runs from a separate
database on a separate host with synthetic rows only.

## Backing up the local lab

Run these before any work that touches the local database.

### 1. The database

```powershell
docker compose exec -T mysql mysqldump -u desk -p$env:DB_PASSWORD --single-transaction --routines --triggers harbor > backup-harbor.sql
```

`--single-transaction` keeps the dump consistent without locking the tables.
The dump contains synthetic data only, so it can be stored with the repository
or anywhere else.

### 2. The log

```powershell
Copy-Item logs/app.log "backup-app-$(Get-Date -Format yyyyMMdd-HHmmss).log"
```

Keep the log that covers the period of the investigation. The application
rotates it at 5 MB and keeps two backups, so an investigation that spans a
long session needs the file copied before it rotates away.

### 3. The evidence

Copy the `investigations/` folder to the same place. The database rows and the
log lines are only meaningful together with the queries that produced them.

## Restoring the local lab

```powershell
docker compose down
docker compose up -d --wait
Get-Content backup-harbor.sql | docker compose exec -T mysql mysql -u desk -p$env:DB_PASSWORD harbor
```

Then check the restore rather than trusting it:

```powershell
docker compose exec -T app python -m db.validate
docker compose exec -T app python -m pytest -q
```

`db.validate` reports how many stays, payment attempts and refunds it checked
against the business rules. The test suite has to pass on the restored data
before the lab is used again.

## Deployment rollback for the public demonstration

The demonstration database is disposable, so a rollback is a redeploy.

| Step | Action | Check |
|---|---|---|
| 1 | Note the failing version and the previous good deploy | Both revision identifiers recorded |
| 2 | Redeploy the previous source revision | The platform reports a healthy deploy |
| 3 | Confirm the health endpoint | 200 and `"database":"ok"` |
| 4 | Re-run the smoke test checklist | Every write check still returns 403 |
| 5 | Record the rollback in the release report | Time, reason and who did it |

If the database itself is the problem, recreate it and reseed it:

```powershell
docker compose exec -T app python -m db.seed
docker compose exec -T app python -m db.validate
```

The seed refuses to run on a database that already has inventory, so drop the
demonstration database first if the old rows are still there.

## Recovery objectives

| Scenario | Recovery | Expected time |
|---|---|---|
| A single investigation is lost | Restore the database dump and the log copy | Minutes |
| The local database volume is destroyed | `docker compose down -v`, then up and reseed, then restore the dump | About ten minutes |
| The demonstration is broken | Redeploy the previous revision | About five minutes |
| The demonstration database is broken | Drop, seed, validate | About two minutes |

The demonstration carries no real guest data, so no guest is affected by any of
these recoveries. That is the whole point of keeping it synthetic.
