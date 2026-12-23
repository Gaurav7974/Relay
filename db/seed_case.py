from app.db import transaction
from db.seed import seed_case_ticket

with transaction() as cur:
    created = seed_case_ticket(cur)

print("Case ticket rows created:", created)
