"""Birthday courtesy policy, exact discount calculation, annual redemption & CSV report."""

from __future__ import annotations

import csv
import io
import logging
import re
from calendar import isleap
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from restaurant_os import models

ORGANIZATION_ID = "018f6f73-2d0a-74f0-8f1c-000000000001"
DEFAULT_BRANCH_TIMEZONE = "America/Mazatlan"
VALID_WINDOW_MODES = frozenset({"day", "week", "month"})
VALID_BENEFIT_TYPES = frozenset({"percent", "fixed", "courtesy", "product"})
_DECIMAL_PATTERN = re.compile(r"^[0-9]{1,10}(?:[.,][0-9]{1,2})?$")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

logger = logging.getLogger("restaurant_os.birthday_courtesy")


def default_birthday_policy(organization_id: str = ORGANIZATION_ID) -> dict[str, Any]:
    return {
        "organization_id": organization_id,
        "enabled": True,
        "window_mode": "month",
        "benefit_type": "percent",
        "benefit_value": "100.00",
        "benefit_product_id": None,
        "benefit_description": "Cortesía de cumpleaños",
        "requires_supervisor": False,
        "updated_by_user_id": None,
        "updated_at": None,
    }


def _organization_lock(session: Session, organization_id: str) -> None:
    session.execute(
        sa.select(models.organizations.c.id)
        .where(models.organizations.c.id == organization_id)
        .with_for_update()
    ).scalar_one()


def _format_decimal_2dp(value: Decimal | str | int) -> str:
    return f"{Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


def _parse_two_decimal_input(raw: object) -> Decimal:
    from restaurant_os.operations import BusinessError

    if isinstance(raw, bool) or raw is None:
        raise BusinessError("birthday_policy_invalid", "El valor del beneficio es inválido.")
    if isinstance(raw, Decimal):
        text = format(raw, "f")
    elif isinstance(raw, int):
        text = str(raw)
    elif isinstance(raw, float):
        text = f"{raw:.10f}".rstrip("0").rstrip(".") or "0"
    elif isinstance(raw, str):
        text = raw.strip().replace(",", ".")
    else:
        raise BusinessError("birthday_policy_invalid", "El valor del beneficio es inválido.")
    if not _DECIMAL_PATTERN.fullmatch(text):
        raise BusinessError(
            "birthday_policy_invalid",
            "Captura el beneficio como decimal válido con máximo dos decimales.",
        )
    try:
        parsed = Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise BusinessError(
            "birthday_policy_invalid", "El valor del beneficio es inválido."
        ) from exc
    if parsed < Decimal("0.00"):
        raise BusinessError("birthday_policy_invalid", "El beneficio no puede ser negativo.")
    return parsed


def _serialize_policy(row: Mapping[str, Any]) -> dict[str, Any]:
    updated_at = row.get("updated_at")
    raw_product_id = row.get("benefit_product_id")
    raw_updated_by = row.get("updated_by_user_id")
    return {
        "organization_id": str(row["organization_id"]),
        "enabled": bool(row["enabled"]),
        "window_mode": str(row["window_mode"]),
        "benefit_type": str(row["benefit_type"]),
        "benefit_value": _format_decimal_2dp(row["benefit_value"]),
        "benefit_product_id": str(raw_product_id) if raw_product_id else None,
        "benefit_description": str(row["benefit_description"]),
        "requires_supervisor": bool(row["requires_supervisor"]),
        "updated_by_user_id": str(raw_updated_by) if raw_updated_by else None,
        "updated_at": updated_at.isoformat() if isinstance(updated_at, datetime) else updated_at,
    }


def get_birthday_policy(
    session: Session,
    organization_id: str = ORGANIZATION_ID,
) -> dict[str, Any]:
    row = (
        session.execute(
            sa.select(models.organization_birthday_policies).where(
                models.organization_birthday_policies.c.organization_id == organization_id
            )
        )
        .mappings()
        .first()
    )
    if not row:
        return default_birthday_policy(organization_id)
    return _serialize_policy(dict(row))


def _clean_branch_id(branch_id: str | None) -> str | None:
    cleaned = str(branch_id or "").strip()
    return cleaned or None


