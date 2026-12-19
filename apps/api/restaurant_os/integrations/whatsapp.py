"""WhatsApp integration adapter via Asistto Tech Provider.

Implements IOrderChannelAdapter and conversational restaurant AI handler,
customer lookup, address validation, and cash-shift-independent order persistence.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import unicodedata
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from sqlalchemy.orm import Session

from .. import models
from ..branch_schedule import (
    DAY_NAMES_ES,
    DEFAULT_BRANCH_TIMEZONE,
    get_operating_hours_by_branch,
)
from .base import IOrderChannelAdapter, NormalizedOrder, NormalizedOrderItem

logger = logging.getLogger(__name__)

_SCHEDULE_INQUIRY_RE = re.compile(
    r"\b(?:horarios?|abrir|abren?|abres|abierto[sa]?|cerrar|cierran?|cierras|"
    r"cerrado[sa]?|apertura|cierre|a\s+qu[eé]\s+hora)\b",
    re.IGNORECASE,
)

_BRANCH_INFO_INQUIRY_RE = re.compile(
    r"\b(?:sucursal(?:es)?|d[oó]nde|ubicaci[oó]n|direcci[oó]n|"
    r"tel[eé]fonos?|tel|contacto|llamar|n[uú]mero\s+de\s+(?:tel[eé]fono|contacto|sucursal))\b",
    re.IGNORECASE,
)

_WHATSAPP_ORDER_BRANCH_ID = "6bf77697-8270-4cbc-b5a5-b389ba26e3af"
_WHATSAPP_ORDER_BRANCH_NAME = "La Primavera"
_LAUNCH_ORDER_SCOPE_NOTICE = (
    "Por el momento, en esta etapa de lanzamiento, únicamente contamos con servicio "
    "para levantar pedidos por WhatsApp para la sucursal *La Primavera*."
)


def _is_whatsapp_order_branch(branch: Mapping[Any, Any]) -> bool:
    branch_id = str(branch.get("id") or "").strip()
    branch_name = str(branch.get("name") or "").strip().lower()
    return branch_id == _WHATSAPP_ORDER_BRANCH_ID or "la primavera" in branch_name


def _format_day_entry(entry: Mapping[str, Any]) -> str:
    if not entry.get("is_open"):
        return "Cerrado"
    return f"{entry.get('open_time')} - {entry.get('close_time')}"


def _format_branch_schedule_summary(hours: list[dict[str, Any]]) -> str:
    if len(hours) != 7:
        return "Horario por confirmar"
    groups: list[tuple[int, int, str]] = []
    for entry in hours:
        day = int(entry["day_of_week"])
        label = _format_day_entry(entry)
        if groups and groups[-1][2] == label:
            start_day, _, _ = groups[-1]
            groups[-1] = (start_day, day, label)
        else:
            groups.append((day, day, label))
    parts: list[str] = []
    for start_day, end_day, label in groups:
        day_range = (
            DAY_NAMES_ES[start_day]
            if start_day == end_day
            else f"{DAY_NAMES_ES[start_day]} a {DAY_NAMES_ES[end_day]}"
        )
        parts.append(f"{day_range}: {label}")
    return " | ".join(parts)


def _evaluate_branch_schedule_status(
    hours: list[dict[str, Any]],
    tz_name: str,
    now_utc: datetime,
) -> dict[str, Any]:
    ref_utc = now_utc if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc)
    try:
        tz = ZoneInfo(tz_name or DEFAULT_BRANCH_TIMEZONE)
    except Exception:
        tz = ZoneInfo(DEFAULT_BRANCH_TIMEZONE)
    local_dt = ref_utc.astimezone(tz)
    day_of_week = local_dt.weekday()
    local_hhmm = local_dt.strftime("%H:%M")
    day_cfg = hours[day_of_week]

    is_open_now = bool(
        day_cfg.get("is_open")
        and str(day_cfg.get("open_time")) <= local_hhmm <= str(day_cfg.get("close_time"))
    )

    next_open_str: str | None = None
    if not is_open_now:
        if day_cfg.get("is_open") and local_hhmm < str(day_cfg.get("open_time")):
            next_open_str = f"hoy a las {day_cfg['open_time']}"
        else:
            for offset in range(1, 8):
                cand_day = (day_of_week + offset) % 7
                cand_cfg = hours[cand_day]
                if cand_cfg.get("is_open"):
                    day_prefix = "mañana" if offset == 1 else DAY_NAMES_ES[cand_day]
                    next_open_str = f"{day_prefix} a las {cand_cfg['open_time']}"
                    break

    return {
        "is_open_now": is_open_now,
        "local_hhmm": local_hhmm,
        "day_name": DAY_NAMES_ES[day_of_week],
        "next_open": next_open_str,
        "schedule_summary": _format_branch_schedule_summary(hours),
    }


def normalize_mexican_phone(raw_phone: str) -> str:
    """Normalize phone to 10 digits national format."""
    digits = re.sub(r"\D", "", str(raw_phone or ""))
    if len(digits) == 13 and digits.startswith("521"):
        return digits[3:]
    if len(digits) == 12 and digits.startswith("52"):
        return digits[2:]
    if len(digits) == 11 and digits.startswith("1"):
        return digits[1:]
    if len(digits) == 10:
        return digits
    return digits[-10:] if len(digits) > 10 else digits


def _normalize_match_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_marks.casefold()).strip()


def _query_branch_available_product_ids(
    session: Session,
    organization_id: str,
    branch_id: str | None,
    candidate_ids: list[str],
) -> set[str]:
    if not candidate_ids:
        return set()
    rows = list(
        session.execute(
            sa.select(
                models.products.c.id,
                models.products.c.catalog_scope,
                models.products.c.source_branch_id,
            ).where(
                models.products.c.id.in_(candidate_ids),
                models.products.c.organization_id == organization_id,
                models.products.c.status == "active",
            )
        )
        .mappings()
        .all()
    )
    active_ids: set[str] = set()
    for row in rows:
        pid = str(row["id"])
        if (
            branch_id
            and str(row.get("catalog_scope") or "organization") == "branch"
            and str(row.get("source_branch_id") or "") != branch_id
        ):
            continue
        active_ids.add(pid)
    if not branch_id or not active_ids:
        return active_ids
    avail_rows = list(
        session.execute(
            sa.select(
                models.branch_product_availability.c.product_id,
                models.branch_product_availability.c.is_available,
            ).where(
                models.branch_product_availability.c.branch_id == branch_id,
                models.branch_product_availability.c.product_id.in_(list(active_ids)),
            )
        )
        .mappings()
        .all()
    )
    for av in avail_rows:
        if av.get("is_available") is False:
            active_ids.discard(str(av["product_id"]))
    return active_ids


def _fetch_group_and_option_rows(
    session: Session,
    organization_id: str,
    branch_id: str | None,
    target_pids: list[str],
) -> tuple[
    dict[str, list[str]],
    list[dict[str, Any]],
    dict[str, list[dict[str, Any]]],
    set[str],
]:
    if not target_pids:
        return {}, [], {}, set()

    set_to_products: dict[str, list[str]] = {}
    try:
        msp_rows = list(
            session.execute(
                sa.select(
                    models.modifier_set_products.c.product_id,
                    models.modifier_set_products.c.modifier_set_id,
                )
                .select_from(
                    models.modifier_set_products.join(
                        models.modifier_sets,
                        models.modifier_set_products.c.modifier_set_id
                        == models.modifier_sets.c.id,
                    )
                )
                .where(
                    models.modifier_set_products.c.product_id.in_(target_pids),
                    models.modifier_set_products.c.status == "active",
                    models.modifier_sets.c.organization_id == organization_id,
                    models.modifier_sets.c.status == "active",
                )
            )
            .mappings()
            .all()
        )
        for msp in msp_rows:
            set_to_products.setdefault(str(msp["modifier_set_id"]), []).append(
                str(msp["product_id"])
            )
    except Exception as exc:
        logger.warning("Error consultando sets de modificadores para WhatsApp: %s", exc)

    group_conds = [models.modifier_groups.c.product_id.in_(target_pids)]
    if set_to_products:
        group_conds.append(
            models.modifier_groups.c.modifier_set_id.in_(list(set_to_products.keys()))
        )

    group_rows = [
        dict(r)
        for r in session.execute(
            sa.select(models.modifier_groups)
            .where(
                models.modifier_groups.c.organization_id == organization_id,
                models.modifier_groups.c.status == "active",
                sa.or_(*group_conds),
            )
            .order_by(
                models.modifier_groups.c.display_order.asc(),
                models.modifier_groups.c.name.asc(),
            )
        )
        .mappings()
        .all()
    ]
    if not group_rows:
        return set_to_products, [], {}, set()

    group_ids = [str(g["id"]) for g in group_rows]
    if branch_id:
        opt_query = sa.select(
            models.modifier_options,
            models.branch_modifier_options.c.is_enabled.label("branch_enabled"),
            models.branch_modifier_options.c.price_delta_cents.label("branch_price_delta_cents"),
        ).select_from(
            models.modifier_options.outerjoin(
                models.branch_modifier_options,
                sa.and_(
                    models.branch_modifier_options.c.option_id == models.modifier_options.c.id,
                    models.branch_modifier_options.c.branch_id == branch_id,
                ),
            )
        )
    else:
        opt_query = sa.select(models.modifier_options)

    opt_rows = [
        dict(r)
        for r in session.execute(
            opt_query.where(
                models.modifier_options.c.group_id.in_(group_ids),
                models.modifier_options.c.status == "active",
            ).order_by(
                models.modifier_options.c.display_order.asc(),
                models.modifier_options.c.name.asc(),
            )
        )
        .mappings()
        .all()
    ]

    option_ids = [str(o["id"]) for o in opt_rows]
    legacy_ingredient_option_ids: set[str] = set()
    if option_ids:
        legacy_rows = list(
            session.execute(
                sa.select(
                    models.ingredient_variation_products.c.add_option_id,
                    models.ingredient_variation_products.c.remove_option_id,
                ).where(
                    sa.or_(
                        models.ingredient_variation_products.c.add_option_id.in_(option_ids),
                        models.ingredient_variation_products.c.remove_option_id.in_(option_ids),
                    )
                )
            )
            .mappings()
            .all()
        )
        for lr in legacy_rows:
            for col in ("add_option_id", "remove_option_id"):
                if lr.get(col):
                    legacy_ingredient_option_ids.add(str(lr[col]))

    options_by_group: dict[str, list[dict[str, Any]]] = {}
    for opt in opt_rows:
        options_by_group.setdefault(str(opt["group_id"]), []).append(opt)

    return set_to_products, group_rows, options_by_group, legacy_ingredient_option_ids


def load_whatsapp_modifier_catalog(
    session: Session,
    organization_id: str,
    branch_id: str | None,
    product_ids: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Load effective modifier groups, nested component groups, extras, and comments."""
    if product_ids is None:
        target_pids = [
            str(r["id"])
            for r in session.execute(
                sa.select(models.products.c.id).where(
                    models.products.c.organization_id == organization_id,
                    models.products.c.status == "active",
                )
            )
            .mappings()
            .all()
        ]
    else:
        target_pids = list(dict.fromkeys(str(p).strip() for p in product_ids if str(p).strip()))

    if not target_pids:
        return {}

    available_targets = _query_branch_available_product_ids(
        session, organization_id, branch_id, target_pids
    )
    if not available_targets:
        return {}

    target_list = [p for p in target_pids if p in available_targets]
    result: dict[str, dict[str, Any]] = {
        pid: {"modifier_groups": [], "extras": [], "comments": []} for pid in target_list
    }

    set_to_products: dict[str, list[str]] = {}
    group_rows: list[dict[str, Any]] = []
    options_by_group: dict[str, list[dict[str, Any]]] = {}
    legacy_option_ids: set[str] = set()
    try:
        set_to_products, group_rows, options_by_group, legacy_option_ids = (
            _fetch_group_and_option_rows(session, organization_id, branch_id, target_list)
        )
    except Exception as exc:
        logger.warning("Error consultando modificadores para WhatsApp: %s", exc)

    # Discover referenced component products and fetch their modifier groups if not yet loaded
    comp_candidate_ids = list(
        dict.fromkeys(
            str(opt["component_product_id"])
            for opts in options_by_group.values()
            for opt in opts
            if str(opt.get("effect_type") or "") == "product_component"
            and opt.get("component_product_id")
            and str(opt["id"]) not in legacy_option_ids
            and opt.get("branch_enabled") is not False
        )
    )
    available_comp_ids = _query_branch_available_product_ids(
        session, organization_id, branch_id, comp_candidate_ids
    )
    missing_comp_ids = [
        cid for cid in comp_candidate_ids if cid in available_comp_ids and cid not in result
    ]
    if missing_comp_ids:
        try:
            comp_sets, comp_groups, comp_opts_by_group, comp_legacy_ids = (
                _fetch_group_and_option_rows(session, organization_id, branch_id, missing_comp_ids)
            )
            for sid, pids in comp_sets.items():
                existing = set_to_products.setdefault(sid, [])
                for p in pids:
                    if p not in existing:
                        existing.append(p)
            seen_gids = {str(g["id"]) for g in group_rows}
            for cg in comp_groups:
                if str(cg["id"]) not in seen_gids:
                    group_rows.append(cg)
                    seen_gids.add(str(cg["id"]))
            for gid, opts in comp_opts_by_group.items():
                options_by_group.setdefault(gid, opts)
            legacy_option_ids.update(comp_legacy_ids)
        except Exception as exc:
            logger.warning("Error consultando modificadores de componentes para WhatsApp: %s", exc)

    all_pids = list(
        dict.fromkeys(target_list + [c for c in comp_candidate_ids if c in available_comp_ids])
    )

    extras_by_product: dict[str, list[str]] = {}
    try:
        var_rows = list(
            session.execute(
                sa.select(
                    models.ingredient_variation_products.c.product_id,
                    models.ingredient_variation_products.c.allow_add,
                    models.ingredient_variation_products.c.allow_remove,
                    models.ingredient_variation_products.c.charge_additional,
                    models.ingredient_variation_products.c.add_price_delta_cents,
                    models.ingredient_variations.c.add_label,
                    models.ingredient_variations.c.remove_label,
                )
                .select_from(
                    models.ingredient_variation_products.join(
                        models.ingredient_variations,
                        models.ingredient_variation_products.c.variation_id
                        == models.ingredient_variations.c.id,
                    )
                )
                .where(
                    models.ingredient_variation_products.c.product_id.in_(all_pids),
                    models.ingredient_variation_products.c.status == "active",
                    models.ingredient_variations.c.organization_id == organization_id,
                    models.ingredient_variations.c.status == "active",
                )
                .order_by(
                    models.ingredient_variations.c.display_order.asc(),
                    models.ingredient_variations.c.add_label.asc(),
                )
            )
            .mappings()
            .all()
        )
        for vr in var_rows:
            vpid = str(vr["product_id"])
            if vr.get("allow_add"):
                add_lbl = str(vr["add_label"]).strip()
                add_delta = int(vr.get("add_price_delta_cents") or 0)
                if vr.get("charge_additional") and add_delta > 0:
                    extras_by_product.setdefault(vpid, []).append(
                        f"+{add_lbl} (+${add_delta / 100:,.2f})"
                    )
                else:
                    extras_by_product.setdefault(vpid, []).append(f"+{add_lbl} (sin costo)")
            if vr.get("allow_remove"):
                rem_lbl = str(vr["remove_label"]).strip()
                extras_by_product.setdefault(vpid, []).append(rem_lbl)
    except Exception as exc:
        logger.warning("Error consultando variaciones de ingredientes para WhatsApp: %s", exc)

    comments_by_product: dict[str, list[str]] = {}
    comment_norms_by_product: dict[str, set[str]] = {}
    try:
        cmt_rows = list(
            session.execute(
                sa.select(
                    models.order_comment_products.c.product_id,
                    models.order_comment_presets.c.text,
                )
                .select_from(
                    models.order_comment_products.join(
                        models.order_comment_presets,
                        models.order_comment_products.c.comment_preset_id
                        == models.order_comment_presets.c.id,
                    )
                )
                .where(
                    models.order_comment_products.c.product_id.in_(all_pids),
                    models.order_comment_products.c.status == "active",
                    models.order_comment_presets.c.organization_id == organization_id,
                    models.order_comment_presets.c.status == "active",
                )
                .order_by(
                    models.order_comment_presets.c.display_order.asc(),
                    models.order_comment_presets.c.text.asc(),
                )
            )
            .mappings()
            .all()
        )
        for cr in cmt_rows:
            cpid = str(cr["product_id"])
            ctext = str(cr["text"]).strip()
            comments_by_product.setdefault(cpid, []).append(ctext)
            comment_norms_by_product.setdefault(cpid, set()).add(_normalize_match_text(ctext))
    except Exception as exc:
        logger.warning("Error consultando comentarios de pedido para WhatsApp: %s", exc)

    def _build_groups_for_product(
        pid: str,
        *,
        include_nested: bool,
        nested_source: dict[str, list[dict[str, Any]]] | None = None,
    ) -> list[dict[str, Any]]:
        built: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        comment_norms = comment_norms_by_product.get(pid, set())
        for g in group_rows:
            gid = str(g["id"])
            if gid in seen_ids:
                continue
            target_for_group: set[str] = set()
            if g.get("product_id"):
                target_for_group.add(str(g["product_id"]))
            if g.get("modifier_set_id"):
                target_for_group.update(set_to_products.get(str(g["modifier_set_id"]), []))
            if pid not in target_for_group:
                continue

            raw_opts = options_by_group.get(gid) or []
            resolved_opts: list[dict[str, Any]] = []
            for opt in raw_opts:
                oid = str(opt["id"])
                if oid in legacy_option_ids:
                    continue
                if opt.get("branch_enabled") is False:
                    continue
                effect_type = str(opt.get("effect_type") or "addon")
                opt_name = str(opt["name"])
                if (
                    effect_type == "preset_instruction"
                    and _normalize_match_text(opt_name) in comment_norms
                ):
                    continue
                comp_pid = (
                    str(opt["component_product_id"]) if opt.get("component_product_id") else None
                )
                if effect_type == "product_component":
                    if not include_nested:
                        continue
                    if not comp_pid or comp_pid not in available_comp_ids:
                        continue

                if effect_type == "preset_instruction":
                    delta = 0
                elif opt.get("branch_price_delta_cents") is not None:
                    delta = int(opt["branch_price_delta_cents"])
                else:
                    delta = int(opt.get("price_delta_cents") or 0)

                opt_txt = f"{opt_name} (+${delta / 100:,.2f})" if delta > 0 else opt_name
                nested_groups: list[dict[str, Any]] = []
                if effect_type == "product_component" and comp_pid and nested_source is not None:
                    nested_groups = nested_source.get(comp_pid, [])
                    if nested_groups:
                        nested_summary = "; ".join(ng["formatted"] for ng in nested_groups)
                        opt_txt += f" [al elegir también preguntar: {nested_summary}]"

                resolved_opts.append(
                    {
                        "id": oid,
                        "name": opt_name,
                        "effect_type": effect_type,
                        "price_delta_cents": delta,
                        "component_product_id": comp_pid,
                        "component_modifier_groups": nested_groups,
                        "formatted": opt_txt,
                    }
                )

            if not resolved_opts:
                continue

            min_sel = int(g.get("minimum_selections") or 0)
            max_sel = max(1, int(g.get("maximum_selections") or 1))
            incl_sel = int(g.get("included_selections") or 0)
            is_req = bool(g.get("is_required")) or min_sel > 0
            effective_min = max(1, min_sel) if is_req else min_sel
            req_txt = (
                f"OBLIGATORIO (mín {effective_min}, máx {max_sel})"
                if is_req
                else f"opcional (máx {max_sel})"
            )
            incl_txt = f", {incl_sel} incluida(s)" if incl_sel > 0 else ""
            formatted_group = (
                f"{g['name']} [{req_txt}{incl_txt}]: "
                f"{', '.join(o['formatted'] for o in resolved_opts)}"
            )
            seen_ids.add(gid)
            built.append(
                {
                    "id": gid,
                    "name": str(g["name"]),
                    "is_required": is_req,
                    "minimum_selections": effective_min,
                    "maximum_selections": max_sel,
                    "included_selections": incl_sel,
                    "display_order": int(g.get("display_order") or 0),
                    "options": resolved_opts,
                    "formatted": formatted_group,
                }
            )

        built.sort(key=lambda item: (item["display_order"], item["name"]))
        return built

    base_groups_by_comp = {
        cid: _build_groups_for_product(cid, include_nested=False)
        for cid in available_comp_ids
    }
    for pid in target_list:
        result[pid] = {
            "modifier_groups": _build_groups_for_product(
                pid, include_nested=True, nested_source=base_groups_by_comp
            ),
            "extras": extras_by_product.get(pid, []),
            "comments": comments_by_product.get(pid, []),
        }
    return result


