# Local environment

Run the first-start commands in the README from this directory. Docker Compose creates project `harbor-p3`, MySQL on loopback 3323 and the app on loopback 8023. The local setup script generates two random secrets if .env is absent. Keep .env private. The MySQL entrypoint creates a separate harbor_test database for pytest.

This workspace has its own Docker project name, its own database volume and its own ports, so it runs beside any other stack on the same machine without touching it.

For host-side traffic on Windows, activate the existing virtual environment or create one on a new machine.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/traffic.py --count 50 --rate 3 --seed 42
```

Alternatively run inside the container with `docker compose exec app python scripts/traffic.py --base-url http://127.0.0.1:8000 --count 50 --rate 3 --seed 42`.

## The Excel tracker

The tracker is built on the host, not in the container, because it needs
openpyxl and Excel.

```powershell
python -m pip install -r requirements-tracker.txt
python scripts/build_tracker.py
powershell -ExecutionPolicy Bypass -File scripts/add_pivot.ps1
python scripts/verify_tracker.py
```

`build_tracker.py` reads the tickets from the local database and writes
`tracker/sla_tracker.xlsx`. `add_pivot.ps1` opens the workbook in Excel,
recalculates every formula and adds the two pivot tables. `verify_tracker.py`
compares every ticket row with the application and prints the result.

## Reset a disposable practice environment

Stop with `docker compose down`. This keeps the named database volume. Archive any logs, investigations and database evidence you need. For a fresh practice database **only if the data is disposable**, remove the stopped lab volume with `docker volume rm harbor-p3_inventory`. Rename the existing log before restarting if you need separate runs. Repeat the README first-start commands. The reset deletes lab and test records in that volume. Never apply it during a live investigation.

Seed 42 fixes synthetic choices relative to the current IST date. Run validation before changing any seeded stay. Later practice writes are persistent. Tests create new records in harbor_test and do not clear historical rows.

The twelve practice tickets are dated relative to the moment the seed runs, so their ages and SLA states mean something straight after seeding. The stays keep the fixed seed. `SEED_STAYS=2000` seeds a smaller dataset for a host with a small disk.
