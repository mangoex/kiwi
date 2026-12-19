from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from .. import models
from .base import IOrderChannelAdapter, NormalizedOrder
from .didi_food import DiDiFoodAdapter
from .rappi import RappiAdapter
from .uber_eats import UberEatsAdapter
from .whatsapp import (
    WhatsAppAdapter,
    _is_whatsapp_order_branch,
    _normalize_match_text,
    compute_whatsapp_line_modifier_cents,
    resolve_default_whatsapp_modifiers,
    validate_whatsapp_line_modifiers,
)

ORGANIZATION_ID = "018f6f73-2d0a-74f0-8f1c-000000000001"


class ChannelIntegrationService:
    def __init__(self) -> None:
        self.uber_adapter = UberEatsAdapter()
        self.didi_adapter = DiDiFoodAdapter()
        self.rappi_adapter = RappiAdapter()
        self.whatsapp_adapter = WhatsAppAdapter()

    def get_adapter(self, provider: str) -> IOrderChannelAdapter:
        if provider == "UBER_EATS":
            return self.uber_adapter
        if provider == "DIDI_FOOD":
            return self.didi_adapter
        if provider == "RAPPI":
            return self.rappi_adapter
        if provider == "WHATSAPP":
            return self.whatsapp_adapter
        raise ValueError(f"Proveedor no soportado: {provider}")

    def _ensure_schema_columns(self, session: Session) -> None:
        try:
            bind = session.get_bind()
            if bind.dialect.name == "postgresql":
                session.execute(
                    sa.text(
                        "ALTER TABLE channel_integrations ADD COLUMN IF NOT EXISTS "
                        "return_url VARCHAR(500)"
                    )
                )
                session.execute(
                    sa.text(
                        "ALTER TABLE channel_integrations ADD COLUMN IF NOT EXISTS "
                        "master_prompt TEXT"
                    )
                )
                session.execute(
                    sa.text(
                        "ALTER TABLE orders DROP CONSTRAINT IF EXISTS "
                        "ck_orders_cash_shift_required_except_public_intent"
                    )
                )
                session.execute(
                    sa.text(
                        "ALTER TABLE orders ADD CONSTRAINT "
                        "ck_orders_cash_shift_required_except_public_intent "
                        "CHECK (cash_shift_id IS NOT NULL OR channel IN "
                        "('UBER_EATS', 'DIDI_FOOD', 'RAPPI', 'WHATSAPP') "
                        "OR (channel = 'PUBLIC_INTENT' AND public_order_intent_id IS "
                        "NOT NULL AND public_order_intent_status = 'ACCEPTED'))"
                    )
                )
                session.commit()
        except Exception:
            session.rollback()

    def get_config(
        self, session: Session, organization_id: str, provider: str
    ) -> dict[str, Any] | None:
        query = sa.select(models.channel_integrations).where(
            models.channel_integrations.c.organization_id == organization_id,
            models.channel_integrations.c.provider == provider,
        )
        try:
            row = session.execute(query).mappings().first()
        except Exception as exc:
            if "return_url" in str(exc) or "UndefinedColumn" in str(exc):
                session.rollback()
                self._ensure_schema_columns(session)
                row = session.execute(query).mappings().first()
            else:
                raise

        if not row:
            return None
        res = dict(row)
        if provider == "WHATSAPP" and not res.get("webhook_secret"):
            new_secret = f"whsec_{secrets.token_hex(16)}"
            session.execute(
                sa.update(models.channel_integrations)
                .where(
                    models.channel_integrations.c.organization_id == organization_id,
                    models.channel_integrations.c.provider == provider,
                )
                .values(webhook_secret=new_secret)
            )
            session.commit()
            res["webhook_secret"] = new_secret
        return res

    def save_config(
        self,
        session: Session,
        organization_id: str,
        provider: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            existing = self.get_config(session, organization_id, provider)
        except Exception as exc:
            if "return_url" in str(exc) or "UndefinedColumn" in str(exc):
                session.rollback()
                self._ensure_schema_columns(session)
                existing = self.get_config(session, organization_id, provider)
            else:
                raise
        now = datetime.now(timezone.utc)

        webhook_sec = str(data.get("webhook_secret", "")).strip() or None
        if not webhook_sec and existing and existing.get("webhook_secret"):
            webhook_sec = existing["webhook_secret"]
        if provider == "WHATSAPP" and not webhook_sec:
            webhook_sec = f"whsec_{secrets.token_hex(16)}"

        payload = {
            "is_enabled": bool(data.get("is_enabled", False)),
            "environment": str(data.get("environment", "sandbox")),
            "client_id": str(data.get("client_id", "")).strip() or None,
            "client_secret": str(data.get("client_secret", "")).strip() or None,
            "webhook_secret": webhook_sec,
            "return_url": str(data.get("return_url", "")).strip() or None,
            "master_prompt": str(data.get("master_prompt", "")).strip() or None,
            "auto_accept": bool(data.get("auto_accept", True)),
            "default_prep_time_minutes": int(data.get("default_prep_time_minutes", 20)),
            "updated_at": now,
        }

        if existing:
            session.execute(
                sa.update(models.channel_integrations)
                .where(
                    models.channel_integrations.c.organization_id == organization_id,
                    models.channel_integrations.c.provider == provider,
                )
                .values(**payload)
            )
            config_id = existing["id"]
        else:
            config_id = str(uuid.uuid4())
            session.execute(
                models.channel_integrations.insert().values(
                    id=config_id,
                    organization_id=organization_id,
                    provider=provider,
                    created_at=now,
                    **payload,
                )
            )

        session.commit()
        return self.get_config(session, organization_id, provider) or {}

    def list_store_mappings(
        self, session: Session, organization_id: str, provider: str
    ) -> list[dict[str, Any]]:
        query = (
            sa.select(
                models.channel_store_mappings.c.id,
                models.channel_store_mappings.c.branch_id,
                models.channel_store_mappings.c.provider,
                models.channel_store_mappings.c.external_store_id,
                models.channel_store_mappings.c.is_active,
                models.channel_store_mappings.c.created_at,
                models.branches.c.name.label("branch_name"),
                models.branches.c.code.label("branch_code"),
            )
            .join(
                models.branches, models.channel_store_mappings.c.branch_id == models.branches.c.id
            )
            .where(
                models.channel_store_mappings.c.organization_id == organization_id,
                models.channel_store_mappings.c.provider == provider,
            )
            .order_by(models.branches.c.name.asc())
        )
        return [dict(r) for r in session.execute(query).mappings().all()]

    def save_store_mapping(
        self,
        session: Session,
        organization_id: str,
        provider: str,
        branch_id: str,
        external_store_id: str,
        is_active: bool = True,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        existing = (
            session.execute(
                sa.select(models.channel_store_mappings).where(
                    models.channel_store_mappings.c.organization_id == organization_id,
                    models.channel_store_mappings.c.provider == provider,
                    models.channel_store_mappings.c.branch_id == branch_id,
                )
            )
            .mappings()
            .first()
        )

        if existing:
            session.execute(
                sa.update(models.channel_store_mappings)
                .where(models.channel_store_mappings.c.id == existing["id"])
                .values(
                    external_store_id=external_store_id.strip(),
                    is_active=is_active,
                    updated_at=now,
                )
            )
            mapping_id = existing["id"]
        else:
            mapping_id = str(uuid.uuid4())
            session.execute(
                models.channel_store_mappings.insert().values(
                    id=mapping_id,
                    organization_id=organization_id,
                    branch_id=branch_id,
                    provider=provider,
                    external_store_id=external_store_id.strip(),
                    is_active=is_active,
                    created_at=now,
                    updated_at=now,
                )
            )

        session.commit()
        return {
            "id": mapping_id,
            "branch_id": branch_id,
            "external_store_id": external_store_id,
            "is_active": is_active,
        }

    def delete_store_mapping(self, session: Session, organization_id: str, mapping_id: str) -> bool:
        session.execute(
            sa.delete(models.channel_store_mappings).where(
                models.channel_store_mappings.c.id == mapping_id,
                models.channel_store_mappings.c.organization_id == organization_id,
            )
        )
        session.commit()
        return True

    def list_webhook_logs(
        self,
        session: Session,
        organization_id: str,
        provider: str,
        limit: int = 50,
        *,
        actor_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        from restaurant_os.integration_log_views import list_logs

        return list_logs(session, organization_id, provider, limit, actor_user_id)

    def log_webhook(
        self,
        session: Session,
        organization_id: str,
        provider: str,
        event_type: str,
        event_id: str | None,
        signature: str | None,
        payload_raw: dict[str, Any],
        status: str,
        error_message: str | None = None,
    ) -> str:
        now = datetime.now(timezone.utc)
        log_id = str(uuid.uuid4())
        session.execute(
            models.integration_webhook_logs.insert().values(
                id=log_id,
                organization_id=organization_id,
                provider=provider,
                event_type=event_type,
                event_id=event_id,
                signature=signature,
                payload_raw=payload_raw,
                status=status,
                error_message=error_message,
                processed_at=now if status == "processed" else None,
                created_at=now,
            )
        )
        session.commit()
        return log_id

    def process_webhook_order(
        self,
        session: Session,
        organization_id: str,
        provider: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        adapter = self.get_adapter(provider)
        config = self.get_config(session, organization_id, provider)

        # Get product mappings
        product_mappings_rows = session.execute(
            sa.select(
                models.channel_product_mappings.c.external_item_id,
                models.channel_product_mappings.c.product_id,
            ).where(
                models.channel_product_mappings.c.organization_id == organization_id,
                models.channel_product_mappings.c.provider == provider,
                models.channel_product_mappings.c.is_active.is_(True),
            )
        ).all()
        product_mappings = {r[0]: r[1] for r in product_mappings_rows}

        # Default products in catalog for fallback
        products_query = (
            sa.select(
                models.products.c.id,
                models.products.c.name,
                models.products.c.category_id,
                models.products.c.station,
            )
            .where(
                models.products.c.organization_id == organization_id,
                models.products.c.status == "active",
            )
            .limit(10)
        )
        default_products = [dict(r) for r in session.execute(products_query).mappings().all()]
        if not default_products:
            any_prods = (
                session.execute(
                    sa.select(
                        models.products.c.id,
                        models.products.c.name,
                        models.products.c.category_id,
                        models.products.c.station,
                    ).limit(10)
                )
                .mappings()
                .all()
            )
            default_products = [dict(r) for r in any_prods]

        # Normalize order
        normalized: NormalizedOrder = adapter.normalize_order(
            payload, product_mappings, default_products
        )

        # Idempotency check: if order with this external_order_id already exists
        existing_meta = (
            session.execute(
                sa.select(models.channel_orders_meta).where(
                    models.channel_orders_meta.c.provider == provider,
                    models.channel_orders_meta.c.external_order_id == normalized.external_order_id,
                )
            )
            .mappings()
            .first()
        )

        if existing_meta:
            existing_order = (
                session.execute(
                    sa.select(
                        models.orders.c.folio,
                        models.orders.c.status,
                        models.orders.c.total_cents,
                        models.orders.c.branch_id,
                    ).where(models.orders.c.id == existing_meta["order_id"])
                )
                .mappings()
                .first()
            )
            return {
                "status": "already_processed",
                "order_id": existing_meta["order_id"],
                "external_order_id": normalized.external_order_id,
                "folio": existing_order["folio"] if existing_order else None,
                "order_status": existing_order["status"] if existing_order else None,
                "total_cents": existing_order["total_cents"] if existing_order else None,
                "branch_id": existing_order["branch_id"] if existing_order else None,
            }

        # Resolve target branch from external_store_id
        target_branch_id = None
        if normalized.external_store_id:
            store_mapping = session.execute(
                sa.select(models.channel_store_mappings.c.branch_id).where(
                    models.channel_store_mappings.c.organization_id == organization_id,
                    models.channel_store_mappings.c.provider == provider,
                    models.channel_store_mappings.c.external_store_id
                    == normalized.external_store_id,
                    models.channel_store_mappings.c.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if store_mapping:
                target_branch_id = str(store_mapping)

        if not target_branch_id and isinstance(payload, dict) and payload.get("branch_id"):
            explicit_bid = str(payload.get("branch_id")).strip()
            explicit_branch = session.execute(
                sa.select(models.branches.c.id).where(
                    models.branches.c.organization_id == organization_id,
                    models.branches.c.id == explicit_bid,
                    models.branches.c.status == "active",
                )
            ).scalar_one_or_none()
            if not explicit_branch:
                from restaurant_os.operations import BusinessError

                raise BusinessError(
                    "branch_not_found",
                    "La sucursal indicada para el pedido no existe o está inactiva.",
                )
            target_branch_id = str(explicit_branch)

        if not target_branch_id and provider == "WHATSAPP":
            active_branches = list(
                session.execute(
                    sa.select(models.branches.c.id, models.branches.c.name).where(
                        models.branches.c.organization_id == organization_id,
                        models.branches.c.status == "active",
                    )
                )
                .mappings()
                .all()
            )
            for ab in active_branches:
                if _is_whatsapp_order_branch(ab):
                    target_branch_id = str(ab["id"])
                    break

        if not target_branch_id:
            # Fallback to first active branch in organization or any branch
            first_branch = session.execute(
                sa.select(models.branches.c.id)
                .where(
                    models.branches.c.organization_id == organization_id,
                    models.branches.c.status == "active",
                )
                .order_by(models.branches.c.created_at.asc())
                .limit(1)
            ).scalar_one_or_none()
            if not first_branch:
                first_branch = session.execute(
                    sa.select(models.branches.c.id)
                    .where(models.branches.c.status == "active")
                    .order_by(models.branches.c.created_at.asc())
                    .limit(1)
                ).scalar_one_or_none()
            if not first_branch:
                first_branch = session.execute(
                    sa.select(models.branches.c.id)
                    .order_by(models.branches.c.created_at.asc())
                    .limit(1)
                ).scalar_one_or_none()
            if not first_branch:
                raise ValueError("No hay sucursales registradas para enrutar el pedido.")
            target_branch_id = str(first_branch)

        # Create order record in orders table
        now = datetime.now(timezone.utc)
        order_id = str(uuid.uuid4())
        short_suffix = uuid.uuid4().hex[:4].upper()
        prefix = (
            "WA"
            if provider == "WHATSAPP"
            else (provider.split("_")[0] if "_" in provider else provider[:4])
        )
        daily_folio = f"{prefix}-{normalized.display_code.replace('#', '')}-{short_suffix}"

        # Resolve customer if known in WhatsApp channel
        resolved_customer_id = None
        if provider == "WHATSAPP" and normalized.customer_phone:
            customer_match = self.whatsapp_adapter.lookup_customer(
                session, organization_id, normalized.customer_phone
            )
            if customer_match and customer_match.get("found"):
                resolved_customer_id = customer_match.get("customer_id")

        # Category for line items
        cat_id = default_products[0]["category_id"] if default_products else None
        cat_name = "Marketplace"
        if cat_id:
            cat_row = session.execute(
                sa.select(models.product_categories.c.name).where(
                    models.product_categories.c.id == cat_id
                )
            ).scalar_one_or_none()
            if cat_row:
                cat_name = str(cat_row)
        if not cat_id:
            any_cat = session.execute(
                sa.select(models.product_categories.c.id, models.product_categories.c.name).limit(1)
            ).first()
            if any_cat:
                cat_id = str(any_cat[0])
                cat_name = str(any_cat[1])
            else:
                cat_id = "00000000-0000-0000-0000-000000000001"
                cat_name = "General"

        order_status = "ACCEPTED" if (config and config.get("auto_accept")) else "PENDING"
        payment_intent = (
            "whatsapp_cod" if provider == "WHATSAPP" else f"marketplace_{provider.lower()}"
        )
        raw_order_type = (
            str(payload.get("order_type") or "delivery").strip().lower()
            if isinstance(payload, dict)
            else "delivery"
        )
        order_type = (
            "takeout"
            if provider == "WHATSAPP"
            and raw_order_type in ("takeout", "pickup", "recoger", "para_llevar")
            else "delivery"
        )
        from restaurant_os.delivery_fee import require_compatible_channel

        require_compatible_channel(session, target_branch_id, order_type, provider)
        delivery_address_str = ""
        if isinstance(normalized.raw_payload, dict):
            delivery_address_str = str(normalized.raw_payload.get("delivery_address") or "")

        # Resolve fallback product ID and validate all lines before inserting order rows
        fallback_prod_id = default_products[0]["id"] if default_products else None
        if not fallback_prod_id:
            any_p = session.execute(sa.select(models.products.c.id).limit(1)).scalar_one_or_none()
            fallback_prod_id = str(any_p) if any_p else str(uuid.uuid4())

        active_org_products_by_norm_name: dict[str, str] = {}
        active_org_product_ids: set[str] = set()
        if provider == "WHATSAPP":
            org_prod_rows = list(
                session.execute(
                    sa.select(models.products.c.id, models.products.c.name).where(
                        models.products.c.organization_id == organization_id,
                        models.products.c.status == "active",
                    )
                )
                .mappings()
                .all()
            )
            for opr in org_prod_rows:
                opid = str(opr["id"])
                active_org_product_ids.add(opid)
                active_org_products_by_norm_name.setdefault(
                    _normalize_match_text(str(opr["name"])), opid
                )

        from restaurant_os.combo import effective_composition
        from restaurant_os.operations import BusinessError

        raw_payload_items = (
            payload.get("items") or payload.get("lines") or []
            if isinstance(payload, dict)
            else []
        )
        authoritative_pricing = bool(
            provider == "WHATSAPP"
            and isinstance(payload, dict)
            and payload.get("_authoritative_pricing")
        )
        apply_default_modifiers = bool(
            provider == "WHATSAPP"
            and isinstance(payload, dict)
            and payload.get("_apply_default_modifiers")
        )
        prepared_lines: list[tuple[str, Any, str, int, int, int, Any]] = []
        recomputed_total_cents = 0
        for idx, line in enumerate(normalized.items):
            prod_id = str(line.product_id or fallback_prod_id)
            if provider == "WHATSAPP":
                raw_item = (
                    raw_payload_items[idx]
                    if isinstance(raw_payload_items, list)
                    and idx < len(raw_payload_items)
                    and isinstance(raw_payload_items[idx], dict)
                    else {}
                )
                explicit_id = str(
                    raw_item.get("id") or raw_item.get("product_id") or ""
                ).strip()
                if not explicit_id:
                    item_key = str(raw_item.get("item_id") or "").strip()
                    mapped_from_item = product_mappings.get(item_key) if item_key else None
                    if mapped_from_item and mapped_from_item in active_org_product_ids:
                        prod_id = mapped_from_item
                    else:
                        norm_lname = _normalize_match_text(line.product_name)
                        if norm_lname in active_org_products_by_norm_name:
                            prod_id = active_org_products_by_norm_name[norm_lname]

            # Fixed combos have no component choices.  Marketplace orders use
            # the same fail-closed boundary as POS and public intents before a
            # line or any operational acceptance fact is persisted.
            is_fixed_combo = effective_composition(session, str(prod_id), target_branch_id)
            if is_fixed_combo and line.selected_modifiers:
                raise BusinessError(
                    "combo_modifiers_not_supported",
                    "Fixed combo does not accept modifier selections",
                )
            effective_selected_modifiers = line.selected_modifiers
            if provider == "WHATSAPP" and not is_fixed_combo and apply_default_modifiers:
                effective_selected_modifiers = resolve_default_whatsapp_modifiers(
                    session,
                    organization_id,
                    target_branch_id,
                    str(prod_id),
                    line.selected_modifiers,
                )
            if provider == "WHATSAPP" and not is_fixed_combo:
                validate_whatsapp_line_modifiers(
                    session,
                    organization_id,
                    target_branch_id,
                    str(prod_id),
                    line.product_name,
                    effective_selected_modifiers,
                )

            unit_price_cents = int(line.unit_price_cents)
            mod_total_cents = 0
            line_total_cents = int(line.line_total_cents)
            if provider == "WHATSAPP" and (authoritative_pricing or unit_price_cents <= 0):
                db_price = session.execute(
                    sa.select(models.price_versions.c.price_cents)
                    .where(
                        models.price_versions.c.organization_id == organization_id,
                        models.price_versions.c.product_id == str(prod_id),
                        models.price_versions.c.valid_to.is_(None),
                    )
                    .order_by(models.price_versions.c.valid_from.desc())
                    .limit(1)
                ).scalar_one_or_none()
                if db_price is None:
                    raise BusinessError(
                        "product_price_missing",
                        f"El producto '{line.product_name}' no tiene precio vigente en la BD.",
                    )
                unit_price_cents = int(db_price)
                if not is_fixed_combo:
                    mod_total_cents = compute_whatsapp_line_modifier_cents(
                        session,
                        organization_id,
                        target_branch_id,
                        str(prod_id),
                        effective_selected_modifiers,
                    )
                line_total_cents = (unit_price_cents + mod_total_cents) * int(line.quantity)
            recomputed_total_cents += line_total_cents
            prepared_lines.append(
                (
                    str(uuid.uuid4()),
                    line,
                    str(prod_id),
                    unit_price_cents,
                    mod_total_cents,
                    line_total_cents,
                    effective_selected_modifiers,
                )
            )

        is_wa_authoritative = (
            provider == "WHATSAPP"
            and (authoritative_pricing or int(normalized.total_cents) <= 0)
        )
        order_subtotal_cents = (
            recomputed_total_cents
            if is_wa_authoritative
            else int(normalized.total_cents)
        )
        delivery_charge: dict[str, Any] | None = None
        if provider == "WHATSAPP" and order_type == "delivery":
            from restaurant_os.delivery_fee import capture_charge, resolve_charge

            delivery_charge = resolve_charge(
                session,
                target_branch_id,
                order_type,
                {"mode": "AUTO"},
                order_subtotal_cents,
                channel="WHATSAPP",
            )
        delivery_fee_cents = (
            int(delivery_charge["charged_cents"]) if delivery_charge is not None else 0
        )
        order_total_cents = order_subtotal_cents + delivery_fee_cents

        session.execute(
            models.orders.insert().values(
                id=order_id,
                organization_id=organization_id,
                branch_id=target_branch_id,
                cash_shift_id=None,
                public_order_intent_id=None,
                public_order_intent_status=None,
                customer_id=resolved_customer_id,
                customer_snapshot={
                    "name": normalized.customer_name,
                    "phone": normalized.customer_phone or "",
                },
                delivery_address_snapshot={
                    "address": delivery_address_str,
                    "notes": normalized.delivery_notes or "",
                    "channel": provider,
                },
                folio=daily_folio,
                channel=provider,
                status=order_status,
                total_cents=order_total_cents,
                currency=normalized.currency,
                owner_name=normalized.customer_name,
                order_type=order_type,
                payment_method_intent=payment_intent,
                version=1,
                created_at=now,
                accepted_at=now if order_status == "ACCEPTED" else None,
            )
        )
        if delivery_charge is not None:
            actor_id = session.execute(
                sa.select(models.users.c.id)
                .where(
                    models.users.c.organization_id == organization_id,
                    models.users.c.status == "active",
                )
                .order_by(models.users.c.created_at.asc())
                .limit(1)
            ).scalar_one_or_none()
            if not actor_id:
                actor_id = session.execute(
                    sa.select(models.users.c.id)
                    .where(models.users.c.organization_id == organization_id)
                    .order_by(models.users.c.created_at.asc())
                    .limit(1)
                ).scalar_one_or_none()
            if actor_id:
                capture_charge(
                    session,
                    {
                        "id": order_id,
                        "organization_id": organization_id,
                        "branch_id": target_branch_id,
                        "version": 1,
                    },
                    str(actor_id),
                    delivery_charge,
                )

        # Insert lines
        for (
            line_id,
            line,
            prod_id,
            unit_price_cents,
            mod_total_cents,
            line_total_cents,
            effective_selected_modifiers,
        ) in prepared_lines:
            persisted_line = {
                "id": line_id,
                "product_id": prod_id,
                "product_name": line.product_name,
                "quantity": line.quantity,
            }
            session.execute(
                models.order_lines.insert().values(
                    id=line_id,
                    order_id=order_id,
                    product_id=prod_id,
                    product_name=line.product_name,
                    quantity=line.quantity,
                    unit_price_cents=unit_price_cents,
                    line_total_cents=line_total_cents,
                    station="kitchen",
                    selected_modifiers=effective_selected_modifiers,
                    modifier_total_cents=mod_total_cents,
                    line_notes=line.special_instructions,
                    status="active",
                    revision=1,
                    family_id_snapshot=cat_id,
                    family_name_snapshot=cat_name,
                    family_snapshot_source="captured",
                    created_at=now,
                )
            )
            # Marketplace auto-acceptance is an operational acceptance.  Keep
            # a fixed combo as one charged line while freezing component work
            # and its aggregate reservation before this transaction commits.
            if order_status == "ACCEPTED":
                from restaurant_os.combo import capture_combo_line

                capture_combo_line(
                    session,
                    order={
                        "id": order_id,
                        "organization_id": organization_id,
                        "branch_id": target_branch_id,
                        "folio": daily_folio,
                    },
                    line=persisted_line,
                    created_at=now,
                )

        # Insert channel_orders_meta
        session.execute(
            models.channel_orders_meta.insert().values(
                id=str(uuid.uuid4()),
                order_id=order_id,
                provider=provider,
                external_order_id=normalized.external_order_id,
                display_code=normalized.display_code,
                customer_name=normalized.customer_name,
                driver_name=None,
                driver_phone=None,
                external_status="ACCEPTED" if order_status == "ACCEPTED" else "CREATED",
                estimated_ready_at=None,
                raw_payload=payload,
                created_at=now,
                updated_at=now,
            )
        )

        session.commit()
        return {
            "status": "created",
            "order_id": order_id,
            "folio": daily_folio,
            "display_code": normalized.display_code,
            "branch_id": target_branch_id,
            "order_status": order_status,
            "subtotal_cents": order_subtotal_cents,
            "delivery_fee_cents": delivery_fee_cents,
            "total_cents": order_total_cents,
            "items_summary": [
                {
                    "name": line.product_name,
                    "quantity": int(line.quantity),
                    "line_total_cents": int(line_total_cents),
                }
                for _, line, _, _, _, line_total_cents, _ in prepared_lines
            ],
        }

    def list_pos_orders(
        self,
        session: Session,
        branch_id: str,
        provider: str = "UBER_EATS",
        status_filter: str | None = None,
        *,
        actor_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        from restaurant_os.channel_order_views import list_channel_orders

        return list_channel_orders(
            session,
            branch_id,
            provider,
            status_filter,
            actor_user_id,
            lambda: self._list_pos_orders(session, branch_id, provider, status_filter),
        )

    def _list_pos_orders(
        self,
        session: Session,
        branch_id: str,
        provider: str,
        status_filter: str | None,
    ) -> list[dict[str, Any]]:
        query = (
            sa.select(
                models.orders.c.id,
                models.orders.c.folio,
                models.orders.c.channel,
                models.orders.c.status,
                models.orders.c.total_cents,
                models.orders.c.currency,
                models.orders.c.created_at,
                models.orders.c.accepted_at,
                models.orders.c.customer_snapshot,
                models.orders.c.delivery_address_snapshot,
                models.channel_orders_meta.c.external_order_id,
                models.channel_orders_meta.c.display_code,
                models.channel_orders_meta.c.customer_name,
                models.channel_orders_meta.c.driver_name,
                models.channel_orders_meta.c.driver_phone,
                models.channel_orders_meta.c.external_status,
                models.channel_orders_meta.c.estimated_ready_at,
            )
            .join(
                models.channel_orders_meta,
                models.orders.c.id == models.channel_orders_meta.c.order_id,
            )
            .where(
                models.orders.c.branch_id == branch_id,
                models.orders.c.channel == provider,
            )
            .order_by(models.orders.c.created_at.desc())
            .limit(100)
        )

        rows = session.execute(query).mappings().all()
        results: list[dict[str, Any]] = []

        for row in rows:
            # Fetch lines for each order
            lines_rows = (
                session.execute(
                    sa.select(
                        models.order_lines.c.id,
                        models.order_lines.c.product_name,
                        models.order_lines.c.quantity,
                        models.order_lines.c.unit_price_cents,
                        models.order_lines.c.line_total_cents,
                        models.order_lines.c.line_notes,
                        models.order_lines.c.selected_modifiers,
                    )
                    .where(models.order_lines.c.order_id == row["id"])
                    .order_by(models.order_lines.c.created_at.asc())
                )
                .mappings()
                .all()
            )

            order_data = dict(row)
            order_data["lines"] = [dict(item_line) for item_line in lines_rows]
            results.append(order_data)

        return results

    def update_order_status(
        self,
        session: Session,
        order_id: str,
        new_status: str,
        actor_id: str | None = None,
    ) -> dict[str, Any]:
        from restaurant_os import operations as ops
        from restaurant_os.financial_authority import governance_lock, protected_policy_revision

        governance_lock(session, ORGANIZATION_ID)
        branch = session.scalar(
            sa.select(models.orders.c.branch_id).where(
                models.orders.c.id == order_id,
                models.orders.c.organization_id == ORGANIZATION_ID,
            )
        )
        if (
            branch is not None
            and protected_policy_revision(session, ORGANIZATION_ID, str(branch)) is not None
        ):
            # This legacy setter bypasses events, inventory and exact approvals. A protected
            # branch must use canonical commands; enabling this adapter requires its own migration.
            raise ops.BusinessError(
                "channel_contract_upgrade_required", "Use an authorized order workflow"
            )
        now = datetime.now(timezone.utc)
        order = (
            session.execute(sa.select(models.orders).where(models.orders.c.id == order_id))
            .mappings()
            .first()
        )

        if not order:
            raise ValueError(f"Orden no encontrada: {order_id}")

        session.execute(
            sa.update(models.orders)
            .where(models.orders.c.id == order_id)
            .values(
                status=new_status,
                accepted_at=now if new_status == "ACCEPTED" else order["accepted_at"],
            )
        )

        session.execute(
            sa.update(models.channel_orders_meta)
            .where(models.channel_orders_meta.c.order_id == order_id)
            .values(external_status=new_status, updated_at=now)
        )

        session.commit()
        return {"order_id": order_id, "status": new_status, "updated_at": now.isoformat()}


channel_service = ChannelIntegrationService()
