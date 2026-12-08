"""Corpo de POST /api/v1/products/{id}/policy/expire (ADR 0013)."""

from ninja import Schema


class ExpirePolicyRequest(Schema):
    reason: str = ""