def _match_catalog_products_in_text(
    incoming_text: str,
    menu_catalog: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    norm_text = _normalize_match_text(incoming_text)
    if not norm_text or not menu_catalog:
        return []

    candidates: list[tuple[str, dict[str, Any]]] = []
    for prod in menu_catalog:
        pname = _normalize_match_text(str(prod.get("name") or ""))
        if pname:
            candidates.append((pname, prod))
    candidates.sort(key=lambda item: (-len(item[0]), item[0]))

    occupied: list[tuple[int, int]] = []
    matched: list[tuple[int, dict[str, Any]]] = []
    seen_ids: set[str] = set()

    for norm_name, prod in candidates:
        pid = str(prod.get("id") or norm_name)
        if pid in seen_ids:
            continue
        tokens = norm_name.split()
        if not tokens:
            continue
        first_pat = re.escape(tokens[0]) + (r"(?:s|es)?" if len(tokens[0]) >= 4 else "")
        rest_pats = [re.escape(tok) for tok in tokens[1:]]
        full_pat = r"\s+".join([first_pat, *rest_pats])
        regex = re.compile(rf"(?<!\w){full_pat}(?!\w)")
        for m in regex.finditer(norm_text):
            start, end = m.span()
            if any(not (end <= o_start or start >= o_end) for o_start, o_end in occupied):
                continue
            occupied.append((start, end))
            matched.append((start, prod))
            seen_ids.add(pid)
            break

    matched.sort(key=lambda item: item[0])
    return [prod for _, prod in matched]


def _prompt_uses_default_product_mode(system_prompt: str | None) -> bool:
    norm = _normalize_match_text(system_prompt or "")
    return any(
        marker in norm
        for marker in (
            "no muestres opciones para personalizar",
            "no muestres opciones de personalizacion",
            "nunca muestres opciones",
            "no ofrezcas opciones de personalizacion",
            "omite opciones de personalizacion",
            "sin mostrar opciones",
            "resolucion silenciosa de modificadores",
            "no preguntes tamano",
            "nunca preguntes tamano",
            "tamano predeterminado",
            "no preguntes tamaño",
            "tamaño predeterminado",
        )
    )


def detect_human_intervention(payload: Mapping[str, Any]) -> bool:
    if not isinstance(payload, Mapping):
        return False
    if payload.get("from_me") is True or payload.get("fromMe") is True:
        return True
    sender_type = str(payload.get("sender_type") or "").strip().lower()
    if sender_type in ("agent", "human", "team"):
        return True
    ev_type = str(
        payload.get("event") or payload.get("event_type") or payload.get("type") or ""
    ).strip().lower()
    return ev_type in ("human_intervention", "agent_message")


def detect_unsolicited_media(payload: Mapping[str, Any], incoming_text: str | None) -> bool:
    if not isinstance(payload, Mapping):
        return False
    media_types = {"audio", "voice", "sticker", "video", "document"}
    top_type = str(payload.get("type") or payload.get("message_type") or "").strip().lower()
    if top_type in media_types and not incoming_text:
        return True
    entries = payload.get("entry")
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, Mapping):
                continue
            for change in entry.get("changes") or []:
                val = change.get("value") if isinstance(change, Mapping) else None
                if not isinstance(val, Mapping):
                    continue
                for msg in val.get("messages") or []:
                    if isinstance(msg, Mapping):
                        mtype = str(msg.get("type") or "").strip().lower()
                        if mtype in media_types and not incoming_text:
                            return True
    return False


