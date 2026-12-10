# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-cash-hub-cut-print-v1
"""TDD-TS-166: cash purchase block, retained fund, and FINALIZED-only print summary."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
import sqlalchemy as sa
from restaurant_os import models
from restaurant_os.operations import (
    BusinessError,
    UserCashCutService,
    create_cash_concept,
    create_cash_concept_version,
    create_cash_movement,
    suggested_opening_cash_cents,
)
from test_cash_concepts import OWNER_ID, OWNER_ROLE_ID, _concept_payload
from test_cash_ledger import (
    BRANCH_A,
    CASHIER_ID,
    NOW,
    ORG_ID,
    SHIFT_ID,
    _insert_movement,
    _movement_payload,
    _new_session,
)
from test_user_cash_cuts import _closed_shift


def _grant_owner(session, code: str) -> None:
    permission_id = f"permission-tdd166-{code}"
    session.execute(
        models.permissions.insert().values(
            id=permission_id, code=code, description=code, created_at=NOW
        )
    )
    session.execute(
        models.role_permissions.insert().values(role_id=OWNER_ROLE_ID, permission_id=permission_id)
    )
    session.commit()


SEEDED_PURCHASE_CONCEPT_ID = "018f6f73-2d0a-74f0-8f1c-conc00000001"

# Names an auditor used to bypass the first phrase-based detector (Sol F1).
RESERVED_NAMES = [
    "COMPRAS EN EFECTIVO",
    "COMPRA EFECTIVO",
    "Compras efect.",
    "COMPRAS (EFECTIVO)",
    "COMPRAS DE CONTADO",
    "Compra en efectivo de verdura",
]


def _insert_legacy_concept(session, concept_id: str, code: str, name: str) -> None:
    """Concepts that already exist in production predate the creation guard."""
    session.execute(
        models.cash_movement_concepts.insert().values(
            id=concept_id,
            organization_id=ORG_ID,
            code=code,
            status="active",
            created_by_user_id=OWNER_ID,
            created_at=NOW - timedelta(days=1),
        )
    )
    session.execute(
        models.cash_movement_concept_versions.insert().values(
            id=f"{concept_id}-v1",
            concept_id=concept_id,
            version=1,
            name=name,
            allowed_movement_type="withdrawal",
            requires_reference=True,
            requires_evidence=True,
            valid_from=NOW - timedelta(days=1),
            created_by_user_id=OWNER_ID,
            created_at=NOW - timedelta(days=1),
        )
    )
    session.commit()


def _assert_withdrawal_blocked(session, concept_id: str, key: str) -> None:
    before = session.scalar(sa.select(sa.func.count()).select_from(models.cash_movements))
    with pytest.raises(BusinessError) as blocked:
        create_cash_movement(session, _movement_payload(concept_id), key, CASHIER_ID)
    assert blocked.value.code == "cash_purchase_requires_document"
    after = session.scalar(sa.select(sa.func.count()).select_from(models.cash_movements))
    assert after == before


@pytest.mark.parametrize(
    ("code", "name"),
    [
        *[(f"LEGACY_{index}", name) for index, name in enumerate(RESERVED_NAMES)],
        ("CASH_PURCHASE", "Abasto"),
        ("SUPPLY_PURCHASE", "Abasto"),
        ("COMPRA_EFECTIVO", "Abasto"),
    ],
)
def test_tdd_tc_513_legacy_reserved_concepts_block_manual_withdrawal(code: str, name: str) -> None:
    engine, session = _new_session()
    try:
        _insert_legacy_concept(session, f"concept-{code}", code, name)
        _assert_withdrawal_blocked(session, f"concept-{code}", f"mv-{code}")
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_513_seeded_purchase_concept_is_blocked_even_after_rename() -> None:
    engine, session = _new_session()
    try:
        # Seed 0054 uses code "001"; a renamed version must not re-enable the bypass.
        _insert_legacy_concept(session, SEEDED_PURCHASE_CONCEPT_ID, "001", "INSUMOS DEL DIA")
        _assert_withdrawal_blocked(session, SEEDED_PURCHASE_CONCEPT_ID, "mv-seeded")
    finally:
        session.close()
        engine.dispose()


@pytest.mark.parametrize("name", RESERVED_NAMES)
def test_tdd_tc_513_new_withdrawal_concepts_cannot_use_purchase_names(name: str) -> None:
    engine, session = _new_session()
    try:
        for movement_type in ("withdrawal", "both"):
            with pytest.raises(BusinessError) as rejected:
                create_cash_concept(
                    session,
                    _concept_payload(code="NUEVO", name=name, allowed_movement_type=movement_type),
                    f"concept-{movement_type}-{name}",
                    OWNER_ID,
                )
            assert rejected.value.code == "cash_concept_reserved_purchase"
        with pytest.raises(BusinessError) as reserved_code:
            create_cash_concept(
                session, _concept_payload(code="CASH_PURCHASE", name="Abasto"), "c-code", OWNER_ID
            )
        assert reserved_code.value.code == "cash_concept_reserved_purchase"
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_513_concept_cannot_be_versioned_into_purchase_name() -> None:
    engine, session = _new_session()
    try:
        concept = create_cash_concept(session, _concept_payload(), "concept-versioned", OWNER_ID)
        version_payload = _concept_payload(name="COMPRA EFECTIVO")
        version_payload.pop("code")
        with pytest.raises(BusinessError) as rejected:
            create_cash_concept_version(
                session, str(concept["id"]), version_payload, "version-1", OWNER_ID
            )
        assert rejected.value.code == "cash_concept_reserved_purchase"
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_513_regular_manual_withdrawal_and_deposit_still_allowed() -> None:
    engine, session = _new_session()
    try:
        concept = create_cash_concept(session, _concept_payload(), "concept-regular", OWNER_ID)
        created = create_cash_movement(
            session, _movement_payload(str(concept["id"])), "mv-regular", CASHIER_ID
        )
        assert created["summary_at_commit"]["expected_cash_cents"] == 8_000
        deposit_concept = create_cash_concept(
            session,
            _concept_payload(
                code="COMPRA_CAMBIO", name="Compra de morralla", allowed_movement_type="deposit"
            ),
            "concept-deposit",
            OWNER_ID,
        )
        # Reserved purchase concepts only block withdrawals, never deposits.
        deposit = create_cash_movement(
            session,
            _movement_payload(str(deposit_concept["id"]), movement_type="deposit"),
            "mv-deposit",
            CASHIER_ID,
        )
        assert deposit["movement"]["movement_type"] == "deposit"
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_514_retained_fund_validation_projection_and_suggestion() -> None:
    engine, session = _new_session()
    try:
        payload = _closed_shift(session)
        service = UserCashCutService(session)
        draft = service.create(payload, "tc514-create", OWNER_ID)["cash_cut"]
        assert draft["retained_fund_cents"] is None
        assert draft["withdrawn_cash_cents"] is None
        for bad in (-1, 10_001, True, "500"):
            with pytest.raises(BusinessError) as invalid:
                service.counted_cash(
                    draft["id"],
                    {"counted_cash_cents": 10_000, "retained_fund_cents": bad, "version": 1},
                    f"tc514-bad-{bad!r}",
                    OWNER_ID,
                )
            assert invalid.value.code == "cash_cut_scope_invalid"
        counted = service.counted_cash(
            draft["id"],
            {"counted_cash_cents": 10_000, "retained_fund_cents": 4_000, "version": 1},
            "tc514-count",
            OWNER_ID,
        )["cash_cut"]
        assert counted["retained_fund_cents"] == 4_000
        assert counted["withdrawn_cash_cents"] == 6_000
        # Suggestion only comes from FINALIZED cuts.
        assert suggested_opening_cash_cents(session, BRANCH_A, "CAJA-01") is None
        service.finalize(counted["id"], {"version": 2}, "tc514-finalize", OWNER_ID)
        assert suggested_opening_cash_cents(session, BRANCH_A, "CAJA-01") == 4_000
        assert suggested_opening_cash_cents(session, BRANCH_A, "CAJA-99") is None
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_514_counted_cash_without_retained_fund_stays_compatible() -> None:
    engine, session = _new_session()
    try:
        payload = _closed_shift(session)
        service = UserCashCutService(session)
        draft = service.create(payload, "tc514c-create", OWNER_ID)["cash_cut"]
        counted = service.counted_cash(
            draft["id"], {"counted_cash_cents": 10_000, "version": 1}, "tc514c-count", OWNER_ID
        )["cash_cut"]
        assert counted["retained_fund_cents"] is None
        assert counted["withdrawn_cash_cents"] is None
    finally:
        session.close()
        engine.dispose()


def _seed_shift_activity(session) -> None:
    order_id = "order-tdd166"
    session.execute(
        models.orders.insert().values(
            id=order_id,
            organization_id=ORG_ID,
            branch_id=BRANCH_A,
            cash_shift_id=SHIFT_ID,
            folio="TDD166-1",
            channel="POS",
            status="CLOSED",
            total_cents=50_000,
            created_at=NOW + timedelta(minutes=5),
        )
    )
    for index, (method, cents) in enumerate(
        [("cash", 20_000), ("debit_card", 15_000), ("transfer", 10_000), ("credit_card", 5_000)]
    ):
        session.execute(
            models.payments.insert().values(
                id=f"payment-tdd166-{index}",
                organization_id=ORG_ID,
                branch_id=BRANCH_A,
                order_id=order_id,
                cash_shift_id=SHIFT_ID,
                method=method,
                status="CONFIRMED",
                amount_cents=cents,
                settlement_group_id=order_id,
                leg_index=index,
                confirmed_at=NOW + timedelta(minutes=10),
                created_at=NOW + timedelta(minutes=10),
            )
        )
    within = NOW + timedelta(minutes=15)
    _insert_movement(session, "mv-manual", "withdrawal", 1_000, created_at=within)
    _insert_movement(
        session, "mv-expense", "withdrawal", 500, created_at=within, source_type="EXPENSE"
    )
    _insert_movement(
        session, "mv-purchase", "withdrawal", 1_500, created_at=within, source_type="PURCHASE"
    )
    _insert_movement(session, "mv-deposit", "deposit", 2_000, created_at=within)
    # Compensation of the manual withdrawal: shown as a reversal, never as a deposit (Sol F3).
    _insert_movement(
        session,
        "mv-compensation",
        "deposit",
        1_000,
        created_at=within,
        source_type="COMPENSATION",
        compensates_movement_id="mv-manual",
    )
    for folio, method, total, confirmed_at, status in [
        ("TRF-1", "transfer", "400.00", NOW + timedelta(minutes=20), "confirmed"),
        ("CARD-1", "card", "100.00", NOW + timedelta(minutes=20), "confirmed"),
        ("OTHER-1", "other", "250.00", NOW + timedelta(minutes=20), "confirmed"),
        ("TRF-OUT", "transfer", "999.00", NOW + timedelta(hours=3), "confirmed"),
        ("TRF-DRAFT", "transfer", "111.00", NOW + timedelta(minutes=20), "draft"),
        ("CASH-1", "cash", "15.00", NOW + timedelta(minutes=20), "confirmed"),
    ]:
        session.execute(
            models.purchase_documents.insert().values(
                id=f"purchase-{folio}",
                organization_id=ORG_ID,
                branch_id=BRANCH_A,
                supplier_id="supplier-tdd166",
                document_type="NOTE",
                folio=folio,
                document_date=NOW,
                subtotal=Decimal(total),
                discount_total=Decimal("0"),
                tax_total=Decimal("0"),
                total=Decimal(total),
                payment_method=method,
                paid_from_cash=method == "cash",
                status=status,
                created_by=OWNER_ID,
                created_at=NOW,
                confirmed_at=confirmed_at if status == "confirmed" else None,
            )
        )
    session.commit()


def test_tdd_tc_515_print_summary_is_finalized_only_and_authoritative() -> None:
    engine, session = _new_session()
    try:
        _seed_shift_activity(session)
        payload = _closed_shift(session)
        _grant_owner(session, "cash.user_cut.read")
        service = UserCashCutService(session)
        draft = service.create(payload, "tc515-create", OWNER_ID)["cash_cut"]
        with pytest.raises(BusinessError) as premature:
            service.print_summary(draft["id"], OWNER_ID)
        assert premature.value.code == "cash_cut_not_finalized"
        # expected = 10,000 + 20,000 + (2,000 + 1,000) - (1,000 + 500 + 1,500) = 30,000
        counted = service.counted_cash(
            draft["id"],
            {"counted_cash_cents": 29_900, "retained_fund_cents": 10_000, "version": 1},
            "tc515-count",
            OWNER_ID,
        )["cash_cut"]
        with pytest.raises(BusinessError) as still_blind:
            service.print_summary(counted["id"], OWNER_ID)
        assert still_blind.value.code == "cash_cut_not_finalized"
        service.finalize(counted["id"], {"version": 2}, "tc515-finalize", OWNER_ID)

        summary = service.print_summary(counted["id"], OWNER_ID)
        assert summary["cash_cut_id"] == counted["id"]
        assert summary["register_code"] == "CAJA-01"
        assert summary["payments_by_method"] == {
            "cash": 20_000,
            "debit": 15_000,
            "credit": 5_000,
            "transfer": 10_000,
            "platform": 0,
            "other": 0,
        }
        assert summary["payments_total_cents"] == 50_000
        assert summary["cash_movements"] == {
            "opening_cash_cents": 10_000,
            "cash_sales_cents": 20_000,
            "deposits_cents": 2_000,
            "reversals_cents": 1_000,
            "manual_withdrawals_cents": 1_000,
            "cash_expenses_cents": 500,
            "cash_purchases_cents": 1_500,
        }
        # Purchase methods are cash/transfer/card/other; none of them touches the drawer.
        assert summary["non_cash_purchases"] == {
            "count": 3,
            "total_cents": 75_000,
            "by_method": {"transfer": 40_000, "card": 10_000, "other": 25_000},
        }
        assert summary["reconciliation"] == {
            "expected_cash_cents": 30_000,
            "counted_cash_cents": 29_900,
            "difference_cents": -100,
            "retained_fund_cents": 10_000,
            "withdrawn_cash_cents": 19_900,
        }

        # Sol F4: any ledger drift after FINALIZED must fail closed, never print a wrong arqueo.
        _insert_movement(
            session, "mv-late", "withdrawal", 700, created_at=NOW + timedelta(minutes=30)
        )
        session.commit()
        with pytest.raises(BusinessError) as drift:
            service.print_summary(counted["id"], OWNER_ID)
        assert drift.value.code == "cash_cut_print_inconsistent"
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_514_suggestion_never_falls_back_to_an_older_cut() -> None:
    engine, session = _new_session()
    try:
        payload = _closed_shift(session)
        service = UserCashCutService(session)
        draft = service.create(payload, "tc514s-create", OWNER_ID)["cash_cut"]
        service.counted_cash(
            draft["id"],
            {"counted_cash_cents": 10_000, "retained_fund_cents": 4_000, "version": 1},
            "tc514s-count",
            OWNER_ID,
        )
        service.finalize(draft["id"], {"version": 2}, "tc514s-finalize", OWNER_ID)
        assert suggested_opening_cash_cents(session, BRANCH_A, "CAJA-01") == 4_000
        # A newer FINALIZED cut of the same register that did not record a retained fund.
        newer_shift, later = "shift-tdd166-newer", NOW + timedelta(days=1)
        session.execute(
            models.cash_shifts.insert().values(
                id=newer_shift,
                organization_id=ORG_ID,
                branch_id=BRANCH_A,
                register_code="CAJA-01",
                status="OPERATIVELY_CLOSED",
                opening_cash_cents=4_000,
                opened_at=later,
                closed_at=later + timedelta(hours=1),
                created_at=later,
            )
        )
        original = (
            session.execute(
                sa.select(models.user_cash_cuts).where(models.user_cash_cuts.c.id == draft["id"])
            )
            .mappings()
            .one()
        )
        session.execute(
            models.user_cash_cuts.insert().values(
                **{
                    **dict(original),
                    "id": "cut-tdd166-newer",
                    "cash_shift_id": newer_shift,
                    "period_start": later,
                    "period_end": later + timedelta(hours=1),
                    "retained_fund_cents": None,
                    "finalized_at": original["finalized_at"] + timedelta(hours=1),
                }
            )
        )
        session.commit()
        assert suggested_opening_cash_cents(session, BRANCH_A, "CAJA-01") is None
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_515_print_summary_requires_read_permission() -> None:
    engine, session = _new_session()
    try:
        payload = _closed_shift(session)
        service = UserCashCutService(session)
        draft = service.create(payload, "tc515p-create", OWNER_ID)["cash_cut"]
        service.counted_cash(
            draft["id"], {"counted_cash_cents": 10_000, "version": 1}, "tc515p-count", OWNER_ID
        )
        service.finalize(draft["id"], {"version": 2}, "tc515p-finalize", OWNER_ID)
        with pytest.raises(Exception) as denied:
            service.print_summary(draft["id"], CASHIER_ID)
        assert type(denied.value).__name__ == "AuthorizationError"
    finally:
        session.close()
        engine.dispose()


def test_tdd_tc_515_print_summary_route_is_registered() -> None:
    from restaurant_os.api import router

    paths = {getattr(route, "path", "") for route in router.routes}
    assert any(path.endswith("/cash/user-cuts/{cash_cut_id}/print-summary") for path in paths)
