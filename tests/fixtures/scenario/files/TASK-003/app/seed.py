"""Synthetic reference data: routing rules from the pilot's routing-rules.csv.

The customer-service category deliberately has no rule so that unmatched
requests reach the administrator queue.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RoutingRule

SYNTHETIC_ROUTING_RULES = [
    ("consumption", "metering.data.owner@example.test", "Metering Data"),
    ("network-assets", "asset.data.owner@example.test", "Network Assets"),
    ("outages", "operations.data.owner@example.test", "Network Operations"),
]

CATEGORIES = ["consumption", "network-assets", "outages", "customer-service"]


def seed_routing_rules(session: Session) -> None:
    """Insert the synthetic routing rules if no rules exist yet."""
    if session.scalar(select(RoutingRule.id).limit(1)) is not None:
        return
    for category, owner, queue in SYNTHETIC_ROUTING_RULES:
        session.add(RoutingRule(category=category, owner=owner, queue=queue, active=True))
    session.commit()