def upsert_birthday_policy(
    session: Session,
    payload: Mapping[str, Any],
    actor_user_id: str | None,
    *,
    organization_id: str = ORGANIZATION_ID,
    branch_id: str | None = None,
) -> dict[str, Any]:
    from restaurant_os.operations import (
        AuthorizationError,
        BusinessError,
        _actor_has_organization_scope,
        _actor_user_id,
        _audit,
        _now,
        authorize_branch_scope,
        require_permission,
    )

    actor_id = _actor_user_id(actor_user_id)
    cleaned_branch = _clean_branch_id(branch_id)
    authorized_branch = (
        authorize_branch_scope(session, actor_id, "customers.manage", cleaned_branch)
        if cleaned_branch
        else None
    )
    require_permission(session, actor_id, "customers.manage", None)
    if not _actor_has_organization_scope(session, actor_id, "customers.manage"):
        raise AuthorizationError(
            "authorization_denied",
            "Sólo administradores con alcance organizacional pueden modificar la política de "
            "cumpleaños.",
        )

    current = get_birthday_policy(session, organization_id)
    enabled = bool(payload.get("enabled", current["enabled"]))
    window_mode = str(payload.get("window_mode", current["window_mode"])).strip().lower()
    if window_mode not in VALID_WINDOW_MODES:
        raise BusinessError(
            "birthday_policy_invalid", "window_mode debe ser 'day', 'week' o 'month'."
        )
    benefit_type = str(payload.get("benefit_type", current["benefit_type"])).strip().lower()
    if benefit_type not in VALID_BENEFIT_TYPES:
        raise BusinessError(
            "birthday_policy_invalid",
            "benefit_type debe ser 'percent', 'fixed', 'courtesy' o 'product'.",
        )

    if benefit_type == "courtesy":
        raw_val = payload.get("benefit_value", "100.00")
        benefit_value = (
            _parse_two_decimal_input(raw_val)
            if "benefit_value" in payload
            else Decimal("100.00")
        )
    else:
        benefit_value = _parse_two_decimal_input(
            payload.get("benefit_value", current["benefit_value"])
        )

    if benefit_type == "percent" and not (Decimal("0.00") < benefit_value <= Decimal("100.00")):
        raise BusinessError(
            "birthday_policy_invalid", "El porcentaje de cortesía debe ser > 0 y <= 100.00."
        )
    if benefit_type == "fixed" and benefit_value <= Decimal("0.00"):
        raise BusinessError("birthday_policy_invalid", "El monto fijo debe ser mayor a 0.00.")

    raw_product = (
        payload.get("benefit_product_id")
        if "benefit_product_id" in payload
        else current["benefit_product_id"]
    )
    benefit_product_id = str(raw_product or "").strip() or None
    if benefit_type == "product":
        if not benefit_product_id:
            raise BusinessError(
                "birthday_policy_invalid",
                "Selecciona un producto activo para cortesía por producto.",
            )
        active_prod = session.scalar(
            sa.select(models.products.c.id).where(
                models.products.c.id == benefit_product_id,
                models.products.c.organization_id == organization_id,
                models.products.c.status == "active",
            )
        )
        if not active_prod:
            raise BusinessError(
                "birthday_policy_invalid", "El producto configurado para cortesía no está activo."
            )
    elif benefit_type != "product":
        benefit_product_id = None

    default_desc = "Cortesía de cumpleaños"
    raw_desc = payload.get("benefit_description", current["benefit_description"])
    description = str(raw_desc or default_desc).strip()[:200] or default_desc
    requires_supervisor = bool(payload.get("requires_supervisor", current["requires_supervisor"]))
    now = _now()

    values: dict[str, Any] = {
        "enabled": enabled,
        "window_mode": window_mode,
        "benefit_type": benefit_type,
        "benefit_value": benefit_value,
        "benefit_product_id": benefit_product_id,
        "benefit_description": description,
        "requires_supervisor": requires_supervisor,
        "updated_by_user_id": actor_id,
        "updated_at": now,
    }
    _organization_lock(session, organization_id)
    exists = session.scalar(
        sa.select(models.organization_birthday_policies.c.organization_id).where(
            models.organization_birthday_policies.c.organization_id == organization_id
        )
    )
    if exists:
        session.execute(
            sa.update(models.organization_birthday_policies)
            .where(models.organization_birthday_policies.c.organization_id == organization_id)
            .values(**values)
        )
    else:
        session.execute(
            models.organization_birthday_policies.insert().values(
                organization_id=organization_id, **values
            )
        )
    _audit(
        session,
        action="birthday_policy.updated",
        entity_type="organization_birthday_policy",
        entity_id=organization_id,
        payload={
            "enabled": enabled,
            "window_mode": window_mode,
            "benefit_type": benefit_type,
            "benefit_value": _format_decimal_2dp(benefit_value),
            "requires_supervisor": requires_supervisor,
        },
        branch_id=authorized_branch,
        actor_user_id=actor_id,
    )
    session.commit()
    return get_birthday_policy(session, organization_id)


