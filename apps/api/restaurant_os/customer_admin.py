"""CRM-ADMIN-001: administrator actions over customers (reset, delete, merge).

Customer history (orders, public intents, deliveries) is never rewritten: deletion is refused
when any exists, and a merge only re-points ``customer_id`` while order snapshots stay intact.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from restaurant_os import mobile_customers, models
from restaurant_os import mobile_passwords as passwords
from restaurant_os.config import get_settings
from restaurant_os.operations import (
    ORGANIZATION_ID,
    AuthorizationError,
    BusinessError,
    NotFoundError,
    _actor_has_organization_scope,
    _actor_user_id,
    _audit,
    _now,
    _record_authorization_denied,
    authorize_branch_scope,
    require_permission,
)

PERMISSION = "customers.manage"
_HISTORY_TABLES = (
    "orders",
    "public_order_intents",
    "delivery_assignments",
    "customer_birthday_redemptions",
)


def _clean_branch_id(branch_id: str | None) -> str | None:
    if branch_id is None:
        return None
    cleaned = str(branch_id).strip()
    return cleaned or None


def _customer(session: Session, customer_id: str) -> dict[str, Any]:
    row = (
        session.execute(
            sa.select(models.customers).where(
                models.customers.c.id == customer_id,
                models.customers.c.organization_id == ORGANIZATION_ID,
            )
        )
        .mappings()
        .first()
    )
    if not row:
        raise NotFoundError("customer_not_found", "Customer was not found")
    return dict(row)


def _authorize_customer(session: Session, actor_id: str, customer: dict[str, Any]) -> None:
    origin_branch_id = customer.get("origin_branch_id")
    if origin_branch_id is not None:
        require_permission(session, actor_id, PERMISSION, str(origin_branch_id))
        return
    if not _actor_has_organization_scope(session, actor_id, PERMISSION):
        _record_authorization_denied(
            session,
            actor_user_id=actor_id,
            permission_code=PERMISSION,
            branch_id=None,
            reason="organization_scope_required",
        )
        raise AuthorizationError(
            "permission_denied", "Organization scope is required to manage global customers"
        )


def _phones(session: Session, customer_id: str) -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in session.execute(
            sa.select(models.customer_phones)
            .where(models.customer_phones.c.customer_id == customer_id)
            .order_by(
                models.customer_phones.c.is_primary.desc(),
                models.customer_phones.c.created_at,
            )
        ).mappings()
    ]


def _history(session: Session, customer_id: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for name in _HISTORY_TABLES:
        table: sa.Table = getattr(models, name)
        rows: list[Any] = list(
            session.scalars(sa.select(table.c.id).where(table.c.customer_id == customer_id))
        )
        result[name] = [str(item) for item in rows]
    return result


def _delete_identity(session: Session, identity_id: str) -> None:
    session.execute(
        models.mobile_customer_sessions.delete().where(
            models.mobile_customer_sessions.c.identity_id == identity_id
        )
    )
    session.execute(
        models.mobile_access_challenges.delete().where(
            models.mobile_access_challenges.c.identity_id == identity_id
        )
    )
    session.execute(
        models.mobile_customer_credentials.delete().where(
            models.mobile_customer_credentials.c.identity_id == identity_id
        )
    )
    session.execute(
        models.mobile_customer_identities.delete().where(
            models.mobile_customer_identities.c.id == identity_id
        )
    )


def reset_mobile_password(
    session: Session,
    customer_id: str,
    password: str,
    confirm_phone_last4: str,
    branch_id: str | None,
    actor_user_id: str | None,
) -> dict[str, Any]:
    actor_id = _actor_user_id(actor_user_id)
    cleaned_branch = _clean_branch_id(branch_id)
    if cleaned_branch is not None:
        authorized_branch = authorize_branch_scope(session, actor_id, PERMISSION, cleaned_branch)
    else:
        require_permission(session, actor_id, PERMISSION, None)
        authorized_branch = None
    customer = _customer(session, customer_id)
    _authorize_customer(session, actor_id, customer)
    if len(password) != 6:
        raise BusinessError("mobile_password_policy", "Password must have exactly 6 characters")
    if customer["status"] != "active":
        raise BusinessError(
            "customer_inactive", "Inactive customers cannot have their mobile password reset"
        )

    mobile_customers._organization_lock(session, ORGANIZATION_ID)
    customer = _customer(session, customer_id)
    if customer["status"] != "active":
        raise BusinessError(
            "customer_inactive", "Inactive customers cannot have their mobile password reset"
        )

    table = models.mobile_customer_identities
    linked = (
        session.execute(
            sa.select(table).where(
                table.c.organization_id == ORGANIZATION_ID,
                table.c.customer_id == customer_id,
            )
        )
        .mappings()
        .first()
    )
    identity_created = False
    if linked:
        identity = dict(linked)
        target_phone = str(identity["phone"])
        if str(confirm_phone_last4).strip() != target_phone[-4:]:
            raise BusinessError("confirmation_mismatch", "Phone confirmation does not match")
    else:
        active_phones = [p for p in _phones(session, customer_id) if p["status"] == "active"]
        if not active_phones:
            raise BusinessError(
                "customer_phone_required", "Customer requires an active phone for mobile access"
            )
        target_phone = str(active_phones[0]["normalized_number"])
        if str(confirm_phone_last4).strip() != target_phone[-4:]:
            raise BusinessError("confirmation_mismatch", "Phone confirmation does not match")

        existing = (
            session.execute(
                sa.select(table).where(
                    table.c.organization_id == ORGANIZATION_ID,
                    table.c.phone == target_phone,
                )
            )
            .mappings()
            .first()
        )
        if existing:
            if existing["customer_id"] and existing["customer_id"] != customer_id:
                raise BusinessError(
                    "mobile_identity_belongs_to_other_customer",
                    "Phone mobile identity belongs to another duplicate customer",
                )
            identity = dict(existing)
            session.execute(
                table.update().where(table.c.id == identity["id"]).values(customer_id=customer_id)
            )
            identity["customer_id"] = customer_id
        else:
            identity = {
                "id": str(uuid4()),
                "organization_id": ORGANIZATION_ID,
                "phone": target_phone,
                "customer_id": customer_id,
                "created_at": _now(),
            }
            session.execute(table.insert().values(**identity))
            identity_created = True

    passwords.store_password(session, str(identity["id"]), password)
    passwords.clear_phone_throttle(
        session, ORGANIZATION_ID, str(identity["phone"]), get_settings().secret_key
    )
    session.execute(
        models.mobile_customer_sessions.update()
        .where(models.mobile_customer_sessions.c.identity_id == identity["id"])
        .values(revoked=True)
    )
    _audit(
        session,
        "customer.mobile_password_reset",
        "customer",
        customer_id,
        {
            "identity_id": identity["id"],
            "identity_created": identity_created,
            "sessions_revoked": True,
        },
        customer["origin_branch_id"] or authorized_branch,
        actor_user_id=actor_id,
    )
    session.commit()
    return {
        "customer_id": customer_id,
        "password_reset": True,
        "identity_created": identity_created,
    }


def delete_customer(
    session: Session,
    customer_id: str,
    branch_id: str | None,
    actor_user_id: str | None,
) -> dict[str, Any]:
    actor_id = _actor_user_id(actor_user_id)
    cleaned_branch = _clean_branch_id(branch_id)
    if cleaned_branch is not None:
        authorized_branch = authorize_branch_scope(session, actor_id, PERMISSION, cleaned_branch)
    else:
        require_permission(session, actor_id, PERMISSION, None)
        authorized_branch = None
    customer = _customer(session, customer_id)
    _authorize_customer(session, actor_id, customer)

    mobile_customers._organization_lock(session, ORGANIZATION_ID)
    customer = _customer(session, customer_id)
    if any(_history(session, customer_id).values()):
        raise BusinessError("customer_has_history", "Customers with orders cannot be deleted")
    phones = _phones(session, customer_id)
    identity = session.execute(
        sa.select(models.mobile_customer_identities.c.id).where(
            models.mobile_customer_identities.c.organization_id == ORGANIZATION_ID,
            models.mobile_customer_identities.c.customer_id == customer_id,
        )
    ).scalar()
    try:
        if identity:
            _delete_identity(session, str(identity))
        session.execute(
            models.customer_tax_profiles.delete().where(
                models.customer_tax_profiles.c.customer_id == customer_id
            )
        )
        session.execute(
            models.customer_addresses.delete().where(
                models.customer_addresses.c.customer_id == customer_id
            )
        )
        session.execute(
            models.customer_phones.delete().where(
                models.customer_phones.c.customer_id == customer_id
            )
        )
        session.execute(models.customers.delete().where(models.customers.c.id == customer_id))
        _audit(
            session,
            "customer.deleted",
            "customer",
            customer_id,
            {
                "name": customer["name"],
                "email": customer["email"],
                "phones": [p["normalized_number"] for p in phones],
                "mobile_identity_removed": bool(identity),
            },
            customer["origin_branch_id"] or authorized_branch,
            actor_user_id=actor_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise BusinessError(
            "customer_has_history", "Customer is referenced by operational records"
        ) from exc
    return {"customer_id": customer_id, "deleted": True}


def merge_customers(
    session: Session,
    target_id: str,
    source_ids: list[str],
    branch_id: str | None,
    actor_user_id: str | None,
    dry_run: bool = False,
) -> dict[str, Any]:
    actor_id = _actor_user_id(actor_user_id)
    cleaned_branch = _clean_branch_id(branch_id)
    if cleaned_branch is not None:
        authorized_branch = authorize_branch_scope(session, actor_id, PERMISSION, cleaned_branch)
    else:
        require_permission(session, actor_id, PERMISSION, None)
        authorized_branch = None
    sources = list(dict.fromkeys(str(value) for value in source_ids))
    if not sources or target_id in sources:
        raise BusinessError("invalid_merge", "Choose at least one different customer to merge")
    target = _customer(session, target_id)
    _authorize_customer(session, actor_id, target)
    if target["status"] != "active":
        raise BusinessError("customer_inactive", "Inactive customers cannot receive merges")
    source_rows = {sid: _customer(session, sid) for sid in sources}
    for row in source_rows.values():
        _authorize_customer(session, actor_id, row)

    if not dry_run:
        mobile_customers._organization_lock(session, ORGANIZATION_ID)
        target = _customer(session, target_id)
        if target["status"] != "active":
            raise BusinessError("customer_inactive", "Inactive customers cannot receive merges")
        source_rows = {sid: _customer(session, sid) for sid in sources}

    moved: dict[str, int] = {
        k: 0
        for k in (
            "orders",
            "public_order_intents",
            "delivery_assignments",
            "customer_birthday_redemptions",
            "phones",
            "addresses",
            "tax_profiles",
            "mobile_identities_transferred",
            "mobile_identities_deactivated",
        )
    }
    detail: list[dict[str, Any]] = []
    year_rows: list[Any] = list(
        session.scalars(
            sa.select(models.customer_birthday_redemptions.c.redemption_year).where(
                models.customer_birthday_redemptions.c.customer_id == target_id,
                models.customer_birthday_redemptions.c.status == "REDEEMED",
            )
        )
    )
    target_redeemed_years = {int(year) for year in year_rows}
    target_phones = _phones(session, target_id)
    target_active_numbers = {
        p["normalized_number"] for p in target_phones if p.get("status") == "active"
    }
    target_inactive_numbers = (
        {p["normalized_number"] for p in target_phones if p.get("status") != "active"}
        - target_active_numbers
    )
    target_has_primary_phone = any(
        bool(p["is_primary"]) and p.get("status") == "active" for p in target_phones
    )
    target_has_default_address = (
        session.scalar(
            sa.select(models.customer_addresses.c.id).where(
                models.customer_addresses.c.customer_id == target_id,
                models.customer_addresses.c.is_default.is_(True),
            )
        )
        is not None
    )
    target_has_tax = (
        session.scalar(
            sa.select(models.customer_tax_profiles.c.customer_id).where(
                models.customer_tax_profiles.c.customer_id == target_id
            )
        )
        is not None
    )
    target_has_identity = (
        session.scalar(
            sa.select(models.mobile_customer_identities.c.id).where(
                models.mobile_customer_identities.c.organization_id == ORGANIZATION_ID,
                models.mobile_customer_identities.c.customer_id == target_id,
            )
        )
        is not None
    )
    fill: dict[str, Any] = {}

    try:
        for sid, row in source_rows.items():
            history = _history(session, sid)
            phones = _phones(session, sid)
            movable: list[dict[str, Any]] = []
            duplicates: list[dict[str, Any]] = []
            for p in phones:
                num = p["normalized_number"]
                if p.get("status") == "active":
                    if num not in target_active_numbers:
                        movable.append(p)
                        target_active_numbers.add(num)
                    else:
                        duplicates.append(p)
                elif num not in target_active_numbers and num not in target_inactive_numbers:
                    movable.append(p)
                    target_inactive_numbers.add(num)
                else:
                    duplicates.append(p)

            address_rows = [
                dict(item)
                for item in session.execute(
                    sa.select(
                        models.customer_addresses.c.id,
                        models.customer_addresses.c.is_default,
                    )
                    .where(models.customer_addresses.c.customer_id == sid)
                    .order_by(
                        models.customer_addresses.c.is_default.desc(),
                        models.customer_addresses.c.created_at,
                    )
                ).mappings()
            ]
            address_ids: list[str] = [str(item["id"]) for item in address_rows]
            keep_default_address_id: str | None = None
            if not target_has_default_address and address_rows:
                preferred = next((item for item in address_rows if item["is_default"]), None)
                if preferred:
                    keep_default_address_id = str(preferred["id"])
                    target_has_default_address = True

            tax = (
                session.scalar(
                    sa.select(models.customer_tax_profiles.c.customer_id).where(
                        models.customer_tax_profiles.c.customer_id == sid
                    )
                )
                is not None
            )
            move_tax = tax and not target_has_tax
            target_has_tax = target_has_tax or move_tax

            identity = session.execute(
                sa.select(models.mobile_customer_identities.c.id).where(
                    models.mobile_customer_identities.c.organization_id == ORGANIZATION_ID,
                    models.mobile_customer_identities.c.customer_id == sid,
                )
            ).scalar()
            identity_action: str | None = None
            if identity:
                if not target_has_identity:
                    identity_action = "transferred"
                    moved["mobile_identities_transferred"] += 1
                    target_has_identity = True
                else:
                    identity_action = "deactivated"
                    moved["mobile_identities_deactivated"] += 1

            for key in _HISTORY_TABLES:
                moved[key] += len(history[key])
            moved["phones"] += len(movable)
            moved["addresses"] += len(address_ids)
            moved["tax_profiles"] += int(move_tax)

            for column in ("email", "notes"):
                if (
                    target[column] in (None, "")
                    and row[column] not in (None, "")
                    and column not in fill
                ):
                    fill[column] = row[column]
            if (
                target["birthday_day"] is None
                and target["birthday_month"] is None
                and row["birthday_day"] is not None
                and row["birthday_month"] is not None
                and "birthday_day" not in fill
            ):
                fill["birthday_day"] = row["birthday_day"]
                fill["birthday_month"] = row["birthday_month"]
                fill["birthday_year"] = row["birthday_year"]
            if not target.get("marketing_opt_in") and row.get("marketing_opt_in"):
                fill["marketing_opt_in"] = True
                if not target.get("marketing_opt_in_at") and row.get("marketing_opt_in_at"):
                    fill["marketing_opt_in_at"] = row["marketing_opt_in_at"]
            if (
                not target.get("privacy_notice_accepted_at")
                and row.get("privacy_notice_accepted_at")
                and "privacy_notice_accepted_at" not in fill
            ):
                fill["privacy_notice_accepted_at"] = row["privacy_notice_accepted_at"]

            detail.append(
                {
                    "id": sid,
                    "name": row["name"],
                    "email": row["email"],
                    **history,
                    "phone_ids": [p["id"] for p in movable],
                    "dropped_duplicate_phone_ids": [p["id"] for p in duplicates],
                    "address_ids": address_ids,
                    "tax_profile_moved": move_tax,
                    "identity_id": identity,
                    "mobile_identity_action": identity_action,
                }
            )
            if dry_run:
                continue

            source_redemptions = list(
                session.execute(
                    sa.select(
                        models.customer_birthday_redemptions.c.id,
                        models.customer_birthday_redemptions.c.redemption_year,
                    ).where(
                        models.customer_birthday_redemptions.c.customer_id == sid,
                        models.customer_birthday_redemptions.c.status == "REDEEMED",
                    )
                ).mappings()
            )
            now_merge = _now()
            for red_row in source_redemptions:
                red_year = int(red_row["redemption_year"])
                if red_year in target_redeemed_years:
                    session.execute(
                        models.customer_birthday_redemptions.update()
                        .where(models.customer_birthday_redemptions.c.id == red_row["id"])
                        .values(
                            status="REVERSED",
                            reversed_at=now_merge,
                            reversed_by_user_id=actor_id,
                            reversal_reason="merged_into_customer",
                        )
                    )
                else:
                    target_redeemed_years.add(red_year)

            for name in _HISTORY_TABLES:
                table = getattr(models, name)
                session.execute(
                    table.update().where(table.c.customer_id == sid).values(customer_id=target_id)
                )
            if movable:
                primary_id: str | None = None
                if not target_has_primary_phone:
                    active_movable = [p for p in movable if p.get("status") == "active"]
                    if active_movable:
                        preferred_phone = next(
                            (p for p in active_movable if p["is_primary"]), active_movable[0]
                        )
                        primary_id = str(preferred_phone["id"])
                        target_has_primary_phone = True
                non_primary_ids = [str(p["id"]) for p in movable if str(p["id"]) != primary_id]
                if primary_id:
                    session.execute(
                        models.customer_phones.update()
                        .where(models.customer_phones.c.id == primary_id)
                        .values(customer_id=target_id, is_primary=True)
                    )
                if non_primary_ids:
                    session.execute(
                        models.customer_phones.update()
                        .where(models.customer_phones.c.id.in_(non_primary_ids))
                        .values(customer_id=target_id, is_primary=False)
                    )
            if duplicates:
                session.execute(
                    models.customer_phones.delete().where(
                        models.customer_phones.c.id.in_([p["id"] for p in duplicates])
                    )
                )
            if keep_default_address_id:
                session.execute(
                    models.customer_addresses.update()
                    .where(models.customer_addresses.c.id == keep_default_address_id)
                    .values(customer_id=target_id, is_default=True)
                )
            other_addresses = [aid for aid in address_ids if aid != keep_default_address_id]
            if other_addresses:
                session.execute(
                    models.customer_addresses.update()
                    .where(models.customer_addresses.c.id.in_(other_addresses))
                    .values(customer_id=target_id, is_default=False)
                )
            if move_tax:
                session.execute(
                    models.customer_tax_profiles.update()
                    .where(models.customer_tax_profiles.c.customer_id == sid)
                    .values(customer_id=target_id)
                )
            else:
                session.execute(
                    models.customer_tax_profiles.delete().where(
                        models.customer_tax_profiles.c.customer_id == sid
                    )
                )
            if identity:
                if identity_action == "transferred":
                    session.execute(
                        models.mobile_customer_identities.update()
                        .where(models.mobile_customer_identities.c.id == identity)
                        .values(customer_id=target_id)
                    )
                else:
                    _delete_identity(session, str(identity))
            session.execute(models.customers.delete().where(models.customers.c.id == sid))

        result = {
            "target_id": target_id,
            "target_name": target["name"],
            "dry_run": dry_run,
            "moved": moved,
            "filled_fields": sorted(fill),
            "sources": [{"id": d["id"], "name": d["name"]} for d in detail],
        }
        if dry_run:
            return result
        session.execute(
            models.customers.update()
            .where(models.customers.c.id == target_id)
            .values(updated_at=_now(), **fill)
        )
        _audit(
            session,
            "customer.merged",
            "customer",
            target_id,
            {
                "target_name": target["name"],
                "filled": sorted(fill),
                "moved": moved,
                "sources": detail,
            },
            target["origin_branch_id"] or authorized_branch,
            actor_user_id=actor_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise BusinessError("merge_conflict", "Customers could not be merged safely") from exc
    return result