_ESCALATION_RE = re.compile(
    r"\b(?:hablar\s+con\s+(?:una\s+persona|un\s+humano|alguien|asesor|agente)|"
    r"queja|reclamo|asesor\s+humano|agente\s+humano)\b",
    re.IGNORECASE,
)

_REOPEN_ORDER_RE = re.compile(
    r"\b(?:nuevo\s+pedido|levantar\s+(?:un\s+)?(?:nuevo\s+)?pedido|"
    r"hacer\s+(?:un\s+)?pedido|quiero\s+(?:pedir|ordenar))\b",
    re.IGNORECASE,
)


def detect_escalation_intent(text: str | None) -> bool:
    if not text:
        return False
    return bool(_ESCALATION_RE.search(_normalize_match_text(text)))


def detect_reopen_order_intent(text: str | None) -> bool:
    if not text:
        return False
    return bool(_REOPEN_ORDER_RE.search(_normalize_match_text(text)))


def _default_modifier_option_rank(
    group_name: str,
    option: Mapping[str, Any],
    index: int,
    *,
    included_selections: int = 0,
) -> tuple[int, int, int]:
    """Rank options for default selection: free/included first, then domain defaults."""
    is_free_default = included_selections > 0 or int(option.get("price_delta_cents") or 0) == 0
    price_rank = 0 if is_free_default else 1
    g_norm = _normalize_match_text(group_name)
    o_norm = _normalize_match_text(str(option.get("name") or ""))
    pref_rank = 1
    if "queso" in g_norm and "panela" in o_norm:
        pref_rank = 0
    elif "fritura" in g_norm and "fritura" in o_norm and "sin fritura" not in o_norm:
        pref_rank = 0
    elif "pan" in g_norm and "integral" in o_norm:
        pref_rank = 0
    elif "aderezo" in g_norm and "cilantro" in o_norm:
        pref_rank = 0
    return (price_rank, pref_rank, index)


def resolve_default_whatsapp_modifiers(
    session: Session,
    organization_id: str,
    branch_id: str | None,
    product_id: str,
    selected_modifiers: list[Any] | None,
    *,
    allow_product_components: bool = True,
) -> list[dict[str, Any]]:
    """Fill missing required modifier groups with deterministic default options."""
    resolved: list[dict[str, Any]] = []
    for sel in selected_modifiers or []:
        if isinstance(sel, Mapping):
            resolved.append(dict(sel))
        elif isinstance(sel, str) and sel.strip():
            resolved.append({"name": sel.strip()})

    catalog = load_whatsapp_modifier_catalog(
        session, organization_id, branch_id, [str(product_id)]
    )
    prod_entry = catalog.get(str(product_id))
    if not prod_entry:
        return resolved
    groups: list[dict[str, Any]] = prod_entry.get("modifier_groups") or []
    if not groups:
        return resolved

    option_to_group: dict[str, str] = {}
    option_by_id: dict[str, dict[str, Any]] = {}
    option_by_group_and_name: dict[tuple[str, str], dict[str, Any]] = {}
    option_name_to_group: dict[str, list[str]] = {}
    option_name_to_opt: dict[str, list[dict[str, Any]]] = {}
    for g in groups:
        for opt in g["options"]:
            option_to_group[opt["id"]] = g["id"]
            option_by_id[opt["id"]] = opt
            norm_oname = _normalize_match_text(opt["name"])
            option_by_group_and_name[(g["id"], norm_oname)] = opt
            option_name_to_group.setdefault(norm_oname, []).append(g["id"])
            option_name_to_opt.setdefault(norm_oname, []).append(opt)

    counts: dict[str, int] = {g["id"]: 0 for g in groups}
    for sel in resolved:
        oid = str(sel.get("option_id") or sel.get("id") or "").strip()
        gid = str(sel.get("group_id") or "").strip()
        oname = _normalize_match_text(
            str(sel.get("name") or sel.get("option_name") or sel.get("option") or "")
        )
        matched_opt: dict[str, Any] | None = None
        if oid and oid in option_to_group:
            counts[option_to_group[oid]] += 1
            matched_opt = option_by_id.get(oid)
        elif gid and gid in counts:
            counts[gid] += 1
            if oname:
                matched_opt = option_by_group_and_name.get((gid, oname))
        elif oname and oname in option_name_to_group:
            counts[option_name_to_group[oname][0]] += 1
            matched_opt = option_name_to_opt[oname][0]
        if (
            allow_product_components
            and matched_opt is not None
            and matched_opt.get("effect_type") == "product_component"
            and matched_opt.get("component_product_id")
        ):
            existing_comp = sel.get("component_modifiers")
            sel["component_modifiers"] = resolve_default_whatsapp_modifiers(
                session,
                organization_id,
                branch_id,
                str(matched_opt["component_product_id"]),
                existing_comp if isinstance(existing_comp, list) else [],
                allow_product_components=False,
            )

    for g in groups:
        if not g.get("is_required"):
            continue
        needed = max(0, int(g.get("minimum_selections") or 1) - counts[g["id"]])
        if needed <= 0 or not g.get("options"):
            continue
        opts = list(g["options"])
        incl = int(g.get("included_selections") or 0)
        ordered_candidates = [
            opt
            for _, opt in sorted(
                enumerate(opts),
                key=lambda item: _default_modifier_option_rank(
                    str(g.get("name") or ""),
                    item[1],
                    item[0],
                    included_selections=incl,
                ),
            )
        ]
        for opt in ordered_candidates[:needed]:
            entry: dict[str, Any] = {
                "option_id": opt["id"],
                "name": opt["name"],
                "group_id": g["id"],
                "group_name": g["name"],
            }
            if (
                allow_product_components
                and opt.get("effect_type") == "product_component"
                and opt.get("component_product_id")
            ):
                entry["component_modifiers"] = resolve_default_whatsapp_modifiers(
                    session,
                    organization_id,
                    branch_id,
                    str(opt["component_product_id"]),
                    [],
                    allow_product_components=False,
                )
            resolved.append(entry)
    return resolved


def validate_whatsapp_line_modifiers(
    session: Session,
    organization_id: str,
    branch_id: str | None,
    product_id: str,
    product_name: str,
    selected_modifiers: list[Any] | None,
    *,
    allow_product_components: bool = True,
) -> None:
    """Enforce required modifier groups and max selection limits for a WhatsApp order line."""
    from ..operations import BusinessError

    catalog = load_whatsapp_modifier_catalog(
        session, organization_id, branch_id, [str(product_id)]
    )
    prod_entry = catalog.get(str(product_id))
    if not prod_entry:
        return
    groups: list[dict[str, Any]] = prod_entry.get("modifier_groups") or []
    if not groups:
        return

    group_by_id: dict[str, dict[str, Any]] = {g["id"]: g for g in groups}
    group_by_norm_name: dict[str, dict[str, Any]] = {
        _normalize_match_text(g["name"]): g for g in groups
    }
    option_by_id: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    options_by_group_and_name: dict[tuple[str, str], dict[str, Any]] = {}
    options_by_norm_name: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}

    for g in groups:
        for opt in g["options"]:
            option_by_id[opt["id"]] = (g, opt)
            norm_opt = _normalize_match_text(opt["name"])
            options_by_group_and_name[(g["id"], norm_opt)] = opt
            options_by_norm_name.setdefault(norm_opt, []).append((g, opt))

    counts: dict[str, int] = {g["id"]: 0 for g in groups}
    component_checks: list[tuple[dict[str, Any], list[Any]]] = []

    for sel in selected_modifiers or []:
        if isinstance(sel, str):
            sel_opt_id = ""
            sel_group_id = ""
            sel_group_name = ""
            sel_opt_name = sel.strip()
            raw_comp_mods: list[Any] = []
        elif isinstance(sel, Mapping):
            sel_opt_id = str(sel.get("option_id") or sel.get("id") or "").strip()
            sel_group_id = str(sel.get("group_id") or "").strip()
            sel_group_name = str(sel.get("group_name") or sel.get("group") or "").strip()
            sel_opt_name = str(
                sel.get("name") or sel.get("option_name") or sel.get("option") or ""
            ).strip()
            comp_val = sel.get("component_modifiers")
            raw_comp_mods = comp_val if isinstance(comp_val, list) else []
        else:
            continue

        matched_group: dict[str, Any] | None = None
        matched_opt: dict[str, Any] | None = None

        if sel_opt_id and sel_opt_id in option_by_id:
            cand_group, cand_opt = option_by_id[sel_opt_id]
            if not sel_group_id or cand_group["id"] == sel_group_id:
                matched_group, matched_opt = cand_group, cand_opt
        elif sel_opt_name:
            norm_opt = _normalize_match_text(sel_opt_name)
            target_gid: str | None = None
            if sel_group_id and sel_group_id in group_by_id:
                target_gid = sel_group_id
            elif sel_group_name:
                norm_gname = _normalize_match_text(sel_group_name)
                if norm_gname in group_by_norm_name:
                    target_gid = group_by_norm_name[norm_gname]["id"]

            if target_gid is not None:
                cand_opt_opt = options_by_group_and_name.get((target_gid, norm_opt))
                if cand_opt_opt is not None:
                    matched_group, matched_opt = group_by_id[target_gid], cand_opt_opt
            else:
                cands = options_by_norm_name.get(norm_opt, [])
                if cands:
                    matched_group, matched_opt = cands[0]

        if matched_group is not None and matched_opt is not None:
            counts[matched_group["id"]] += 1
            if (
                matched_opt.get("effect_type") == "product_component"
                and matched_opt.get("component_product_id")
                and allow_product_components
            ):
                component_checks.append((matched_opt, raw_comp_mods))

    missing_groups: list[str] = []
    for g in groups:
        cnt = counts[g["id"]]
        max_sel = int(g["maximum_selections"])
        min_sel = int(g["minimum_selections"])
        if cnt > max_sel:
            raise BusinessError(
                "modifier_group_maximum_exceeded",
                f"El grupo '{g['name']}' de '{product_name}' permite máximo {max_sel} "
                "selección(es).",
            )
        if g["is_required"] and cnt < min_sel:
            opts_preview = ", ".join(o["formatted"] for o in g["options"])
            missing_groups.append(f"{g['name']} (opciones: {opts_preview})")

    if missing_groups:
        raise BusinessError(
            "whatsapp_required_modifiers_missing",
            f"Faltan modificadores obligatorios para '{product_name}': "
            f"{'; '.join(missing_groups)}",
        )

    for comp_opt, raw_comp_mods in component_checks:
        comp_pid = str(comp_opt["component_product_id"])
        comp_name = str(comp_opt["name"])
        validate_whatsapp_line_modifiers(
            session,
            organization_id,
            branch_id,
            comp_pid,
            comp_name,
            raw_comp_mods,
            allow_product_components=False,
        )