def branch_local_today(
    session: Session,
    branch_id: str | None,
    now: datetime | None = None,
) -> date:
    utc_now = (now or datetime.now(UTC)).astimezone(UTC)
    tz_name = DEFAULT_BRANCH_TIMEZONE
    if branch_id:
        found = session.scalar(
            sa.select(models.branches.c.timezone).where(models.branches.c.id == branch_id)
        )
        if found:
            tz_name = str(found)
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo(DEFAULT_BRANCH_TIMEZONE)
    return utc_now.astimezone(tz).date()


def _birthday_for_year(year: int, month: int, day: int) -> date:
    if month == 2 and day == 29 and not isleap(year):
        return date(year, 2, 28)
    return date(year, month, day)


def is_birthday_in_window(
    birthday_day: int | None,
    birthday_month: int | None,
    today_local: date,
    window_mode: str,
) -> bool:
    if not birthday_day or not birthday_month:
        return False
    if window_mode == "month":
        return int(birthday_month) == today_local.month
    if window_mode == "day":
        target = _birthday_for_year(today_local.year, int(birthday_month), int(birthday_day))
        return today_local == target
    if window_mode == "week":
        min_distance = min(
            abs(
                (
                    today_local
                    - _birthday_for_year(year, int(birthday_month), int(birthday_day))
                ).days
            )
            for year in (today_local.year - 1, today_local.year, today_local.year + 1)
        )
        return min_distance <= 3
    return False


def evaluate_customer_birthday_status(
    session: Session,
    customer_id: str,
    branch_id: str | None,
    now: datetime | None = None,
    *,
    organization_id: str = ORGANIZATION_ID,
) -> dict[str, Any]:
    policy = get_birthday_policy(session, organization_id)
    today_local = branch_local_today(session, branch_id, now)
    redemption_year = today_local.year

    customer = (
        session.execute(
            sa.select(
                models.customers.c.id,
                models.customers.c.birthday_day,
                models.customers.c.birthday_month,
            ).where(
                models.customers.c.id == customer_id,
                models.customers.c.organization_id == organization_id,
                models.customers.c.status == "active",
            )
        )
        .mappings()
        .first()
    )
    active_phone = session.scalar(
        sa.select(models.customer_phones.c.id).where(
            models.customer_phones.c.customer_id == customer_id,
            models.customer_phones.c.status == "active",
        ).limit(1)
    )
    redemption = (
        session.execute(
            sa.select(models.customer_birthday_redemptions).where(
                models.customer_birthday_redemptions.c.organization_id == organization_id,
                models.customer_birthday_redemptions.c.customer_id == customer_id,
                models.customer_birthday_redemptions.c.redemption_year == redemption_year,
                models.customer_birthday_redemptions.c.status == "REDEEMED",
            )
        )
        .mappings()
        .first()
    )
    already_redeemed = redemption is not None
    has_birthday = bool(
        customer and customer["birthday_day"] and customer["birthday_month"] and active_phone
    )
    in_window = (
        is_birthday_in_window(
            customer["birthday_day"],
            customer["birthday_month"],
            today_local,
            str(policy["window_mode"]),
        )
        if has_birthday and customer is not None
        else False
    )
    if not policy["enabled"]:
        reason = "policy_disabled"
    elif not has_birthday:
        reason = "no_birthday"
    elif already_redeemed:
        reason = "already_redeemed"
    elif not in_window:
        reason = "outside_window"
    else:
        reason = "eligible"

    return {
        "eligible": reason == "eligible",
        "reason": reason,
        "in_window": in_window,
        "already_redeemed": already_redeemed,
        "redemption_year": redemption_year,
        "redeemed_order_id": str(redemption["order_id"]) if redemption else None,
        "policy": policy,
    }


