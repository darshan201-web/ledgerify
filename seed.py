from __future__ import annotations

from typing import Dict, Any

import db
import memory_agent
from config import settings
from data import SEED_CUSTOMERS


def seed_all(sync_hindsight: bool = True) -> Dict[str, Any]:
    """Reset SQLite with sample data and optionally retain seed interactions in Hindsight."""
    customer_count = db.reset_and_seed_db(SEED_CUSTOMERS)
    retained_count = 0
    hindsight_errors = 0

    if sync_hindsight and settings.has_hindsight:
        for cust in SEED_CUSTOMERS:
            for inter in cust.get("interactions", []):
                content = (
                    f"[{inter['date']}] Customer: {cust['name']} ({cust['contact_name']}). "
                    f"Channel: {inter['channel']}. Tone: {inter.get('tone', 'neutral')}. "
                    f"Outcome: {inter['outcome']}. Note: {inter['summary']}"
                )
                res = memory_agent.retain_customer_memory(
                    customer_id=cust["id"],
                    content=content,
                    context="seed_history",
                    tags=[inter["outcome"], inter["channel"].lower().replace(" ", "_")],
                )
                if res.get("stored_in_hindsight"):
                    retained_count += 1
                else:
                    hindsight_errors += 1

    return {
        "customers_seeded": customer_count,
        "hindsight_configured": settings.has_hindsight,
        "hindsight_retained": retained_count,
        "hindsight_errors": hindsight_errors,
    }


if __name__ == "__main__":
    summary = seed_all(sync_hindsight=True)
    print(f"Seed complete: {summary}")