def compute_whatsapp_line_modifier_cents(
    session: Session,
    organization_id: str,
    branch_id: str | None,
    product_id: str,
    selected_modifiers: list[Any] | None,
    *,
    allow_product_components: bool = True,
) -> int:
    """Compute authoritative modifier price delta in integer cents for a WhatsApp order line."""
    if not selected_modifiers:
        return 0
    catalog = load_whatsapp_modifier_catalog(
        session, organization_id, branch_id, [str(product_id)]
    )
    prod_entry = catalog.get(str(product_id))
    if not prod_entry:
        return 0
    groups: list[dict[str, Any]] = prod_entry.get("modifier_groups") or []
    if not groups:
        return 0

    group_by_id: dict[str, dict[str, Any]] = {g["id"]: g for g in groups}
    group_by_norm_name: dict[str, dict[str, Any]] = {
        _normalize_match_text(g["name"]): g for g in groups
    }
    option_by_id: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    options_by_group_and_name: dict[tuple[str, str], dict[str, Any]] = {}
    options_by_norm_name: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}

    for g in groups:
        for opt in g["options"]:
            option_by_id[opt["id"]] = (g, opt)
            norm_opt = _normalize_match_text(opt["name"])
            options_by_group_and_name[(g["id"], norm_opt)] = opt
            options_by_norm_name.setdefault(norm_opt, []).append((g, opt))

    total_delta = 0
    group_selection_counts: dict[str, int] = {}
    for sel in selected_modifiers:
        if isinstance(sel, str):
            sel_opt_id = ""
            sel_group_id = ""
            sel_group_name = ""
            sel_opt_name = sel.strip()
            raw_comp_mods: list[Any] = []
        elif isinstance(sel, Mapping):
            sel_opt_id = str(sel.get("option_id") or sel.get("id") or "").strip()
            sel_group_id = str(sel.get("group_id") or "").strip()
            sel_group_name = str(sel.get("group_name") or sel.get("group") or "").strip()
            sel_opt_name = str(
                sel.get("name") or sel.get("option_name") or sel.get("option") or ""
            ).strip()
            comp_val = sel.get("component_modifiers")
            raw_comp_mods = comp_val if isinstance(comp_val, list) else []
        else:
            continue

        matched_group: dict[str, Any] | None = None
        matched_opt: dict[str, Any] | None = None
        if sel_opt_id and sel_opt_id in option_by_id:
            cand_group, cand_opt = option_by_id[sel_opt_id]
            if not sel_group_id or cand_group["id"] == sel_group_id:
                matched_group = cand_group
                matched_opt = cand_opt
        elif sel_opt_name:
            norm_opt = _normalize_match_text(sel_opt_name)
            target_gid: str | None = None
            if sel_group_id and sel_group_id in group_by_id:
                target_gid = sel_group_id
            elif sel_group_name:
                norm_gname = _normalize_match_text(sel_group_name)
                if norm_gname in group_by_norm_name:
                    target_gid = group_by_norm_name[norm_gname]["id"]
            if target_gid is not None:
                matched_opt = options_by_group_and_name.get((target_gid, norm_opt))
                if matched_opt is not None:
                    matched_group = group_by_id.get(target_gid)
            else:
                cands = options_by_norm_name.get(norm_opt, [])
                if cands:
                    matched_group = cands[0][0]
                    matched_opt = cands[0][1]

        if matched_opt is not None:
            is_comment = matched_opt.get("variation_kind") == "order_comment"
            if matched_group is not None:
                gid_key = str(matched_group["id"])
                sel_pos = group_selection_counts.get(gid_key, 0)
                group_selection_counts[gid_key] = sel_pos + 1
                included_selections = int(matched_group.get("included_selections") or 0)
            else:
                sel_pos = 0
                included_selections = 0
            if not is_comment and sel_pos >= included_selections:
                total_delta += int(matched_opt.get("price_delta_cents") or 0)
            if (
                matched_opt.get("effect_type") == "product_component"
                and matched_opt.get("component_product_id")
                and allow_product_components
                and raw_comp_mods
            ):
                total_delta += compute_whatsapp_line_modifier_cents(
                    session,
                    organization_id,
                    branch_id,
                    str(matched_opt["component_product_id"]),
                    raw_comp_mods,
                    allow_product_components=False,
                )
    return total_delta


_ORDER_CONFIRM_BLOCK_RE = re.compile(
    r"<KIWI_ORDER_CONFIRM>\s*(\{.*?\})\s*</KIWI_ORDER_CONFIRM>",
    re.DOTALL | re.IGNORECASE,
)


def _extract_order_confirm_block(text: str) -> tuple[str, dict[str, Any] | None]:
    match = _ORDER_CONFIRM_BLOCK_RE.search(text or "")
    if not match:
        return (text or "").strip(), None
    clean_text = _ORDER_CONFIRM_BLOCK_RE.sub("", text).strip()
    try:
        parsed = json.loads(match.group(1))
        if isinstance(parsed, dict):
            return clean_text, parsed
    except Exception:
        pass
    return clean_text, None


def _build_register_order_tool_schema(order_branch_id: str | None) -> dict[str, Any]:
    branch_hint = (
        f" (sucursal autorizada por lanzamiento: {order_branch_id})" if order_branch_id else ""
    )
    return {
        "type": "function",
        "function": {
            "name": "register_whatsapp_order",
            "description": (
                "Registra un pedido confirmado por el cliente en estado PENDING en el POS de la "
                f"sucursal{branch_hint}. Invoca esta herramienta SOLO cuando el cliente ya "
                "confirmó sus platillos, todos los modificadores obligatorios/anidados, la "
                "modalidad (takeout o delivery) y la dirección si es delivery."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "branch_id": {"type": "string"},
                    "order_type": {"type": "string", "enum": ["takeout", "delivery"]},
                    "customer_name": {"type": "string"},
                    "delivery_address": {"type": "string"},
                    "delivery_notes": {"type": "string"},
                    "items": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "properties": {
                                "product_id": {"type": "string"},
                                "product_name": {"type": "string"},
                                "quantity": {"type": "integer", "minimum": 1},
                                "instructions": {"type": "string"},
                                "modifiers": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "option_id": {"type": "string"},
                                            "name": {"type": "string"},
                                            "group_name": {"type": "string"},
                                            "component_modifiers": {
                                                "type": "array",
                                                "items": {"type": "object"},
                                            },
                                        },
                                    },
                                },
                            },
                            "required": ["product_name", "quantity"],
                        },
                    },
                },
                "required": ["order_type", "items"],
            },
        },
    }