def calculate_birthday_discount_cents(
    policy: Mapping[str, Any],
    priced_lines: Sequence[Mapping[str, Any]],
    subtotal_cents: int,
) -> int:
    from restaurant_os.operations import BusinessError

    if subtotal_cents <= 0:
        return 0
    benefit_type = str(policy["benefit_type"])
    benefit_value = Decimal(str(policy["benefit_value"]))

    if benefit_type == "courtesy":
        return subtotal_cents
    if benefit_type == "percent":
        discounted = int(
            (Decimal(subtotal_cents) * benefit_value / Decimal("100")).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        return max(0, min(subtotal_cents, discounted))
    if benefit_type == "fixed":
        fixed_cents = int(
            (benefit_value * Decimal("100")).to_integral_value(rounding=ROUND_HALF_UP)
        )
        return max(0, min(subtotal_cents, fixed_cents))
    if benefit_type == "product":
        target_id = str(policy.get("benefit_product_id") or "")
        matching = next(
            (
                line
                for line in priced_lines
                if str(line.get("product_id")) == target_id and int(line.get("quantity", 0)) >= 1
            ),
            None,
        )
        if matching is None:
            raise BusinessError(
                "birthday_product_not_in_cart",
                "Agrega al carrito el producto configurado para la cortesía de cumpleaños.",
            )
        unit_cents = int(matching.get("unit_price_cents", 0))
        return max(0, min(subtotal_cents, unit_cents))
    raise BusinessError("birthday_policy_invalid", "Tipo de cortesía de cumpleaños inválido.")


def redeem_birthday_courtesy_for_order(
    session: Session,
    *,
    organization_id: str,
    branch_id: str,
    customer_id: str,
    order_id: str,
    redemption_year: int,
    discount_cents: int,
    policy_snapshot: Mapping[str, Any],
    actor_user_id: str,
    now: datetime,
) -> dict[str, Any]:
    from restaurant_os.operations import BusinessError, _audit

    _organization_lock(session, organization_id)
    existing = session.scalar(
        sa.select(models.customer_birthday_redemptions.c.id).where(
            models.customer_birthday_redemptions.c.organization_id == organization_id,
            models.customer_birthday_redemptions.c.customer_id == customer_id,
            models.customer_birthday_redemptions.c.redemption_year == redemption_year,
            models.customer_birthday_redemptions.c.status == "REDEEMED",
        )
    )
    if existing is not None:
        logger.info(
            "birthday_courtesy_outcome",
            extra={
                "status": "already_redeemed",
                "year": redemption_year,
                "branch_id": branch_id,
            },
        )
        raise BusinessError(
            "birthday_courtesy_already_redeemed",
            "Este cliente ya usó su cortesía de cumpleaños este año.",
        )

    redemption_id = str(uuid4())
    row = {
        "id": redemption_id,
        "organization_id": organization_id,
        "branch_id": branch_id,
        "customer_id": customer_id,
        "order_id": order_id,
        "redemption_year": redemption_year,
        "status": "REDEEMED",
        "discount_cents": int(discount_cents),
        "policy_snapshot": dict(policy_snapshot),
        "redeemed_by_user_id": actor_user_id,
        "redeemed_at": now,
        "reversed_at": None,
        "reversed_by_user_id": None,
        "reversal_reason": None,
    }
    try:
        with session.begin_nested():
            session.execute(models.customer_birthday_redemptions.insert().values(**row))
    except IntegrityError as exc:
        logger.info(
            "birthday_courtesy_outcome",
            extra={
                "status": "already_redeemed",
                "year": redemption_year,
                "branch_id": branch_id,
            },
        )
        raise BusinessError(
            "birthday_courtesy_already_redeemed",
            "Este cliente ya usó su cortesía de cumpleaños este año.",
        ) from exc

    _audit(
        session,
        action="customer.birthday_courtesy_redeemed",
        entity_type="customer",
        entity_id=customer_id,
        payload={
            "order_id": order_id,
            "redemption_id": redemption_id,
            "redemption_year": redemption_year,
            "discount_cents": int(discount_cents),
            "benefit_type": str(policy_snapshot.get("benefit_type") or ""),
        },
        branch_id=branch_id,
        actor_user_id=actor_user_id,
    )
    logger.info(
        "birthday_courtesy_outcome",
        extra={
            "status": "redeemed",
            "year": redemption_year,
            "branch_id": branch_id,
            "discount_cents": int(discount_cents),
        },
    )
    return row


def reverse_birthday_redemption_for_order(
    session: Session,
    *,
    order_id: str,
    actor_user_id: str,
    reason: str,
    branch_id: str,
    now: datetime,
    organization_id: str = ORGANIZATION_ID,
) -> bool:
    from restaurant_os.operations import _audit

    active = (
        session.execute(
            sa.select(models.customer_birthday_redemptions).where(
                models.customer_birthday_redemptions.c.organization_id == organization_id,
                models.customer_birthday_redemptions.c.order_id == order_id,
                models.customer_birthday_redemptions.c.status == "REDEEMED",
            )
        )
        .mappings()
        .first()
    )
    if not active:
        return False

    clean_reason = reason.strip()[:240] or "Pedido cancelado"
    session.execute(
        sa.update(models.customer_birthday_redemptions)
        .where(models.customer_birthday_redemptions.c.id == active["id"])
        .values(
            status="REVERSED",
            reversed_at=now,
            reversed_by_user_id=actor_user_id,
            reversal_reason=clean_reason,
        )
    )
    _audit(
        session,
        action="customer.birthday_courtesy_reversed",
        entity_type="customer",
        entity_id=str(active["customer_id"]),
        payload={
            "order_id": order_id,
            "redemption_id": str(active["id"]),
            "redemption_year": int(active["redemption_year"]),
            "reason": clean_reason,
        },
        branch_id=branch_id,
        actor_user_id=actor_user_id,
    )
    logger.info(
        "birthday_courtesy_outcome",
        extra={
            "status": "reversed",
            "year": int(active["redemption_year"]),
            "branch_id": branch_id,
        },
    )
    return True


def list_birthday_customers(
    session: Session,
    *,
    month: int,
    actor_user_id: str | None,
    marketing_opt_in: bool | None = None,
    branch_id: str | None = None,
    year: int | None = None,
    now: datetime | None = None,
    organization_id: str = ORGANIZATION_ID,
) -> dict[str, Any]:
    from restaurant_os.operations import (
        AuthorizationError,
        BusinessError,
        _actor_has_permission,
        _actor_user_id,
        authorize_branch_scope,
    )

    actor_id = _actor_user_id(actor_user_id)
    cleaned_branch = _clean_branch_id(branch_id)
    authorized_branch = (
        authorize_branch_scope(session, actor_id, "customers.read", cleaned_branch)
        if cleaned_branch
        and _actor_has_permission(session, actor_id, "customers.read", cleaned_branch)
        else None
    )
    has_access = any(
        _actor_has_permission(session, actor_id, perm, cleaned_branch)
        for perm in ("customers.read", "customers.manage", "reports.sales.read", "admin.manage")
    )
    if not has_access:
        raise AuthorizationError(
            "authorization_denied",
            "No tienes permiso para consultar el reporte de cumpleañeros.",
        )

    if not 1 <= int(month) <= 12:
        raise BusinessError("birthday_policy_invalid", "El mes debe estar entre 1 y 12.")

    today_local = branch_local_today(session, authorized_branch or cleaned_branch, now)
    target_year = int(year or today_local.year)
    policy = get_birthday_policy(session, organization_id)

    criteria: list[Any] = [
        models.customers.c.organization_id == organization_id,
        models.customers.c.status == "active",
        models.customers.c.birthday_month == int(month),
        models.customers.c.birthday_day.is_not(None),
    ]
    if marketing_opt_in is True:
        criteria.append(models.customers.c.marketing_opt_in.is_(True))
    elif marketing_opt_in is False:
        criteria.append(models.customers.c.marketing_opt_in.is_(False))

    customer_rows = list(
        session.execute(
            sa.select(
                models.customers.c.id,
                models.customers.c.name,
                models.customers.c.birthday_day,
                models.customers.c.birthday_month,
                models.customers.c.birthday_year,
                models.customers.c.marketing_opt_in,
                models.customers.c.marketing_opt_in_at,
                models.customers.c.origin_branch_id,
            )
            .where(*criteria)
            .order_by(models.customers.c.birthday_day, models.customers.c.name)
        ).mappings()
    )
    customer_ids = [str(row["id"]) for row in customer_rows]

    phones_by_customer: dict[str, dict[str, Any]] = {}
    redeemed_ids: set[str] = set()
    if customer_ids:
        phone_rows = list(
            session.execute(
                sa.select(
                    models.customer_phones.c.customer_id,
                    models.customer_phones.c.captured_number,
                    models.customer_phones.c.normalized_number,
                    models.customer_phones.c.is_primary,
                )
                .where(
                    models.customer_phones.c.customer_id.in_(customer_ids),
                    models.customer_phones.c.status == "active",
                )
                .order_by(models.customer_phones.c.is_primary.desc())
            ).mappings()
        )
        for prow in phone_rows:
            cid = str(prow["customer_id"])
            if cid not in phones_by_customer:
                phones_by_customer[cid] = dict(prow)

        redemption_rows: list[Any] = list(
            session.execute(
                sa.select(models.customer_birthday_redemptions.c.customer_id).where(
                    models.customer_birthday_redemptions.c.organization_id == organization_id,
                    models.customer_birthday_redemptions.c.customer_id.in_(customer_ids),
                    models.customer_birthday_redemptions.c.redemption_year == target_year,
                    models.customer_birthday_redemptions.c.status == "REDEEMED",
                )
            ).scalars()
        )
        redeemed_ids = {str(cid) for cid in redemption_rows}

    items: list[dict[str, Any]] = []
    for row in customer_rows:
        cid = str(row["id"])
        phone_info = phones_by_customer.get(cid)
        if not phone_info:
            # Business rule: birthdays without a valid phone are never eligible or actionable.
            continue
        raw_normalized = str(phone_info.get("normalized_number") or "")
        digits = "".join(ch for ch in raw_normalized if ch.isdigit())
        captured_fallback = str(phone_info.get("captured_number") or "")
        ten_digits = digits[-10:] if len(digits) >= 10 else captured_fallback
        redeemed = cid in redeemed_ids
        in_win = is_birthday_in_window(
            row["birthday_day"],
            row["birthday_month"],
            today_local,
            str(policy["window_mode"]),
        )
        opt_in_at = row["marketing_opt_in_at"]
        b_year = row["birthday_year"]
        items.append(
            {
                "customer_id": cid,
                "name": str(row["name"]),
                "phone": ten_digits,
                "normalized_phone": str(phone_info["normalized_number"]),
                "whatsapp_phone": f"52{ten_digits}" if len(ten_digits) == 10 else digits,
                "birthday_day": int(row["birthday_day"]),
                "birthday_month": int(row["birthday_month"]),
                "birthday_year": int(b_year) if b_year is not None else None,
                "marketing_opt_in": bool(row["marketing_opt_in"]),
                "marketing_opt_in_at": (
                    opt_in_at.isoformat() if isinstance(opt_in_at, datetime) else opt_in_at
                ),
                "redeemed_this_year": redeemed,
                "in_window": in_win,
                "eligible_now": bool(policy["enabled"] and in_win and not redeemed),
            }
        )

    return {
        "month": int(month),
        "year": target_year,
        "policy": policy,
        "items": items,
    }


def _csv_safe_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if not text:
        return ""
    stripped = text.lstrip(" ")
    if text[0] in _CSV_FORMULA_PREFIXES or (stripped and stripped[0] in _CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def format_birthdays_csv(report: Mapping[str, Any]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "nombre",
            "celular",
            "dia",
            "mes",
            "acepta_promociones",
            "cortesia_usada_anio",
            "elegible_hoy",
        ]
    )
    for item in report.get("items", []):
        writer.writerow(
            [
                _csv_safe_cell(item.get("name", "")),
                _csv_safe_cell(item.get("phone", "")),
                _csv_safe_cell(item.get("birthday_day", "")),
                _csv_safe_cell(item.get("birthday_month", "")),
                "si" if item.get("marketing_opt_in") else "no",
                "si" if item.get("redeemed_this_year") else "no",
                "si" if item.get("eligible_now") else "no",
            ]
        )
    return buffer.getvalue()
