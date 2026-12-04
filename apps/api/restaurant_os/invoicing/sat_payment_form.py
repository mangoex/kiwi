"""SAT CFDI 4.0 c_FormaPago resolution for single and mixed payments."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from restaurant_os import models
from restaurant_os.operations import BusinessError

SAT_PAYMENT_FORM_MAP: dict[str, str] = {
    "cash": "01",
    "transfer": "03",
    "bank_transfer": "03",
    "spei": "03",
    "credit_card": "04",
    "card_credit": "04",
    "debit_card": "28",
    "card_debit": "28",
    "card": "28",
    "marketplace_uber": "31",
    "marketplace_rappi": "31",
    "marketplace_didi": "31",
}

SAT_TIE_PRIORITY: tuple[str, ...] = ("03", "04", "28", "31", "01")


def map_method_to_sat_code(method: str) -> str:
    normalized = str(method or "").strip().lower()
    code = SAT_PAYMENT_FORM_MAP.get(normalized)
    if code is None:
        raise BusinessError(
            "fiscal_payment_method_unknown",
            "Confirmed payment method does not map to a supported SAT FormaPago code",
        )
    return code


def select_sat_payment_form(
    payments: Sequence[Mapping[str, Any]],
    adjustments: Sequence[Mapping[str, Any]] = (),
) -> str:
    totals_by_code: dict[str, int] = {}
    for payment in payments:
        amount = payment.get("amount_cents")
        if type(amount) is not int or amount < 0:
            raise BusinessError(
                "fiscal_payment_evidence_invalid", "Payment amount requires review"
            )
        code = map_method_to_sat_code(str(payment.get("method") or ""))
        totals_by_code[code] = totals_by_code.get(code, 0) + amount

    for adjustment in adjustments:
        amount = adjustment.get("amount_cents")
        adj_type = str(adjustment.get("adjustment_type") or "")
        if type(amount) is not int or amount < 0 or adj_type not in {"CHARGE", "REFUND"}:
            raise BusinessError(
                "fiscal_payment_evidence_invalid", "Payment adjustment evidence requires review"
            )
        code = map_method_to_sat_code(str(adjustment.get("method") or ""))
        signed = amount if adj_type == "CHARGE" else -amount
        totals_by_code[code] = totals_by_code.get(code, 0) + signed

    positive = {code: net for code, net in totals_by_code.items() if net > 0}
    if sum(totals_by_code.values()) <= 0 or not positive:
        raise BusinessError("fiscal_order_not_fully_paid", "A fully paid order is required")

    return max(positive, key=lambda code: (positive[code], -SAT_TIE_PRIORITY.index(code)))


def resolve_sat_payment_form_for_orders(
    session: Session,
    organization_id: str,
    branch_id: str,
    order_ids: Sequence[str],
) -> str:
    normalized_ids = [str(order_id) for order_id in order_ids if str(order_id)]
    if not normalized_ids:
        raise BusinessError("fiscal_order_set_invalid", "Unique order IDs are required")

    payments: list[dict[str, Any]] = [
        dict(row)
        for row in session.execute(
            sa.select(models.payments)
            .where(
                models.payments.c.order_id.in_(normalized_ids),
                models.payments.c.organization_id == organization_id,
                models.payments.c.branch_id == branch_id,
                models.payments.c.status == "CONFIRMED",
            )
            .order_by(
                models.payments.c.order_id,
                models.payments.c.leg_index,
                models.payments.c.id,
            )
        ).mappings()
    ]
    if not payments:
        raise BusinessError("fiscal_order_not_fully_paid", "A fully paid order is required")

    correction_ids: list[str] = [
        str(row["id"])
        for row in session.execute(
            sa.select(models.order_corrections.c.id).where(
                models.order_corrections.c.order_id.in_(normalized_ids),
                models.order_corrections.c.organization_id == organization_id,
                models.order_corrections.c.branch_id == branch_id,
                models.order_corrections.c.status == "APPLIED",
            )
        ).mappings()
    ]
    adjustments: list[dict[str, Any]] = (
        [
            dict(row)
            for row in session.execute(
                sa.select(models.order_payment_adjustments).where(
                    models.order_payment_adjustments.c.correction_id.in_(correction_ids),
                    models.order_payment_adjustments.c.status == "CONFIRMED",
                )
            ).mappings()
        ]
        if correction_ids
        else []
    )
    return select_sat_payment_form(payments, adjustments)