class WhatsAppAdapter(IOrderChannelAdapter):
    def verify_webhook_signature(
        self,
        payload_bytes: bytes,
        signature_header: str | None,
        secret: str | None,
    ) -> bool:
        """Verify token or HMAC signature from Asistto."""
        if not secret:
            return True
        if not signature_header:
            return False

        header_val = signature_header.strip()
        # Direct token match (e.g. Bearer <secret> or raw token)
        if header_val.startswith("Bearer "):
            token = header_val[7:].strip()
            if hmac.compare_digest(token, secret):
                return True
        if hmac.compare_digest(header_val, secret):
            return True

        # Fallback: HMAC SHA-256 validation if header contains hex digest
        computed = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
        clean_sig = header_val.replace("sha256=", "").strip()
        return hmac.compare_digest(clean_sig, computed)

    def parse_webhook_event(self, payload: dict[str, Any]) -> tuple[str, str | None]:
        """Extract event type and message ID."""
        event_type = str(payload.get("event") or payload.get("type") or "message")
        event_id = str(
            payload.get("message_id")
            or payload.get("id")
            or payload.get("external_order_id")
            or uuid.uuid4()
        )
        return event_type, event_id

    def extract_incoming_message(
        self, payload: dict[str, Any]
    ) -> tuple[str | None, str | None, bool]:
        """Extract (sender_phone, message_text, is_status_receipt) from webhook formats."""
        # 1. Delivery/read status receipts from Meta Cloud API
        if "statuses" in payload:
            return None, None, True
        entries = payload.get("entry", [])
        if isinstance(entries, list):
            for entry in entries:
                for change in entry.get("changes", []):
                    val = change.get("value", {})
                    if "statuses" in val:
                        return None, None, True

        sender_phone = (
            payload.get("from")
            or payload.get("phone")
            or payload.get("customer_phone")
            or payload.get("wa_id")
        )
        incoming_text = payload.get("message") or payload.get("text") or payload.get("body")

        # Meta Cloud API standard format
        if isinstance(entries, list):
            for entry in entries:
                for change in entry.get("changes", []):
                    val = change.get("value", {})
                    msgs = val.get("messages", [])
                    if msgs and isinstance(msgs, list):
                        msg = msgs[0]
                        if not sender_phone:
                            sender_phone = msg.get("from")
                        if not incoming_text:
                            if isinstance(msg.get("text"), dict):
                                incoming_text = msg["text"].get("body")
                            elif "body" in msg:
                                incoming_text = msg.get("body")
                            elif "button" in msg and isinstance(msg["button"], dict):
                                incoming_text = msg["button"].get("text")
                            elif "interactive" in msg and isinstance(msg["interactive"], dict):
                                incoming_text = msg["interactive"].get("button_reply", {}).get(
                                    "title"
                                ) or msg["interactive"].get("list_reply", {}).get("title")
                    contacts = val.get("contacts", [])
                    if contacts and not sender_phone:
                        sender_phone = contacts[0].get("wa_id")

        if not incoming_text and "messages" in payload and isinstance(payload["messages"], list):
            m0 = payload["messages"][0]
            if isinstance(m0, dict):
                sender_phone = sender_phone or m0.get("from")
                if isinstance(m0.get("text"), dict):
                    incoming_text = m0["text"].get("body")
                else:
                    incoming_text = m0.get("text") or m0.get("body")

        normalized_phone = normalize_mexican_phone(sender_phone) if sender_phone else None
        clean_text = str(incoming_text).strip() if incoming_text else None
        return normalized_phone, clean_text, False

    def extract_contact_name(self, payload: dict[str, Any]) -> str | None:
        """Extract WhatsApp profile name from Meta/Asistto webhook payload if present."""
        if not isinstance(payload, dict):
            return None
        for key in ("contact_name", "profile_name", "customer_name"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        entries = payload.get("entry", [])
        if isinstance(entries, list):
            for entry in entries:
                for change in entry.get("changes", []):
                    val = change.get("value", {})
                    contacts = val.get("contacts", [])
                    if isinstance(contacts, list) and contacts:
                        profile = contacts[0].get("profile") or {}
                        name = profile.get("name")
                        if isinstance(name, str) and name.strip():
                            return name.strip()
        return None

    def build_runtime_context(
        self,
        session: Session,
        organization_id: str,
        sender_phone: str | None,
        payload: dict[str, Any] | None = None,
        default_prep_time_minutes: int = 25,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Build full live context from DB: customer, menu/prices, branches, and history."""
        ref_now_utc = now_utc or datetime.now(timezone.utc)
        customer: dict[str, Any] = {
            "found": False,
            "normalized_phone": normalize_mexican_phone(sender_phone or ""),
        }
        if sender_phone:
            try:
                customer = self.lookup_customer(session, organization_id, sender_phone)
            except Exception as exc:
                logger.warning("Error consultando cliente en build_runtime_context: %s", exc)

        contact_name = self.extract_contact_name(payload or {})
        customer_found = bool(customer and customer.get("found"))
        if customer_found:
            customer_name = str(customer.get("name") or contact_name or "Estimado cliente").strip()
        else:
            customer_name = ""

        # Format saved addresses
        addresses = (customer.get("addresses") if customer else None) or []
        if addresses:
            addr_lines = []
            for addr in addresses:
                alias = addr.get("alias") or "Domicilio"
                street = addr.get("street") or ""
                ext = addr.get("exterior_number") or ""
                col = addr.get("neighborhood") or ""
                city = addr.get("city") or ""
                refs = f" (Ref: {addr['references']})" if addr.get("references") else ""
                default_tag = " [Predeterminada]" if addr.get("is_default") else ""
                addr_lines.append(
                    f"{alias}: {street} #{ext}, Col. {col}, {city}{refs}{default_tag}".strip()
                )
            delivery_address_str = " | ".join(addr_lines)
        else:
            delivery_address_str = (
                "Sin domicilio registrado en el sistema (preguntar dirección o si pasa a recoger)"
            )

        # Format favorite dishes
        favorites = (customer.get("favorites") if customer else None) or []
        if favorites:
            fav_parts = [
                (
                    f"{f['product_name']} (pedido {f['times_ordered']} "
                    f"{'vez' if f['times_ordered'] == 1 else 'veces'})"
                )
                for f in favorites
                if f.get("product_name")
            ]
            favorite_dishes_str = (
                ", ".join(fav_parts) if fav_parts else "Sin platillos favoritos registrados aún"
            )
        else:
            favorite_dishes_str = "Sin platillos favoritos registrados aún"

        # Format past orders
        past_orders_list = (customer.get("past_orders") if customer else None) or []
        if past_orders_list:
            past_orders_str = " | ".join(past_orders_list)
        else:
            past_orders_str = "Sin pedidos previos registrados"

        # Fetch active branches with schedules and current open/closed status
        branches_str = ""
        order_branch_closed: bool | None = None
        order_branch_id: str | None = None
        try:
            branch_rows = list(
                session.execute(
                    sa.select(
                        models.branches.c.id,
                        models.branches.c.name,
                        models.branches.c.code,
                        models.branches.c.street,
                        models.branches.c.exterior_number,
                        models.branches.c.interior_number,
                        models.branches.c.neighborhood,
                        models.branches.c.city,
                        models.branches.c.cross_streets,
                        models.branches.c.phone,
                        models.branches.c.timezone,
                    )
                    .where(
                        models.branches.c.organization_id == organization_id,
                        models.branches.c.status == "active",
                    )
                    .order_by(models.branches.c.name.asc())
                )
                .mappings()
                .all()
            )
            if branch_rows:
                branch_ids = [str(b["id"]) for b in branch_rows]
                hours_by_branch = get_operating_hours_by_branch(session, branch_ids)
                b_lines = []
                for b in branch_rows:
                    bid = str(b["id"])
                    street_val = str(b.get("street") or "").strip()
                    ext_val = str(b.get("exterior_number") or "").strip()
                    int_val = str(b.get("interior_number") or "").strip()
                    neighborhood_val = str(b.get("neighborhood") or "").strip()
                    city_val = str(b.get("city") or "").strip()
                    cross_val = str(b.get("cross_streets") or "").strip()
                    phone_val = str(b.get("phone") or "").strip()

                    addr_parts = [
                        p
                        for p in (
                            street_val or None,
                            f"#{ext_val}" if ext_val else None,
                            f"Int. {int_val}" if int_val else None,
                            neighborhood_val or None,
                            city_val or None,
                            f"({cross_val})" if cross_val else None,
                        )
                        if p
                    ]
                    addr_txt = f" — Dirección: {', '.join(addr_parts)}" if addr_parts else ""
                    phone_txt = f" — Tel: {phone_val}" if phone_val else " — Tel: No registrado"
                    branch_hours = hours_by_branch.get(bid, [])
                    sched_status = _evaluate_branch_schedule_status(
                        branch_hours,
                        str(b.get("timezone") or DEFAULT_BRANCH_TIMEZONE),
                        ref_now_utc,
                    )
                    if sched_status["is_open_now"]:
                        status_txt = (
                            f"ABIERTA ahora ({sched_status['day_name']} "
                            f"{sched_status['local_hhmm']})"
                        )
                    else:
                        next_open = (
                            f", abre {sched_status['next_open']}"
                            if sched_status.get("next_open")
                            else ""
                        )
                        status_txt = (
                            f"CERRADA en este momento ({sched_status['day_name']} "
                            f"{sched_status['local_hhmm']}{next_open})"
                        )
                    is_order_branch = _is_whatsapp_order_branch(b)
                    if is_order_branch:
                        order_branch_id = bid
                        order_branch_closed = not bool(sched_status["is_open_now"])
                        order_scope_txt = " | Pedidos por WhatsApp: DISPONIBLE"
                    else:
                        order_scope_txt = (
                            " | Pedidos por WhatsApp: SOLO CONSULTA "
                            "(por lanzamiento no disponible para levantar pedidos)"
                        )
                    b_lines.append(
                        f"• {b['name']} ({b['code']}){addr_txt}{phone_txt} — "
                        f"Estado: {status_txt} | Horario: {sched_status['schedule_summary']}"
                        f"{order_scope_txt}"
                    )
                if order_branch_id is None:
                    order_branch_id = str(branch_rows[0]["id"])
                branches_str = "\n".join(b_lines)
        except Exception as exc:
            logger.warning("Error consultando sucursales para WhatsApp: %s", exc)
        if not branches_str:
            branches_str = "• Sucursal Principal Kiwi (Activa)"

        # Fetch full active menu with categories and official prices
        menu_items_str = ""
        menu_catalog: list[dict[str, Any]] = []
        try:
            prod_rows = list(
                session.execute(
                    sa.select(
                        models.products.c.id,
                        models.products.c.name,
                        models.products.c.description,
                        models.products.c.catalog_scope,
                        models.products.c.source_branch_id,
                        models.product_categories.c.name.label("category_name"),
                        models.product_categories.c.display_order.label("cat_order"),
                    )
                    .select_from(
                        models.products.outerjoin(
                            models.product_categories,
                            models.products.c.category_id == models.product_categories.c.id,
                        )
                    )
                    .where(
                        models.products.c.organization_id == organization_id,
                        models.products.c.status == "active",
                    )
                    .order_by(
                        sa.func.coalesce(models.product_categories.c.display_order, 999).asc(),
                        models.product_categories.c.name.asc(),
                        models.products.c.name.asc(),
                    )
                )
                .mappings()
                .all()
            )
            if prod_rows and order_branch_id:
                avail_ids = _query_branch_available_product_ids(
                    session,
                    organization_id,
                    order_branch_id,
                    [str(r["id"]) for r in prod_rows],
                )
                prod_rows = [r for r in prod_rows if str(r["id"]) in avail_ids]

            price_map: dict[str, int] = {}
            if prod_rows:
                prod_ids = [str(r["id"]) for r in prod_rows]
                price_rows = list(
                    session.execute(
                        sa.select(
                            models.price_versions.c.product_id,
                            models.price_versions.c.price_cents,
                            models.price_versions.c.valid_from,
                        )
                        .where(
                            models.price_versions.c.organization_id == organization_id,
                            models.price_versions.c.product_id.in_(prod_ids),
                            models.price_versions.c.valid_to.is_(None),
                        )
                        .order_by(models.price_versions.c.valid_from.desc())
                    )
                    .mappings()
                    .all()
                )
                for pr in price_rows:
                    pid = str(pr["product_id"])
                    if pid not in price_map and pr["price_cents"] is not None:
                        price_map[pid] = int(pr["price_cents"])

                catalog_mods = load_whatsapp_modifier_catalog(
                    session, organization_id, order_branch_id, prod_ids
                )

                by_category: dict[str, list[str]] = {}
                for r in prod_rows:
                    pid = str(r["id"])
                    cat = str(r.get("category_name") or "Menú General")
                    pname = str(r["name"])
                    pdesc = str(r.get("description") or "").strip()
                    if _normalize_match_text(pdesc).rstrip(".") in {
                        "producto creado desde admin",
                        "producto creado desde administrador",
                    }:
                        pdesc = ""
                    price_cents = price_map.get(pid)
                    price_txt = (
                        f" — ${price_cents / 100:,.2f} MXN" if price_cents is not None else ""
                    )
                    desc_txt = f" ({pdesc})" if pdesc else ""
                    mods_entry = catalog_mods.get(
                        pid, {"modifier_groups": [], "extras": [], "comments": []}
                    )
                    mod_groups = mods_entry["modifier_groups"]
                    extras = mods_entry["extras"]
                    comments = mods_entry["comments"]

                    var_parts: list[str] = [g["formatted"] for g in mod_groups]
                    if extras:
                        var_parts.append(f"Extras/Ingredientes: {', '.join(extras)}")
                    if comments:
                        var_parts.append(f"Comentarios: {', '.join(comments)}")
                    var_txt = f"\n  ↳ Variaciones: {' | '.join(var_parts)}" if var_parts else ""
                    by_category.setdefault(cat, []).append(
                        f"• {pname}{price_txt}{desc_txt}{var_txt}"
                    )
                    menu_catalog.append(
                        {
                            "id": pid,
                            "name": pname,
                            "category": cat,
                            "description": pdesc,
                            "price_cents": price_cents,
                            "modifier_groups": mod_groups,
                            "extras": extras,
                            "comments": comments,
                        }
                    )

                cat_blocks = []
                for cat, lines in by_category.items():
                    cat_blocks.append(f"*{cat}*:\n" + "\n".join(lines))
                menu_items_str = "\n\n".join(cat_blocks)
        except Exception as exc:
            logger.warning("Error consultando catálogo completo para WhatsApp: %s", exc)

        # Fetch recent conversation history for this sender_phone
        conversation_history: list[dict[str, str]] = []
        phone_10 = normalize_mexican_phone(sender_phone or "")
        if phone_10:
            try:
                recent_logs = list(
                    session.execute(
                        sa.select(
                            models.integration_webhook_logs.c.event_type,
                            models.integration_webhook_logs.c.payload_raw,
                            models.integration_webhook_logs.c.created_at,
                        )
                        .where(
                            models.integration_webhook_logs.c.organization_id == organization_id,
                            models.integration_webhook_logs.c.provider == "WHATSAPP",
                        )
                        .order_by(models.integration_webhook_logs.c.created_at.desc())
                        .limit(60)
                    )
                    .mappings()
                    .all()
                )
                # Skip the very first log if it is the current incoming message just logged
                skipped_current = False
                turns: list[dict[str, str]] = []
                for log_row in recent_logs:
                    ev_type = str(log_row.get("event_type") or "")
                    raw = log_row.get("payload_raw")
                    if not isinstance(raw, dict):
                        continue
                    if ev_type in (
                        "conversational_order_created",
                        "conversation_paused",
                        "conversation_reopened",
                    ):
                        ev_phone = normalize_mexican_phone(str(raw.get("phone") or ""))
                        if ev_phone == phone_10:
                            break
                        continue
                    if ev_type == "assistant_reply":
                        to_phone = normalize_mexican_phone(str(raw.get("to") or ""))
                        reply_msg = str(raw.get("reply") or "").strip()
                        if to_phone == phone_10 and reply_msg:
                            turns.append({"role": "assistant", "content": reply_msg})
                    else:
                        msg_phone, msg_text, is_status = self.extract_incoming_message(raw)
                        if not is_status and msg_phone == phone_10 and msg_text:
                            if not skipped_current:
                                skipped_current = True
                                continue
                            turns.append({"role": "user", "content": msg_text})
                    if len(turns) >= 16:
                        break
                conversation_history = list(reversed(turns))
                while conversation_history and conversation_history[0].get("role") == "assistant":
                    conversation_history.pop(0)
            except Exception as exc:
                logger.warning("Error cargando historial conversacional de WhatsApp: %s", exc)

        return {
            "customer": customer,
            "customer_found": customer_found,
            "customer_name": customer_name or "Estimado cliente",
            "customer_name_for_prompt": customer_name
            if customer_found
            else (
                f"{contact_name} (Cliente nuevo no registrado aún en BD)"
                if contact_name
                else "Cliente nuevo (no registrado aún en BD)"
            ),
            "customer_phone": phone_10,
            "delivery_address": delivery_address_str,
            "favorite_dishes": favorite_dishes_str,
            "past_orders": past_orders_str,
            "menu_items": menu_items_str,
            "menu_catalog": menu_catalog,
            "branches": branches_str,
            "active_branch": branches_str,
            "order_branch_id": order_branch_id,
            "order_branch_name": _WHATSAPP_ORDER_BRANCH_NAME,
            "order_branch_closed": order_branch_closed,
            "default_prep_time_minutes": str(default_prep_time_minutes),
            "conversation_history": conversation_history,
        }

    def render_system_prompt(
        self,
        system_prompt: str,
        customer_name: str,
        menu_items: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        """Interpolate all runtime variables into the master prompt and append live DB context."""
        ctx = context or {}
        customer_found = bool(
            ctx.get("customer_found", customer_name and customer_name != "Estimado cliente")
        )
        prompt_customer_name = str(
            ctx.get("customer_name_for_prompt")
            or (customer_name if customer_found else "Cliente nuevo (no registrado aún en BD)")
        )
        menu_str = str(ctx.get("menu_items") or menu_items or "Catálogo en actualización")
        fav_str = str(ctx.get("favorite_dishes") or "Sin platillos favoritos registrados aún")
        past_str = str(ctx.get("past_orders") or "Sin pedidos previos registrados")
        addr_str = str(ctx.get("delivery_address") or "Sin domicilio registrado aún")
        branches_str = str(
            ctx.get("branches") or ctx.get("active_branch") or "• Sucursal Principal Kiwi"
        )
        prep_str = str(ctx.get("default_prep_time_minutes") or "25")
        phone_str = str(ctx.get("customer_phone") or "")

        base_prompt = (system_prompt or "").strip()
        if not base_prompt:
            base_prompt = (
                "Eres KiwiBot, el anfitrión y sommelier virtual de Kiwi - Comida Saludable. "
                "Atiende con calidez, informa ubicación, teléfono y horarios de todas las "
                "sucursales activas, ofrece el menú oficial con sus precios reales y aclara "
                "que por el momento el servicio para levantar pedidos por WhatsApp es "
                "exclusivo para la sucursal La Primavera."
            )

        replacements = {
            "{customer_name}": prompt_customer_name,
            "{menu_items}": menu_str,
            "{favorite_dishes}": fav_str,
            "{past_orders}": past_str,
            "{delivery_address}": addr_str,
            "{active_branch}": branches_str,
            "{branches}": branches_str,
            "{default_prep_time_minutes}": prep_str,
            "{customer_phone}": phone_str,
        }
        rendered = base_prompt
        for placeholder, value in replacements.items():
            rendered = rendered.replace(placeholder, value)

        # Always append the authoritative live database snapshot so the AI has full visibility
        # even if the user's custom master_prompt omitted some placeholders.
        customer_status_line = (
            f"Cliente registrado en BD: SÍ — Nombre: {customer_name} (Tel: {phone_str})"
            if customer_found
            else (
                f"Cliente registrado en BD: NO (Teléfono: {phone_str}). "
                "Es cliente nuevo; salúdalo cálidamente y pregúntale su nombre."
            )
        )
        use_default_mode = _prompt_uses_default_product_mode(system_prompt)
        prep_line = (
            "" if use_default_mode else f"- Tiempo estimado de preparación: {prep_str} minutos\n"
        )
        variations_block = (
            "- REGLAS DE TOMA ÁGIL DEL PROMPT MAESTRO:\n"
            "  * Respeta estrictamente las instrucciones del Prompt Maestro: NO preguntes tamaño "
            "ni muestres opciones para personalizar (aderezos, quesos, frituras o ingredientes) "
            "salvo que el cliente pida un cambio específico.\n"
            "  * Toma cada producto con su tamaño y configuración predeterminada y registra el "
            "pedido invocando `register_whatsapp_order` en el mismo mensaje de cierre.\n\n"
            if use_default_mode
            else (
                "- REGLAS DE VARIACIONES Y MODIFICADORES:\n"
                "  * Cuando el cliente pida uno o más platillos que tengan '↳ Variaciones:', "
                "revisa TODOS sus grupos de modificadores, extras/ingredientes y comentarios "
                "antes de confirmar el pedido.\n"
                "  * SIEMPRE debes preguntar al cliente por TODOS los grupos de modificadores "
                "configurados para CADA platillo que aún no haya elegido —tanto las selecciones "
                "OBLIGATORIAS como los grupos opcionales de personalización (por ejemplo: tipo de "
                "pan, tipo de queso, aderezo, proteína, tamaño, tipo de leche o guarnición).\n"
                "  * Para cada grupo, enumera TODAS las opciones disponibles exactamente como "
                "aparecen en el menú (indicando mínimo/máximo y su costo extra cuando aplique), "
                "sin omitir ni resumir opciones.\n"
                "  * Si una opción elegida o disponible incluye modificadores anidados "
                "('al elegir también preguntar'), pregunta también TODOS sus grupos y opciones "
                "antes de confirmar.\n"
                "  * Pregunta también de forma amable por los Extras/Ingredientes y Comentarios "
                "disponibles cuando existan para el platillo.\n"
                "  * En pedidos con varios platillos o varias piezas de un mismo platillo, "
                "pregunta y confirma los modificadores de CADA platillo/pieza por separado.\n"
                "  * Respeta si el cliente indica explícitamente que no desea un grupo opcional "
                "(por ejemplo 'sin queso'), y nunca des por cerrado ni confirmado un platillo "
                "mientras falte elegir alguna variación OBLIGATORIA o quede un grupo configurado "
                "sin preguntar.\n\n"
            )
        )
        launch_scope_block = (
            "- COBERTURA DE PEDIDOS:\n"
            f"  * Solo levanta pedidos para {_WHATSAPP_ORDER_BRANCH_NAME} (SUC06). "
            "No menciones avisos de lanzamiento salvo que el cliente pida otra sucursal.\n"
            "  * Si el cliente pregunta por horarios, ubicación o teléfono de otras sucursales, "
            "responde con los datos listados arriba sin inventar información.\n\n"
            if use_default_mode
            else (
                "- REGLAS DE COBERTURA DE PEDIDOS POR WHATSAPP (LANZAMIENTO):\n"
                "  * Informa con claridad la ubicación (dirección y referencias), teléfono y "
                "horarios de TODAS las sucursales activas listadas arriba cuando el cliente "
                "pregunte; si una sucursal muestra 'Tel: No registrado', indícalo tal cual y "
                "nunca inventes un número telefónico.\n"
                "  * Aclara explícitamente siempre que el cliente pregunte por pedidos o intente "
                "ordenar que, en esta etapa de lanzamiento, el servicio para levantar pedidos por "
                "WhatsApp está disponible EXCLUSIVAMENTE para la sucursal "
                f"{_WHATSAPP_ORDER_BRANCH_NAME} (SUC06).\n"
                "  * Si el cliente solicita levantar un pedido para cualquier sucursal marcada "
                "como 'SOLO CONSULTA': infórmale amablemente que por el momento no es posible "
                "levantar pedidos por WhatsApp para esa sucursal, compártele su ubicación, "
                "teléfono y horarios para atención directa, y ofrécele tomar su pedido para "
                f"{_WHATSAPP_ORDER_BRANCH_NAME}. Nunca confirmes un pedido para una sucursal "
                "'SOLO CONSULTA'.\n\n"
            )
        )
        registration_rule_block = (
            "- REGLAS DE REGISTRO REAL DE PEDIDO (MODO ÁGIL):\n"
            "  * Si el cliente inicia con un saludo ('Hola'), saluda brevemente ('¡Hola!') una "
            "sola vez por pedido.\n"
            "  * Si el cliente ya está registrado arriba con su nombre, NUNCA le pidas su nombre.\n"
            "  * Si el pedido es a domicilio y el cliente tiene domicilio guardado en BD pero no "
            "indicó dirección, confirma primero: '¿Te lo enviamos a [dirección guardada]?' antes "
            "de registrar el pedido.\n"
            "  * En pedidos a domicilio ('delivery'), confirma la forma de pago (efectivo y con "
            "cuánto paga, o transferencia con/sin factura) ANTES de invocar "
            "`register_whatsapp_order`.\n"
            "  * En cuanto tengas platillos y modalidad 'takeout' (o platillos, dirección "
            "confirmada y forma de pago en 'delivery'), invoca `register_whatsapp_order` de "
            "inmediato aplicando los modificadores predeterminados sin preguntarlos al cliente.\n"
            "  * Si la sucursal está CERRADA, dilo una sola vez y NUNCA prometas entrega en 10 ni "
            "30 minutos.\n"
            "  * NUNCA afirmes que el pedido quedó registrado si no invocaste "
            "`register_whatsapp_order` en ese turno.\n\n"
            if use_default_mode
            else (
                "- REGLAS DE REGISTRO REAL DE PEDIDO EN POS:\n"
                "  * Cuando el cliente confirme explícitamente sus platillos, todos los "
                "modificadores obligatorios/anidados, la modalidad ('takeout' para recoger o "
                "'delivery' a domicilio) y su dirección (si es delivery) para la sucursal "
                "autorizada, DEBES invocar `register_whatsapp_order` para registrar el pedido "
                "en estado PENDING en el POS.\n"
                "  * NUNCA afirmes ni prometas que el pedido quedó levantado o registrado si no "
                "invocaste `register_whatsapp_order` en ese turno.\n\n"
            )
        )
        live_block = (
            "\n\n=== DATOS EN TIEMPO REAL DE LA BASE DE DATOS (KIWI POS) ===\n"
            f"- {customer_status_line}\n"
            f"- Domicilios guardados del cliente: {addr_str}\n"
            f"- Platillos favoritos del cliente: {fav_str}\n"
            f"- Historial de pedidos recientes: {past_str}\n"
            f"{prep_line}"
            "- Sucursales activas (ubicación, teléfono, estado actual, horarios y "
            f"disponibilidad de pedidos por WhatsApp):\n{branches_str}\n\n"
            f"{launch_scope_block}"
            "- REGLAS DE HORARIOS Y SUCURSAL CERRADA:\n"
            "  * Si el cliente pregunta por horarios de atención, comparte exactamente los "
            "horarios configurados de cada sucursal indicados arriba (nunca inventes horarios).\n"
            f"  * Si el cliente solicita o confirma un pedido para {_WHATSAPP_ORDER_BRANCH_NAME} "
            "cuando aparece como CERRADA en este momento:\n"
            f"    1. Infórmale amablemente que {_WHATSAPP_ORDER_BRANCH_NAME} se encuentra cerrada "
            "en este momento y compártele sus horarios de atención (y cuándo vuelve a abrir).\n"
            "    2. Aclárale que con gusto levantarás y registrarás su pedido de una vez para "
            f"que el equipo de {_WHATSAPP_ORDER_BRANCH_NAME} lo considere en cuanto abran.\n"
            "    3. Continúa tomando su pedido normalmente sin rechazar el pedido.\n\n"
            f"{variations_block}"
            f"{registration_rule_block}"
            f"- MENÚ OFICIAL ACTIVO CON PRECIOS Y VARIACIONES:\n{menu_str}\n"
            "============================================================"
        )
        return rendered + live_block

    def generate_ai_reply(
        self,
        incoming_text: str,
        system_prompt: str,
        customer_name: str,
        menu_items: str,
        settings: Any,
        context: dict[str, Any] | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> str:
        """Generate conversational reply using OpenRouter/Gemini with live DB context."""
        turn = self.generate_ai_turn(
            incoming_text=incoming_text,
            system_prompt=system_prompt,
            customer_name=customer_name,
            menu_items=menu_items,
            settings=settings,
            context=context,
            conversation_history=conversation_history,
        )
        return str(turn.get("reply") or "")

    def generate_ai_turn(
        self,
        incoming_text: str,
        system_prompt: str,
        customer_name: str,
        menu_items: str,
        settings: Any,
        context: dict[str, Any] | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Generate conversational turn and optional register_whatsapp_order tool payload."""
        rendered_prompt = self.render_system_prompt(
            system_prompt=system_prompt,
            customer_name=customer_name,
            menu_items=menu_items,
            context=context,
        )
        history = (
            conversation_history
            if conversation_history is not None
            else (context.get("conversation_history") if isinstance(context, dict) else None) or []
        )
        order_branch_id = (
            str(context.get("order_branch_id") or "") if isinstance(context, dict) else None
        )

        api_key = (
            getattr(settings, "openrouter_api_key", None)
            or os.environ.get("OPENROUTER_API_KEY")
            or os.environ.get("RESTAURANTOS_OPENROUTER_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
        )
        ai_error: str | None = None
        if not api_key:
            ai_error = "OPENROUTER_API_KEY / GEMINI_API_KEY no configurada en entorno"
        else:
            try:
                base_url = getattr(
                    settings, "openrouter_base_url", "https://openrouter.ai/api/v1"
                ).rstrip("/")
                messages: list[dict[str, str]] = [{"role": "system", "content": rendered_prompt}]
                for turn in history[-16:]:
                    if (
                        isinstance(turn, dict)
                        and turn.get("role") in ("user", "assistant")
                        and turn.get("content")
                    ):
                        messages.append({"role": turn["role"], "content": str(turn["content"])})
                messages.append({"role": "user", "content": incoming_text})

                body = {
                    "model": getattr(settings, "openrouter_model", "google/gemini-3.1-flash-lite"),
                    "messages": messages,
                    "tools": [_build_register_order_tool_schema(order_branch_id or None)],
                    "tool_choice": "auto",
                    "temperature": 0.3,
                    "max_tokens": 1200,
                }
                req = Request(
                    f"{base_url}/chat/completions",
                    data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                        "X-OpenRouter-Title": "Kiwi RestaurantOS WhatsApp",
                    },
                    method="POST",
                )
                with urlopen(req, timeout=20.0) as resp:
                    envelope = json.loads(resp.read().decode("utf-8"))
                    message = envelope["choices"][0]["message"]
                    tool_calls = message.get("tool_calls") or []
                    content_str = str(message.get("content") or "").strip()
                    for tc in tool_calls:
                        fn = tc.get("function") if isinstance(tc, dict) else None
                        if isinstance(fn, dict) and fn.get("name") == "register_whatsapp_order":
                            raw_args = fn.get("arguments")
                            parsed_args: dict[str, Any] | None = None
                            if isinstance(raw_args, dict):
                                parsed_args = raw_args
                            elif isinstance(raw_args, str) and raw_args.strip():
                                try:
                                    cand = json.loads(raw_args)
                                    if isinstance(cand, dict):
                                        parsed_args = cand
                                except json.JSONDecodeError:
                                    parsed_args = None
                            if parsed_args is not None:
                                return {
                                    "reply": content_str or None,
                                    "order_payload": parsed_args,
                                    "tool_name": "register_whatsapp_order",
                                    "ai_error": None,
                                }
                    if content_str:
                        clean_text, block_payload = _extract_order_confirm_block(content_str)
                        return {
                            "reply": clean_text,
                            "order_payload": block_payload,
                            "tool_name": "register_whatsapp_order" if block_payload else None,
                            "ai_error": None,
                        }
                    ai_error = "Respuesta vacía del proveedor OpenRouter"
            except HTTPError as he:
                try:
                    err_body = he.read().decode("utf-8", errors="ignore")[:220]
                except Exception:
                    err_body = str(he.reason)
                ai_error = f"HTTP {he.code}: {err_body}"
                logger.warning("Error invocando OpenRouter para WhatsApp (%s)", ai_error)
            except Exception as e:
                ai_error = f"{type(e).__name__}: {str(e)[:200]}"
                logger.warning("Error invocando OpenRouter para WhatsApp: %s", ai_error)

        if _prompt_uses_default_product_mode(system_prompt):
            return {
                "reply": "En un momento te atiende una persona del equipo.",
                "order_payload": None,
                "tool_name": None,
                "ai_error": ai_error,
            }

        fallback_reply = self._generate_fallback_reply(
            incoming_text=incoming_text,
            customer_name=customer_name,
            menu_items=menu_items,
            context=context,
        )
        return {
            "reply": fallback_reply,
            "order_payload": None,
            "tool_name": None,
            "ai_error": ai_error,
        }

    def _generate_fallback_reply(
        self,
        incoming_text: str,
        customer_name: str,
        menu_items: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        ctx = context or {}
        effective_menu = str(ctx.get("menu_items") or menu_items or "").strip()
        effective_branches = str(ctx.get("branches") or "").strip()
        effective_favs = str(ctx.get("favorite_dishes") or "").strip()
        effective_addr = str(ctx.get("delivery_address") or "").strip()
        raw_order_branch_closed = ctx.get("order_branch_closed")
        if raw_order_branch_closed is None:
            order_branch_closed = any(
                "la primavera" in line.lower() and "CERRADA" in line
                for line in effective_branches.splitlines()
            )
        else:
            order_branch_closed = bool(raw_order_branch_closed)
        text_lower = incoming_text.lower().strip()
        has_known_name = bool(customer_name and customer_name != "Estimado cliente")
        greeting_name = f" {customer_name}" if has_known_name else ""

        if _SCHEDULE_INQUIRY_RE.search(text_lower):
            branch_info = (
                f"\n\n📍 *Sucursales, ubicación, teléfono y horarios:*\n{effective_branches}"
                if effective_branches
                else ""
            )
            closed_note = (
                f"\n\nLa sucursal *{_WHATSAPP_ORDER_BRANCH_NAME}* se encuentra cerrada en este "
                "momento, pero con gusto puedo levantar tu pedido para La Primavera de una vez "
                "para que lo consideren en cuanto abran."
                if order_branch_closed
                else ""
            )
            return (
                f"⏰ *Horarios de Atención Kiwi:*{branch_info}{closed_note}\n\n"
                f"ℹ️ {_LAUNCH_ORDER_SCOPE_NOTICE}\n\n"
                "¿Deseas conocer el menú o levantar un pedido para "
                f"*{_WHATSAPP_ORDER_BRANCH_NAME}*?"
            )
        if any(
            w in text_lower
            for w in (
                "menu",
                "menú",
                "carta",
                "platillo",
                "que tienen",
                "qué tienen",
                "opciones",
                "comida",
                "precio",
                "precios",
                "venden",
            )
        ):
            preview = (
                effective_menu
                if effective_menu
                else (
                    "• Bowls de Proteína Limpia\n• Ensaladas Frescas\n"
                    "• Wraps Saludables\n• Jugos Verdes y Smoothies"
                )
            )
            if len(preview) > 3200:
                preview = preview[:3200].rsplit("\n", 1)[0] + "\n…"
            fav_note = (
                f"\n\n⭐ *Tus favoritos registrados:* {effective_favs}"
                if has_known_name and effective_favs and "Sin platillos" not in effective_favs
                else ""
            )
            return (
                f"¡Hola{greeting_name}! 🥑 Aquí tienes nuestro *Menú Saludable de Kiwi*:\n\n"
                f"{preview}{fav_note}\n\n"
                f"ℹ️ {_LAUNCH_ORDER_SCOPE_NOTICE}\n\n"
                f"¿Cuál se te antoja ordenar hoy para *{_WHATSAPP_ORDER_BRANCH_NAME}*? "
                "Dime si prefieres entrega a domicilio o pasar a recoger en sucursal."
            )
        if _BRANCH_INFO_INQUIRY_RE.search(text_lower):
            branch_info = (
                effective_branches if effective_branches else "• Sucursal Principal Kiwi (Activa)"
            )
            return (
                "📍 *Nuestras Sucursales Kiwi (ubicación, teléfono y horarios):*\n"
                f"{branch_info}\n\n"
                f"ℹ️ {_LAUNCH_ORDER_SCOPE_NOTICE}\n\n"
                f"¿Deseas levantar un pedido para *{_WHATSAPP_ORDER_BRANCH_NAME}* "
                "(para recoger o a domicilio)?"
            )
        raw_catalog = ctx.get("menu_catalog")
        menu_catalog = raw_catalog if isinstance(raw_catalog, list) else []
        matched_products = _match_catalog_products_in_text(incoming_text, menu_catalog)
        matched_with_mods = [
            prod
            for prod in matched_products
            if prod.get("modifier_groups") or prod.get("extras") or prod.get("comments")
        ]
        if matched_with_mods:
            prod_blocks: list[str] = []
            for prod in matched_with_mods:
                lines = [f"*{prod['name']}:*"]
                for grp in prod.get("modifier_groups", []):
                    req_label = (
                        f"OBLIGATORIO (mín {grp['minimum_selections']}, "
                        f"máx {grp['maximum_selections']})"
                        if grp.get("is_required")
                        else f"Opcional (máx {grp['maximum_selections']})"
                    )
                    opts_str = ", ".join(
                        f"{opt['name']} (+${int(opt.get('price_delta_cents') or 0) / 100:,.2f})"
                        if int(opt.get("price_delta_cents") or 0) > 0
                        else str(opt["name"])
                        for opt in grp.get("options", [])
                    )
                    lines.append(f"  • *{grp['name']}* [{req_label}]: {opts_str}")
                    for opt in grp.get("options", []):
                        for ng in opt.get("component_modifier_groups") or []:
                            ng_req = (
                                f"OBLIGATORIO (mín {ng['minimum_selections']}, "
                                f"máx {ng['maximum_selections']})"
                                if ng.get("is_required")
                                else f"Opcional (máx {ng['maximum_selections']})"
                            )
                            ng_opts = ", ".join(
                                no["formatted"] for no in ng.get("options", [])
                            )
                            lines.append(
                                f"    ↳ Si eliges *{opt['name']}*, elige *{ng['name']}* "
                                f"[{ng_req}]: {ng_opts}"
                            )
                if prod.get("extras"):
                    lines.append(
                        f"  • *Extras/Ingredientes opcionales:* {', '.join(prod['extras'])}"
                    )
                if prod.get("comments"):
                    lines.append(
                        f"  • *Comentarios disponibles:* {', '.join(prod['comments'])}"
                    )
                prod_blocks.append("\n".join(lines))

            closed_note = (
                f"\n\n⏰ La sucursal *{_WHATSAPP_ORDER_BRANCH_NAME}* se encuentra cerrada en este "
                "momento, pero con gusto levanto y registro tu pedido de una vez para que lo "
                "consideren en cuanto abran."
                if order_branch_closed
                else ""
            )
            details_block = "\n\n".join(prod_blocks)
            return (
                f"¡Con gusto{greeting_name}! 🥑 Para preparar tu pedido tal como lo quieres, "
                "por favor confírmame estas opciones para cada platillo:\n\n"
                f"{details_block}{closed_note}\n\n"
                f"ℹ️ {_LAUNCH_ORDER_SCOPE_NOTICE}\n\n"
                f"Indícame tus selecciones y si prefieres recoger en "
                f"*{_WHATSAPP_ORDER_BRANCH_NAME}* o entrega a domicilio."
            )
        if any(w in text_lower for w in ("hola", "buen", "buenas", "que tal", "qué tal", "inicio")):
            if has_known_name:
                addr_hint = (
                    f"\n📍 Domicilio registrado: {effective_addr}"
                    if effective_addr and "Sin domicilio" not in effective_addr
                    else ""
                )
                return (
                    f"¡Hola {customer_name}! 🥑 Qué gusto saludarte de nuevo en "
                    f"*Kiwi - Comida Saludable* 🥝{addr_hint}\n\n"
                    "Puedo informarte ubicación, teléfono y horarios de todas nuestras sucursales, "
                    "mostrarte el menú o repetir tus platillos favoritos.\n\n"
                    f"ℹ️ {_LAUNCH_ORDER_SCOPE_NOTICE}"
                )
            return (
                "¡Hola! 🥗 Bienvenido a *Kiwi - Comida Saludable* 🥝\n\n"
                "¿Con quién tengo el gusto hoy? Puedo informarte ubicación, teléfono y horarios "
                "de todas nuestras sucursales o mostrarte nuestro menú con precios.\n\n"
                f"ℹ️ {_LAUNCH_ORDER_SCOPE_NOTICE}"
            )

        return (
            f"¡Hola{greeting_name}! Con gusto te ayudo con tu pedido para "
            f"*{_WHATSAPP_ORDER_BRANCH_NAME}*.\n\n"
            f"ℹ️ {_LAUNCH_ORDER_SCOPE_NOTICE}\n\n"
            "Indícame qué platillos deseas ordenar y si prefieres pasar a recoger en sucursal "
            "o envío a domicilio."
        )

    def normalize_order(
        self,
        payload: dict[str, Any],
        product_mappings: dict[str, str],
        default_products: list[dict[str, Any]] | None = None,
    ) -> NormalizedOrder:
        """Convert a structured order payload into a canonical NormalizedOrder."""
        external_order_id = str(
            payload.get("external_order_id") or payload.get("order_id") or uuid.uuid4()
        )
        customer = payload.get("customer") or {}
        customer_name = str(
            customer.get("name") or payload.get("customer_name") or "Cliente WhatsApp"
        ).strip()
        raw_phone = str(
            customer.get("phone") or payload.get("customer_phone") or payload.get("wa_id") or ""
        )
        customer_phone = normalize_mexican_phone(raw_phone)
        delivery_address = payload.get("delivery_address")
        delivery_notes = str(payload.get("delivery_notes") or payload.get("notes") or "")
        if delivery_address and isinstance(delivery_address, dict):
            street = delivery_address.get("street", "")
            ext = delivery_address.get("exterior_number", "")
            col = delivery_address.get("neighborhood", "")
            addr_str = f"{street} #{ext}, {col}".strip(" ,#")
            delivery_notes = f"{addr_str}. {delivery_notes}".strip(" .")
        elif isinstance(delivery_address, str) and delivery_address.strip():
            if delivery_address.strip() not in delivery_notes:
                delivery_notes = f"{delivery_address.strip()}. {delivery_notes}".strip(" .")

        raw_items = payload.get("items") or payload.get("lines") or []
        items: list[NormalizedOrderItem] = []
        total_cents = 0

        fallback_product = (default_products or [{}])[0]
        fallback_id = str(fallback_product.get("id") or "00000000-0000-0000-0000-000000000001")
        fallback_name = str(fallback_product.get("name") or "Platillo Especial")

        for raw_item in raw_items:
            ext_id = str(raw_item.get("id") or raw_item.get("product_id") or "")
            matched_id = product_mappings.get(ext_id) or ext_id or fallback_id
            name = str(raw_item.get("name") or raw_item.get("product_name") or fallback_name)
            qty = max(1, int(raw_item.get("quantity") or 1))
            unit_price = int(raw_item.get("price_cents") or raw_item.get("unit_price_cents") or 0)
            line_total = unit_price * qty
            total_cents += line_total
            instructions = str(raw_item.get("instructions") or raw_item.get("notes") or "") or None
            modifiers = raw_item.get("modifiers") or raw_item.get("selected_options") or []

            items.append(
                NormalizedOrderItem(
                    product_id=matched_id,
                    product_name=name,
                    quantity=qty,
                    unit_price_cents=unit_price,
                    line_total_cents=line_total,
                    special_instructions=instructions,
                    selected_modifiers=modifiers,
                )
            )

        if not items and default_products:
            # Fallback single item if empty
            items.append(
                NormalizedOrderItem(
                    product_id=fallback_id,
                    product_name=fallback_name,
                    quantity=1,
                    unit_price_cents=int(payload.get("total_cents") or 12000),
                    line_total_cents=int(payload.get("total_cents") or 12000),
                )
            )
            total_cents = int(payload.get("total_cents") or 12000)

        return NormalizedOrder(
            external_order_id=external_order_id,
            provider="WHATSAPP",
            display_code=str(payload.get("display_code") or external_order_id[:8]),
            external_store_id=str(
                payload.get("external_store_id") or payload.get("bot_id") or "default"
            ),
            customer_name=customer_name,
            customer_phone=customer_phone,
            delivery_notes=delivery_notes or None,
            items=items,
            total_cents=int(payload.get("total_cents") or total_cents),
            currency=str(payload.get("currency") or "MXN"),
            placed_at=datetime.now(timezone.utc),
            raw_payload=payload,
        )

    def lookup_customer(
        self, session: Session, organization_id: str, raw_phone: str
    ) -> dict[str, Any]:
        """Look up customer details, saved addresses, and past order history by normalized phone."""
        phone_10 = normalize_mexican_phone(raw_phone)
        if not phone_10:
            return {"found": False, "normalized_phone": ""}

        phone_variants = [
            phone_10,
            f"52{phone_10}",
            f"521{phone_10}",
            f"+52{phone_10}",
            f"+521{phone_10}",
        ]

        # Join customer_phones with customers scoped to organization_id first
        joined_row = (
            session.execute(
                sa.select(
                    models.customers.c.id.label("customer_id"),
                    models.customers.c.name,
                    models.customers.c.customer_segment,
                    models.customer_phones.c.normalized_number,
                )
                .select_from(
                    models.customer_phones.join(
                        models.customers,
                        models.customer_phones.c.customer_id == models.customers.c.id,
                    )
                )
                .where(
                    models.customers.c.organization_id == organization_id,
                    models.customers.c.status == "active",
                    models.customer_phones.c.status == "active",
                    sa.or_(
                        models.customer_phones.c.normalized_number.in_(phone_variants),
                        models.customer_phones.c.normalized_number.like(f"%{phone_10}"),
                        models.customer_phones.c.captured_number.like(f"%{phone_10}%"),
                    ),
                )
                .order_by(models.customer_phones.c.is_primary.desc())
            )
            .mappings()
            .first()
        )

        if not joined_row:
            return {"found": False, "normalized_phone": phone_10}

        customer_id = str(joined_row["customer_id"])

        # Retrieve saved addresses
        addresses = list(
            session.execute(
                sa.select(models.customer_addresses)
                .where(
                    models.customer_addresses.c.customer_id == customer_id,
                    models.customer_addresses.c.status == "active",
                )
                .order_by(models.customer_addresses.c.is_default.desc())
            )
            .mappings()
            .all()
        )

        formatted_addresses = [
            {
                "id": str(addr["id"]),
                "alias": str(addr["alias"]),
                "street": str(addr["street"]),
                "exterior_number": str(addr["exterior_number"]),
                "neighborhood": str(addr["neighborhood"]),
                "city": str(addr["city"]),
                "references": str(addr["references"] or ""),
                "is_default": bool(addr["is_default"]),
            }
            for addr in addresses
        ]

        # Retrieve past top favorite products
        favorite_rows = list(
            session.execute(
                sa.select(
                    models.order_lines.c.product_id,
                    models.order_lines.c.product_name,
                    sa.func.count(models.order_lines.c.id).label("times_ordered"),
                )
                .select_from(
                    models.order_lines.join(
                        models.orders, models.order_lines.c.order_id == models.orders.c.id
                    )
                )
                .where(
                    models.orders.c.organization_id == organization_id,
                    models.orders.c.customer_id == customer_id,
                    models.orders.c.status != "cancelled",
                )
                .group_by(models.order_lines.c.product_id, models.order_lines.c.product_name)
                .order_by(sa.desc("times_ordered"))
                .limit(5)
            )
            .mappings()
            .all()
        )

        favorites = [
            {
                "product_id": str(r["product_id"]),
                "product_name": str(r["product_name"]),
                "times_ordered": int(r["times_ordered"]),
            }
            for r in favorite_rows
        ]

        # Retrieve last 5 orders summary for {past_orders}
        past_orders: list[str] = []
        try:
            recent_order_rows = list(
                session.execute(
                    sa.select(
                        models.orders.c.id,
                        models.orders.c.folio,
                        models.orders.c.total_cents,
                        models.orders.c.order_type,
                        models.orders.c.created_at,
                    )
                    .where(
                        models.orders.c.organization_id == organization_id,
                        models.orders.c.customer_id == customer_id,
                        models.orders.c.status != "cancelled",
                    )
                    .order_by(models.orders.c.created_at.desc())
                    .limit(5)
                )
                .mappings()
                .all()
            )
            for orow in recent_order_rows:
                total_mxn = (int(orow.get("total_cents") or 0)) / 100.0
                folio_str = str(orow.get("folio") or "")
                past_orders.append(f"Pedido {folio_str} (${total_mxn:,.2f} MXN)")
        except Exception:
            past_orders = []

        return {
            "found": True,
            "customer_id": customer_id,
            "name": str(joined_row["name"]),
            "normalized_phone": phone_10,
            "customer_segment": joined_row.get("customer_segment"),
            "addresses": formatted_addresses,
            "favorites": favorites,
            "past_orders": past_orders,
        }

    def dispatch_outgoing_response(
        self,
        return_url: str,
        token: str | None = None,
        payload: dict[str, Any] | None = None,
        recipient_phone: str | None = None,
        message_text: str | None = None,
        outgoing_secret: str | None = None,
    ) -> bool:
        """Send asynchronous reply back to Asistto webhook return URL."""
        if not return_url:
            return False
        if return_url.startswith("https://mock.localhost") or return_url.startswith(
            "http://mock.localhost"
        ):
            return True

        auth_token = (outgoing_secret or token or "").strip()
        headers = {
            "Content-Type": "application/json",
        }
        if auth_token:
            clean_token = auth_token
            if clean_token.lower().startswith("bearer "):
                clean_token = clean_token[7:].strip()
            headers["Authorization"] = f"Bearer {clean_token}"
            headers["X-API-Key"] = clean_token

        data = dict(payload) if payload else {}
        if recipient_phone:
            data["to"] = recipient_phone
        if message_text:
            data["message"] = message_text
            data["text"] = message_text

        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        req = Request(return_url, data=body, headers=headers, method="POST")
        try:
            with urlopen(req, timeout=5.0) as resp:
                return resp.status in (200, 201, 202)
        except (HTTPError, URLError, TimeoutError) as e:
            logger.warning("Error despachando respuesta a Asistto: %s", e)
            return False
        except Exception as e:
            logger.warning("Error inesperado despachando a Asistto: %s", e)
            return False
